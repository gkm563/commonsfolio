"""
CommonsFolio — Wikimedia Commons Contributor Portfolio, Topic Breakdown & Impact Explorer.
Serves the interactive UI and REST API endpoints for local use, Vercel, and Wikimedia Toolforge.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
import sys
import urllib.parse
from typing import Any, Dict, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.analytics import summarize_portfolio
from core.commons_explorer import CommonsFolioClient
from core.curation import (
    CurationSafetyError,
    apply_category_batch_to_commons,
    preview_bulk_category_edits,
    search_commons_categories,
    suggest_categories_for_text,
)

logger = logging.getLogger(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "public" if os.path.isdir(os.path.join(BASE_DIR, "public")) else "static")
explorer = CommonsFolioClient()

MAX_JSON_BODY_BYTES = 64 * 1024  # 64 KB cap for /api/global-usage

SECURITY_HEADERS = [
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "SAMEORIGIN"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
]


def resolve_safe_static_path(url_path: str) -> Optional[str]:
    unquoted = urllib.parse.unquote(url_path or "")
    if "\x00" in unquoted:
        return None
    parts = [p for p in unquoted.split("/") if p]
    if any(p in (".", "..") for p in parts):
        return None
    real_root = os.path.realpath(STATIC_DIR)
    candidate = os.path.realpath(os.path.join(real_root, *parts)) if parts else real_root
    if candidate != real_root and not candidate.startswith(real_root + os.sep):
        return None
    if os.path.isfile(candidate):
        return candidate
    return None


def _guess_content_type(filepath: str) -> str:
    low = filepath.lower()
    if low.endswith(".html"):
        return "text/html; charset=utf-8"
    if low.endswith(".css"):
        return "text/css; charset=utf-8"
    if low.endswith(".js"):
        return "application/javascript; charset=utf-8"
    if low.endswith(".xml"):
        return "application/xml; charset=utf-8"
    if low.endswith(".txt"):
        return "text/plain; charset=utf-8"
    if low.endswith(".webmanifest"):
        return "application/manifest+json; charset=utf-8"
    if low.endswith(".json"):
        return "application/json; charset=utf-8"
    if low.endswith(".png"):
        return "image/png"
    if low.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if low.endswith(".webp"):
        return "image/webp"
    if low.endswith(".svg"):
        return "image/svg+xml"
    if low.endswith(".ico"):
        return "image/x-icon"
    return "application/octet-stream"


def _handle_api_get(path: str, query: Dict[str, list]) -> tuple:
    clean_path = path.rstrip("/")
    if clean_path in ("/healthz", "/api/health", "/api/health.py", "/api/healthz"):
        return 200, {"status": "healthy", "service": "CommonsFolio", "app": "CommonsFolio"}

    if clean_path in ("/api/user-info", "/api/user-info.py"):
        raw_user = (query.get("user") or [""])[0]
        try:
            info = explorer.fetch_user_info(raw_user)
            return 200, {"success": True, "user": info}
        except ValueError as exc:
            return 400, {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.exception("Error fetching user info: %s", exc)
            return 502, {"success": False, "error": "Could not fetch user profile from Wikimedia Commons."}

    if clean_path in ("/api/user-uploads", "/api/user-uploads.py"):
        raw_user = (query.get("user") or [""])[0]
        cont = (query.get("continue") or [""])[0]
        raw_limit = (query.get("limit") or ["200"])[0]
        try:
            limit_val = int(raw_limit)
        except ValueError:
            limit_val = 200
        try:
            data = explorer.fetch_uploads_chunk(raw_user, gaicontinue=cont, limit=limit_val)
            return 200, {"success": True, **data}
        except ValueError as exc:
            return 400, {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.exception("Error fetching user uploads: %s", exc)
            return 502, {"success": False, "error": "Could not fetch uploads from Wikimedia Commons."}

    if clean_path in ("/api/user-summary", "/api/user-summary.py"):
        raw_user = (query.get("user") or [""])[0]
        raw_sample = (query.get("sample") or ["100"])[0]
        try:
            sample_limit = max(1, min(int(raw_sample), 250))
        except ValueError:
            sample_limit = 100
        try:
            info = explorer.fetch_user_info(raw_user)
            chunk = explorer.fetch_uploads_chunk(info["username"], limit=sample_limit)
            summary = summarize_portfolio(chunk.get("items") or [])
            return 200, {
                "success": True,
                "user": info,
                "sample_count": chunk.get("count", 0),
                "has_more": bool(chunk.get("has_more")),
                "summary": summary,
            }
        except ValueError as exc:
            return 400, {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.exception("Error fetching user summary: %s", exc)
            return 502, {"success": False, "error": "Could not compute portfolio summary."}

    if clean_path in ("/api/categories", "/api/categories.py"):
        q = (query.get("q") or [""])[0]
        try:
            return 200, {"success": True, "categories": search_commons_categories(q)}
        except Exception as exc:
            logger.exception("Category autocomplete failed: %s", exc)
            return 502, {"success": False, "categories": [], "error": "Could not search Wikimedia Commons categories."}

    if clean_path in ("/api/categories/suggest", "/api/categories/suggest.py"):
        q = (query.get("q") or [""])[0]
        try:
            return 200, {"success": True, "categories": suggest_categories_for_text(q)}
        except Exception as exc:
            logger.exception("Category suggestion failed: %s", exc)
            return 502, {"success": False, "categories": [], "error": "Could not suggest categories."}

    return 404, {"success": False, "error": "Not Found"}


def _handle_api_post(path: str, raw_body: bytes) -> tuple:
    clean_path = path.rstrip("/")
    allowed_post = (
        "/api/global-usage",
        "/api/global-usage.py",
        "/api/impact-stats",
        "/api/impact-stats.py",
        "/api/curate/preview",
        "/api/curate/preview.py",
        "/api/curate/apply",
        "/api/curate/apply.py",
    )
    if clean_path not in allowed_post:
        return 404, {"success": False, "error": "Not Found"}

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        return 400, {"success": False, "error": "Invalid JSON body."}

    if not isinstance(payload, dict):
        return 400, {"success": False, "error": "Invalid JSON payload."}

    if clean_path in ("/api/curate/preview", "/api/curate/preview.py"):
        try:
            report = preview_bulk_category_edits(
                raw_titles=payload.get("titles") or [],
                add_categories=payload.get("add_categories") or [],
                remove_categories=payload.get("remove_categories") or [],
            )
            return 200, {"success": True, "report": report}
        except ValueError as exc:
            return 400, {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.exception("Bulk curation preview failed: %s", exc)
            return 502, {"success": False, "error": "Could not preview Commons wikitext changes."}

    if clean_path in ("/api/curate/apply", "/api/curate/apply.py"):
        try:
            res = apply_category_batch_to_commons(
                raw_titles=payload.get("titles") or [],
                add_categories=payload.get("add_categories") or [],
                remove_categories=payload.get("remove_categories") or [],
                auth_mode=payload.get("auth_mode") or "oauth2",
                oauth_token=payload.get("oauth_token") or "",
                bot_username=payload.get("bot_username") or "",
                bot_password=payload.get("bot_password") or "",
            )
            return 200, {"success": True, **res}
        except CurationSafetyError as exc:
            return 403, {"success": False, "error": str(exc)}
        except ValueError as exc:
            return 400, {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.exception("Bulk curation apply failed: %s", exc)
            return 502, {"success": False, "error": "Could not update Wikimedia Commons file pages."}

    if clean_path in ("/api/impact-stats", "/api/impact-stats.py"):
        items = payload.get("items")
        if not isinstance(items, list):
            return 400, {"success": False, "error": "Request must include an 'items' array."}
        if not items:
            return 200, {"success": True, "impact": {}}
        try:
            impact = explorer.fetch_impact_stats(items)
            return 200, {"success": True, "impact": impact}
        except Exception as exc:
            logger.exception("Error fetching impact stats: %s", exc)
            return 502, {"success": False, "error": "Could not fetch image views and usage stats."}

    if not isinstance(payload.get("titles"), list):
        return 400, {"success": False, "error": "Request must include a 'titles' array."}

    titles = payload["titles"]
    if not titles:
        return 200, {"success": True, "usage": {}}

    try:
        usage = explorer.fetch_global_usage(titles)
        return 200, {"success": True, "usage": usage}
    except Exception as exc:
        logger.exception("Error fetching global usage: %s", exc)
        return 502, {"success": False, "error": "Could not fetch Wikipedia usage stats from Wikimedia Commons."}


class ExplorerHandler(BaseHTTPRequestHandler):
    def _send_security_headers(self):
        for k, v in SECURITY_HEADERS:
            self.send_header(k, v)

    def _send_json(self, data: Dict[str, Any], status: int = 200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            fp = os.path.join(STATIC_DIR, "index.html")
            with open(fp, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(content)
            return

        if path.startswith("/api/") or path == "/healthz":
            status, payload = _handle_api_get(path, query)
            self._send_json(payload, status=status)
            return

        safe_file = resolve_safe_static_path(path)
        if safe_file:
            with open(safe_file, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", _guess_content_type(safe_file))
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(content)
            return

        self._send_json({"success": False, "error": "Not Found"}, status=404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        raw_len = self.headers.get("Content-Length")
        try:
            length = int(raw_len or 0)
        except ValueError:
            self._send_json({"success": False, "error": "Invalid Content-Length."}, status=400)
            return
        if length < 0 or length > MAX_JSON_BODY_BYTES:
            self._send_json({"success": False, "error": "Request body exceeds 64 KB limit."}, status=413)
            return
        body = self.rfile.read(length) if length > 0 else b"{}"
        status, payload = _handle_api_post(parsed.path, body)
        self._send_json(payload, status=status)

    def log_message(self, format, *args):
        sys.stderr.write(f"[{self.log_date_time_string()}] {format % args}\n")


_STATUS_TEXT = {
    200: "200 OK",
    400: "400 Bad Request",
    404: "404 Not Found",
    405: "405 Method Not Allowed",
    413: "413 Payload Too Large",
    502: "502 Bad Gateway",
}


def _wsgi_json(start_response, status: int, payload: Dict[str, Any]):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    start_response(
        _STATUS_TEXT.get(status, f"{status} Error"),
        [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ] + SECURITY_HEADERS,
    )
    return [body]


def app(environ, start_response):
    """PEP 3333 WSGI entry point for Wikimedia Toolforge (uWSGI / Gunicorn) & Vercel."""
    method = (environ.get("REQUEST_METHOD") or "GET").upper()
    path = environ.get("PATH_INFO") or "/"

    if method == "POST":
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            return _wsgi_json(start_response, 400, {"success": False, "error": "Invalid Content-Length."})
        if length < 0 or length > MAX_JSON_BODY_BYTES:
            return _wsgi_json(start_response, 413, {"success": False, "error": "Request body exceeds 64 KB limit."})
        wsgi_input = environ.get("wsgi.input")
        raw_body = wsgi_input.read(length) if wsgi_input and length > 0 else b"{}"
        status, payload = _handle_api_post(path, raw_body)
        return _wsgi_json(start_response, status, payload)

    if method != "GET":
        return _wsgi_json(start_response, 405, {"success": False, "error": "Method Not Allowed"})

    qs = environ.get("QUERY_STRING") or ""
    query = urllib.parse.parse_qs(qs)

    if path in ("/", "/index.html"):
        fp = os.path.join(STATIC_DIR, "index.html")
        with open(fp, "rb") as f:
            content = f.read()
        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(content)))] + SECURITY_HEADERS)
        return [content]

    if path.startswith("/api/") or path == "/healthz":
        status, payload = _handle_api_get(path, query)
        return _wsgi_json(start_response, status, payload)

    safe_file = resolve_safe_static_path(path)
    if safe_file:
        with open(safe_file, "rb") as f:
            content = f.read()
        start_response(
            "200 OK",
            [
                ("Content-Type", _guess_content_type(safe_file)),
                ("Content-Length", str(len(content))),
                ("Cache-Control", "public, max-age=3600"),
            ] + SECURITY_HEADERS,
        )
        return [content]

    body = json.dumps({"success": False, "error": "Not Found"}).encode("utf-8")
    start_response("404 Not Found", [("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(body)))] + SECURITY_HEADERS)
    return [body]


application = app


def run(port: int = 8788):
    server = ThreadingHTTPServer(("127.0.0.1", port), ExplorerHandler)
    server.daemon_threads = True
    print("===========================================================")
    print(f" CommonsFolio running at http://127.0.0.1:{port}/")
    print("===========================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping CommonsFolio...")
        server.server_close()


if __name__ == "__main__":
    run(int(os.environ.get("PORT", 8788)))

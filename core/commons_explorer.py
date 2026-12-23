"""
CommonsFolio Wikimedia Commons Client.
Fetches a contributor's uploaded files in fast 200-item batches via MediaWiki
`list=allimages` (exact `aicontinue` pagination) + parallel 50-title
`prop=imageinfo` metadata enrichment (`ImageDescription`, `Categories`,
`DateTimeOriginal`, `Assessments`, `thumburl`) and on-demand `prop=globalusage`
impact lookups in a polite, Toolforge-safe way with automatic retries.
"""

from concurrent.futures import ThreadPoolExecutor
import html
import re
from typing import Any, Dict, List

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = (
    "CommonsFolio/1.0 "
    "(https://commonsfolio.toolforge.org; https://meta.wikimedia.org/wiki/User:Gkm563) "
    f"python-requests/{requests.__version__}"
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_INVALID_USER_CHARS_RE = re.compile(r"[#<>\[\]|\{\}/]")

# Noisy maintenance/license categories de-emphasized in topic chips (still searchable)
_MAINTENANCE_CAT_PREFIXES = (
    "cc-by",
    "cc-zero",
    "cc0",
    "gfdl",
    "self-published work",
    "creative commons",
    "pd-",
    "pages using ",
    "files ",
    "media ",
    "images ",
    "all ",
    "wikidata",
    "structured data",
    "missing sdc",
    "taken with ",
    "uploaded ",
    "quality images",
    "featured pictures",
    "valued images",
    "license ",
    "items with ",
)


def normalize_username(raw_user: str) -> str:
    """Normalizes and validates a Wikimedia Commons username."""
    clean = (raw_user or "").strip()
    clean = re.sub(r"^User\s*:\s*", "", clean, flags=re.IGNORECASE).strip()
    clean = clean.replace("_", " ")
    if not clean or len(clean) > 85 or _INVALID_USER_CHARS_RE.search(clean):
        raise ValueError("Enter a valid Wikimedia Commons username (e.g. Gkm563).")
    return clean[0].upper() + clean[1:] if len(clean) > 1 else clean.upper()


def _clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    stripped = _HTML_TAG_RE.sub(" ", str(raw))
    unescaped = html.unescape(stripped)
    return re.sub(r"\s+", " ", unescaped).strip()


def _is_maintenance_category(cat_name: str) -> bool:
    low = cat_name.lower().strip()
    if any(low.startswith(p) for p in _MAINTENANCE_CAT_PREFIXES):
        return True
    if "missing sdc" in low or "uploaded with" in low or "taken on " in low:
        return True
    return False


def _parse_categories(raw_pipe_cats: str) -> List[str]:
    if not raw_pipe_cats:
        return []
    seen = set()
    out: List[str] = []
    for part in str(raw_pipe_cats).split("|"):
        c = part.strip()
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out


def _parse_assessments(raw_assessments: str) -> List[str]:
    if not raw_assessments:
        return []
    out: List[str] = []
    for part in str(raw_assessments).split("|"):
        val = part.strip().lower()
        if val and val not in out:
            out.append(val)
    return out


def _mime_short(mime: str) -> str:
    m = (mime or "").lower()
    if "jpeg" in m or "jpg" in m:
        return "JPEG"
    if "png" in m:
        return "PNG"
    if "webp" in m:
        return "WEBP"
    if "tiff" in m:
        return "TIFF"
    if "svg" in m:
        return "SVG"
    if "pdf" in m:
        return "PDF"
    if "webm" in m or "ogg" in m or "video" in m:
        return "MEDIA"
    return (mime.split("/")[-1].upper() if "/" in m else "FILE")[:8]


class CommonsUserExplorer:
    """Thread-safe, retry-hardened client for exploring a Wikimedia Commons contributor's uploads."""

    def __init__(self, api_url: str = COMMONS_API_URL):
        self.api_url = api_url
        self.session = requests.Session()
        retry = Retry(
            total=3,
            connect=2,
            read=2,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=8)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update({"User-Agent": USER_AGENT})

    def _api_get_json(self, params: Dict[str, Any], timeout: int = 20) -> Dict[str, Any]:
        resp = self.session.get(self.api_url, params=params, timeout=timeout)
        resp.raise_for_status()
        try:
            payload = resp.json()
        except ValueError as exc:
            raise RuntimeError("Wikimedia Commons returned an unexpected non-JSON response.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Wikimedia Commons returned an invalid response structure.")
        if "error" in payload:
            err = payload["error"]
            raise RuntimeError(err.get("info") or err.get("code") or "Wikimedia API error.")
        return payload

    def fetch_user_info(self, raw_username: str) -> Dict[str, Any]:
        username = normalize_username(raw_username)
        payload = self._api_get_json(
            {
                "action": "query",
                "list": "users",
                "ususers": username,
                "usprop": "editcount|registration|groups",
                "format": "json",
            },
            timeout=15,
        )
        users = (payload.get("query") or {}).get("users") or []
        if not users:
            raise ValueError(f"User '{username}' not found on Wikimedia Commons.")
        u = users[0]
        if u.get("missing") is not None or u.get("invalid") is not None:
            raise ValueError(f"User '{username}' does not exist on Wikimedia Commons.")
        canon = u.get("name") or username
        return {
            "username": canon,
            "userid": u.get("userid"),
            "editcount": u.get("editcount", 0),
            "registration": (u.get("registration") or "")[:10],
            "groups": [g for g in (u.get("groups") or []) if g not in ("*", "user")],
            "user_page_url": f"https://commons.wikimedia.org/wiki/User:{canon.replace(' ', '_')}",
            "list_files_url": f"https://commons.wikimedia.org/wiki/Special:ListFiles/{canon.replace(' ', '_')}",
        }

    def _enrich_metadata_batch(self, titles_chunk: List[str], thumb_width: int) -> Dict[str, Dict[str, Any]]:
        if not titles_chunk:
            return {}
        try:
            payload = self._api_get_json(
                {
                    "action": "query",
                    "titles": "|".join(titles_chunk),
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiextmetadatafilter": "ImageDescription|Categories|DateTimeOriginal|Assessments",
                    "iiurlwidth": thumb_width,
                    "format": "json",
                },
                timeout=22,
            )
        except Exception:
            return {}

        pages = (payload.get("query") or {}).get("pages") or {}
        enriched: Dict[str, Dict[str, Any]] = {}
        for page in pages.values():
            title = page.get("title") or ""
            infos = page.get("imageinfo") or []
            if not title:
                continue
            ii = infos[0] if infos else {}
            ext = ii.get("extmetadata") or {}
            enriched[title] = {
                "pageid": page.get("pageid"),
                "thumburl": ii.get("thumburl") or "",
                "extmetadata": ext,
            }
        return enriched

    def fetch_uploads_chunk(
        self,
        raw_username: str,
        gaicontinue: str = "",
        limit: int = 200,
        thumb_width: int = 360,
    ) -> Dict[str, Any]:
        username = normalize_username(raw_username)
        safe_limit = max(20, min(500, int(limit or 200)))
        safe_thumb = max(160, min(640, int(thumb_width or 360)))

        params: Dict[str, Any] = {
            "action": "query",
            "list": "allimages",
            "aiuser": username,
            "aisort": "timestamp",
            "aidir": "descending",
            "ailimit": safe_limit,
            "aiprop": "url|timestamp|size|mime",
            "format": "json",
        }
        if gaicontinue:
            params["aicontinue"] = gaicontinue

        payload = self._api_get_json(params, timeout=25)
        raw_imgs = (payload.get("query") or {}).get("allimages") or []
        next_cont = (payload.get("continue") or {}).get("aicontinue") or ""

        titles = [
            f"File:{img['name']}" if not str(img.get("title") or "").startswith("File:") else img["title"]
            for img in raw_imgs
            if img.get("title") or img.get("name")
        ]
        chunks = [titles[i : i + 50] for i in range(0, len(titles), 50)]
        enriched_map: Dict[str, Dict[str, Any]] = {}
        if len(chunks) == 1:
            enriched_map.update(self._enrich_metadata_batch(chunks[0], safe_thumb))
        elif chunks:
            with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
                for batch_res in pool.map(lambda ch: self._enrich_metadata_batch(ch, safe_thumb), chunks):
                    enriched_map.update(batch_res)

        items: List[Dict[str, Any]] = []
        for img in raw_imgs:
            title = img.get("title") or f"File:{img.get('name', '')}"
            if not title or title == "File:":
                continue
            extra = enriched_map.get(title, {})
            ext = extra.get("extmetadata") or {}
            raw_cats = (ext.get("Categories") or {}).get("value") or ""
            all_cats = _parse_categories(raw_cats)
            topic_cats = [c for c in all_cats if not _is_maintenance_category(c)]
            desc_raw = (ext.get("ImageDescription") or {}).get("value") or ""
            desc_clean = _clean_html_text(desc_raw)
            date_orig = _clean_html_text((ext.get("DateTimeOriginal") or {}).get("value") or "")
            assessments = _parse_assessments((ext.get("Assessments") or {}).get("value") or "")

            ts = img.get("timestamp") or ""
            width = int(img.get("width") or 0)
            height = int(img.get("height") or 0)
            size_bytes = int(img.get("size") or 0)
            mime = img.get("mime") or ""
            short_title = re.sub(r"^File:", "", title, flags=re.IGNORECASE)

            items.append({
                "pageid": extra.get("pageid") or title,
                "title": title,
                "short_title": short_title,
                "description": desc_clean,
                "categories": all_cats,
                "topic_categories": topic_cats,
                "assessments": assessments,
                "timestamp": ts,
                "upload_date": ts[:10],
                "upload_year": ts[:4] if len(ts) >= 4 and ts[:4].isdigit() else "",
                "date_taken": date_orig[:19],
                "width": width,
                "height": height,
                "megapixels": round((width * height) / 1_000_000, 2) if width and height else 0.0,
                "size": size_bytes,
                "mime": mime,
                "mime_short": _mime_short(mime),
                "url": img.get("url") or "",
                "thumburl": extra.get("thumburl") or img.get("url") or "",
                "descriptionurl": img.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
            })

        return {
            "username": username,
            "count": len(items),
            "items": items,
            "next_continue": next_cont,
            "has_more": bool(next_cont),
        }

    def _fetch_global_usage_batch(self, titles_chunk: List[str]) -> Dict[str, Dict[str, Any]]:
        if not titles_chunk:
            return {}
        try:
            payload = self._api_get_json(
                {
                    "action": "query",
                    "titles": "|".join(titles_chunk),
                    "prop": "globalusage",
                    "gulimit": 100,
                    "guprop": "url|namespace",
                    "format": "json",
                },
                timeout=18,
            )
        except Exception:
            return {}

        pages = (payload.get("query") or {}).get("pages") or {}
        out: Dict[str, Dict[str, Any]] = {}
        for page in pages.values():
            title = page.get("title") or ""
            if not title:
                continue
            usages = page.get("globalusage") or []
            wikis = sorted({u.get("wiki", "") for u in usages if u.get("wiki")})
            out[title] = {
                "usage_count": len(usages),
                "wiki_count": len(wikis),
                "usages": [
                    {
                        "wiki": u.get("wiki", ""),
                        "title": u.get("title", ""),
                        "url": u.get("url", ""),
                    }
                    for u in usages[:12]
                ],
            }
        return out

    def fetch_global_usage(self, raw_titles: List[str]) -> Dict[str, Dict[str, Any]]:
        """Fetches cross-wiki usage counts & links for up to 100 File titles safely."""
        clean_titles: List[str] = []
        seen = set()
        for t in (raw_titles or []):
            s = str(t or "").strip()
            if not s:
                continue
            if not s.lower().startswith("file:"):
                s = f"File:{s}"
            if len(s) > 255 or s in seen:
                continue
            seen.add(s)
            clean_titles.append(s)
            if len(clean_titles) >= 100:
                break

        if not clean_titles:
            return {}

        chunks = [clean_titles[i : i + 25] for i in range(0, len(clean_titles), 25)]
        results: Dict[str, Dict[str, Any]] = {}
        if len(chunks) == 1:
            results.update(self._fetch_global_usage_batch(chunks[0]))
        else:
            with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
                for batch_res in pool.map(self._fetch_global_usage_batch, chunks):
                    results.update(batch_res)
        return results


CommonsFolioClient = CommonsUserExplorer

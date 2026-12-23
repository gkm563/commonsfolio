"""
Vercel Serverless entry point for CommonsFolio API.
Delegates cleanly to app._handle_api_get and app._handle_api_post.
"""

from http.server import BaseHTTPRequestHandler
import json
import os
import sys
import urllib.parse

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app import MAX_JSON_BODY_BYTES, SECURITY_HEADERS, _handle_api_get, _handle_api_post


class handler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in SECURITY_HEADERS:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        status, payload = _handle_api_get(parsed.path, query)
        self._send_json(payload, status=status)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send_json({"success": False, "error": "Invalid Content-Length."}, status=400)
            return
        if length < 0 or length > MAX_JSON_BODY_BYTES:
            self._send_json({"success": False, "error": "Request body exceeds 64 KB limit."}, status=413)
            return
        body = self.rfile.read(length) if length > 0 else b"{}"
        status, payload = _handle_api_post(parsed.path, body)
        self._send_json(payload, status=status)

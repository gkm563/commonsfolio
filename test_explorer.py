"""
Automated unit, WSGI, HTTP server, and frontend JS syntax tests for CommonsFolio.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch

from app import ExplorerHandler, app as wsgi_app, resolve_safe_static_path
from core.commons_explorer import CommonsFolioClient, normalize_username


class TestCommonsFolio(unittest.TestCase):
    def test_username_normalization(self):
        self.assertEqual(normalize_username("gkm563"), "Gkm563")
        self.assertEqual(normalize_username("User:Suyash.dwivedi"), "Suyash.dwivedi")
        self.assertEqual(normalize_username("John_Doe"), "John Doe")
        with self.assertRaises(ValueError):
            normalize_username("")
        with self.assertRaises(ValueError):
            normalize_username("Bad<User>")

    def test_fetch_uploads_chunk_parses_metadata_year_and_categories(self):
        client = CommonsFolioClient()
        mock_list_payload = {
            "continue": {"aicontinue": "20261219|Next.jpg", "continue": "-||"},
            "query": {
                "allimages": [
                    {
                        "name": "IIT_BHU_Lecture_Hall_01.jpg",
                        "title": "File:IIT BHU Lecture Hall 01.jpg",
                        "timestamp": "2026-12-19T10:00:00Z",
                        "size": 123456,
                        "width": 1600,
                        "height": 1200,
                        "mime": "image/jpeg",
                        "url": "https://upload.wikimedia.org/example.jpg",
                        "descriptionurl": "https://commons.wikimedia.org/wiki/File:IIT_BHU_Lecture_Hall_01.jpg",
                    }
                ]
            },
        }
        mock_meta_payload = {
            "query": {
                "pages": {
                    "101": {
                        "pageid": 101,
                        "title": "File:IIT BHU Lecture Hall 01.jpg",
                        "imageinfo": [
                            {
                                "thumburl": "https://thumb.wikimedia.org/example.jpg",
                                "extmetadata": {
                                    "ImageDescription": {"value": "<p>Keynote at <b>IIT BHU</b></p>"},
                                    "Categories": {"value": "Self-published work|CC-Zero|IIT BHU|Hacktoberfest 2026"},
                                    "DateTimeOriginal": {"value": "2026-12-19 09:30:00"},
                                    "Assessments": {"value": "quality"},
                                },
                            }
                        ],
                    }
                }
            }
        }
        r1 = MagicMock()
        r1.json.return_value = mock_list_payload
        r1.raise_for_status.return_value = None
        r2 = MagicMock()
        r2.json.return_value = mock_meta_payload
        r2.raise_for_status.return_value = None

        with patch.object(client.session, "get", side_effect=[r1, r2]):
            res = client.fetch_uploads_chunk("gkm563", limit=200)

        self.assertEqual(res["username"], "Gkm563")
        self.assertEqual(res["count"], 1)
        self.assertTrue(res["has_more"])
        self.assertEqual(res["next_continue"], "20261219|Next.jpg")

        item = res["items"][0]
        self.assertEqual(item["short_title"], "IIT BHU Lecture Hall 01.jpg")
        self.assertEqual(item["description"], "Keynote at IIT BHU")
        self.assertEqual(item["upload_year"], "2026")
        self.assertEqual(item["megapixels"], 1.92)
        self.assertEqual(item["mime_short"], "JPEG")
        self.assertIn("IIT BHU", item["topic_categories"])
        self.assertNotIn("Self-published work", item["topic_categories"])
        self.assertNotIn("CC-Zero", item["topic_categories"])
        self.assertIn("Self-published work", item["categories"])
        self.assertEqual(item["assessments"], ["quality"])

    def test_fetch_global_usage_parses_wikis_and_caps_empty(self):
        client = CommonsFolioClient()
        self.assertEqual(client.fetch_global_usage([]), {})

        mock_gu = {
            "query": {
                "pages": {
                    "101": {
                        "pageid": 101,
                        "title": "File:Example.jpg",
                        "globalusage": [
                            {"wiki": "en.wikipedia.org", "title": "Varanasi", "url": "https://en.wikipedia.org/wiki/Varanasi"},
                            {"wiki": "hi.wikipedia.org", "title": "वाराणसी", "url": "https://hi.wikipedia.org/wiki/वाराणसी"},
                        ],
                    }
                }
            }
        }
        r = MagicMock()
        r.json.return_value = mock_gu
        r.raise_for_status.return_value = None

        with patch.object(client.session, "get", return_value=r):
            out = client.fetch_global_usage(["Example.jpg"])

        self.assertIn("File:Example.jpg", out)
        self.assertEqual(out["File:Example.jpg"]["usage_count"], 2)
        self.assertEqual(out["File:Example.jpg"]["wiki_count"], 2)

    def test_http_wsgi_and_frontend_syntax(self):
        self.assertIsNone(resolve_safe_static_path("/../app.py"))
        self.assertIsNotNone(resolve_safe_static_path("/index.html"))

        with open("static/index.html", encoding="utf-8") as f:
            html = f.read()
        self.assertIn("CommonsFolio", html)
        self.assertIn("function escapeHtml(", html)
        self.assertIn("function safeHref(", html)
        self.assertIn('id="keywordInput"', html)
        self.assertIn('id="analyticsDrawer"', html)
        self.assertIn('id="checkUsageBtn"', html)

        if shutil.which("node"):
            scripts = re.findall(r"<script(?:\s+[^>]*)?>(.*?)</script>", html, flags=re.S | re.I)
            for s in scripts:
                if not s.strip():
                    continue
                with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
                    tf.write(s)
                    p = tf.name
                try:
                    res = subprocess.run(["node", "--check", p], capture_output=True, text=True)
                    self.assertEqual(res.returncode, 0, res.stderr)
                finally:
                    os.unlink(p)

        # WSGI /api/health check
        captured = {}
        def start_response(status, headers):
            captured["status"] = status
        wsgi_body = b"".join(wsgi_app({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/health", "QUERY_STRING": ""}, start_response))
        self.assertTrue(captured["status"].startswith("200"))
        self.assertEqual(json.loads(wsgi_body.decode("utf-8"))["service"], "CommonsFolio")

        # Local HTTP server check
        srv = ThreadingHTTPServer(("127.0.0.1", 0), ExplorerHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(json.loads(r.read().decode("utf-8"))["service"], "CommonsFolio")

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/user-info?user=Bad%3CUser%3E", timeout=3)
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/global-usage",
                data=b'{"titles":[]}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(json.loads(r.read().decode("utf-8"))["usage"], {})
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

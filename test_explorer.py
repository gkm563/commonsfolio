"""
Automated unit, WSGI, HTTP server, SEO, and frontend syntax tests for CommonsFolio.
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
from core.commons_explorer import (
    CommonsFolioClient,
    _format_tenure,
    _is_maintenance_category,
    _mime_short,
    normalize_username,
)


class TestCommonsFolio(unittest.TestCase):
    def test_username_normalization_and_tenure(self):
        self.assertEqual(normalize_username("gkm563"), "Gkm563")
        self.assertEqual(normalize_username("User:Suyash.dwivedi"), "Suyash.dwivedi")
        self.assertEqual(normalize_username("John_Doe"), "John Doe")
        self.assertTrue(len(_format_tenure("2020-01-15")) > 0)
        self.assertEqual(_mime_short("image/jpeg"), "JPEG")
        self.assertEqual(_mime_short("image/svg+xml"), "SVG")
        self.assertTrue(_is_maintenance_category("CC-Zero"))
        self.assertTrue(_is_maintenance_category("Self-published work"))
        self.assertFalse(_is_maintenance_category("Prayagraj"))
        with self.assertRaises(ValueError):
            normalize_username("")
        with self.assertRaises(ValueError):
            normalize_username("Bad<User>")

    def test_fetch_user_info_merges_mediawiki_and_xtools(self):
        client = CommonsFolioClient()

        def mock_get(url, params=None, timeout=15):
            r = MagicMock()
            r.ok = True
            r.status_code = 200
            r.raise_for_status.return_value = None
            if "simple_editcount" in url:
                r.json.return_value = {"live_edit_count": 3665, "deleted_edit_count": 30}
            elif "pages_count" in url:
                r.json.return_value = {"counts": {"6": {"count": 1896, "deleted": 24}}}
            elif "log_counts" in url:
                r.json.return_value = {"log_counts": {"upload-upload": 1896, "upload-overwrite": 1, "thanks-thank": 5}}
            elif params and params.get("meta") == "globaluserinfo":
                r.json.return_value = {
                    "query": {
                        "globaluserinfo": {
                            "editcount": 4459,
                            "home": "metawiki",
                            "merged": [
                                {"wiki": "commonswiki", "url": "https://commons.wikimedia.org", "editcount": 3678},
                                {"wiki": "metawiki", "url": "https://meta.wikimedia.org", "editcount": 410},
                                {"wiki": "enwiki", "url": "https://en.wikipedia.org", "editcount": 0},
                            ],
                        }
                    }
                }
            else:
                r.json.return_value = {
                    "query": {
                        "users": [
                            {
                                "userid": 14177423,
                                "name": "Gkm563",
                                "editcount": 3678,
                                "registration": "2025-11-12T10:00:00Z",
                                "groups": ["*", "user", "autoconfirmed"],
                            }
                        ]
                    }
                }
            return r

        with patch.object(client.session, "get", side_effect=mock_get):
            info = client.fetch_user_info("gkm563")

        self.assertEqual(info["username"], "Gkm563")
        self.assertEqual(info["userid"], 14177423)
        self.assertEqual(info["total_contributions"], 3695)
        self.assertEqual(info["global_editcount"], 4459)
        self.assertEqual(info["total_files_created"], 1896)
        self.assertEqual(info["deleted_files"], 24)
        self.assertEqual(info["live_files_estimate"], 1872)
        self.assertEqual(info["thanks_received"], 5)
        self.assertEqual(info["active_wikis_count"], 2)
        self.assertEqual(info["top_wikis"][0]["wiki"], "commonswiki")
        self.assertTrue(len(info["tenure_text"]) > 0)

    def test_fetch_user_info_handles_xtools_outage_gracefully(self):
        client = CommonsFolioClient()

        def mock_get(url, params=None, timeout=15):
            if "xtools.wmcloud.org" in url:
                raise RuntimeError("XTools timeout")
            r = MagicMock()
            r.ok = True
            r.status_code = 200
            r.raise_for_status.return_value = None
            if params and params.get("meta") == "globaluserinfo":
                r.ok = False
                return r
            r.json.return_value = {
                "query": {
                    "users": [
                        {
                            "userid": 14177423,
                            "name": "Gkm563",
                            "editcount": 3678,
                            "registration": "2025-11-12T10:00:00Z",
                            "groups": ["user"],
                        }
                    ]
                }
            }
            return r

        with patch.object(client.session, "get", side_effect=mock_get):
            info = client.fetch_user_info("gkm563")

        self.assertEqual(info["username"], "Gkm563")
        self.assertEqual(info["total_contributions"], 3678)
        self.assertIsNone(info["deleted_files"])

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
                        "url": "https://upload.wikimedia.org/wikipedia/commons/1/11/IIT_BHU_Lecture_Hall_01.jpg",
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
                                    "Categories": {"value": "Self-published work|CC-Zero|Taken with Canon EOS 600D|Wiki Loves Monuments in India|IIT BHU|Hacktoberfest 2026"},
                                    "DateTimeOriginal": {"value": "2026-12-19 09:30:00"},
                                    "Assessments": {"value": "quality"},
                                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                    "GPSLatitude": {"value": "25.2677"},
                                    "GPSLongitude": {"value": "82.9913"},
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
        self.assertEqual(item["license"], "CC BY-SA 4.0")
        self.assertEqual(item["camera"], "Canon EOS 600D")
        self.assertIn("Wiki Loves Monuments", item["campaigns"])
        self.assertTrue(item["has_gps"])
        self.assertEqual(item["latitude"], 25.2677)

    def test_fetch_impact_stats_combines_globalusage_and_mediarequests(self):
        client = CommonsFolioClient()
        self.assertEqual(client.fetch_impact_stats([]), {})

        def mock_get(url, params=None, timeout=15):
            r = MagicMock()
            r.ok = True
            r.status_code = 200
            r.raise_for_status.return_value = None
            if "mediarequests" in url:
                r.json.return_value = {"items": [{"requests": 1200}, {"requests": 350}]}
            else:
                r.json.return_value = {
                    "query": {
                        "pages": {
                            "101": {
                                "pageid": 101,
                                "title": "File:Raghuvir Yadav.jpg",
                                "globalusage": [
                                    {"wiki": "en.wikipedia.org", "title": "Raghuvir Yadav", "url": "https://en.wikipedia.org/wiki/Raghuvir_Yadav"},
                                    {"wiki": "hi.wikipedia.org", "title": "रघुवीर यादव", "url": "https://hi.wikipedia.org/wiki/रघुवीर_यादव"},
                                ],
                            }
                        }
                    }
                }
            return r

        with patch.object(client.session, "get", side_effect=mock_get):
            out = client.fetch_impact_stats([
                {
                    "title": "File:Raghuvir Yadav.jpg",
                    "url": "https://upload.wikimedia.org/wikipedia/commons/8/87/Raghuvir_Yadav.jpg",
                }
            ])

        self.assertIn("File:Raghuvir Yadav.jpg", out)
        entry = out["File:Raghuvir Yadav.jpg"]
        self.assertEqual(entry["usage_count"], 2)
        self.assertEqual(entry["wiki_count"], 2)
        self.assertEqual(entry["views_24m"], 1550)
        self.assertEqual(entry["views_last_month"], 350)

    def test_http_wsgi_seo_routes_and_frontend_syntax(self):
        self.assertIsNone(resolve_safe_static_path("/../app.py"))
        for fname in (
            "/index.html",
            "/logo.png",
            "/favicon.ico",
            "/robots.txt",
            "/sitemap.xml",
            "/site.webmanifest",
            "/humans.txt",
            "/llms.txt",
        ):
            self.assertIsNotNone(resolve_safe_static_path(fname), f"Missing static file: {fname}")

        with open("static/index.html", encoding="utf-8") as f:
            html = f.read()
        for token in (
            "CommonsFolio",
            "Gautam Kumar Maurya",
            "Gkm563",
            'rel="canonical"',
            'property="og:title"',
            "function escapeHtml(",
            "function safeHref(",
            "function computeStreakStats(",
            "function copyUserpageWikitext(",
            "function copyShareLink(",
            "function copyFileTitle(",
            "function renderActiveFiltersBar(",
            'id="licenseBreakdownList"',
            'id="cameraBreakdownList"',
            'id="campaignToolBreakdownList"',
            'id="modalCopyEmbedBtn"',
            'value="gps"',
            'value="campaigns"',
            'value="unused_hires"',
            "function exportPdf(",
            "function toggleMonthFilter(",
            "function toggleWikiFilter(",
            'id="activeFiltersBar"',
            'id="modalCopyTitleBtn"',
            'value="fmt:JPEG"',
            'value="hires"',
            'id="kpiTotalImages"',
            'id="kpiContributions"',
            'id="kpiDeleted"',
            'id="kpiAssessed"',
            'id="kpiStreak"',
            'id="kpiViews"',
            'id="impactSpotlight"',
            'id="analyticsDrawer"',
            'id="portfolioInsightsBar"',
            'id="monthBreakdownList"',
            'id="wikiBreakdownList"',
            'id="checkUsageBtn"',
            'id="sampleContributorsRow"',
            'id="recentSearchesRow"',
            'id="seoGuideAccordion"',
            'id="scrollTopBtn"',
            'id="scrollBottomBtn"',
            "MAX_RECENT_USERS = 10",
        ):
            self.assertIn(token, html)

        ld_blocks = re.findall(r'<script\s+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, flags=re.S | re.I)
        self.assertTrue(len(ld_blocks) >= 1)
        for ld in ld_blocks:
            parsed_ld = json.loads(ld)
            self.assertIn("@graph", parsed_ld)
            types = {node.get("@type") for node in parsed_ld["@graph"]}
            self.assertIn("WebApplication", types)
            self.assertIn("FAQPage", types)

        if shutil.which("node"):
            scripts = re.findall(r"<script(?![^>]*application/ld\+json)(?![^>]*src=)[^>]*>(.*?)</script>", html, flags=re.S | re.I)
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

        captured = {}
        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = dict(headers)
        wsgi_body = b"".join(wsgi_app({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/health", "QUERY_STRING": ""}, start_response))
        self.assertTrue(captured["status"].startswith("200"))
        self.assertEqual(captured["headers"].get("Cache-Control"), "no-store")
        self.assertEqual(json.loads(wsgi_body.decode("utf-8"))["service"], "CommonsFolio")

        srv = ThreadingHTTPServer(("127.0.0.1", 0), ExplorerHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(r.headers.get("Cache-Control"), "no-store")
                self.assertEqual(json.loads(r.read().decode("utf-8"))["service"], "CommonsFolio")

            with patch("app.explorer.fetch_user_info", return_value={"username": "Gkm563", "total_contributions": 100}), \
                 patch("app.explorer.fetch_uploads_chunk", return_value={"count": 1, "has_more": False, "items": [{"size": 1024, "width": 4000, "height": 3000, "megapixels": 12.0, "mime_short": "JPEG", "upload_year": "2026", "timestamp": "2026-12-23T10:00:00Z", "description": "Demo", "assessments": [], "topic_categories": ["Wiki"]}] }):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/user-summary?user=gkm563&sample=10", timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    summary_payload = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(summary_payload["success"])
                    self.assertEqual(summary_payload["user"]["username"], "Gkm563")
                    self.assertEqual(summary_payload["summary"]["high_res_4k_count"], 1)

            for route, expected_mime in (
                ("/robots.txt", "text/plain"),
                ("/sitemap.xml", "application/xml"),
                ("/site.webmanifest", "application/manifest+json"),
                ("/humans.txt", "text/plain"),
                ("/llms.txt", "text/plain"),
            ):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{route}", timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    self.assertIn(expected_mime, r.headers.get("Content-Type", ""))
                    self.assertIn("max-age=3600", r.headers.get("Cache-Control", ""))

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/user-info?user=Bad%3CUser%3E", timeout=3)
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/impact-stats",
                data=b'{"items":[]}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(json.loads(r.read().decode("utf-8"))["impact"], {})

            # Reject oversized POST payload (> 64 KB) cleanly with 413
            oversized = b'{"items":[' + (b'"a",' * 20000) + b'"b"]}'
            req_big = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/impact-stats",
                data=oversized,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx_big:
                urllib.request.urlopen(req_big, timeout=3)
            self.assertEqual(ctx_big.exception.code, 413)
            ctx_big.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

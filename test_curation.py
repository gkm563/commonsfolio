"""Unit and HTTP/API tests for CommonsFolio bulk category curation engine."""

import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch

from app import ExplorerHandler
from core.curation import (
    CurationSafetyError,
    apply_categories_to_wikitext,
    apply_category_batch_to_commons,
    normalize_categories,
    normalize_file_titles,
    preview_bulk_category_edits,
)


class TestCommonsFolioCuration(unittest.TestCase):
    def test_normalize_categories_and_wikitext_transforms(self):
        self.assertEqual(
            normalize_categories("Category:Prayagraj, [[Category:NASI_2026|NASI]], prayagraj"),
            ["Prayagraj", "NASI 2026"],
        )
        self.assertEqual(
            normalize_file_titles(["Example.jpg", "File:Example.jpg", "Second.png"]),
            ["File:Example.jpg", "File:Second.png"],
        )

        orig = (
            "== {{int:filedesc}} ==\n"
            "{{Information|description=Demo}}\n"
            "{{self|cc-by-sa-4.0}}\n"
            "{{Uncategorized|year=2026|month=December|day=29}}\n"
            "[[Category:Events in India]]\n"
        )
        new_wt, meta = apply_categories_to_wikitext(
            orig,
            add_categories=["Prayagraj", "Events in India"],
            remove_categories=["Events in India"],
            strip_uncat=True,
        )
        self.assertTrue(meta["changed"])
        self.assertEqual(meta["added"], ["Prayagraj"])
        self.assertEqual(meta["removed"], ["Events in India"])
        self.assertTrue(meta["uncat_stripped"])
        self.assertNotIn("{{Uncategorized", new_wt)
        self.assertNotIn("[[Category:Events in India]]", new_wt)
        self.assertIn("[[Category:Prayagraj]]", new_wt)

        # Idempotent when category already exists
        same_wt, same_meta = apply_categories_to_wikitext(
            new_wt, add_categories=["Prayagraj"], strip_uncat=True
        )
        self.assertFalse(same_meta["changed"])
        self.assertEqual(same_wt.strip(), new_wt.strip())

    def test_preview_and_apply_bulk_category_safety_guards(self):
        mock_sess = MagicMock()

        def mock_get(url, params=None, timeout=15):
            r = MagicMock()
            r.ok = True
            r.raise_for_status.return_value = None
            if params and "titles" in params and "prop" not in params:
                r.json.return_value = {
                    "query": {
                        "pages": {
                            "1": {"title": "Category:Prayagraj"},
                            "-1": {"title": "Category:FutureCat", "missing": ""},
                        }
                    }
                }
            else:
                r.json.return_value = {
                    "query": {
                        "pages": {
                            "10": {
                                "pageid": 10,
                                "title": "File:Sample 01.jpg",
                                "revisions": [{
                                    "revid": 99,
                                    "timestamp": "2026-12-29T00:00:00Z",
                                    "slots": {"main": {"*": "{{self|cc-by-sa-4.0}}\n{{Uncategorized|year=2026}}\n"}},
                                }],
                            },
                            "11": {
                                "pageid": 11,
                                "title": "File:Sample 02.jpg",
                                "revisions": [{
                                    "revid": 100,
                                    "timestamp": "2026-12-29T00:00:00Z",
                                    "slots": {"main": {"*": "{{self|cc-by-sa-4.0}}\n[[Category:Prayagraj]]\n"}},
                                }],
                            },
                        }
                    }
                }
            return r

        mock_sess.get.side_effect = mock_get
        rep = preview_bulk_category_edits(
            ["File:Sample 01.jpg", "File:Sample 02.jpg"],
            add_categories=["Prayagraj", "FutureCat"],
            session=mock_sess,
        )
        self.assertEqual(rep["will_update_count"], 2)
        self.assertEqual(rep["categories_missing"], ["FutureCat"])
        self.assertTrue(rep["items"][0]["uncat_stripped"])

        # Main password without '@' must fail cleanly
        with self.assertRaises(CurationSafetyError):
            apply_category_batch_to_commons(
                ["File:Sample 01.jpg"],
                add_categories=["Prayagraj"],
                auth_mode="botpassword",
                bot_username="Gkm563",
                bot_password="pw",
            )

    def test_http_curation_routes(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), ExplorerHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with patch("app.search_commons_categories", return_value=["Prayagraj", "Prayagraj Sangam"]):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/categories?q=Prayag", timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    data = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(data["categories"], ["Prayagraj", "Prayagraj Sangam"])

            with patch("app.preview_bulk_category_edits", return_value={"total": 1, "will_update_count": 1, "no_change_count": 0, "missing_count": 0, "categories_existing": ["Prayagraj"], "categories_missing": [], "items": []}):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/curate/preview",
                    data=json.dumps({"titles": ["File:Demo.jpg"], "add_categories": ["Prayagraj"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=3) as r:
                    res = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(res["success"])
                    self.assertEqual(res["report"]["will_update_count"], 1)

            with patch("app.apply_category_batch_to_commons", side_effect=CurationSafetyError("Blocked test")):
                req_bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/curate/apply",
                    data=json.dumps({"titles": ["File:Demo.jpg"], "add_categories": ["Prayagraj"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_bad, timeout=3)
                self.assertEqual(ctx.exception.code, 403)
                ctx.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

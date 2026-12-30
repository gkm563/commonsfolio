"""Unit tests for CommonsFolio portfolio and streak analytics helpers."""

from datetime import datetime
import unittest

from core.analytics import compute_upload_streak, summarize_portfolio


class TestCommonsFolioAnalytics(unittest.TestCase):
    def test_empty_streak_and_portfolio(self):
        streak = compute_upload_streak([])
        self.assertEqual(streak["active_days"], 0)
        self.assertEqual(streak["highest_streak_days"], 0)
        self.assertEqual(streak["current_streak_days"], 0)

        summary = summarize_portfolio([])
        self.assertEqual(summary["total_files"], 0)
        self.assertEqual(summary["total_megabytes"], 0.0)
        self.assertEqual(summary["description_coverage_pct"], 0.0)

    def test_compute_upload_streak_handles_gaps_and_active_streak(self):
        timestamps = [
            "2026-12-01T10:00:00Z",
            "2026-12-02T11:00:00Z",
            "2026-12-05T09:00:00Z",
            "2026-12-22T08:00:00Z",
            "2026-12-23T09:30:00Z",
            "2026-12-23T18:00:00Z",
            "2026-12-24T07:45:00Z",
            "invalid-date",
        ]
        streak = compute_upload_streak(timestamps, reference_day=datetime(2026, 12, 24))
        self.assertEqual(streak["active_days"], 6)
        self.assertEqual(streak["highest_streak_days"], 3)
        self.assertEqual(streak["highest_streak_start"], "2026-12-22")
        self.assertEqual(streak["highest_streak_end"], "2026-12-24")
        self.assertEqual(streak["current_streak_days"], 3)
        self.assertEqual(streak["peak_day"], "2026-12-23")
        self.assertEqual(streak["peak_day_uploads"], 2)

    def test_summarize_portfolio_aggregates_formats_res_and_topics(self):
        items = [
            {
                "size": 2 * 1024 * 1024,
                "width": 4000,
                "height": 3000,
                "megapixels": 12.0,
                "mime_short": "JPEG",
                "upload_year": "2026",
                "timestamp": "2026-12-23T10:00:00Z",
                "description": "Sangam Ghat at dawn",
                "license": "CC BY-SA 4.0",
                "camera": "iPhone 15",
                "campaigns": ["Wiki Loves Earth"],
                "has_gps": True,
                "assessments": ["quality"],
                "topic_categories": ["Prayagraj", "Ganga"],
            },
            {
                "size": 1024 * 1024,
                "width": 1200,
                "height": 800,
                "megapixels": 0.96,
                "mime_short": "PNG",
                "upload_year": "2025",
                "timestamp": "2025-11-12T10:00:00Z",
                "description": "",
                "license": "CC0 1.0",
                "has_gps": False,
                "assessments": [],
                "topic_categories": ["Prayagraj"],
            },
        ]
        summary = summarize_portfolio(items)
        self.assertEqual(summary["total_files"], 2)
        self.assertEqual(summary["total_megabytes"], 3.0)
        self.assertEqual(summary["high_res_4k_count"], 1)
        self.assertEqual(summary["assessed_count"], 1)
        self.assertEqual(summary["geotagged_count"], 1)
        self.assertEqual(summary["geotagged_pct"], 50.0)
        self.assertEqual(summary["licenses"]["CC BY-SA 4.0"], 1)
        self.assertEqual(summary["cameras"]["iPhone 15"], 1)
        self.assertEqual(summary["campaigns"]["Wiki Loves Earth"], 1)
        self.assertEqual(summary["with_description_count"], 1)
        self.assertEqual(summary["description_coverage_pct"], 50.0)
        self.assertEqual(summary["formats"], {"JPEG": 1, "PNG": 1})
        self.assertEqual(summary["years"], {"2026": 1, "2025": 1})
        self.assertEqual(summary["top_topics"][0], {"name": "Prayagraj", "count": 2})


if __name__ == "__main__":
    unittest.main()

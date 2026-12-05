import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.config import Config
from app.services.speedtest_tracker import (
    count_speedtests_below_expected,
    get_latest_speedtest_result,
    get_speedtest_results_since,
    get_speedtest_statistics,
)


def _response(payload, status_code=200):
    return SimpleNamespace(
        is_error=status_code >= 400,
        status_code=status_code,
        json=lambda: payload,
    )


class SpeedtestTrackerTests(unittest.TestCase):
    def setUp(self):
        self.url = patch.object(
            Config, "SPEEDTEST_TRACKER_URL", "http://127.0.0.1:8080"
        )
        self.token = patch.object(Config, "SPEEDTEST_TRACKER_API_TOKEN", "test-token")
        self.url.start()
        self.token.start()
        self.addCleanup(self.url.stop)
        self.addCleanup(self.token.stop)

    @patch("app.services.speedtest_tracker.httpx.get")
    def test_latest_result_returns_metrics_without_interface_details(self, get):
        get.return_value = _response(
            {
                "id": 8,
                "created_at": "2026-12-04T10:00:00Z",
                "download": 250,
                "upload": 30,
                "ping": 12,
                "data": {
                    "isp": "Example ISP",
                    "interface": {"externalIp": "192.0.2.1"},
                },
            }
        )

        result = get_latest_speedtest_result()

        self.assertTrue(result["success"])
        self.assertEqual(result["result"]["download_mbps"], 250)
        self.assertNotIn("interface", result["result"])
        self.assertEqual(
            get.call_args.kwargs["headers"]["Authorization"],
            "Bearer test-token",
        )

    @patch("app.services.speedtest_tracker.httpx.get")
    def test_statistics_rejects_unknown_period_without_request(self, get):
        result = get_speedtest_statistics("90d")

        self.assertFalse(result["success"])
        get.assert_not_called()

    @patch("app.services.speedtest_tracker.httpx.get")
    def test_statistics_aggregates_results_from_read_only_endpoint(self, get):
        created_at = datetime.now(timezone.utc).isoformat()
        get.return_value = _response(
            {
                "data": [
                    {
                        "id": 1,
                        "created_at": created_at,
                        "download": 250,
                        "upload": 30,
                        "ping": 10,
                    },
                    {
                        "id": 2,
                        "created_at": created_at,
                        "download": 150,
                        "upload": 10,
                        "ping": 20,
                    },
                ],
                "meta": {"last_page": 1},
            }
        )

        result = get_speedtest_statistics("24h")

        self.assertTrue(result["success"])
        self.assertEqual(result["statistics"]["total_results"], 2)
        self.assertEqual(result["statistics"]["avg_download"], 200)
        self.assertEqual(result["statistics"]["avg_upload"], 20)
        self.assertIn("/api/v1/results", get.call_args.args[0])

    @patch("app.services.speedtest_tracker.httpx.get")
    def test_count_uses_pagination_and_both_speed_limits(self, get):
        now = datetime.now(timezone.utc)
        recent = (now - timedelta(hours=1)).isoformat()
        older = (now - timedelta(days=8)).isoformat()
        get.side_effect = [
            _response(
                {
                    "data": [
                        {"id": 1, "created_at": recent, "download": 90, "upload": 20},
                        {"id": 2, "created_at": recent, "download": 110, "upload": 5},
                    ],
                    "meta": {"last_page": 2},
                }
            ),
            _response(
                {
                    "data": [
                        {"id": 3, "created_at": older, "download": 10, "upload": 1}
                    ],
                    "meta": {"last_page": 2},
                }
            ),
        ]
        download = patch.object(Config, "SPEEDTEST_MIN_DOWNLOAD_MBPS", 100)
        upload = patch.object(Config, "SPEEDTEST_MIN_UPLOAD_MBPS", 10)
        download.start()
        upload.start()
        self.addCleanup(download.stop)
        self.addCleanup(upload.stop)

        result = count_speedtests_below_expected()

        self.assertTrue(result["success"])
        self.assertEqual(result["total_tests"], 2)
        self.assertEqual(result["below_expected_count"], 2)
        self.assertEqual(get.call_count, 2)

    @patch("app.services.speedtest_tracker.httpx.get")
    def test_results_since_returns_only_unprocessed_tests_in_order(self, get):
        now = datetime.now(timezone.utc)
        marker = now - timedelta(hours=3)
        newer = marker + timedelta(hours=1)
        newest = marker + timedelta(hours=2)
        get.return_value = _response(
            {
                "data": [
                    {
                        "id": 3,
                        "created_at": newest.isoformat(),
                        "download": 300,
                        "upload": 30,
                    },
                    {
                        "id": 2,
                        "created_at": newer.isoformat(),
                        "download": 200,
                        "upload": 20,
                    },
                    {
                        "id": 1,
                        "created_at": marker.isoformat(),
                        "download": 100,
                        "upload": 10,
                    },
                ],
                "meta": {"last_page": 1},
            }
        )

        result = get_speedtest_results_since(marker.isoformat(), 1)

        self.assertTrue(result["success"])
        self.assertEqual([item["id"] for item in result["results"]], [2, 3])


if __name__ == "__main__":
    unittest.main()

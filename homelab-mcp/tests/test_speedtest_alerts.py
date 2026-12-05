import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import Config
from app.services.speedtest_alerts import run_speedtest_alert_check


class SpeedtestAlertsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.state_path = Path(self.temp_dir.name) / "state.json"
        self.state_patch = patch.object(
            Config, "SPEEDTEST_MONITOR_STATE_FILE", str(self.state_path)
        )
        self.download_patch = patch.object(Config, "SPEEDTEST_MIN_DOWNLOAD_MBPS", 100)
        self.upload_patch = patch.object(Config, "SPEEDTEST_MIN_UPLOAD_MBPS", 10)
        self.state_patch.start()
        self.download_patch.start()
        self.upload_patch.start()
        self.addCleanup(self.state_patch.stop)
        self.addCleanup(self.download_patch.stop)
        self.addCleanup(self.upload_patch.stop)

    @staticmethod
    def _latest(result_id, download, upload):
        return {
            "success": True,
            "result": {
                "id": result_id,
                "created_at": f"2026-12-04T10:0{result_id}:00Z",
                "download_mbps": download,
                "upload_mbps": upload,
            },
        }

    @patch("app.services.speedtest_alerts._send_telegram_message")
    @patch("app.services.speedtest_alerts.get_speedtest_results_since")
    @patch("app.services.speedtest_alerts.get_latest_speedtest_result")
    def test_warns_twice_then_critical_without_repeating_and_recovers(
        self, latest, recent, send
    ):
        latest.return_value = self._latest(1, 80, 20)
        recent.side_effect = [
            {"success": True, "results": [self._latest(2, 80, 20)["result"]]},
            {"success": True, "results": [self._latest(3, 80, 20)["result"]]},
            {"success": True, "results": [self._latest(4, 80, 20)["result"]]},
            {"success": True, "results": []},
            {"success": True, "results": [self._latest(5, 120, 20)["result"]]},
        ]

        first = run_speedtest_alert_check()
        warning = run_speedtest_alert_check()
        critical = run_speedtest_alert_check()
        persistent = run_speedtest_alert_check()
        duplicate = run_speedtest_alert_check()
        recovered = run_speedtest_alert_check()

        self.assertEqual(first["consecutive_bad"], 1)
        self.assertEqual(warning["alert_level"], "warning")
        self.assertEqual(critical["alert_level"], "critical")
        self.assertEqual(persistent["alert_level"], "critical")
        self.assertFalse(duplicate["processed"])
        self.assertEqual(recovered["alert_level"], "none")
        self.assertEqual(send.call_count, 3)
        self.assertIn("recuperada", send.call_args.args[0])

    @patch("app.services.speedtest_alerts._send_telegram_message")
    @patch("app.services.speedtest_alerts.get_speedtest_results_since")
    @patch("app.services.speedtest_alerts.get_latest_speedtest_result")
    def test_failed_notification_does_not_consume_bad_result(
        self, latest, recent, send
    ):
        latest.return_value = self._latest(1, 80, 20)
        recent.side_effect = [
            {"success": True, "results": [self._latest(2, 80, 20)["result"]]},
            {"success": True, "results": [self._latest(2, 80, 20)["result"]]},
        ]
        send.side_effect = [RuntimeError("telegram indisponível"), None]

        first = run_speedtest_alert_check()
        failed_notification = run_speedtest_alert_check()
        retry = run_speedtest_alert_check()

        self.assertTrue(first["success"])
        self.assertFalse(failed_notification["success"])
        self.assertTrue(retry["success"])
        self.assertEqual(retry["consecutive_bad"], 2)
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["last_result_id"], 2)

    @patch("app.services.speedtest_alerts._send_telegram_message")
    @patch("app.services.speedtest_alerts.get_speedtest_results_since")
    @patch("app.services.speedtest_alerts.get_latest_speedtest_result")
    def test_processes_each_test_missed_between_timer_runs(
        self, latest, recent, send
    ):
        self.state_path.write_text(
            json.dumps(
                {
                    "last_result_id": 1,
                    "last_result_timestamp": "2026-12-04T10:01:00Z",
                    "consecutive_bad": 0,
                    "alert_level": "none",
                }
            ),
            encoding="utf-8",
        )
        recent.return_value = {
            "success": True,
            "results": [
                self._latest(2, 80, 20)["result"],
                self._latest(3, 80, 20)["result"],
                self._latest(4, 80, 20)["result"],
            ],
        }

        result = run_speedtest_alert_check()

        self.assertEqual(result["processed_count"], 3)
        self.assertEqual(result["alert_level"], "critical")
        self.assertEqual(send.call_count, 2)
        latest.assert_not_called()


if __name__ == "__main__":
    unittest.main()

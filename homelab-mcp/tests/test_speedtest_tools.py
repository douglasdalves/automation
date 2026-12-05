import unittest
from unittest.mock import patch

from app.tools.speedtest import register_speedtest_tools


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def register(function):
            self.tools[function.__name__] = function
            return function

        return register


class SpeedtestToolsTests(unittest.TestCase):
    @patch("app.tools.speedtest.query_latest_speedtest", return_value={"success": True})
    @patch(
        "app.tools.speedtest.query_speedtest_statistics",
        return_value={"period": "7d"},
    )
    @patch(
        "app.tools.speedtest.query_speedtests_below_expected",
        return_value={"days": 7},
    )
    def test_registered_tools_delegate_to_services(
        self, below_expected, statistics, latest
    ):
        mcp = FakeMCP()
        register_speedtest_tools(mcp)

        self.assertEqual(mcp.tools["get_latest_speedtest"](), {"success": True})
        self.assertEqual(mcp.tools["get_speedtest_statistics"]("7d"), {"period": "7d"})
        self.assertEqual(
            mcp.tools["count_speedtests_below_expected"](), {"days": 7}
        )
        latest.assert_called_once_with()
        statistics.assert_called_once_with("7d")
        below_expected.assert_called_once_with(7)


if __name__ == "__main__":
    unittest.main()

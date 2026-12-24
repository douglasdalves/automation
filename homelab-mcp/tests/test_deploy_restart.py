import os
import unittest
from unittest.mock import patch

from app.services import deploy


@patch.dict(
    os.environ,
    DEPLOY_SERVICES="homelab-mcp,other,homelab-telegram-bot,homelab-telegram-bot.service",
    DEPLOY_REPOSITORY_DIR=".",
)
@patch.object(deploy, "_git_pull", return_value={"success": True, "output": "ok"})
@patch("app.services.deploy.subprocess.run")
@patch("app.services.deploy.threading.Timer")
class DeployRestartTests(unittest.TestCase):
    def test_mcp_restarts_after_other_services(self, timer, run, pull):
        run.return_value.returncode = 0
        result = deploy.deploy(via_mcp=True)
        pull.assert_called_once()
        self.assertTrue(result["mcp_restart_scheduled"])
        self.assertEqual(result["restarted_services"], ["other"])
        timer.return_value.start.assert_called_once()
        self.assertTrue(deploy._deploy_lock.locked())
        timer.call_args.args[1](*timer.call_args.kwargs["args"])
        self.assertEqual(run.call_args.args[0][-1], "homelab-mcp")
        self.assertFalse(deploy._deploy_lock.locked())

    def test_cli_remains_synchronous(self, timer, run, pull):
        run.return_value.returncode = 0
        result = deploy.deploy()
        self.assertEqual(result["restarted_services"], ["homelab-mcp", "other"])
        timer.assert_not_called()

    def test_no_restart_on_failure(self, timer, run, pull):
        run.return_value.returncode = 1
        self.assertFalse(deploy.deploy(via_mcp=True)["success"])
        timer.assert_not_called()
        self.assertFalse(deploy._deploy_lock.locked())

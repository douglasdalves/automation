import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services import infra


class InfraTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.root = home / "homelab-deploy"
        self.root.mkdir()
        (self.root / "deploy.toml").touch()
        for target, kwargs in [
            ("app.services.infra.Path.home", {"return_value": home}),
            ("app.services.infra._run", {"side_effect": self.run_command}),
        ]:
            mock = patch(target, **kwargs)
            mock.start()
            self.addCleanup(mock.stop)
        self.calls = []
        self.fail = False

    def run_command(self, root, *cmd):
        self.calls.append(cmd)
        if cmd[1] == "branch":
            return "main"
        if cmd[1] == "rev-parse":
            return "abcdef1234"
        if cmd[1] == "checkout":
            for name in ("deploy.py", "test_deploy.py", *infra.UNITS):
                (root / name).touch()
        if "unittest" in cmd and self.fail:
            raise subprocess.CalledProcessError(
                1, cmd, stderr="FAIL: test_upgrade (test_deploy.Tests)\nprivate"
            )
        return ""

    def test_success(self):
        with patch.dict("sys.modules", {"fcntl": unittest.mock.MagicMock()}):
            result = infra.deploy_infra()
        self.assertEqual(result, {"success": True, "commit": "abcdef12"})
        self.assertTrue(any("--no-hardlinks" in cmd for cmd in self.calls))
        self.assertIn(("git", "merge", "--ff-only", "abcdef1234"), self.calls)
        self.assertIn(("systemctl", "--user", "daemon-reload"), self.calls)
        self.assertIn(("systemctl", "--user", "restart", infra.TIMER), self.calls)
        self.assertEqual(sum(cmd[0] == "install" for cmd in self.calls), 2)

    def test_bad_candidate(self):
        self.fail = True
        result = infra.deploy_infra()
        self.assertFalse(result["success"])
        self.assertIn("test_upgrade", result["error"])
        self.assertNotIn("private", result["error"])
        self.assertFalse(any("merge" in cmd or "restart" in cmd for cmd in self.calls))

    def test_busy(self):
        with infra._deploy_lock:
            self.assertFalse(infra.deploy_infra()["success"])
        self.assertFalse(self.calls)

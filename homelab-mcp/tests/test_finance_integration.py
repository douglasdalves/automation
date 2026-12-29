import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

with patch("dotenv.load_dotenv"):
    from app.config import Config
    from app.services import diagnostics, docker
    from app.tools.deploy import register_deploy_tools
    from app.tools.finance import register_finance_tools


class FinanceTests(unittest.TestCase):
    def setUp(self):
        self.tools = {}
        mcp = Mock()
        mcp.tool.return_value = lambda f: self.tools.setdefault(f.__name__, f)
        register_deploy_tools(mcp)
        register_finance_tools(mcp)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_legacy(self):
        self.assertNotIn("deploy_finance_app", self.tools)
        old = "dc-finan-dashboard.yaml"
        for name in (old, "other.yml"):
            (self.root / name).touch()
        with ExitStack() as stack:
            stack.enter_context(
                patch.object(docker, "_get_compose_directory", return_value=self.root)
            )
            run = stack.enter_context(patch.object(docker, "_run_docker_command"))
            self.assertEqual(docker.list_compose_files()["files"], ["other.yml"])
            self.assertFalse(docker.start_compose_file(old)["success"])
            run.assert_not_called()

    def test_versions(self):
        prefix = "ghcr.io/douglasdalves/homelab-finance-"
        with patch.object(docker, "_run_docker_command") as run:
            for state in ("running", "exited"):
                run.side_effect = [
                    {"success": True, "stdout": f"running {prefix}api:v1.0.0"},
                    {"success": True, "stdout": f"{state} {prefix}web:v1.0.1"},
                ]
                result = self.tools["get_finance_versions"]()
                self.assertEqual(result["api"], "v1.0.0")
                self.assertEqual(
                    result["web"], "v1.0.1" if state == "running" else None
                )

    def test_backup(self):
        script = self.root / "backup.sh"
        script.touch()
        (self.root / "finance-latest.zip").touch()
        with ExitStack() as stack:
            stack.enter_context(
                patch.object(Config, "FINANCE_BACKUP_SCRIPT", str(script))
            )
            stack.enter_context(
                patch.object(Config, "FINANCE_BACKUP_DIR", str(self.root))
            )
            run = stack.enter_context(
                patch("app.services.finance_backup.subprocess.run")
            )
            run.return_value = Mock(returncode=0, stdout="ok")
            self.assertTrue(self.tools["start_finance_backup"]()["success"])
            self.assertEqual(run.call_args.args[0], ["sudo", "-n", str(script)])
            self.assertEqual(diagnostics._backup_status()["status"], "ok")

    def test_account(self):
        save = self.tools["set_current_finance_fixed_account"]
        with patch.object(Config, "FINANCE_WRITE_TOKEN", "test"), patch(
            "app.services.finance.httpx.post"
        ) as post:
            post.return_value.json.return_value = {"ok": True}
            self.assertFalse(save("Luz", 120.5, "wrong", month="Dez/26")["success"])
            post.assert_not_called()
            self.assertTrue(save("Luz", 120.5, "test", month="Dez/26")["success"])
            self.assertEqual(
                post.call_args.kwargs["json"]["months"],
                [{"label": "Dez/26", "categorias": [{"item": "Luz", "total": 120.5}]}],
            )

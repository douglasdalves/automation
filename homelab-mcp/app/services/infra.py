"""Update the existing user-owned release agent on Linux."""

import os
import subprocess
import tempfile
from pathlib import Path

from app.services.deploy import _COMMAND_TIMEOUT, _deploy_lock

TIMER = "homelab-deploy.timer"
UNITS = ("homelab-deploy.service", TIMER)


def _run(root, *args):
    env = os.environ.copy()
    if args[0] == "systemctl":
        runtime = f"/run/user/{os.getuid()}"
        env.update(
            XDG_RUNTIME_DIR=runtime, DBUS_SESSION_BUS_ADDRESS=f"unix:path={runtime}/bus"
        )
    return subprocess.run(
        args,
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=_COMMAND_TIMEOUT,
    ).stdout.strip()


def _activate(root, revision):
    import fcntl

    destination = Path.home() / ".config/systemd/user"
    with (root / "deploy.toml").open("rb") as config:
        fcntl.flock(config, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _run(root, "git", "merge", "--ff-only", revision)
        destination.mkdir(parents=True, exist_ok=True)
        for unit in UNITS:
            _run(root, "install", "-m", "644", unit, str(destination / unit))
        _run(root, "systemctl", "--user", "daemon-reload")
        _run(root, "systemctl", "--user", "restart", TIMER)
        _run(root, "systemctl", "--user", "is-active", "--quiet", TIMER)


def deploy_infra():
    root = Path.home() / "homelab-deploy"
    if not _deploy_lock.acquire(blocking=False):
        return {"success": False, "error": "Outro deploy em andamento."}
    step = "verificar o clone e o systemd do usuário"
    try:
        if _run(root, "git", "branch", "--show-current") != "main" or _run(
            root, "git", "status", "--porcelain", "--untracked-files=no"
        ):
            return {"success": False, "error": "A main precisa estar limpa."}
        _run(root, "systemctl", "--user", "show", "--property=Version")
        step = "buscar a main e validar o avanço direto"
        _run(root, "git", "fetch", "origin", "refs/heads/main")
        revision = _run(root, "git", "rev-parse", "FETCH_HEAD")
        _run(root, "git", "merge-base", "--is-ancestor", "HEAD", revision)
        step = "testar a versão candidata"
        with tempfile.TemporaryDirectory() as folder:
            candidate = Path(folder)
            _run(root, "git", "clone", "--local", "--no-checkout", str(root), folder)
            _run(candidate, "git", "checkout", "--detach", revision)
            for name in ("deploy.py", "test_deploy.py", *UNITS):
                path = candidate / name
                if path.is_symlink() or not path.is_file():
                    return {
                        "success": False,
                        "error": f"Arquivo inválido em main: {name}",
                    }
            _run(candidate, "/usr/bin/python3", "-m", "unittest", "test_deploy")
        step = "atualizar o clone, instalar as unidades e reiniciar o timer"
        _activate(root, revision)
        return {"success": True, "commit": revision[:8]}
    except BlockingIOError:
        return {
            "success": False,
            "error": "Agente ocupado. Tente novamente em instantes.",
        }
    except (OSError, subprocess.SubprocessError):
        return {"success": False, "error": f"Falha ao {step}."}
    finally:
        _deploy_lock.release()

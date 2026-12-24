from __future__ import annotations

import logging
import os
import subprocess
import threading
from pathlib import Path
from typing import Any

from app.config import Config
from app.services.docker import manage_container

_deploy_lock = threading.Lock()
_COMMAND_TIMEOUT = Config.DEPLOY_COMMAND_TIMEOUT
_MAX_OUTPUT_LENGTH = 2000
_DEFAULT_SERVICES = ("homelab-mcp",)
_FINANCE_CONTAINERS = ("dc-finance-api", "dc-finance-dash")


def configured_services() -> tuple[str, ...]:
    return tuple(
        service.strip()
        for service in os.getenv("DEPLOY_SERVICES", ",".join(_DEFAULT_SERVICES)).split(
            ","
        )
        if service.strip()
    )


def restart_service(service: str) -> dict[str, Any]:
    if service not in configured_services():
        return {"success": False, "error": f"Serviço não permitido: {service}"}

    try:
        result = subprocess.run(
            ["sudo", "systemctl", "restart", service],
            capture_output=True,
            text=True,
            check=False,
            timeout=_COMMAND_TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {"success": False, "service": service, "error": str(exc)}

    if result.returncode != 0:
        return {
            "success": False,
            "service": service,
            "error": _output(result) or f"failed to restart {service}",
        }

    return {"success": True, "service": service}


def _output(result: subprocess.CompletedProcess[str]) -> str:
    text = (result.stdout or result.stderr or "").strip()
    if len(text) <= _MAX_OUTPUT_LENGTH:
        return text
    return text[-_MAX_OUTPUT_LENGTH:]


def _git_pull(repository_dir: Path) -> dict[str, Any]:
    try:
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=repository_dir,
            capture_output=True,
            text=True,
            check=False,
            timeout=_COMMAND_TIMEOUT,
        )
        if branch.returncode != 0:
            return {
                "success": False,
                "step": "git_pull",
                "error": _output(branch) or "failed to determine current branch",
            }

        branch_name = branch.stdout.strip()
        if not branch_name:
            return {
                "success": False,
                "step": "git_pull",
                "error": "Cannot pull while HEAD is detached.",
            }

        pull = subprocess.run(
            ["git", "pull", "--ff-only", "origin", branch_name],
            cwd=repository_dir,
            capture_output=True,
            text=True,
            check=False,
            timeout=_COMMAND_TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {"success": False, "step": "git_pull", "error": str(exc)}

    if pull.returncode != 0:
        return {
            "success": False,
            "step": "git_pull",
            "error": _output(pull) or "git pull failed",
        }

    return {"success": True, "output": _output(pull)}


def _restart_after_response(service: str) -> None:
    try:
        if not restart_service(service)["success"]:
            logging.getLogger(__name__).error(
                "Falha ao reiniciar %s depois do deploy", service
            )
    finally:
        _deploy_lock.release()


def deploy(*, via_mcp: bool = False) -> dict[str, Any]:
    repository_dir = Path(os.getenv("DEPLOY_REPOSITORY_DIR", ".")).expanduser()
    telegram_bot_repository_dir = Path(
        os.getenv(
            "TELEGRAM_BOT_REPOSITORY_DIR",
            "/home/dalves/homelab-telegram-bot",
        )
    ).expanduser()

    if not repository_dir.is_dir():
        return {
            "success": False,
            "error": f"Repository directory not found: {repository_dir}",
        }

    if not _deploy_lock.acquire(blocking=False):
        return {"success": False, "error": "A deploy is already running."}

    scheduled = False
    try:
        pull = _git_pull(repository_dir)
        if not pull["success"]:
            return pull

        if "homelab-telegram-bot" in configured_services():
            if not telegram_bot_repository_dir.is_dir():
                return {
                    "success": False,
                    "step": "git_pull_bot",
                    "error": (
                        "Telegram bot repository directory not found: "
                        f"{telegram_bot_repository_dir}"
                    ),
                }

            bot_pull = _git_pull(telegram_bot_repository_dir)
            if not bot_pull["success"]:
                return {
                    "success": False,
                    "step": "git_pull_bot",
                    "error": bot_pull["error"],
                }

        sync_dir = repository_dir / "configs-apps" / "app-config-sync"
        sync_commands = [
            ["sudo", "mkdir", "-p", "/etc/app-config-sync"],
            [
                "sudo",
                "cp",
                str(sync_dir / "sync.conf"),
                "/etc/app-config-sync/sync.conf",
            ],
            [
                "sudo",
                "cp",
                str(sync_dir / "sync-configs.sh"),
                "/usr/local/bin/sync-configs.sh",
            ],
            ["sudo", "chmod", "+x", "/usr/local/bin/sync-configs.sh"],
            [
                "sudo",
                "cp",
                str(sync_dir / "app-config-sync.service"),
                str(sync_dir / "app-config-sync.path"),
                "/etc/systemd/system/",
            ],
            ["sudo", "systemctl", "daemon-reload"],
            ["sudo", "systemctl", "enable", "--now", "app-config-sync.path"],
            ["sudo", "systemctl", "start", "app-config-sync.service"],
        ]
        for command in sync_commands:
            try:
                sync_setup = subprocess.run(
                    command,
                    cwd=repository_dir,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=_COMMAND_TIMEOUT,
                )
            except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
                return {
                    "success": False,
                    "step": "sync_setup",
                    "command": command,
                    "error": str(exc),
                }

            if sync_setup.returncode != 0:
                return {
                    "success": False,
                    "step": "sync_setup",
                    "command": command,
                    "error": _output(sync_setup) or "app-config-sync setup failed",
                }

        services = configured_services()
        deferred = None
        if via_mcp:
            # Restart the API only after giving the caller time to receive the response.
            names = ("homelab-mcp", "homelab-mcp.service")
            deferred = next((name for name in services if name in names), None)
            services = tuple(name for name in services if name not in names)
        restarted_services: list[str] = []
        for service in services:
            try:
                restart = subprocess.run(
                    ["sudo", "systemctl", "restart", service],
                    cwd=repository_dir,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=_COMMAND_TIMEOUT,
                )
            except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
                return {
                    "success": False,
                    "step": "restart_service",
                    "service": service,
                    "restarted_services": restarted_services,
                    "error": str(exc),
                }

            if restart.returncode != 0:
                return {
                    "success": False,
                    "step": "restart_service",
                    "service": service,
                    "restarted_services": restarted_services,
                    "error": _output(restart) or f"failed to restart {service}",
                }
            restarted_services.append(service)

        if deferred:
            timer = threading.Timer(3, _restart_after_response, args=(deferred,))
            timer.daemon = True
            timer.start()
            scheduled = True
        return {
            "success": True,
            "mcp_restart_scheduled": scheduled,
            "step": "complete",
            "git_pull": pull["output"],
            "restarted_services": restarted_services,
        }
    finally:
        if not scheduled:
            _deploy_lock.release()


def sync_app_configs() -> dict[str, Any]:
    """Copies the files configured in app-config-sync without a full deploy."""
    if not _deploy_lock.acquire(blocking=False):
        return {"success": False, "error": "A deploy or sync is already running."}

    try:
        try:
            sync = subprocess.run(
                ["sudo", "systemctl", "start", "app-config-sync.service"],
                capture_output=True,
                text=True,
                check=False,
                timeout=_COMMAND_TIMEOUT,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return {"success": False, "step": "sync_configs", "error": str(exc)}

        if sync.returncode != 0:
            return {
                "success": False,
                "step": "sync_configs",
                "error": _output(sync) or "app-config-sync failed",
            }

        return {"success": True, "step": "sync_configs"}
    finally:
        _deploy_lock.release()


def deploy_finance() -> dict[str, Any]:
    repository_dir = Path(
        os.getenv("FINANCE_REPOSITORY_DIR", "/home/dalves/homelab-finance")
    ).expanduser()

    if not repository_dir.is_dir():
        return {
            "success": False,
            "step": "git_pull",
            "error": f"Repository directory not found: {repository_dir}",
        }

    if not _deploy_lock.acquire(blocking=False):
        return {"success": False, "error": "A deploy is already running."}

    try:
        pull = _git_pull(repository_dir)
        if not pull["success"]:
            return pull

        restarted_containers: list[str] = []
        for container in _FINANCE_CONTAINERS:
            restart = manage_container(container, "restart")
            if not restart["success"]:
                return {
                    "success": False,
                    "step": "restart_container",
                    "container": container,
                    "restarted_containers": restarted_containers,
                    "error": restart.get("error", "failed to restart container"),
                }
            restarted_containers.append(container)

        return {
            "success": True,
            "step": "complete",
            "git_pull": pull["output"],
            "restarted_containers": restarted_containers,
        }
    finally:
        _deploy_lock.release()

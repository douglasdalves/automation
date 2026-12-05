from __future__ import annotations

import json
import math
import os
import tempfile
from pathlib import Path

import httpx

from app.config import Config
from app.services.speedtest_tracker import (
    get_latest_speedtest_result,
    get_speedtest_results_since,
)


def _load_state(path: Path) -> dict:
    if not path.exists():
        return {
            "last_result_id": None,
            "last_result_timestamp": None,
            "consecutive_bad": 0,
            "alert_level": "none",
        }

    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(
            "Não foi possível ler o estado dos alertas de velocidade."
        ) from exc
    if (
        not isinstance(state, dict)
        or type(state.get("consecutive_bad")) is not int
        or state["consecutive_bad"] < 0
        or state.get("alert_level") not in {"none", "warning", "critical"}
        or (
            state.get("last_result_id") is not None
            and (
                type(state.get("last_result_id")) is not int
                or state["last_result_id"] < 1
                or not isinstance(state.get("last_result_timestamp"), str)
            )
        )
        or (
            state.get("last_result_id") is None
            and state.get("last_result_timestamp") is not None
        )
    ):
        raise RuntimeError("O arquivo de estado dos alertas está inválido.")
    return state


def _save_state(path: Path, state: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            json.dump(state, handle)
            temporary_path = Path(handle.name)
        try:
            os.replace(str(temporary_path), str(path))
        finally:
            if temporary_path.exists():
                temporary_path.unlink()
    except OSError as exc:
        raise RuntimeError(
            "Não foi possível salvar o estado dos alertas de velocidade."
        ) from exc


def _send_telegram_message(message: str) -> None:
    token = Config.TELEGRAM_BOT_TOKEN
    chat_id = Config.SPEEDTEST_ALERT_CHAT_ID
    if not token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN não está configurado no arquivo .env.token."
        )
    if not chat_id:
        raise RuntimeError(
            "SPEEDTEST_ALERT_CHAT_ID ou TELEGRAM_ALLOWED_USER_ID "
            "não está configurado."
        )

    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": message},
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        raise RuntimeError(
            "Não foi possível enviar a notificação ao Telegram."
        ) from exc
    if response.is_error:
        raise RuntimeError(
            "Telegram respondeu com HTTP "
            f"{response.status_code} ao enviar a notificação."
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Telegram retornou uma resposta inválida.") from exc
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        raise RuntimeError(
            "Telegram não confirmou o envio da notificação."
        )


def _format_result(result: dict) -> str:
    download = float(result["download_mbps"])
    upload = float(result["upload_mbps"])
    return f"Download: {download:.1f} Mbps | Upload: {upload:.1f} Mbps"


def run_speedtest_alert_check() -> dict:
    if (
        Config.SPEEDTEST_MIN_DOWNLOAD_MBPS is None
        or Config.SPEEDTEST_MIN_UPLOAD_MBPS is None
    ):
        return {
            "success": False,
            "error": (
                "Configure SPEEDTEST_MIN_DOWNLOAD_MBPS e "
                "SPEEDTEST_MIN_UPLOAD_MBPS no arquivo .env."
            ),
        }

    state_path = Path(Config.SPEEDTEST_MONITOR_STATE_FILE).expanduser()
    try:
        state = _load_state(state_path)
        if state.get("last_result_id") is None:
            latest = get_latest_speedtest_result()
            if not latest.get("success"):
                return latest
            results = [latest["result"]]
        else:
            recent = get_speedtest_results_since(
                state["last_result_timestamp"],
                state["last_result_id"],
            )
            if not recent.get("success"):
                return recent
            results = recent["results"]

        if not results:
            return {
                "success": True,
                "processed": False,
                "message": "Nenhum teste novo para processar.",
            }

        for result in results:
            result_id = result["id"]
            download = float(result["download_mbps"])
            upload = float(result["upload_mbps"])
            if (
                not math.isfinite(download)
                or not math.isfinite(upload)
                or download < 0
                or upload < 0
            ):
                raise RuntimeError("Um resultado contém velocidades inválidas.")

            next_state = dict(state)
            next_state["last_result_id"] = result_id
            next_state["last_result_timestamp"] = result["created_at"]
            is_below = (
                download < Config.SPEEDTEST_MIN_DOWNLOAD_MBPS
                or upload < Config.SPEEDTEST_MIN_UPLOAD_MBPS
            )

            if is_below:
                next_state["consecutive_bad"] = state["consecutive_bad"] + 1
                target_level = (
                    "critical"
                    if next_state["consecutive_bad"] >= 3
                    else "warning"
                    if next_state["consecutive_bad"] >= 2
                    else state["alert_level"]
                )
                if target_level != state["alert_level"]:
                    title = (
                        "🔴 Alerta crítico"
                        if target_level == "critical"
                        else "⚠️ Alerta de internet"
                    )
                    _send_telegram_message(
                        f"{title}: {next_state['consecutive_bad']} testes consecutivos "
                        f"abaixo do esperado.\n{_format_result(result)}\n"
                        f"Mínimos: download "
                        f"{Config.SPEEDTEST_MIN_DOWNLOAD_MBPS:g} Mbps, "
                        f"upload {Config.SPEEDTEST_MIN_UPLOAD_MBPS:g} Mbps."
                    )
                next_state["alert_level"] = target_level
            else:
                if state["alert_level"] != "none":
                    _send_telegram_message(
                        f"🟢 Internet recuperada após {state['consecutive_bad']} "
                        f"teste(s) abaixo do esperado.\n{_format_result(result)}"
                    )
                next_state["consecutive_bad"] = 0
                next_state["alert_level"] = "none"

            _save_state(state_path, next_state)
            state = next_state
    except RuntimeError as exc:
        return {"success": False, "error": str(exc)}

    return {
        "success": True,
        "processed": True,
        "processed_count": len(results),
        "result_id": state["last_result_id"],
        "consecutive_bad": state["consecutive_bad"],
        "alert_level": state["alert_level"],
    }

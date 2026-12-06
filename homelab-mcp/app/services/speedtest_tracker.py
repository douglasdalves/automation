from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Config

_MAX_RESULT_PAGES = 40
_PAGE_SIZE = 500
_PERIODS = {
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}


class SpeedtestTrackerError(RuntimeError):
    pass


def _configured() -> None:
    if not Config.SPEEDTEST_TRACKER_URL:
        raise SpeedtestTrackerError(
            "SPEEDTEST_TRACKER_URL não está configurada no arquivo .env."
        )
    try:
        parsed_url = urlparse(Config.SPEEDTEST_TRACKER_URL)
    except ValueError as exc:
        raise SpeedtestTrackerError(
            "SPEEDTEST_TRACKER_URL não é uma URL válida."
        ) from exc
    if (
        parsed_url.scheme not in {"http", "https"}
        or not parsed_url.hostname
        or parsed_url.username
        or parsed_url.password
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise SpeedtestTrackerError(
            "SPEEDTEST_TRACKER_URL deve ser uma URL HTTP(S) sem credenciais."
        )
    if parsed_url.scheme == "http":
        try:
            is_loopback = ip_address(parsed_url.hostname).is_loopback
        except ValueError:
            is_loopback = parsed_url.hostname.lower() == "localhost"
        if not is_loopback:
            raise SpeedtestTrackerError(
                "Use HTTPS para o Speedtest Tracker remoto; HTTP só é permitido "
                "para localhost."
            )
    if not Config.SPEEDTEST_TRACKER_API_TOKEN:
        raise SpeedtestTrackerError(
            "SPEEDTEST_TRACKER_API_TOKEN não está configurada no arquivo .env.token."
        )


def _get_json(path: str, params: dict | None = None) -> dict:
    _configured()
    url = f"{Config.SPEEDTEST_TRACKER_URL}/api/v1/{path.lstrip('/')}"
    try:
        response = httpx.get(
            url,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {Config.SPEEDTEST_TRACKER_API_TOKEN}",
            },
            params=params,
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        raise SpeedtestTrackerError(
            "Não foi possível conectar à API do Speedtest Tracker."
        ) from exc

    if response.is_error:
        raise SpeedtestTrackerError(
            f"Speedtest Tracker respondeu com HTTP {response.status_code}."
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise SpeedtestTrackerError(
            "A API do Speedtest Tracker retornou JSON inválido."
        ) from exc
    if not isinstance(payload, dict):
        raise SpeedtestTrackerError(
            "A API do Speedtest Tracker retornou uma resposta inesperada."
        )
    return payload


def _error_result(exc: SpeedtestTrackerError) -> dict:
    return {"success": False, "error": str(exc)}


def _speed_mbps(result: dict, field: str) -> float | None:
    bytes_per_second = _finite_speed(result, field)
    if bytes_per_second is None:
        return None
    return bytes_per_second * 8 / 1_000_000


def _normalize_result(result: dict) -> dict:
    if type(result.get("id")) is not int or result["id"] < 1:
        raise SpeedtestTrackerError("Um resultado da API não contém um ID válido.")
    timestamp = _parse_timestamp(result.get("created_at"))
    if timestamp is None:
        raise SpeedtestTrackerError("Um resultado da API não contém uma data válida.")
    download = _speed_mbps(result, "download")
    upload = _speed_mbps(result, "upload")
    if download is None or upload is None:
        raise SpeedtestTrackerError(
            "Um resultado da API não contém velocidades válidas."
        )

    data = result.get("data")
    isp = data.get("isp") if isinstance(data, dict) else None
    return {
        "id": result["id"],
        "created_at": timestamp.astimezone().isoformat(timespec="seconds"),
        "download_mbps": download,
        "upload_mbps": upload,
        "ping_ms": _finite_speed(result, "ping"),
        "packet_loss_percent": (
            _finite_speed(data, "packetLoss") if isinstance(data, dict) else None
        ),
        "healthy": result.get("healthy"),
        "status": result.get("status"),
        "isp": isp if isinstance(isp, str) else None,
    }


def get_latest_speedtest_result() -> dict:
    try:
        payload = _get_json("results/latest")
        result = payload.get("data")
        if not isinstance(result, dict):
            raise SpeedtestTrackerError(
                "A API não retornou um resultado válido do Speedtest Tracker."
            )
        return {"success": True, "result": _normalize_result(result)}
    except SpeedtestTrackerError as exc:
        return _error_result(exc)


def get_speedtest_statistics(period: str = "24h") -> dict:
    if not isinstance(period, str) or period not in _PERIODS:
        return {
            "success": False,
            "error": "Período inválido. Use 24h, 7d ou 30d.",
        }

    end_at = datetime.now(timezone.utc)
    start_at = end_at - _PERIODS[period]
    try:
        results = _get_results_in_range(start_at, end_at)
    except SpeedtestTrackerError as exc:
        return _error_result(exc)

    downloads = []
    uploads = []
    pings = []
    for result in results:
        if not isinstance(result, dict):
            return {
                "success": False,
                "error": "A API retornou um resultado em formato inválido.",
            }
        timestamp = _parse_timestamp(result.get("created_at"))
        if timestamp is None:
            return {
                "success": False,
                "error": "Um resultado da API não contém uma data válida.",
            }
        if not start_at <= timestamp <= end_at:
            continue
        download = _speed_mbps(result, "download")
        upload = _speed_mbps(result, "upload")
        if download is None or upload is None:
            return {
                "success": False,
                "error": "Um resultado da API não contém velocidades válidas.",
            }
        downloads.append(download)
        uploads.append(upload)
        ping = _finite_speed(result, "ping")
        if ping is not None:
            pings.append(ping)

    def average(values: list) -> float | None:
        return round(sum(values) / len(values), 2) if values else None

    statistics = {
        "total_results": len(downloads),
        "avg_ping": average(pings),
        "avg_download": average(downloads),
        "avg_upload": average(uploads),
        "min_ping": min(pings) if pings else None,
        "min_download": min(downloads) if downloads else None,
        "min_upload": min(uploads) if uploads else None,
        "max_ping": max(pings) if pings else None,
        "max_download": max(downloads) if downloads else None,
        "max_upload": max(uploads) if uploads else None,
    }
    return {
        "success": True,
        "period": period,
        "start_at": start_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "end_at": end_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "statistics": statistics,
    }


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _finite_speed(result: dict, field: str) -> float | None:
    try:
        value = float(result[field])
    except (KeyError, TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _get_results_in_range(start_at: datetime, end_at: datetime) -> list:
    params = {
        "per.page": _PAGE_SIZE,
        "filter[start_at]": start_at.date().isoformat(),
        "filter[end_at]": end_at.date().isoformat(),
        "sort": "-created_at",
    }
    first_page = _get_json("results", params=params)
    results = first_page.get("data")
    meta = first_page.get("meta")
    if not isinstance(results, list) or not isinstance(meta, dict):
        raise SpeedtestTrackerError(
            "A lista de resultados da API está em formato inesperado."
        )
    last_page = meta.get("last_page")
    if type(last_page) is not int or last_page < 1:
        raise SpeedtestTrackerError(
            "A API não informou uma paginação válida dos resultados."
        )
    if last_page > _MAX_RESULT_PAGES:
        raise SpeedtestTrackerError(
            "O período contém resultados demais para consultar com segurança."
        )

    all_results = list(results)
    for page in range(2, last_page + 1):
        page_payload = _get_json("results", params=dict(params, page=page))
        page_results = page_payload.get("data")
        if not isinstance(page_results, list):
            raise SpeedtestTrackerError(
                "A API retornou uma página de resultados inválida."
            )
        all_results.extend(page_results)
    return all_results


def get_speedtest_results_since(created_at: str, result_id: int) -> dict:
    last_timestamp = _parse_timestamp(created_at)
    if last_timestamp is None or type(result_id) is not int:
        return {
            "success": False,
            "error": "O marcador do último teste processado está inválido.",
        }

    end_at = datetime.now(timezone.utc)
    try:
        results = _get_results_in_range(last_timestamp, end_at)
        new_results = []
        for result in results:
            if not isinstance(result, dict):
                raise SpeedtestTrackerError(
                    "A API retornou um resultado em formato inválido."
                )
            timestamp = _parse_timestamp(result.get("created_at"))
            if timestamp is None:
                raise SpeedtestTrackerError(
                    "Um resultado da API não contém uma data válida."
                )
            normalized = _normalize_result(result)
            if (timestamp, normalized["id"]) > (last_timestamp, result_id):
                new_results.append(normalized)
        new_results.sort(
            key=lambda item: (
                _parse_timestamp(item["created_at"]),
                item["id"],
            )
        )
    except SpeedtestTrackerError as exc:
        return _error_result(exc)

    return {"success": True, "results": new_results}


def count_speedtests_below_expected(days: int = 7) -> dict:
    if type(days) is not int or not 1 <= days <= 30:
        return {
            "success": False,
            "error": "O período deve ser um número inteiro entre 1 e 30 dias.",
        }

    minimum_download = Config.SPEEDTEST_MIN_DOWNLOAD_MBPS
    minimum_upload = Config.SPEEDTEST_MIN_UPLOAD_MBPS
    if minimum_download is None or minimum_upload is None:
        return {
            "success": False,
            "error": (
                "Configure SPEEDTEST_MIN_DOWNLOAD_MBPS e "
                "SPEEDTEST_MIN_UPLOAD_MBPS no arquivo .env."
            ),
        }

    end_at = datetime.now(timezone.utc)
    start_at = end_at - timedelta(days=days)
    try:
        all_results = _get_results_in_range(start_at, end_at)
    except SpeedtestTrackerError as exc:
        return _error_result(exc)

    failures = []
    valid_test_count = 0
    for result in all_results:
        if not isinstance(result, dict):
            return {
                "success": False,
                "error": "A API retornou um resultado em formato inválido.",
            }
        timestamp = _parse_timestamp(result.get("created_at"))
        if timestamp is None:
            return {
                "success": False,
                "error": "Um resultado da API não contém uma data válida.",
            }
        if not start_at <= timestamp <= end_at:
            continue
        download = _speed_mbps(result, "download")
        upload = _speed_mbps(result, "upload")
        if download is None or upload is None:
            return {
                "success": False,
                "error": "Um resultado da API não contém velocidades válidas.",
            }
        valid_test_count += 1
        if download < minimum_download or upload < minimum_upload:
            failures.append(
                {
                    "created_at": result["created_at"],
                    "download_mbps": download,
                    "upload_mbps": upload,
                }
            )

    return {
        "success": True,
        "days": days,
        "expected_minimum_mbps": {
            "download": minimum_download,
            "upload": minimum_upload,
        },
        "total_tests": valid_test_count,
        "below_expected_count": len(failures),
        "recent_below_expected": failures[:5],
    }

"""Read the monthly summary published by the finance dashboard."""

from __future__ import annotations

import math
import re
from datetime import date, datetime

import httpx

from app.config import Config

_MONTHS = (
    "jan",
    "fev",
    "mar",
    "abr",
    "mai",
    "jun",
    "jul",
    "ago",
    "set",
    "out",
    "nov",
    "dez",
)


def _month_label(today: date | None = None) -> str:
    if today is None:
        today = datetime.now().astimezone().date()
    return f"{_MONTHS[today.month - 1]}/{today.year % 100:02d}"


def _month_index(label: object) -> int:
    """Parse dashboard labels such as ``set/26`` into a sortable index."""
    text = str(label or "").lower()
    month = next(
        (number for number, name in enumerate(_MONTHS, start=1) if name in text),
        None,
    )
    if month is None:
        return 0

    year_match = re.search(r"(19|20)\d{2}|\d{2}", text)
    year = int(year_match.group(0)) if year_match else 2026
    if year < 100:
        year += 2000
    return year * 12 + month


def _parse_month_filter(label: str, parameter: str) -> int | None:
    if not label:
        return None

    match = re.fullmatch(r"([a-z]{3})/(\d{2}|\d{4})", label.strip(), re.IGNORECASE)
    if not match or match.group(1).lower() not in _MONTHS:
        raise ValueError(
            f"{parameter} inválido. Use o formato Mmm/aa, por exemplo Nov/26."
        )

    month_name, year_text = match.groups()
    year = int(year_text)
    if len(year_text) == 2:
        year += 2000
    if year < 2000 or year > 2099:
        raise ValueError(f"O ano em {parameter} deve estar entre 2000 e 2099.")

    month = _MONTHS.index(month_name.lower()) + 1
    return year * 12 + month


def _select_current_or_previous_month(
    months: list, current_index: int
) -> tuple[dict | None, bool]:
    valid_months = [
        month
        for month in months
        if isinstance(month, dict) and _month_index(month.get("label", "")) > 0
    ]
    selected = next(
        (
            month
            for month in valid_months
            if _month_index(month.get("label", "")) == current_index
        ),
        None,
    )
    if selected is not None:
        return selected, True

    previous_months = [
        month
        for month in valid_months
        if _month_index(month.get("label", "")) < current_index
    ]
    if not previous_months:
        return None, False
    selected = max(
        previous_months,
        key=lambda month: _month_index(month.get("label", "")),
    )
    return selected, False


def _current_month_missing_error() -> dict:
    return {
        "success": False,
        "error": "Não há mês cadastrado até o mês atual; registros futuros não serão usados.",
    }


def get_current_month_summary() -> dict:
    """Return the dashboard summary for the current calendar month."""
    if not Config.FINANCE_DASHBOARD_DATA_URL:
        return {
            "success": False,
            "error": "FINANCE_DASHBOARD_DATA_URL não está configurada no arquivo .env.",
        }

    try:
        response = httpx.get(Config.FINANCE_DASHBOARD_DATA_URL, timeout=10.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "success": False,
            "error": f"Não foi possível consultar o painel financeiro: {exc}",
        }

    months = payload.get("months", []) if isinstance(payload, dict) else []
    if not isinstance(months, list) or not months:
        return {
            "success": False,
            "error": "O painel financeiro não possui meses cadastrados.",
        }

    today = datetime.now().astimezone().date()
    current_label = _month_label(today)
    current_index = today.year * 12 + today.month
    selected, is_current_month = _select_current_or_previous_month(
        months, current_index
    )
    if selected is None:
        return _current_month_missing_error()

    fields = (
        "saldo_anterior",
        "receita",
        "ganho_extra",
        "despesas",
        "extras",
        "investimentos",
        "saldo",
    )
    summary = {field: float(selected.get(field) or 0) for field in fields}
    return {
        "success": True,
        "requested_month": current_label,
        "month": selected.get("label", current_label),
        "is_current_month": is_current_month,
        "summary": summary,
    }


def get_finance_summary(month: str = "") -> dict:
    """Return the summary for an exact calendar month or for the current month."""
    month = str(month or "").strip()
    requested_index = None
    month_label = ""
    if month:
        try:
            requested_index = _parse_month_filter(month, "Mês")
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        match = re.fullmatch(r"([a-z]{3})/(\d{2}|\d{4})", month, re.IGNORECASE)
        assert match is not None
        month_name, year_text = match.groups()
        year = int(year_text)
        if len(year_text) == 2:
            year += 2000
        month_label = f"{month_name.lower().capitalize()}/{year % 100:02d}"

    if not Config.FINANCE_DASHBOARD_DATA_URL:
        return {
            "success": False,
            "error": "FINANCE_DASHBOARD_DATA_URL não está configurada no arquivo .env.",
        }

    try:
        response = httpx.get(Config.FINANCE_DASHBOARD_DATA_URL, timeout=10.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "success": False,
            "error": f"Não foi possível consultar o painel financeiro: {exc}",
        }

    months = payload.get("months", []) if isinstance(payload, dict) else []
    if not isinstance(months, list) or not months:
        return {
            "success": False,
            "error": "O painel financeiro não possui meses cadastrados.",
        }

    if requested_index is not None:
        selected = next(
            (
                item
                for item in months
                if isinstance(item, dict)
                and _month_index(item.get("label", "")) == requested_index
            ),
            None,
        )
        if selected is None:
            return {
                "success": False,
                "error": f"Não há saldo cadastrado para {month_label}.",
            }
        today = datetime.now().astimezone().date()
        is_current_month = requested_index == today.year * 12 + today.month
    else:
        today = datetime.now().astimezone().date()
        current_index = today.year * 12 + today.month
        selected, is_current_month = _select_current_or_previous_month(
            months, current_index
        )
        if selected is None:
            return _current_month_missing_error()
        month_label = str(selected.get("label", _month_label(today)))

    fields = (
        "saldo_anterior",
        "receita",
        "ganho_extra",
        "despesas",
        "extras",
        "investimentos",
        "saldo",
    )
    summary = {field: float(selected.get(field) or 0) for field in fields}
    return {
        "success": True,
        "requested_month": month_label,
        "month": str(selected.get("label", month_label)),
        "is_current_month": is_current_month,
        "summary": summary,
    }


def list_finance_months(year: str = "") -> dict:
    """List registered months, optionally filtered by year."""
    year = str(year or "").strip()
    selected_year = None
    if year:
        match = re.fullmatch(r"(\d{2}|\d{4})", year)
        if not match:
            return {
                "success": False,
                "error": "Ano inválido. Use AA ou AAAA, por exemplo 26 ou 2026.",
            }
        selected_year = int(year)
        if len(year) == 2:
            selected_year += 2000
        if selected_year < 2000 or selected_year > 2099:
            return {
                "success": False,
                "error": "O ano deve estar entre 2000 e 2099.",
            }

    if not Config.FINANCE_DASHBOARD_DATA_URL:
        return {
            "success": False,
            "error": "FINANCE_DASHBOARD_DATA_URL não está configurada no arquivo .env.",
        }

    try:
        response = httpx.get(Config.FINANCE_DASHBOARD_DATA_URL, timeout=10.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "success": False,
            "error": f"Não foi possível consultar o painel financeiro: {exc}",
        }

    months = payload.get("months", []) if isinstance(payload, dict) else []
    if not isinstance(months, list):
        months = []

    today = datetime.now().astimezone().date()
    current_index = today.year * 12 + today.month
    records = []
    for month in months:
        if not isinstance(month, dict):
            continue
        month_index = _month_index(month.get("label", ""))
        if month_index <= 0 or month_index >= current_index:
            continue
        month_year = month_index // 12
        if selected_year is not None and month_year != selected_year:
            continue
        records.append(
            {
                "month": str(month.get("label", "")),
                "saldo": float(month.get("saldo") or 0),
            }
        )

    records.sort(key=lambda record: _month_index(record["month"]), reverse=True)
    return {
        "success": True,
        "year": selected_year,
        "count": len(records),
        "months": records,
    }


def get_finance_investments(month: str = "") -> dict:
    """Return investment items for an exact month or the current month."""
    month = str(month or "").strip()
    requested_index = None
    month_label = ""
    if month:
        try:
            requested_index = _parse_month_filter(month, "Mês")
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        match = re.fullmatch(r"([a-z]{3})/(\d{2}|\d{4})", month, re.IGNORECASE)
        assert match is not None
        month_name, year_text = match.groups()
        year = int(year_text)
        if len(year_text) == 2:
            year += 2000
        month_label = f"{month_name.lower().capitalize()}/{year % 100:02d}"

    if not Config.FINANCE_DASHBOARD_DATA_URL:
        return {
            "success": False,
            "error": "FINANCE_DASHBOARD_DATA_URL não está configurada no arquivo .env.",
        }

    try:
        response = httpx.get(Config.FINANCE_DASHBOARD_DATA_URL, timeout=10.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "success": False,
            "error": f"Não foi possível consultar o painel financeiro: {exc}",
        }

    months = payload.get("months", []) if isinstance(payload, dict) else []
    if not isinstance(months, list) or not months:
        return {
            "success": False,
            "error": "O painel financeiro não possui meses cadastrados.",
        }

    today = datetime.now().astimezone().date()
    current_index = today.year * 12 + today.month
    if requested_index is not None:
        selected = next(
            (
                item
                for item in months
                if isinstance(item, dict)
                and _month_index(item.get("label", "")) == requested_index
            ),
            None,
        )
        if selected is None:
            return {
                "success": False,
                "error": f"Não há investimentos cadastrados para {month_label}.",
            }
        is_current_month = requested_index == current_index
    else:
        selected, is_current_month = _select_current_or_previous_month(
            months, current_index
        )
    if selected is None:
        return _current_month_missing_error()

    items = selected.get("investimentos_itens", [])
    if not isinstance(items, list):
        items = []
    return {
        "success": True,
        "requested_month": month_label or _month_label(today),
        "month": selected.get("label", _month_label(today)),
        "is_current_month": is_current_month,
        "total": float(selected.get("investimentos") or 0),
        "items": [
            {
                "item": str(item.get("item") or "Investimento"),
                "valor": float(item.get("valor") or 0),
            }
            for item in items
            if isinstance(item, dict)
        ],
    }


def get_current_month_investments() -> dict:
    """Return investment items shown by the dashboard for the current month."""
    return get_finance_investments()


def get_current_month_accounts() -> dict:
    """Return fixed and extra bill items shown for the current dashboard month."""
    if not Config.FINANCE_DASHBOARD_DATA_URL:
        return {
            "success": False,
            "error": "FINANCE_DASHBOARD_DATA_URL não está configurada no arquivo .env.",
        }

    try:
        response = httpx.get(Config.FINANCE_DASHBOARD_DATA_URL, timeout=10.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "success": False,
            "error": f"Não foi possível consultar o painel financeiro: {exc}",
        }

    months = payload.get("months", []) if isinstance(payload, dict) else []
    if not isinstance(months, list) or not months:
        return {
            "success": False,
            "error": "O painel financeiro não possui meses cadastrados.",
        }

    today = datetime.now().astimezone().date()
    current_index = today.year * 12 + today.month
    selected, is_current_month = _select_current_or_previous_month(
        months, current_index
    )
    if selected is None:
        return _current_month_missing_error()

    def normalize_items(key: str, value_key: str) -> list[dict]:
        items = selected.get(key, [])
        if not isinstance(items, list):
            return []
        return [
            {
                "item": str(item.get("item") or "Conta"),
                "valor": float(item.get(value_key) or 0),
            }
            for item in items
            if isinstance(item, dict)
        ]

    fixed = normalize_items("categorias", "total")
    extras = normalize_items("extras_itens", "valor")
    return {
        "success": True,
        "month": selected.get("label", _month_label(today)),
        "is_current_month": is_current_month,
        "fixed_total": sum(item["valor"] for item in fixed),
        "fixed_items": fixed,
        "extras_total": sum(item["valor"] for item in extras),
        "extra_items": extras,
    }


def search_finance_history(
    search_term: str,
    item_type: str = "all",
    start_month: str = "",
    end_month: str = "",
) -> dict:
    """Search account or investment items across the dashboard's past months."""
    search_term = " ".join(str(search_term or "").split())
    item_type = str(item_type or "all").strip().lower()
    if not search_term or len(search_term) > 100:
        return {
            "success": False,
            "error": "O termo de busca deve ter entre 1 e 100 caracteres.",
        }
    if item_type not in {"all", "account", "investment"}:
        return {
            "success": False,
            "error": "Tipo inválido. Use all, account ou investment.",
        }

    try:
        start_index = _parse_month_filter(start_month, "Mês inicial")
        end_index = _parse_month_filter(end_month, "Mês final")
    except ValueError as exc:
        return {"success": False, "error": str(exc)}
    if start_index is not None and end_index is not None and start_index > end_index:
        return {
            "success": False,
            "error": "O mês inicial não pode ser posterior ao mês final.",
        }

    if not Config.FINANCE_DASHBOARD_DATA_URL:
        return {
            "success": False,
            "error": "FINANCE_DASHBOARD_DATA_URL não está configurada no arquivo .env.",
        }

    try:
        response = httpx.get(Config.FINANCE_DASHBOARD_DATA_URL, timeout=10.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "success": False,
            "error": f"Não foi possível consultar o painel financeiro: {exc}",
        }

    months = payload.get("months", []) if isinstance(payload, dict) else []
    if not isinstance(months, list) or not months:
        return {
            "success": False,
            "error": "O painel financeiro não possui meses cadastrados.",
        }

    today = datetime.now().astimezone().date()
    current_index = today.year * 12 + today.month
    term = search_term.casefold()
    month_records = []
    for month in months:
        if not isinstance(month, dict):
            continue
        month_index = _month_index(month.get("label", ""))
        if month_index <= 0 or month_index >= current_index:
            continue
        if start_index is not None and month_index < start_index:
            continue
        if end_index is not None and month_index > end_index:
            continue
        month_records.append((month_index, month))

    matches = []
    item_groups = (
        ("account", "conta_fixa", "categorias", "total"),
        ("account", "conta_extra", "extras_itens", "valor"),
        ("investment", "investimento", "investimentos_itens", "valor"),
    )
    for month_index, month in sorted(
        month_records, key=lambda record: record[0], reverse=True
    ):
        for group_type, category, key, value_key in item_groups:
            if item_type != "all" and item_type != group_type:
                continue
            items = month.get(key, [])
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("item") or "")
                if term not in name.casefold():
                    continue
                matches.append(
                    {
                        "month": str(month.get("label", "")),
                        "category": category,
                        "item": name,
                        "amount": float(item.get(value_key) or 0),
                    }
                )

    return {
        "success": True,
        "search_term": search_term,
        "item_type": item_type,
        "start_month": start_month or None,
        "end_month": end_month or None,
        "matched_count": len(matches),
        "matches": matches,
    }


def set_month_fixed_account(item: str, amount: float, month: str = "") -> dict:
    """Set one fixed-account amount for the selected calendar month."""
    item = " ".join(str(item or "").split())
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return {"success": False, "error": "O valor informado é inválido."}

    if not item or len(item) > 100:
        return {
            "success": False,
            "error": "O nome da conta deve ter entre 1 e 100 caracteres.",
        }
    if not math.isfinite(amount) or amount <= 0:
        return {"success": False, "error": "O valor deve ser maior que zero."}
    if round(amount, 2) != amount:
        return {
            "success": False,
            "error": "O valor deve ter no máximo duas casas decimais.",
        }
    if not Config.FINANCE_DASHBOARD_SAVE_URL:
        return {
            "success": False,
            "error": "FINANCE_DASHBOARD_SAVE_URL não está configurada no arquivo .env.",
        }

    if month:
        match = re.fullmatch(r"([a-z]{3})/(\d{2}|\d{4})", month.strip(), re.IGNORECASE)
        if not match or match.group(1).lower() not in _MONTHS:
            return {
                "success": False,
                "error": "Mês inválido. Use o formato Mmm/aa, por exemplo Nov/26.",
            }
        month_name, year_text = match.groups()
        year = int(year_text)
        if len(year_text) == 2:
            year += 2000
        if year < 2000 or year > 2099:
            return {
                "success": False,
                "error": "O ano deve estar entre 2000 e 2099.",
            }
        month_label = f"{month_name.lower().capitalize()}/{year % 100:02d}"
    else:
        month_label = _month_label(datetime.now().astimezone().date()).capitalize()

    payload = {
        "months": [
            {
                "label": month_label,
                "categorias": [{"item": item, "total": round(amount, 2)}],
            }
        ]
    }
    try:
        response = httpx.post(
            Config.FINANCE_DASHBOARD_SAVE_URL,
            json=payload,
            timeout=10.0,
        )
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "success": False,
            "error": f"Não foi possível salvar a conta fixa no painel financeiro: {exc}",
        }

    if not isinstance(result, dict) or not result.get("ok"):
        error = (
            result.get("error", "Resposta inválida do painel financeiro.")
            if isinstance(result, dict)
            else "Resposta inválida do painel financeiro."
        )
        return {"success": False, "error": str(error)}

    return {
        "success": True,
        "month": month_label,
        "item": item,
        "amount": round(amount, 2),
    }

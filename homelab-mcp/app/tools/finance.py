import secrets

from app.config import Config
from app.services.docker import finance_versions
from app.services.finance import (
    get_current_month_accounts,
    get_current_month_investments,
    get_current_month_summary,
    search_finance_history,
    set_month_fixed_account,
)
from app.services.finance import (
    get_finance_investments as get_month_finance_investments,
)
from app.services.finance import (
    get_finance_summary as get_exact_finance_summary,
)
from app.services.finance import (
    list_finance_months as list_available_finance_months,
)
from app.services.finance_backup import run_finance_backup


def register_finance_tools(mcp):
    @mcp.tool()
    def get_finance_versions() -> dict:
        """Consulta as versões da API e do dashboard em execução no Docker."""
        return finance_versions()

    @mcp.tool()
    def get_current_finance_summary() -> dict:
        """Consulta no dashboard financeiro o resumo mensal do mês atual."""
        return get_current_month_summary()

    @mcp.tool()
    def get_finance_summary(month: str = "") -> dict:
        """Consulta o resumo financeiro de um mês exato no formato Mmm/aa, como Nov/26."""
        return get_exact_finance_summary(month)

    @mcp.tool()
    def list_finance_months(year: str = "") -> dict:
        """Lista os meses cadastrados que não são o mês atual, com filtro opcional de ano AA ou AAAA."""
        return list_available_finance_months(year)

    @mcp.tool()
    def get_current_finance_investments() -> dict:
        """Consulta no dashboard financeiro os investimentos do mês atual."""
        return get_current_month_investments()

    @mcp.tool()
    def get_finance_investments(month: str = "") -> dict:
        """Consulta os itens e o total de investimentos de um mês exato no formato Mmm/aa, como Nov/26."""
        return get_month_finance_investments(month)

    @mcp.tool()
    def get_current_finance_accounts() -> dict:
        """Consulta no dashboard as contas fixas e extras do mês atual."""
        return get_current_month_accounts()

    @mcp.tool()
    def search_finance_history_items(
        search_term: str,
        item_type: str = "all",
        start_month: str = "",
        end_month: str = "",
    ) -> dict:
        """Busca parcial por nome nos meses anteriores. item_type: all, account ou investment; período: Mmm/aa."""
        return search_finance_history(
            search_term,
            item_type,
            start_month,
            end_month,
        )

    @mcp.tool()
    def set_current_finance_fixed_account(
        item: str,
        amount: float,
        write_token: str,
        month: str = "",
    ) -> dict:
        """Define o valor de uma conta fixa no mês indicado, mediante token."""
        if not Config.FINANCE_WRITE_TOKEN:
            return {
                "success": False,
                "error": "FINANCE_WRITE_TOKEN não está configurado no servidor MCP.",
            }
        if not isinstance(write_token, str) or not secrets.compare_digest(
            write_token.encode("utf-8"),
            Config.FINANCE_WRITE_TOKEN.encode("utf-8"),
        ):
            return {"success": False, "error": "Não autorizado."}
        return set_month_fixed_account(item, amount, month)

    @mcp.tool()
    def start_finance_backup() -> dict:
        """Executa o backup financeiro configurado, usando o mesmo script do cron."""
        return run_finance_backup()

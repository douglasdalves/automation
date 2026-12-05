from app.services.speedtest_tracker import (
    count_speedtests_below_expected as query_speedtests_below_expected,
)
from app.services.speedtest_tracker import (
    get_latest_speedtest_result as query_latest_speedtest,
)
from app.services.speedtest_tracker import (
    get_speedtest_statistics as query_speedtest_statistics,
)


def register_speedtest_tools(mcp):
    @mcp.tool()
    def get_latest_speedtest() -> dict:
        """Consulta o resultado mais recente do Speedtest Tracker."""
        return query_latest_speedtest()

    @mcp.tool()
    def get_speedtest_statistics(period: str = "24h") -> dict:
        """Consulta médias de velocidade para 24h, 7d ou 30d."""
        return query_speedtest_statistics(period)

    @mcp.tool()
    def count_speedtests_below_expected(days: int = 7) -> dict:
        """Conta testes abaixo das velocidades mínimas configuradas, até 30 dias."""
        return query_speedtests_below_expected(days)

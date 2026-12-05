import logging
import sys

from app.services.speedtest_alerts import run_speedtest_alert_check

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

result = run_speedtest_alert_check()
if not result.get("success"):
    logger.error("Falha ao verificar alertas Speedtest: %s", result.get("error"))
    sys.exit(1)

logger.info("Verificação de velocidade concluída: %s", result)

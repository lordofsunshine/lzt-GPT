import sys
from loguru import logger
from config.settings import config


def setup_logger(retention=None):
    retention = retention or config.get("log_retention", "14 days")
    logger.remove()
    logger.add(
        "bot.log",
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <white>{message}</white>",
        level="INFO",
        rotation="10 MB",
        retention=retention,
        compression="zip",
        encoding="utf-8",
    )

    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <white>{message}</white>",
        level="INFO",
        colorize=True,
    )

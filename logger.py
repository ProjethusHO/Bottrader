import logging
from logging.handlers import RotatingFileHandler
from config import LOG_FILE, LOG_LEVEL


def setup_logging():
    """
    Configura logging estruturado para console e arquivo rotativo.
    """
    root_logger = logging.getLogger("bottrader")
    if root_logger.handlers:
        return root_logger

    level = getattr(logging, str(LOG_LEVEL).upper(), logging.INFO)
    root_logger.setLevel(level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    root_logger.propagate = False
    return root_logger


def get_logger(name):
    """
    Retorna um logger filho configurado sob o namespace bottrader.
    """
    setup_logging()
    return logging.getLogger(f"bottrader.{name}")

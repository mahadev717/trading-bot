"""
logging_config.py
=================
Centralized logging setup for the trading bot.

- Writes structured logs to  logs/trading_bot.log
- Also streams WARNING+ logs to the console
- Automatically MASKS the API key and secret so they
  never appear in plain-text inside any log file
"""

import logging
import os
import re
from pathlib import Path


# ── Log file location ─────────────────────────────────────────────────────────
LOG_DIR  = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "trading_bot.log"

# ── Format ────────────────────────────────────────────────────────────────────
LOG_FORMAT     = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT    = "%Y-%m-%d %H:%M:%S"


class SecretMaskingFilter(logging.Filter):
    """
    A logging Filter that redacts the API key and secret from every
    log record before it is written to disk or printed to console.

    Example:
        Raw message : "Header X-MBX-APIKEY: abcd1234efgh5678"
        After filter: "Header X-MBX-APIKEY: ****MASKED****"
    """

    def __init__(self):
        super().__init__()
        # Collect secrets from environment at filter-creation time.
        # If keys are not yet set, we still create the filter safely.
        self._secrets: list[str] = []
        for env_var in ("BINANCE_API_KEY", "BINANCE_API_SECRET"):
            value = os.getenv(env_var, "")
            if value:
                self._secrets.append(value)

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        # Step 1: interpolate %s args into the message string first
        if record.args:
            try:
                record.msg = str(record.msg) % record.args
            except Exception:
                record.msg = str(record.msg)
            record.args = ()
        # Step 2: mask secrets from the now-interpolated message
        record.msg = self._mask(str(record.msg))
        return True

    def _mask(self, text: str) -> str:
        for secret in self._secrets:
            if secret and len(secret) > 4:
                text = text.replace(secret, "****MASKED****")
        # Also mask HMAC signatures (64-char hex strings after "signature=")
        text = re.sub(r"(signature=)[0-9a-fA-F]{10,}", r"\1****MASKED****", text)
        return text


def setup_logging(log_level: str = "INFO") -> logging.Logger:
    """
    Configure and return the root 'trading_bot' logger.

    Args:
        log_level: One of DEBUG | INFO | WARNING | ERROR  (default: INFO)

    Returns:
        logging.Logger: Configured logger instance.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    mask_filter   = SecretMaskingFilter()

    # ── File handler (all levels → log file) ─────────────────────────────────
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))
    file_handler.addFilter(mask_filter)

    # ── Console handler (WARNING+ → terminal) ─────────────────────────────────
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))
    console_handler.addFilter(mask_filter)

    # ── Root logger for the bot ───────────────────────────────────────────────
    logger = logging.getLogger("trading_bot")
    logger.setLevel(numeric_level)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.propagate = False          # don't bubble up to root logger

    logger.info("=" * 70)
    logger.info("Trading Bot session started  |  log level: %s", log_level.upper())
    logger.info("Log file: %s", LOG_FILE)
    logger.info("=" * 70)

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a child logger under the 'trading_bot' namespace.

    Args:
        name: Sub-module name (e.g. 'client', 'orders', 'validators')

    Returns:
        logging.Logger
    """
    return logging.getLogger(f"trading_bot.{name}")

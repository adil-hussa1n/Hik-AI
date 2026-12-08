"""Structured rotating logging with automatic secret & credential redaction."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Redact credentials embedded in rtsp://, http://, https:// URLs
    (re.compile(r"((?:rtsp|rtsps|http|https)://)([^:/@\s]+):([^@\s]+)@", re.IGNORECASE), r"\1\2:***@"),
    # Redact Telegram bot tokens
    (re.compile(r"\bbot\d{6,14}:[A-Za-z0-9_-]{20,64}\b"), "bot***:***"),
    # Redact Bearer tokens
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1***"),
)


def redact_sensitive_text(text: str) -> str:
    """Remove passwords, tokens, and credentialed URLs from text."""
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


class CredentialRedactingFilter(logging.Filter):
    """Logging filter that strips secrets from log messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(a) if isinstance(a, str) else a
                    for a in record.args
                )
        return True


def configure_logging(logs_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure root and hik_ai loggers with rotating file + console output."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "hik_ai.log"

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redactor = CredentialRedactingFilter()

    file_handler = RotatingFileHandler(
        filename=str(log_file),
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redactor)

    logger = logging.getLogger("hik_ai")
    logger.setLevel(level)
    logger.handlers.clear()
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.propagate = False
    return logger

"""Local rotating logs for the bridge server and browser diagnostics."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any


DEFAULT_LOG_DIR = Path(__file__).resolve().parent / ".logs"
SERVER_LOG = "server.log"
EXTENSION_DIAGNOSTICS_LOG = "extension-diagnostics.jsonl"
MAX_LOG_BYTES = 2 * 1024 * 1024
BACKUP_COUNT = 3
_configured_log_dir: Path | None = None


def configure_logging(log_dir: Path = DEFAULT_LOG_DIR) -> None:
    """Log server and Uvicorn messages to console and a rotating local file."""
    global _configured_log_dir

    log_dir = log_dir.resolve()
    if _configured_log_dir == log_dir:
        return
    log_dir.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = RotatingFileHandler(
        log_dir / SERVER_LOG,
        maxBytes=MAX_LOG_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        handler.close()
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    diagnostics_logger = logging.getLogger("bridge.extension_diagnostics")
    for handler in diagnostics_logger.handlers[:]:
        diagnostics_logger.removeHandler(handler)
        handler.close()
    diagnostics_logger.setLevel(logging.INFO)
    diagnostics_logger.propagate = False
    diagnostics_handler = RotatingFileHandler(
        log_dir / EXTENSION_DIAGNOSTICS_LOG,
        maxBytes=MAX_LOG_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    diagnostics_handler.setFormatter(logging.Formatter("%(message)s"))
    diagnostics_logger.addHandler(diagnostics_handler)
    _configured_log_dir = log_dir


def log_extension_diagnostic(observation: Any) -> None:
    """Append one timestamped extension observation as a JSONL record."""
    record = {
        "received_at": datetime.now(timezone.utc).isoformat(),
        "observation": observation,
    }
    logging.getLogger("bridge.extension_diagnostics").info(
        json.dumps(record, ensure_ascii=False, default=str)
    )

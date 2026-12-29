from __future__ import annotations

import logging
from pathlib import Path

LOG_DIR = Path("logs")
LOG_FILE = LOG_DIR / "app.log"
_CONFIGURED = False


def setup_logging() -> Path:
    """Configure a single fresh log file for the current uvicorn run."""
    global _CONFIGURED
    LOG_DIR.mkdir(exist_ok=True)

    root = logging.getLogger()
    if _CONFIGURED:
        return LOG_FILE

    fmt = logging.Formatter(
        fmt="%(asctime)s.%(msecs)03d | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    file_handler.setFormatter(fmt)
    file_handler.setLevel(logging.INFO)

    root.setLevel(logging.INFO)
    root.addHandler(file_handler)

    # Also capture uvicorn error logs in the same file
    for name in ("uvicorn.error",):
        uv_logger = logging.getLogger(name)
        if not any(isinstance(h, logging.FileHandler) for h in uv_logger.handlers):
            uv_logger.addHandler(file_handler)

    _CONFIGURED = True
    logging.getLogger("weekmark").info("Logging started -> %s", LOG_FILE.resolve())
    return LOG_FILE

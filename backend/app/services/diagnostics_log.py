"""Keeps the most recent WARNING/ERROR log records in memory for the officer Diagnostics view."""

from __future__ import annotations

import collections
import datetime
import logging
from typing import Any, Deque, Dict, List

_BUFFER: Deque[Dict[str, Any]] = collections.deque(maxlen=200)
_INSTALLED = False


class _RingHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            _BUFFER.appendleft({
                "at": datetime.datetime.fromtimestamp(record.created, datetime.timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage()[:1000],
                "exception": self.formatException(record.exc_info)[-1500:] if record.exc_info else None,
            })
        except Exception:  # never let logging break the app
            pass

    def formatException(self, ei) -> str:  # noqa: N802 (logging API name)
        return logging.Formatter().formatException(ei)


def install_log_capture() -> None:
    global _INSTALLED
    if _INSTALLED:
        return
    h = _RingHandler(level=logging.WARNING)
    logging.getLogger().addHandler(h)  # app loggers propagate to root
    logging.getLogger("uvicorn").addHandler(h)  # uvicorn does not propagate to root
    _INSTALLED = True


def recent_records(limit: int = 100) -> List[Dict[str, Any]]:
    return list(_BUFFER)[:limit]


def clear_records() -> None:
    _BUFFER.clear()

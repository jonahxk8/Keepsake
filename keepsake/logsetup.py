"""Structured logging that cannot leak secrets or private bodies.

A redaction filter scrubs anything that looks like a Discord token,
a bearer credential, or a signed Discord CDN URL query string from
every record. Callers must still never log letter/dua/note bodies —
this filter is the safety net, not permission.
"""

from __future__ import annotations

import logging
import re
import sys

_PATTERNS = [
    # Discord bot token shape: three base64-ish segments.
    (re.compile(r"\b[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{20,}\b"), "<redacted-token>"),
    (re.compile(r"(?i)\b(bearer|token|password|secret)\s*[:=]\s*\S+"), r"\1=<redacted>"),
    # Signed CDN urls: keep the path, drop the signature query.
    (re.compile(r"(cdn\.discordapp\.com/\S+?)\?\S+"), r"\1?<redacted>"),
    (re.compile(r"(media\.discordapp\.net/\S+?)\?\S+"), r"\1?<redacted>"),
]


def redact(text: str) -> str:
    out = str(text)
    for pattern, replacement in _PATTERNS:
        out = pattern.sub(replacement, out)
    return out


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
        except Exception:
            pass
        return True


class _DynamicStdoutHandler(logging.StreamHandler):
    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, value):
        pass


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("keepsake")
    if not getattr(logger, "_keepsake_configured", False):
        handler = _DynamicStdoutHandler()
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        ))
        handler.addFilter(RedactionFilter())
        logger.addHandler(handler)
        logger.setLevel(level)
        logger.propagate = False
        logger._keepsake_configured = True  # type: ignore[attr-defined]
    return logger

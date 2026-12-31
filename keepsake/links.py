"""Expiring Discord CDN link refresh.

Discord attachment URLs are signed and expire. The durable pointer
is the original message (channel_id + message_id, or the jump
URL). This module re-fetches that message to mint a fresh URL,
caches it briefly, and falls back to the jump URL — a dead stored
URL is never presented as if it works.

The fetcher is injected: bot.py passes a Discord-backed one, tests
pass fakes. A fetcher is ``async (channel_id, message_id, url_hint)
-> fresh_url | None``.
"""

from __future__ import annotations

import re
import time

_JUMP_RE = re.compile(r"discord(?:app)?\.com/channels/(\d+|@me)/(\d+)/(\d+)")


def parse_jump_url(url: str | None) -> tuple[int, int] | None:
    """(channel_id, message_id) from a jump URL, else None."""
    if not url:
        return None
    match = _JUMP_RE.search(str(url))
    if not match:
        return None
    return int(match.group(2)), int(match.group(3))


def entry_ids(entry: dict) -> tuple[int | None, int | None]:
    channel_id = entry.get("channel_id")
    message_id = entry.get("message_id")
    if channel_id and message_id:
        return int(channel_id), int(message_id)
    parsed = parse_jump_url(entry.get("jump_url"))
    if parsed:
        return parsed
    return (int(channel_id) if channel_id else None,
            int(message_id) if message_id else None)


class LinkRefresher:
    def __init__(self, fetcher=None, ttl_seconds: float = 3600.0, clock=time.monotonic):
        self.fetcher = fetcher
        self.ttl = ttl_seconds
        self.clock = clock
        self._cache: dict[tuple[int, int], tuple[float, str]] = {}

    async def fresh_url(self, entry: dict, url_key: str = "url") -> str | None:
        """A currently-valid attachment URL, or None.

        None means "use the jump URL" — callers must not fall back
        to the stored (likely expired) URL.
        """
        channel_id, message_id = entry_ids(entry)
        if not channel_id or not message_id or self.fetcher is None:
            return None
        key = (channel_id, message_id)
        cached = self._cache.get(key)
        if cached and self.clock() - cached[0] < self.ttl:
            return cached[1]
        try:
            fresh = await self.fetcher(channel_id, message_id, entry.get(url_key) or "")
        except Exception:
            return None
        if fresh:
            self._cache[key] = (self.clock(), fresh)
            return fresh
        return None

    async def refresh_entry(self, entry: dict, url_key: str = "url") -> dict:
        """Copy of entry with a fresh URL when obtainable; otherwise
        the URL is blanked and ``url_expired`` is set so exporters
        show the jump URL instead of a dead link."""
        out = dict(entry)
        fresh = await self.fresh_url(entry, url_key)
        if fresh:
            out[url_key] = fresh
            out["url_refreshed"] = True
        elif out.get(url_key):
            out[url_key] = ""
            out["url_expired"] = True
        return out

    async def refresh_entries(self, entries: list[dict], url_key: str = "url") -> list[dict]:
        return [await self.refresh_entry(e, url_key) for e in entries]

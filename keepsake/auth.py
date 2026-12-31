"""Central authorization + a small rate limiter.

Two modes, decided by environment (see config.Settings):

* Allowlist mode — KEEPSAKE_USER_IDS and/or KEEPSAKE_OWNER_IDS is
  set. Only those people may use Keepsake at all; only owners (or,
  when no owner list is set, allowlisted users) may run sensitive
  actions such as full backup / restore / health.
* Open private-server mode — neither is set. This preserves the
  pre-v10 behaviour exactly (anyone in the private server), except
  destructive/sensitive actions additionally require the server
  owner when a guild is known. Startup logs a warning in this mode.

Letter/dua open rules stay stricter than this layer and are
checked separately in logic.py — passing auth never grants access
to someone else's sealed letter.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque


class AuthPolicy:
    def __init__(self, user_ids=frozenset(), owner_ids=frozenset()):
        self.user_ids = frozenset(int(i) for i in user_ids)
        self.owner_ids = frozenset(int(i) for i in owner_ids)

    @property
    def configured(self) -> bool:
        return bool(self.user_ids or self.owner_ids)

    def is_authorized(self, user_id) -> bool:
        if not self.configured:
            return True
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return False
        return uid in self.user_ids or uid in self.owner_ids

    def is_owner(self, user_id, guild_owner_id=None) -> bool:
        """Sensitive actions: backup full/list/restore, health."""
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return False
        if self.owner_ids:
            return uid in self.owner_ids
        if self.user_ids:
            return uid in self.user_ids
        # Open mode: fall back to the Discord server owner so a
        # random member of a shared server cannot restore data.
        if guild_owner_id is not None:
            return uid == int(guild_owner_id)
        return False


class RateLimiter:
    """Sliding-window limiter for expensive/sensitive commands."""

    def __init__(self, limit: int = 6, window_seconds: float = 60.0, clock=time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self.clock = clock
        self._hits: dict[tuple, deque] = defaultdict(deque)

    def allow(self, key) -> bool:
        now = self.clock()
        hits = self._hits[key]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True

    def retry_after(self, key) -> float:
        hits = self._hits.get(key)
        if not hits:
            return 0.0
        return max(0.0, self.window - (self.clock() - hits[0]))

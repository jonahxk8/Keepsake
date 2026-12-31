"""Environment configuration, parsed and validated in one place.

Every variable is optional except DISCORD_TOKEN. Invalid values
fall back to a safe default and are reported in ``problems`` so
startup can log them loudly instead of crashing or silently
misbehaving. No secret values are ever included in problem text.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def parse_id_list(raw: str | None) -> tuple[frozenset[int], list[str]]:
    """'111, 222 333' -> ({111, 222, 333}, problems)."""
    ids: set[int] = set()
    problems: list[str] = []
    if not raw:
        return frozenset(), problems
    for token in raw.replace(",", " ").split():
        token = token.strip().strip("<@!>")
        if not token:
            continue
        if token.isdigit() and 5 <= len(token) <= 25:
            ids.add(int(token))
        else:
            problems.append(f"ignored a non-numeric id in an id list ({len(token)} chars)")
    return frozenset(ids), problems


def _int_env(env: dict, name: str, default: int, lo: int, hi: int,
             problems: list[str]) -> int:
    raw = env.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = int(str(raw).strip())
    except ValueError:
        problems.append(f"{name} is not a whole number; using {default}")
        return default
    if not lo <= value <= hi:
        problems.append(f"{name}={value} is outside {lo}..{hi}; using {default}")
        return default
    return value


def _bool_env(env: dict, name: str, default: bool) -> bool:
    raw = env.get(name)
    if raw is None:
        return default
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    user_ids: frozenset[int] = frozenset()      # KEEPSAKE_USER_IDS
    owner_ids: frozenset[int] = frozenset()     # KEEPSAKE_OWNER_IDS
    backup_keep: int = 14                       # KEEPSAKE_BACKUP_KEEP
    backup_daily: bool = True                   # KEEPSAKE_BACKUP_DAILY
    backup_dm_owner: bool = False               # KEEPSAKE_BACKUP_DM_OWNER
    seed_lock: bool = True                      # KEEPSAKE_SEED_LOCK (off = no pre-lock)
    db_enabled: bool = True                     # KEEPSAKE_DB (off = JSON only)
    daily_memory_channel_id: int | None = None  # KEEPSAKE_DAILY_MEMORY_CHANNEL_ID
    http_timeout: float = 15.0                  # KEEPSAKE_HTTP_TIMEOUT
    http_retries: int = 2                       # KEEPSAKE_HTTP_RETRIES
    shard_count: int | None = None              # KEEPSAKE_SHARD_COUNT (unset = single process)
    shard_ids: tuple[int, ...] = ()             # KEEPSAKE_SHARD_IDS e.g. "0,1"
    environment: str = "production"             # KEEPSAKE_ENV dev|production
    problems: tuple[str, ...] = field(default_factory=tuple)

    @property
    def auth_configured(self) -> bool:
        return bool(self.user_ids or self.owner_ids)

    @property
    def auth_mode(self) -> str:
        if self.user_ids and self.owner_ids:
            return "allowlist (users + owners)"
        if self.owner_ids:
            return "allowlist (owners only)"
        if self.user_ids:
            return "allowlist (users)"
        return ("locked to the two people (seed)" if self.seed_lock
                else "open private-server mode (seed lock off)")


def load_settings(env: dict | None = None) -> Settings:
    env = dict(os.environ if env is None else env)
    problems: list[str] = []
    user_ids, p = parse_id_list(env.get("KEEPSAKE_USER_IDS"))
    problems += [f"KEEPSAKE_USER_IDS: {x}" for x in p]
    owner_ids, p = parse_id_list(env.get("KEEPSAKE_OWNER_IDS"))
    problems += [f"KEEPSAKE_OWNER_IDS: {x}" for x in p]
    channel_raw = (env.get("KEEPSAKE_DAILY_MEMORY_CHANNEL_ID") or "").strip()
    channel_id = None
    if channel_raw:
        if channel_raw.isdigit():
            channel_id = int(channel_raw)
        else:
            problems.append("KEEPSAKE_DAILY_MEMORY_CHANNEL_ID is not numeric; daily memory off")
    shard_count = None
    if (env.get("KEEPSAKE_SHARD_COUNT") or "").strip():
        shard_count = _int_env(env, "KEEPSAKE_SHARD_COUNT", 1, 1, 1000, problems)
    shard_ids: tuple[int, ...] = ()
    raw_ids = (env.get("KEEPSAKE_SHARD_IDS") or "").strip()
    if raw_ids:
        parsed_ids, p = parse_id_list(raw_ids)
        # parse_id_list expects snowflake-length ids; shard ids are
        # small, so parse them directly instead.
        try:
            shard_ids = tuple(sorted(int(x) for x in raw_ids.replace(",", " ").split()))
            if any(i < 0 or (shard_count and i >= shard_count) for i in shard_ids):
                problems.append("KEEPSAKE_SHARD_IDS outside shard count; ignoring")
                shard_ids = ()
        except ValueError:
            problems.append("KEEPSAKE_SHARD_IDS is not a list of numbers; ignoring")
    environment = (env.get("KEEPSAKE_ENV") or "production").strip().lower()
    if environment not in ("dev", "development", "production", "prod"):
        problems.append(f"KEEPSAKE_ENV={environment!r} unknown; using production")
        environment = "production"
    return Settings(
        shard_count=shard_count,
        shard_ids=shard_ids,
        environment=environment,
        data_dir=Path(env.get("DATA_DIR") or "data"),
        user_ids=user_ids,
        owner_ids=owner_ids,
        backup_keep=_int_env(env, "KEEPSAKE_BACKUP_KEEP", 14, 1, 365, problems),
        backup_daily=_bool_env(env, "KEEPSAKE_BACKUP_DAILY", True),
        backup_dm_owner=_bool_env(env, "KEEPSAKE_BACKUP_DM_OWNER", False),
        seed_lock=_bool_env(env, "KEEPSAKE_SEED_LOCK", True),
        db_enabled=_bool_env(env, "KEEPSAKE_DB", True),
        daily_memory_channel_id=channel_id,
        http_timeout=float(_int_env(env, "KEEPSAKE_HTTP_TIMEOUT", 15, 2, 60, problems)),
        http_retries=_int_env(env, "KEEPSAKE_HTTP_RETRIES", 2, 0, 5, problems),
        problems=tuple(problems),
    )

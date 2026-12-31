"""Health diagnostics text (no secrets, no private content)."""

from __future__ import annotations

import shutil
from pathlib import Path


def health_lines(*, version: str, discord_ok: bool, guild_count: int,
                 store, data_dir: Path, auth_mode: str, tasks: dict,
                 voice: dict, backup_count: int, last_backup: str | None,
                 api_status: dict | None = None) -> str:
    data_dir = Path(data_dir)
    try:
        usage = shutil.disk_usage(data_dir)
        free_mb = usage.free // (1024 * 1024)
        storage = f"ok ({free_mb} MB free)"
    except OSError:
        storage = "unknown"
    if getattr(store, "db_ok", False):
        db = f"ok (integrity: {store.integrity_check()}, FTS5: {'yes' if store.fts_ok else 'no'})"
    else:
        db = f"JSON-only fallback ({getattr(store, 'db_error', 'unknown')})"
    lines = [
        f"Keepsake v{version}",
        f"Discord: {'connected' if discord_ok else 'not connected'} ({guild_count} server(s))",
        f"Database: {db}",
        f"Storage: {storage} at {data_dir}",
        f"Auth: {auth_mode}",
        "Background tasks: " + (", ".join(
            f"{name}={'running' if running else 'stopped'}"
            for name, running in tasks.items()) or "none"),
        "Voice: " + ", ".join(f"{k}={v}" for k, v in voice.items()),
        f"Backups: {backup_count} saved" + (f", latest {last_backup}" if last_backup else ""),
    ]
    for name, status in (api_status or {}).items():
        lines.append(f"{name}: {status}")
    return "\n".join(lines)

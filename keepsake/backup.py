"""Full backup + restore for every Keepsake store.

A backup is a timestamped zip in DATA_DIR/backups containing every
JSON store, a consistent SQLite snapshot (when the DB is up), and
a manifest with per-file sha256 checksums. Restore validates the
manifest and every checksum, takes a pre-restore safety snapshot
of current data, and only then replaces files — a corrupt backup
changes nothing.
"""

from __future__ import annotations

import hashlib
import json
import logging
import zipfile
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("keepsake.backup")

MANIFEST_NAME = "manifest.json"
DB_NAME = "keepsake.db"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def backups_dir(data_dir: Path) -> Path:
    path = Path(data_dir) / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def create_backup(data_dir: Path, store_files: dict[str, Path], *,
                  store=None, kind: str = "manual", now: datetime | None = None) -> Path:
    """Zip all existing JSON stores + DB snapshot + manifest."""
    data_dir = Path(data_dir)
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
    dest = backups_dir(data_dir) / f"keepsake-backup-{stamp}.zip"
    suffix = 1
    while dest.exists():
        suffix += 1
        dest = backups_dir(data_dir) / f"keepsake-backup-{stamp}-{suffix}.zip"
    manifest = {"created_at": (now or datetime.now(timezone.utc)).isoformat(),
                "kind": kind, "files": {}}
    tmp_db = None
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, path in sorted(store_files.items()):
            path = Path(path)
            if path.exists():
                data = path.read_bytes()
                zf.writestr(path.name, data)
                manifest["files"][path.name] = {
                    "store": name, "sha256": _sha256(data), "size": len(data)}
        if store is not None and getattr(store, "db_ok", False):
            tmp_db = backups_dir(data_dir) / f".snapshot-{stamp}.db"
            if store.snapshot_to(tmp_db):
                data = tmp_db.read_bytes()
                zf.writestr(DB_NAME, data)
                manifest["files"][DB_NAME] = {
                    "store": "database", "sha256": _sha256(data), "size": len(data)}
        zf.writestr(MANIFEST_NAME, json.dumps(manifest, indent=2))
    if tmp_db is not None:
        tmp_db.unlink(missing_ok=True)
    if store is not None:
        store.record_backup(dest.name, kind, dest.stat().st_size,
                            _sha256(dest.read_bytes()))
    log.info("Backup created: %s (%d files)", dest.name, len(manifest["files"]))
    return dest


def list_backups(data_dir: Path) -> list[Path]:
    path = Path(data_dir) / "backups"
    if not path.exists():
        return []
    return sorted(path.glob("keepsake-backup-*.zip"),
                  key=lambda p: p.stat().st_mtime, reverse=True)


def prune_backups(data_dir: Path, keep: int) -> list[str]:
    removed = []
    for path in list_backups(data_dir)[max(keep, 0):]:
        try:
            path.unlink()
            removed.append(path.name)
        except OSError:
            pass
    return removed


def validate_backup(path: Path) -> tuple[bool, str, dict]:
    """(ok, message, manifest). Checks zip integrity, manifest
    presence, and every file checksum. Touches nothing."""
    path = Path(path)
    if not path.exists():
        return False, "That backup does not exist.", {}
    try:
        with zipfile.ZipFile(path) as zf:
            bad = zf.testzip()
            if bad is not None:
                return False, f"Backup is corrupt (bad entry: {bad}).", {}
            names = set(zf.namelist())
            if MANIFEST_NAME not in names:
                return False, "Backup has no manifest; refusing to restore it.", {}
            manifest = json.loads(zf.read(MANIFEST_NAME).decode("utf-8"))
            files = manifest.get("files") or {}
            if not files:
                return False, "Backup manifest lists no files; refusing.", {}
            for filename, meta in files.items():
                if filename not in names:
                    return False, f"Backup is missing {filename}; refusing.", {}
                data = zf.read(filename)
                if _sha256(data) != meta.get("sha256"):
                    return False, f"Checksum mismatch for {filename}; refusing.", {}
                if filename.endswith(".json"):
                    parsed = json.loads(data.decode("utf-8"))
                    if not isinstance(parsed, dict):
                        return False, f"{filename} is not a valid store; refusing.", {}
    except (zipfile.BadZipFile, ValueError, UnicodeDecodeError, OSError) as exc:
        return False, f"Backup could not be read ({type(exc).__name__}); refusing.", {}
    return True, "ok", manifest


def restore_backup(data_dir: Path, backup_path: Path,
                   store_files: dict[str, Path], *, store=None) -> tuple[bool, str]:
    """Validate, snapshot current data, then replace store files.

    The caller must have already obtained explicit confirmation.
    JSON files are replaced atomically; the DB mirror is rebuilt
    from the restored JSON (hash change triggers re-import), so a
    restored DB file inside the zip is kept for reference but the
    JSON remains the rollback-safe source of truth.
    """
    from .store import atomic_write_json

    data_dir = Path(data_dir)
    ok, message, manifest = validate_backup(backup_path)
    if not ok:
        return False, message
    safety = create_backup(data_dir, store_files, store=store, kind="pre-restore")
    by_filename = {Path(p).name: (name, Path(p)) for name, p in store_files.items()}
    restored = []
    with zipfile.ZipFile(backup_path) as zf:
        for filename in manifest["files"]:
            if filename == DB_NAME:
                # Keep the snapshot beside the live DB for reference;
                # never swap a live SQLite file under an open handle.
                (data_dir / "keepsake-restored-snapshot.db").write_bytes(zf.read(filename))
                continue
            target = by_filename.get(filename)
            if target is None:
                continue
            name, path = target
            data = json.loads(zf.read(filename).decode("utf-8"))
            atomic_write_json(path, data)
            restored.append(name)
            if store is not None:
                store.import_json_file(name, path)
    log.info("Restored %d stores from %s (safety snapshot %s)",
             len(restored), Path(backup_path).name, safety.name)
    return True, (f"Restored {len(restored)} stores from {Path(backup_path).name}. "
                  f"Your pre-restore data was saved as {safety.name} first.")

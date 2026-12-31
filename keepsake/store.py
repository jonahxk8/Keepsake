"""SQLite persistence with a safe JSON transition.

Design (v10): the existing JSON files stay exactly where they are
and keep being written atomically on every save, so rolling back
to v9.2 code reads current data. Alongside them, SQLite holds:

* ``kv_store``   — a transactional mirror of every feature store
* ``records``    — the unified memory projection (see records.py)
* ``records_fts``— FTS5 over searchable (never sealed) text
* ``tags`` / ``relationships`` — user-created links between records
* ``migration_log`` / ``backups`` / ``schema_migrations``

Migration safety rules:
1. Original JSON files are never modified by migration.
2. Import is idempotent: a file whose hash matches the last import
   is a no-op. A changed hash (e.g. writes made while rolled back
   to v9.2) is re-imported with a report.
3. Corrupt JSON is never overwritten and never silently reset: if
   the DB has a mirror it is served and the corruption is logged;
   the corrupt file is left in place for manual recovery.
4. If SQLite cannot open, the store runs JSON-only and reports
   ``db_ok=False`` loudly (log + health) instead of losing data.

All access is serialised through one lock + WAL, so concurrent
command handlers cannot interleave a load/mutate/save cycle at the
storage layer. (Handlers still load-then-save whole stores; the
lock makes each individual read/write atomic.)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from . import records as records_mod

log = logging.getLogger("keepsake.store")

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv_store (
    name TEXT PRIMARY KEY, json TEXT NOT NULL,
    source_hash TEXT, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key TEXT NOT NULL UNIQUE,
    store TEXT NOT NULL, kind TEXT NOT NULL,
    title TEXT, body TEXT, search_text TEXT, private_text TEXT,
    allowed_ids TEXT, author_id INTEGER, author_name TEXT,
    created_at TEXT, date TEXT, month TEXT,
    message_id INTEGER, channel_id INTEGER, guild_id INTEGER,
    url TEXT, jump_url TEXT, payload TEXT);
CREATE INDEX IF NOT EXISTS idx_records_kind ON records(kind);
CREATE INDEX IF NOT EXISTS idx_records_month ON records(month);
CREATE INDEX IF NOT EXISTS idx_records_message ON records(message_id);
CREATE INDEX IF NOT EXISTS idx_records_store ON records(store);
CREATE TABLE IF NOT EXISTS tags (
    dedupe_key TEXT NOT NULL, tag TEXT NOT NULL,
    created_by INTEGER, created_at TEXT,
    PRIMARY KEY (dedupe_key, tag));
-- No FK cascade on tags/relationships: record rows are a derived
-- projection rebuilt on every save, and user tags/links must
-- survive that rebuild (dedupe keys are stable).
CREATE TABLE IF NOT EXISTS relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_key TEXT NOT NULL, to_key TEXT NOT NULL,
    relation TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'manual',
    created_by INTEGER, created_at TEXT,
    UNIQUE (from_key, to_key, relation));
CREATE TABLE IF NOT EXISTS migration_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL, source_hash TEXT, imported INTEGER,
    duplicates INTEGER, invalid INTEGER, note TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS backups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL, kind TEXT, size INTEGER,
    sha256 TEXT, created_at TEXT);
"""

_RECORD_COLUMNS = [
    "dedupe_key", "store", "kind", "title", "body", "search_text",
    "private_text", "allowed_ids", "author_id", "author_name",
    "created_at", "date", "month", "message_id", "channel_id",
    "guild_id", "url", "jump_url", "payload",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def file_hash(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def atomic_write_json(path: Path, data: dict) -> None:
    """Write JSON via temp file + fsync + replace (same dir)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


class Store:
    def __init__(self, data_dir: Path, enabled: bool = True):
        self.data_dir = Path(data_dir)
        self.db_path = self.data_dir / "keepsake.db"
        self.lock = threading.RLock()
        self.db_ok = False
        self.db_error: str | None = None
        self.fts_ok = False
        self._conn: sqlite3.Connection | None = None
        self.migration_reports: list[dict] = []
        self._records_cache: list[dict] | None = None
        if not enabled:
            self.db_error = "disabled by KEEPSAKE_DB=off"
            return
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.executescript(_SCHEMA)
            try:
                conn.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS records_fts "
                    "USING fts5(dedupe_key UNINDEXED, search_text)")
                self.fts_ok = True
            except sqlite3.Error as exc:
                log.warning("FTS5 unavailable (%s); search falls back to scanning", exc)
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, _now()))
            conn.commit()
            self._conn = conn
            self.db_ok = True
        except (sqlite3.Error, OSError) as exc:
            self.db_error = f"{type(exc).__name__}: {exc}"
            log.error("SQLite unavailable (%s) — running JSON-only. "
                      "Data is still saved to JSON files.", self.db_error)

    # ------------------------------------------------------------ internals
    def _invalidate_records(self) -> None:
        self._records_cache = None

    def _replace_records(self, store: str, data: dict) -> tuple[int, int, int]:
        """Rebuild one store's record projection. Caller holds lock
        and a transaction. Returns (imported, duplicates, invalid)."""
        projected, invalid = records_mod.extract_records(store, data)
        raw_count = len(projected)
        if self.fts_ok:
            self._conn.execute(
                "DELETE FROM records_fts WHERE dedupe_key IN "
                "(SELECT dedupe_key FROM records WHERE store = ?)", (store,))
        self._conn.execute("DELETE FROM records WHERE store = ?", (store,))
        for record in projected:
            values = []
            for col in _RECORD_COLUMNS:
                value = record.get(col)
                if col in ("allowed_ids", "payload"):
                    value = json.dumps(value if value is not None else ([] if col == "allowed_ids" else {}))
                values.append(value)
            self._conn.execute(
                f"INSERT OR REPLACE INTO records ({', '.join(_RECORD_COLUMNS)}) "
                f"VALUES ({', '.join('?' * len(_RECORD_COLUMNS))})", values)
            if self.fts_ok:
                self._conn.execute(
                    "INSERT INTO records_fts(dedupe_key, search_text) VALUES (?, ?)",
                    (record["dedupe_key"], record.get("search_text") or ""))
        self._infer_relationships(store)
        self._invalidate_records()
        return raw_count, 0, invalid

    def _infer_relationships(self, store: str) -> None:
        """Evidence-only inferred links: records that share the exact
        Discord message id (a journal note on a photo, a pet copy of
        a vault photo). Nothing is guessed from text similarity."""
        rows = self._conn.execute(
            "SELECT dedupe_key, message_id FROM records "
            "WHERE message_id IS NOT NULL AND store = ?", (store,)).fetchall()
        for row in rows:
            others = self._conn.execute(
                "SELECT dedupe_key FROM records WHERE message_id = ? AND dedupe_key != ?",
                (row["message_id"], row["dedupe_key"])).fetchall()
            for other in others:
                a, b = sorted([row["dedupe_key"], other["dedupe_key"]])
                self._conn.execute(
                    "INSERT OR IGNORE INTO relationships"
                    "(from_key, to_key, relation, source, created_at) "
                    "VALUES (?, ?, 'same-message', 'inferred', ?)",
                    (a, b, _now()))

    def _upsert_kv(self, name: str, data: dict, source_hash: str | None) -> None:
        self._conn.execute(
            "INSERT INTO kv_store(name, json, source_hash, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(name) DO UPDATE SET json=excluded.json, "
            "source_hash=excluded.source_hash, updated_at=excluded.updated_at",
            (name, json.dumps(data, ensure_ascii=False), source_hash, _now()))

    # ------------------------------------------------------------ migration
    def import_json_file(self, name: str, path: Path) -> dict:
        """Import one JSON store into the DB if it changed.

        Never modifies the file. Returns a report dict.
        """
        report = {"store": name, "action": "skipped", "imported": 0,
                  "duplicates": 0, "invalid": 0, "note": ""}
        if not self.db_ok:
            report["note"] = "db unavailable"
            return report
        with self.lock:
            digest = file_hash(path)
            if digest is None:
                report["note"] = "no file"
                return report
            row = self._conn.execute(
                "SELECT source_hash FROM kv_store WHERE name = ?", (name,)).fetchone()
            if row is not None and row["source_hash"] == digest:
                report["note"] = "unchanged (idempotent no-op)"
                return report
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, UnicodeDecodeError, OSError) as exc:
                report.update(action="corrupt", note=f"unreadable JSON left untouched: {exc}")
                self._log_migration(report, digest)
                log.error("Store %s: %s", name, report["note"])
                return report
            if not isinstance(data, dict):
                report.update(action="corrupt", note="JSON root is not an object; left untouched")
                self._log_migration(report, digest)
                return report
            try:
                with self._conn:
                    imported, duplicates, invalid = self._replace_records(name, data)
                    self._upsert_kv(name, data, digest)
                report.update(action="imported", imported=imported,
                              duplicates=duplicates, invalid=invalid,
                              note="original JSON untouched")
            except sqlite3.Error as exc:
                report.update(action="failed", note=f"db error: {exc}")
                log.error("Migration of %s failed: %s", name, exc)
            self._log_migration(report, digest)
            self.migration_reports.append(report)
            return report

    def _log_migration(self, report: dict, digest: str | None) -> None:
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO migration_log(store, source_hash, imported, "
                    "duplicates, invalid, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (report["store"], digest, report["imported"],
                     report["duplicates"], report["invalid"],
                     f"{report['action']}: {report['note']}", _now()))
        except sqlite3.Error:
            pass

    def migrate_all(self, files: dict[str, Path]) -> list[dict]:
        return [self.import_json_file(name, path) for name, path in files.items()]

    # ------------------------------------------------------------ load / save
    def load(self, name: str, path: Path, default: dict) -> dict:
        """Load a store. JSON on disk is checked first so writes made
        by rolled-back v9.2 code are picked up (hash change ->
        re-import). Corrupt JSON falls back to the DB mirror and is
        never overwritten by a load."""
        with self.lock:
            if path.exists():
                digest = file_hash(path)
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("root is not an object")
                except (ValueError, UnicodeDecodeError, OSError) as exc:
                    log.error("Store %s JSON is corrupt (%s); serving DB mirror, "
                              "file left untouched for recovery", name, exc)
                    mirrored = self._kv_get(name)
                    return mirrored if mirrored is not None else default
                if self.db_ok:
                    row = self._conn.execute(
                        "SELECT source_hash FROM kv_store WHERE name = ?",
                        (name,)).fetchone()
                    if row is None or row["source_hash"] != digest:
                        self.import_json_file(name, path)
                return data
            mirrored = self._kv_get(name)
            return mirrored if mirrored is not None else default

    def _kv_get(self, name: str) -> dict | None:
        if not self.db_ok:
            return None
        row = self._conn.execute(
            "SELECT json FROM kv_store WHERE name = ?", (name,)).fetchone()
        if row is None:
            return None
        try:
            data = json.loads(row["json"])
            return data if isinstance(data, dict) else None
        except ValueError:
            return None

    def save(self, name: str, path: Path, data: dict) -> None:
        """Dual-write: atomic JSON mirror first (rollback-safe), then
        the DB transaction. A DB failure is logged loudly; the JSON
        hash change makes the next load/startup re-import it."""
        with self.lock:
            atomic_write_json(path, data)
            if not self.db_ok:
                return
            try:
                with self._conn:
                    self._replace_records(name, data)
                    self._upsert_kv(name, data, file_hash(path))
            except sqlite3.Error as exc:
                log.error("DB write for %s failed (%s); JSON mirror is current "
                          "and will re-import on next load", name, exc)

    # ------------------------------------------------------------ records
    def all_records(self) -> list[dict]:
        if not self.db_ok:
            return []
        if self._records_cache is not None:
            return self._records_cache
        with self.lock:
            if self._records_cache is not None:
                return self._records_cache
            rows = self._conn.execute("SELECT * FROM records").fetchall()
        out = []
        for row in rows:
            record = dict(row)
            for col in ("allowed_ids", "payload"):
                try:
                    record[col] = json.loads(record.get(col) or ("[]" if col == "allowed_ids" else "{}"))
                except ValueError:
                    record[col] = [] if col == "allowed_ids" else {}
            # Precompute search haystack once per cache fill.
            record["_haystack"] = (record.get("search_text") or "").lower()
            out.append(record)
        self._records_cache = out
        return out

    def fts_keys(self, terms: list[str]) -> set[str]:
        if not (self.db_ok and self.fts_ok and terms):
            return set()
        query = " OR ".join(
            '"' + t.replace('"', "") + '"*' for t in terms if t.isalnum())
        if not query:
            return set()
        try:
            with self.lock:
                rows = self._conn.execute(
                    "SELECT dedupe_key FROM records_fts WHERE records_fts MATCH ?",
                    (query,)).fetchall()
            return {r["dedupe_key"] for r in rows}
        except sqlite3.Error:
            return set()

    def record_by_message(self, message_id: int) -> dict | None:
        for record in self.all_records():
            if record.get("message_id") == int(message_id):
                return record
        return None

    # ------------------------------------------------------------ tags / links
    def add_tag(self, dedupe_key: str, tag: str, created_by=None) -> bool:
        if not self.db_ok:
            return False
        tag = tag.strip().lower().lstrip("#")
        if not tag or len(tag) > 40:
            return False
        with self.lock:
            exists = self._conn.execute(
                "SELECT 1 FROM records WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
            if exists is None:
                return False
            with self._conn:
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO tags(dedupe_key, tag, created_by, created_at) "
                    "VALUES (?, ?, ?, ?)", (dedupe_key, tag, created_by, _now()))
            return cur.rowcount > 0

    def tags_by_key(self) -> dict[str, list[str]]:
        if not self.db_ok:
            return {}
        with self.lock:
            rows = self._conn.execute(
                "SELECT dedupe_key, tag FROM tags ORDER BY tag").fetchall()
        out: dict[str, list[str]] = {}
        for row in rows:
            out.setdefault(row["dedupe_key"], []).append(row["tag"])
        return out

    def all_tags(self) -> list[tuple[str, int]]:
        if not self.db_ok:
            return []
        with self.lock:
            rows = self._conn.execute(
                "SELECT tag, COUNT(*) AS n FROM tags GROUP BY tag ORDER BY tag").fetchall()
        return [(r["tag"], r["n"]) for r in rows]

    def add_relationship(self, from_key: str, to_key: str, relation: str = "related",
                         created_by=None) -> bool:
        if not self.db_ok or from_key == to_key:
            return False
        with self.lock:
            for key in (from_key, to_key):
                if self._conn.execute(
                        "SELECT 1 FROM records WHERE dedupe_key = ?", (key,)).fetchone() is None:
                    return False
            with self._conn:
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO relationships"
                    "(from_key, to_key, relation, source, created_by, created_at) "
                    "VALUES (?, ?, ?, 'manual', ?, ?)",
                    (from_key, to_key, relation[:60] or "related", created_by, _now()))
            return cur.rowcount > 0

    def relationships_for(self, dedupe_key: str) -> list[dict]:
        if not self.db_ok:
            return []
        with self.lock:
            rows = self._conn.execute(
                "SELECT * FROM relationships WHERE from_key = ? OR to_key = ?",
                (dedupe_key, dedupe_key)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------ misc
    def record_backup(self, filename: str, kind: str, size: int, sha256: str) -> None:
        if not self.db_ok:
            return
        with self.lock:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO backups(filename, kind, size, sha256, created_at) "
                    "VALUES (?, ?, ?, ?, ?)", (filename, kind, size, sha256, _now()))

    def integrity_check(self) -> str:
        if not self.db_ok:
            return f"unavailable ({self.db_error})"
        with self.lock:
            row = self._conn.execute("PRAGMA integrity_check").fetchone()
        return row[0] if row else "unknown"

    def snapshot_to(self, dest: Path) -> bool:
        """Consistent DB snapshot via the SQLite backup API."""
        if not self.db_ok:
            return False
        with self.lock:
            target = sqlite3.connect(dest)
            try:
                self._conn.backup(target)
            finally:
                target.close()
        return True

    def close(self) -> None:
        with self.lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
            self.db_ok = False

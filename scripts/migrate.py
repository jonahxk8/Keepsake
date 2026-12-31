"""Standalone JSON -> SQLite migration runner.

Usage: DATA_DIR=/data python scripts/migrate.py
Idempotent: unchanged files are a no-op. Original JSON files are
never modified. Prints one report line per store.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from keepsake.store import Store  # noqa: E402

STORE_NAMES = [
    "memories", "journal", "letters", "dates", "movies", "lovenotes",
    "cook", "reading", "future_home", "pets", "sunsets", "verses",
    "duas", "outfits", "pray", "adhan", "dua_list", "names",
    "nikahprep", "surah", "quran", "quran_cache", "pot", "anniversaries",
]


def main() -> int:
    data_dir = Path(os.environ.get("DATA_DIR") or "data")
    store = Store(data_dir)
    if not store.db_ok:
        print(f"Database unavailable: {store.db_error}")
        return 1
    files = {name: data_dir / f"{name}.json" for name in STORE_NAMES}
    for report in store.migrate_all(files):
        print(f"{report['store']}: {report['action']} "
              f"({report['imported']} records, {report['invalid']} invalid) "
              f"{report['note']}")
    print(f"integrity: {store.integrity_check()}")
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

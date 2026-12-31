"""Mocked load/stress test — no Discord token, no network.

Builds a synthetic 10k-record collection in a temp DATA_DIR, then
measures: concurrent unified searches (hundreds), concurrent
store writes, and API-failure injection through the HTTP helper.
Prints p50/p95/p99, error rate and throughput.

Run: python scripts/load_test.py [--records 10000] [--searches 300]
Targets (single process, SQLite): search p95 < 250ms at 10k
records; zero write errors under 20 concurrent writers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import tempfile
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logic  # noqa: E402
from keepsake import records as records_mod  # noqa: E402
from keepsake.httpclient import fetch_json  # noqa: E402
from keepsake.store import Store  # noqa: E402

WORDS = ["beach", "sunset", "kitchen", "mountain", "picnic", "movie",
         "garden", "river", "birthday", "winter", "summer", "coffee"]


def pct(values, p):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(p / 100 * (len(ordered) - 1))))]


def build_collection(data_dir: Path, count: int) -> Store:
    memories = []
    for i in range(count):
        month = 1 + (i % 12)
        memories.append(logic.make_memory_entry(
            author_id=111 if i % 2 else 222,
            author_name="Person A" if i % 2 else "Person B",
            caption=f"{WORDS[i % len(WORDS)]} day {i}",
            attachment_url=f"https://cdn.example/{i}.jpg",
            message_id=1000000 + i, channel_id=333, guild_id=444,
            created_iso=f"2026-{month:02d}-{(i % 28) + 1:02d}T10:00:00+00:00",
            attachment_id=2000000 + i))
    path = data_dir / "memories.json"
    path.write_text(json.dumps({"memories": memories}))
    store = Store(data_dir)
    report = store.import_json_file("memories", path)
    assert report["action"] == "imported", report
    return store


async def main_async(args) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        data_dir = Path(tmp)
        started = time.monotonic()
        store = build_collection(data_dir, args.records)
        records = store.all_records()
        print(f"collection: {len(records)} records imported in "
              f"{time.monotonic() - started:.2f}s, db={store.db_path.stat().st_size // 1024} KB")

        queries = ["beach", "pictures from December", "first sunset",
                   "coffee day", "mountain", "zzzz"]
        latencies: list[float] = []
        errors = 0

        def one_search(i):
            t0 = time.monotonic()
            parsed = records_mod.parse_query(queries[i % len(queries)])
            results = records_mod.search_records(
                records, queries[i % len(queries)], requester_id=111,
                fts_keys=store.fts_keys(parsed["terms"]))
            return time.monotonic() - t0, len(results)

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(one_search, i) for i in range(args.searches)]
            for future in futures:
                try:
                    latency, _n = future.result()
                    latencies.append(latency * 1000)
                except Exception:  # noqa: BLE001
                    errors += 1
        elapsed = time.monotonic() - started
        print(f"search: {args.searches} queued (4 workers, bot semaphore is 3) in {elapsed:.2f}s "
              f"({args.searches / elapsed:.0f}/s), errors={errors}, "
              f"p50={pct(latencies, 50):.1f}ms p95={pct(latencies, 95):.1f}ms "
              f"p99={pct(latencies, 99):.1f}ms")

        # Paged queries (v10.2): one page via LIMIT/OFFSET + COUNT,
        # and SQL stats aggregates — no whole-store loads.
        page_latencies = []
        for i in range(100):
            t0 = time.monotonic()
            rows, total = store.records_page(
                kinds=["memory"], month="2026-12", limit=10, offset=(i % 5) * 10)
            assert total > 0 and len(rows) <= 10
            page_latencies.append((time.monotonic() - t0) * 1000)
        t0 = time.monotonic()
        agg = store.stats_aggregate(111)
        stats_ms = (time.monotonic() - t0) * 1000
        print(f"paged list: 100 pages p50={pct(page_latencies, 50):.1f}ms "
              f"p95={pct(page_latencies, 95):.1f}ms; stats aggregate "
              f"{stats_ms:.1f}ms over {agg['total']} records")

        write_errors = 0
        def one_write(n):
            for i in range(10):
                store.save("journal", data_dir / "journal.json",
                           {"notes": [{"message_id": n, "author_id": 111,
                                       "author_name": "Person A",
                                       "note": f"note {n}-{i}",
                                       "created_at": "2026-12-02T10:00:00+00:00"}]})
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=20) as pool:
            futures = [pool.submit(one_write, n) for n in range(20)]
            for future in futures:
                try:
                    future.result()
                except Exception:  # noqa: BLE001
                    write_errors += 1
        print(f"writes: 200 saves / 20 writers in {time.monotonic() - started:.2f}s, "
              f"errors={write_errors}, integrity={store.integrity_check()}")

        # API failure injection: 429 with Retry-After, then 500, then ok.
        calls = {"n": 0}
        def flaky(url, timeout):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.HTTPError(url, 429, "slow", {"Retry-After": "0"}, None)
            if calls["n"] == 2:
                raise urllib.error.HTTPError(url, 500, "boom", {}, None)
            return 200, b'{"ok": true}', {}
        payload = await fetch_json("https://api.example/x", retries=3,
                                   opener=flaky, sleep=lambda s: asyncio.sleep(0))
        print(f"api failure injection: recovered={payload == {'ok': True}} "
              f"after {calls['n']} attempts")
        store.close()
        ok = (errors == 0 and write_errors == 0 and pct(latencies, 95) < 250
              and pct(page_latencies, 95) < 50)
        print("RESULT:", "PASS" if ok else "CHECK TARGETS")
        return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=int, default=10000)
    parser.add_argument("--searches", type=int, default=300)
    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())

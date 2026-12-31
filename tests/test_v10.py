"""v10 overhaul tests: store/migration, backup, search privacy,
auth, link refresh, HTTP resilience, config, clean start."""

import asyncio
import json
import os
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="keepsake-v10-"))

import logic  # noqa: E402
from keepsake import backup as backup_mod  # noqa: E402
from keepsake import records as records_mod  # noqa: E402
from keepsake.auth import AuthPolicy, RateLimiter  # noqa: E402
from keepsake.config import load_settings, parse_id_list  # noqa: E402
from keepsake.httpclient import fetch_json  # noqa: E402
from keepsake.links import LinkRefresher, parse_jump_url  # noqa: E402
from keepsake.logsetup import redact  # noqa: E402
from keepsake.metrics import Metrics  # noqa: E402
from keepsake.store import Store  # noqa: E402

A, B, STRANGER = 111111111111111111, 222222222222222222, 999999999999999999


def memory(mid=1, caption="beach day", author=A, date="2026-12-02T10:00:00+00:00", url=None):
    return logic.make_memory_entry(
        author_id=author, author_name="Person A" if author == A else "Person B",
        caption=caption, attachment_url=url or f"https://cdn.example/{mid}.jpg",
        message_id=mid, channel_id=333, guild_id=444, created_iso=date,
        attachment_id=mid * 10)


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = Store(self.dir)
        self.files = {"memories": self.dir / "memories.json",
                      "letters": self.dir / "letters.json"}

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()


class TestMigration(StoreCase):
    def test_import_preserves_and_is_idempotent(self):
        data = {"memories": [memory(1), memory(2, "sunset pier")]}
        self.files["memories"].write_text(json.dumps(data))
        before = self.files["memories"].read_bytes()
        report = self.store.import_json_file("memories", self.files["memories"])
        self.assertEqual(report["action"], "imported")
        self.assertEqual(report["imported"], 2)
        self.assertEqual(self.files["memories"].read_bytes(), before)  # untouched
        again = self.store.import_json_file("memories", self.files["memories"])
        self.assertEqual(again["action"], "skipped")
        self.assertEqual(len(self.store.all_records()), 2)

    def test_changed_json_reimports_rollback_writes(self):
        self.store.save("memories", self.files["memories"], {"memories": [memory(1)]})
        # Simulate v9.2 rollback writing JSON directly.
        self.files["memories"].write_text(json.dumps({"memories": [memory(1), memory(2)]}))
        loaded = self.store.load("memories", self.files["memories"], {"memories": []})
        self.assertEqual(len(loaded["memories"]), 2)
        self.assertEqual(len(self.store.all_records()), 2)

    def test_corrupt_json_never_overwritten_and_mirror_served(self):
        self.store.save("memories", self.files["memories"], {"memories": [memory(1)]})
        self.files["memories"].write_text("{not json")
        loaded = self.store.load("memories", self.files["memories"], {"memories": []})
        self.assertEqual(len(loaded["memories"]), 1)  # DB mirror
        self.assertEqual(self.files["memories"].read_text(), "{not json")  # untouched

    def test_dual_write_json_mirror_current(self):
        self.store.save("memories", self.files["memories"], {"memories": [memory(1)]})
        on_disk = json.loads(self.files["memories"].read_text())
        self.assertEqual(len(on_disk["memories"]), 1)
        self.assertEqual(self.store.integrity_check(), "ok")

    def test_db_failure_falls_back_to_json(self):
        broken = Store(self.dir / "nope.db" / "sub", enabled=True)
        # Pointing DATA_DIR at a file makes sqlite fail to open.
        blocker = self.dir / "blocker"
        blocker.write_text("x")
        broken2 = Store(blocker / "data", enabled=True)
        self.assertFalse(broken2.db_ok)
        path = self.dir / "memories.json"
        broken2.save("memories", path, {"memories": [memory(1)]})
        self.assertEqual(len(broken2.load("memories", path, {})["memories"]), 1)
        broken.close(); broken2.close()

    def test_concurrent_writes(self):
        import threading
        errors = []
        def write(n):
            try:
                for i in range(20):
                    self.store.save("memories", self.files["memories"],
                                    {"memories": [memory(n * 100 + i)]})
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
        threads = [threading.Thread(target=write, args=(n,)) for n in range(5)]
        for th in threads: th.start()
        for th in threads: th.join()
        self.assertEqual(errors, [])
        self.assertEqual(self.store.integrity_check(), "ok")

    def test_tags_survive_projection_rebuild(self):
        self.store.save("memories", self.files["memories"], {"memories": [memory(1)]})
        key = self.store.all_records()[0]["dedupe_key"]
        self.assertTrue(self.store.add_tag(key, "beach", A))
        self.store.save("memories", self.files["memories"],
                        {"memories": [memory(1), memory(2)]})
        self.assertEqual(self.store.tags_by_key()[key], ["beach"])


class TestBackup(StoreCase):
    def test_round_trip_and_corrupt_rejection(self):
        self.store.save("memories", self.files["memories"], {"memories": [memory(1)]})
        path = backup_mod.create_backup(self.dir, self.files, store=self.store)
        ok, _msg, manifest = backup_mod.validate_backup(path)
        self.assertTrue(ok)
        self.assertIn("memories.json", manifest["files"])
        # Change live data, then restore.
        self.store.save("memories", self.files["memories"], {"memories": []})
        ok, text = backup_mod.restore_backup(self.dir, path, self.files, store=self.store)
        self.assertTrue(ok, text)
        self.assertEqual(len(json.loads(self.files["memories"].read_text())["memories"]), 1)
        # Corrupt backup is refused and changes nothing.
        bad = self.dir / "backups" / "keepsake-backup-bad.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("manifest.json", json.dumps(
                {"files": {"memories.json": {"sha256": "0" * 64, "size": 2}}}))
            zf.writestr("memories.json", "{}")
        ok, _msg, _m = backup_mod.validate_backup(bad)
        self.assertFalse(ok)
        ok, _text = backup_mod.restore_backup(self.dir, bad, self.files, store=self.store)
        self.assertFalse(ok)
        self.assertEqual(len(json.loads(self.files["memories"].read_text())["memories"]), 1)

    def test_prune_retention(self):
        for i in range(4):
            backup_mod.create_backup(self.dir, self.files, store=self.store)
        removed = backup_mod.prune_backups(self.dir, keep=2)
        self.assertEqual(len(backup_mod.list_backups(self.dir)), 2)
        self.assertGreaterEqual(len(removed), 1)


def sample_records():
    stores = {
        "memories": {"memories": [
            memory(1, "beach day", date="2026-12-02T10:00:00+00:00"),
            memory(2, "mountain trip", date="2026-11-05T10:00:00+00:00")]},
        "sunsets": {"days": {"2026-12-01": {"date": "2026-12-01", "entries": [
            {"user_id": A, "user_name": "Person A", "url": "u", "message_id": 9,
             "jump_url": "https://discord.com/channels/444/333/9",
             "place": "pier", "created_at": "2026-12-01T18:00:00+00:00"}]}}},
        "cook": {"entries": {}, "history": [
            {"choice": "pasta", "picked_from": "Person B", "picked_by_id": B,
             "entrants": [], "picked_at": "2026-12-03T19:00:00+00:00",
             "ratings": [], "photos": []}]},
        "future_home": {"photos": [memory(3, "our kitchen", date="2026-12-04T10:00:00+00:00")]},
        "pets": {"pets": [dict(memory(4, "sleepy", date="2026-12-05T10:00:00+00:00"), pet_name="Miso")]},
        "letters": {"letters": [logic.make_letter(
            "L1", A, "Person A", "secretword in here", None, [A, B],
            "2026-12-06T10:00:00+00:00")]},
        "duas": {"duas": [logic.make_dua(
            "D1", A, "Person A", "duasecret", [A, B], "2026-12-06T10:00:00+00:00")]},
    }
    records = []
    for name, data in stores.items():
        projected, _ = records_mod.extract_records(name, data)
        records.extend(projected)
    return records


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.records = sample_records()

    def search(self, query, who=A):
        return records_mod.search_records(self.records, query, requester_id=who)

    def test_natural_language_examples(self):
        self.assertEqual(self.search("find our first sunset")[0]["record"]["kind"], "sunset")
        dec = self.search("show me pictures from December")
        self.assertTrue(dec)
        self.assertTrue(all(r["record"]["month"].endswith("-12") for r in dec))
        self.assertEqual(self.search("find the day we cooked together")[0]["record"]["kind"], "cook")
        self.assertEqual(
            self.search("show me everything related to our future home")[0]["record"]["kind"],
            "future_home")
        self.assertEqual(self.search("find memories involving our pets")[0]["record"]["kind"], "pet")

    def test_exact_partial_fuzzy_and_reasons(self):
        self.assertTrue(self.search("beach"))
        self.assertTrue(self.search("beac"))          # partial
        fuzzy = self.search("beech")                  # fuzzy
        self.assertTrue(fuzzy)
        self.assertTrue(self.search("beach")[0]["reasons"])

    def test_sealed_letter_body_only_for_allowed(self):
        self.assertTrue(self.search("secretword", who=B))
        self.assertFalse(self.search("secretword", who=STRANGER))
        line = records_mod.format_result_line(self.search("secretword", who=B)[0])
        self.assertNotIn("secretword in here", line)

    def test_sealed_dua_invisible_to_stranger(self):
        self.assertTrue(self.search("duasecret", who=B))
        self.assertFalse(self.search("dua", who=STRANGER))

    def test_no_invented_results(self):
        self.assertEqual(self.search("zzzzqqqq"), [])

    def test_timeline_stats_on_this_day(self):
        self.assertIn("2026-12", records_mod.timeline_text(self.records, requester_id=A))
        self.assertIn("memories across", records_mod.stats_text(self.records, requester_id=A))
        found = records_mod.on_this_day(self.records, "2027-12-02", requester_id=A)
        self.assertEqual(len(found), 1)


class TestAuthAndConfig(unittest.TestCase):
    def test_allowlist_and_owner(self):
        policy = AuthPolicy(user_ids={A, B}, owner_ids={A})
        self.assertTrue(policy.is_authorized(B))
        self.assertFalse(policy.is_authorized(STRANGER))
        self.assertTrue(policy.is_owner(A))
        self.assertFalse(policy.is_owner(B))

    def test_open_mode_preserves_behaviour_but_owner_gates_sensitive(self):
        policy = AuthPolicy()
        self.assertTrue(policy.is_authorized(STRANGER))
        self.assertTrue(policy.is_owner(A, guild_owner_id=A))
        self.assertFalse(policy.is_owner(B, guild_owner_id=A))

    def test_rate_limiter(self):
        now = [0.0]
        limiter = RateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
        self.assertTrue(limiter.allow("x"))
        self.assertTrue(limiter.allow("x"))
        self.assertFalse(limiter.allow("x"))
        now[0] = 61
        self.assertTrue(limiter.allow("x"))

    def test_config_defaults_and_validation(self):
        settings = load_settings({})
        self.assertEqual(settings.backup_keep, 14)
        self.assertIsNone(settings.shard_count)
        bad = load_settings({"KEEPSAKE_BACKUP_KEEP": "banana",
                             "KEEPSAKE_USER_IDS": f"{A}, nope"})
        self.assertEqual(bad.backup_keep, 14)
        self.assertIn(A, bad.user_ids)
        self.assertTrue(bad.problems)
        ids, _ = parse_id_list(f"<@{A}> {B}")
        self.assertEqual(ids, frozenset({A, B}))

    def test_redaction(self):
        self.assertNotIn("cdn.example/x.jpg?ex=secret",
                         redact("see https://cdn.discordapp.com/a/b.jpg?ex=secret&is=1"))
        self.assertIn("<redacted>", redact("token=abc123"))

    def test_metrics_snapshot(self):
        metrics = Metrics()
        metrics.command("search")
        metrics.search(0.01)
        snap = metrics.snapshot()
        self.assertEqual(snap["commands_total"], 1)
        self.assertIsNotNone(snap["search_p50_ms"])


class TestLinks(unittest.IsolatedAsyncioTestCase):
    async def test_refresh_and_fallback(self):
        async def fetcher(channel_id, message_id, hint):
            return "https://cdn.example/fresh.jpg"
        refresher = LinkRefresher(fetcher=fetcher)
        entry = memory(1)
        fresh = await refresher.refresh_entry(entry)
        self.assertEqual(fresh["url"], "https://cdn.example/fresh.jpg")
        self.assertTrue(fresh["url_refreshed"])

        async def dead(channel_id, message_id, hint):
            return None
        refresher2 = LinkRefresher(fetcher=dead)
        stale = await refresher2.refresh_entry(entry)
        self.assertEqual(stale["url"], "")
        self.assertTrue(stale["url_expired"])
        self.assertTrue(stale["jump_url"])  # durable fallback remains

    def test_parse_jump_url(self):
        self.assertEqual(
            parse_jump_url("https://discord.com/channels/444/333/222"), (333, 222))
        self.assertIsNone(parse_jump_url("https://example.com/nope"))


class TestHttp(unittest.IsolatedAsyncioTestCase):
    async def test_retry_then_success_and_retry_after(self):
        calls = []
        sleeps = []
        def opener(url, timeout):
            calls.append(url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(url, 429, "slow", {"Retry-After": "3"}, None)
            return 200, b'{"ok": true}', {}
        async def fake_sleep(seconds):
            sleeps.append(seconds)
        payload = await fetch_json("https://api.example/x", opener=opener, sleep=fake_sleep)
        self.assertEqual(payload, {"ok": True})
        self.assertEqual(sleeps, [3.0])

    async def test_permanent_failure_not_retried(self):
        calls = []
        def opener(url, timeout):
            calls.append(url)
            raise urllib.error.HTTPError(url, 404, "no", {}, None)
        payload = await fetch_json("https://api.example/x", opener=opener,
                                   sleep=lambda s: asyncio.sleep(0))
        self.assertIsNone(payload)
        self.assertEqual(len(calls), 1)

    async def test_non_json_returns_none(self):
        payload = await fetch_json(
            "https://api.example/x",
            opener=lambda url, timeout: (200, b"<html>", {}),
            sleep=lambda s: asyncio.sleep(0))
        self.assertIsNone(payload)


class TestLogicFixes(unittest.TestCase):
    def test_multi_attachment_same_message_all_saved(self):
        store = []
        first = memory(1, url="https://cdn.example/a.jpg")
        second = logic.make_memory_entry(
            author_id=A, author_name="Person A", caption="beach day",
            attachment_url="https://cdn.example/b.jpg", message_id=1,
            channel_id=333, guild_id=444,
            created_iso="2026-12-02T10:00:00+00:00", attachment_id=99)
        self.assertTrue(logic.add_memory(store, first))
        self.assertTrue(logic.add_memory(store, second))
        self.assertFalse(logic.add_memory(store, dict(second)))

    def test_cook_replace_updates_message_id(self):
        session = {"entries": {}, "history": [{"choice": "pasta", "photos": []}]}
        logic.attach_cook_photo(session, A, "Person A", "u1", 5, "j1", "2026-12-02")
        logic.attach_cook_photo(session, A, "Person A", "u2", 6, "j2", "2026-12-03")
        photo = session["history"][0]["photos"][0]
        self.assertEqual(photo["message_id"], 6)

    def test_malformed_allowed_ids_do_not_crash(self):
        letter = {"allowed_ids": ["junk", A], "opened_by": []}
        self.assertTrue(logic.can_open_letter(letter, A))
        self.assertFalse(logic.can_open_letter(letter, "junk"))


class TestCleanStart(unittest.TestCase):
    def test_fresh_dir_and_v92_fixture_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            # v9.2-shaped fixture
            (data_dir / "memories.json").write_text(json.dumps({"memories": [memory(1)]}))
            (data_dir / "letters.json").write_text(json.dumps({"letters": [
                logic.make_letter("L1", A, "Person A", "hi", None, [A, B],
                                  "2026-12-02T10:00:00+00:00")]}))
            files = {"memories": data_dir / "memories.json",
                     "letters": data_dir / "letters.json"}
            store = Store(data_dir)
            reports = store.migrate_all(files)
            self.assertTrue(all(r["action"] == "imported" for r in reports))
            self.assertEqual(len(store.all_records()), 2)
            store.close()
            # Second boot: no-op.
            store2 = Store(data_dir)
            reports2 = store2.migrate_all(files)
            self.assertTrue(all(r["action"] == "skipped" for r in reports2))
            store2.close()


if __name__ == "__main__":
    unittest.main()

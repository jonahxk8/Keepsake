"""v10.2 tests: onboarding, paged queries, reminders, sealed
encryption, local vector search, metrics export, channel-ID routing.
Offline fakes only; fake clocks where time matters."""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="keepsake-v102-")
os.environ.setdefault("DISCORD_TOKEN", "x")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logic  # noqa: E402
import bot  # noqa: E402
from keepsake import onboarding as onboarding_mod  # noqa: E402
from keepsake import records as records_mod  # noqa: E402
from keepsake import reminders as reminders_mod  # noqa: E402
from keepsake.crypto import (  # noqa: E402
    SealedCrypto, SealedDecryptError, count_sealed, is_encrypted,
    transform_sealed)
from keepsake.metrics import Metrics  # noqa: E402
from keepsake.store import Store  # noqa: E402
from keepsake.vectors import TfidfIndex  # noqa: E402

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
A, B = 111111111111111111, 222222222222222222


def fresh_key():
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode()


class TestOnboarding(unittest.TestCase):
    def test_progress_resumes_and_restarts(self):
        state = onboarding_mod.new_state()
        onboarding_mod.advance(state, A, 1, NOW.isoformat())
        onboarding_mod.advance(state, A, 1, NOW.isoformat())
        title, _body, step, total = onboarding_mod.render_step(
            state, A, auth_line="auth", channel_line="channels")
        self.assertEqual(step, 2)
        self.assertEqual(total, len(onboarding_mod.STEPS))
        # Other user has their own progress.
        self.assertEqual(onboarding_mod.progress_for(state, B)["step"], 0)
        onboarding_mod.restart(state, A, NOW.isoformat())
        self.assertEqual(onboarding_mod.progress_for(state, A)["step"], 0)

    def test_completion_flag_at_last_step(self):
        state = onboarding_mod.new_state()
        for _ in range(len(onboarding_mod.STEPS)):
            onboarding_mod.advance(state, A, 1, NOW.isoformat())
        entry = onboarding_mod.progress_for(state, A)
        self.assertTrue(entry["completed"])
        self.assertEqual(entry["step"], len(onboarding_mod.STEPS) - 1)

    def test_view_embed_shows_no_user_ids(self):
        view = bot.OnboardView(A, None)
        with mock.patch.object(bot, "load_onboarding",
                               return_value=onboarding_mod.new_state()):
            embed = view.embed()
        self.assertNotIn(str(A), embed.description)
        self.assertIn("Step 1 of", embed.footer.text)


class TestPagedQueries(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = Store(self.dir)
        memories = [
            logic.make_memory_entry(
                author_id=A, author_name="Person A",
                caption=f"beach day {i}" if i % 2 else f"mountain {i}",
                attachment_url=f"https://cdn.example/{i}.jpg",
                message_id=1000 + i, channel_id=333, guild_id=444,
                created_iso=f"2026-12-{(i % 28) + 1:02d}T10:00:00+00:00",
                attachment_id=2000 + i)
            for i in range(25)]
        self.path = self.dir / "memories.json"
        self.store.save("memories", self.path, {"memories": memories})

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_page_limit_and_total(self):
        rows, total = self.store.records_page(kinds=["memory"], limit=10)
        self.assertEqual((len(rows), total), (10, 25))
        rows2, _ = self.store.records_page(kinds=["memory"], limit=10, offset=20)
        self.assertEqual(len(rows2), 5)
        keys = {r["dedupe_key"] for r in rows} & {r["dedupe_key"] for r in rows2}
        self.assertEqual(keys, set())

    def test_month_and_query_filters(self):
        rows, total = self.store.records_page(
            kinds=["memory"], month="2026-12", limit=10)
        self.assertEqual(total, 25)
        rows, total = self.store.records_page(
            kinds=["memory"], query="beach", limit=50)
        self.assertEqual(total, 12)
        self.assertEqual(self.store.latest_month("memory"), "2026-12")

    def test_stats_and_timeline_aggregates(self):
        agg = self.store.stats_aggregate(A)
        self.assertEqual(agg["total"], 25)
        self.assertIn(("memory", 25), agg["kinds"])
        months = self.store.timeline_months()
        self.assertEqual(months[0]["month"], "2026-12")
        self.assertEqual(months[0]["count"], 25)
        self.assertLessEqual(len(months[0]["sample"]), 3)


class TestReminders(unittest.TestCase):
    def test_parse_relative_and_clock(self):
        due, _ = reminders_mod.parse_when("in 2h", NOW)
        self.assertEqual(due, NOW + timedelta(hours=2))
        due, _ = reminders_mod.parse_when("in 30m", NOW)
        self.assertEqual(due, NOW + timedelta(minutes=30))
        due, _ = reminders_mod.parse_when("tomorrow 9am", NOW, "UTC")
        self.assertEqual(due, datetime(2026, 12, 31, 9, tzinfo=timezone.utc))
        due, _ = reminders_mod.parse_when("9am", NOW, "UTC")  # past -> tomorrow
        self.assertEqual(due, datetime(2026, 12, 31, 9, tzinfo=timezone.utc))

    def test_parse_timezones(self):
        due, label = reminders_mod.parse_when("19:30 PST", NOW)
        self.assertEqual(label, "PST")
        self.assertEqual(due.hour, 3)  # 19:30-08:00 = 03:30 UTC next day
        due, _ = reminders_mod.parse_when(
            "2027-01-01 09:00 America/Los_Angeles", NOW)
        self.assertEqual(due, datetime(2027, 1, 1, 17, tzinfo=timezone.utc))
        due, _ = reminders_mod.parse_when("2027-01-01 09:00 +02:00", NOW)
        self.assertEqual(due, datetime(2027, 1, 1, 7, tzinfo=timezone.utc))
        due, error = reminders_mod.parse_when("9am Nowhere/Special", NOW)
        self.assertIsNone(due)
        self.assertIn("timezone", error)

    def test_parse_rejects_past_and_garbage(self):
        self.assertIsNone(reminders_mod.parse_when("2020-01-01 09:00", NOW)[0])
        self.assertIsNone(reminders_mod.parse_when("whenever lol", NOW)[0])
        self.assertIsNone(reminders_mod.parse_when("", NOW)[0])

    def test_due_exactly_once_and_repeat_rolls(self):
        state = reminders_mod.new_state()
        reminders_mod.add_reminder(
            state, user_id=A, user_name="A", channel_id=1, guild_id=2,
            text="once", due_utc=NOW, now=NOW)
        reminders_mod.add_reminder(
            state, user_id=A, user_name="A", channel_id=1, guild_id=2,
            text="daily", due_utc=NOW - timedelta(days=3),
            repeat="daily", now=NOW)
        due = reminders_mod.due_reminders(state, NOW)
        self.assertEqual({r["text"] for r in due}, {"once", "daily"})
        # Restart: same state, same clock -> nothing fires again.
        self.assertEqual(reminders_mod.due_reminders(state, NOW), [])
        remaining = state["reminders"]
        self.assertEqual(len(remaining), 1)  # only the daily survives
        next_due = datetime.fromisoformat(remaining[0]["due_at"])
        self.assertGreater(next_due, NOW)  # missed days skipped

    def test_cancel_only_by_creator(self):
        state = reminders_mod.new_state()
        reminder = reminders_mod.add_reminder(
            state, user_id=A, user_name="A", channel_id=1, guild_id=2,
            text="x", due_utc=NOW + timedelta(hours=1), now=NOW)
        self.assertFalse(reminders_mod.cancel_reminder(state, reminder["id"], B))
        self.assertTrue(reminders_mod.cancel_reminder(state, reminder["id"], A))


class TestCrypto(unittest.TestCase):
    def test_round_trip_and_tamper(self):
        crypto = SealedCrypto(fresh_key())
        token = crypto.encrypt_text("sealed words")
        self.assertTrue(is_encrypted(token))
        self.assertNotIn("sealed words", token)
        self.assertEqual(crypto.decrypt_text(token), "sealed words")
        tampered = token[:-4] + "AAAA"
        with self.assertRaises(SealedDecryptError):
            crypto.decrypt_text(tampered)

    def test_wrong_key_and_unset_and_invalid(self):
        token = SealedCrypto(fresh_key()).encrypt_text("secret")
        with self.assertRaises(SealedDecryptError):
            SealedCrypto(fresh_key()).decrypt_text(token)
        with self.assertRaises(SealedDecryptError):
            SealedCrypto(None).decrypt_text(token)
        self.assertEqual(SealedCrypto(None).status, "disabled")
        self.assertEqual(SealedCrypto("not-a-key").status, "invalid_key")
        self.assertEqual(SealedCrypto(None).decrypt_text("plain"), "plain")

    def test_transform_idempotent(self):
        crypto = SealedCrypto(fresh_key())
        data = {"letters": [{"id": "1", "text": "hello"}]}
        encrypted, changed = transform_sealed("letters", data, crypto, "encrypt")
        self.assertEqual(changed, 1)
        again, changed2 = transform_sealed("letters", encrypted, crypto, "encrypt")
        self.assertEqual(changed2, 0)
        self.assertEqual(count_sealed("letters", encrypted), (1, 0))
        back, _ = transform_sealed("letters", encrypted, crypto, "decrypt")
        self.assertEqual(back, data)


class TestCryptoStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.key = fresh_key()
        self.path = self.dir / "letters.json"
        self.data = {"letters": [{
            "id": "L1", "author_id": A, "author_name": "Person A",
            "text": "sealed words here", "sealed": True,
            "allowed_ids": [A, B], "created_at": "2026-12-30T10:00:00+00:00"}]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_encrypted_in_json_db_and_records(self):
        store = Store(self.dir, crypto=SealedCrypto(self.key))
        store.save("letters", self.path, self.data)
        self.assertNotIn("sealed words", self.path.read_text())
        kv = store._kv_get("letters")
        self.assertTrue(is_encrypted(kv["letters"][0]["text"]))
        raw = store._conn.execute(
            "SELECT private_text FROM records").fetchone()[0]
        self.assertTrue(is_encrypted(raw))
        # Load decrypts transparently; search records decrypt in memory.
        self.assertEqual(store.load("letters", self.path, {}), self.data)
        self.assertEqual(store.all_records()[0]["private_text"], "sealed words here")
        store.close()

    def test_wrong_key_blocks_save_and_preserves_ciphertext(self):
        store = Store(self.dir, crypto=SealedCrypto(self.key))
        store.save("letters", self.path, self.data)
        store.close()
        before = self.path.read_bytes()
        wrong = Store(self.dir, crypto=SealedCrypto(fresh_key()))
        loaded = wrong.load("letters", self.path, {})
        self.assertEqual(loaded["letters"][0]["text"], "")
        self.assertTrue(wrong.sealed_error)
        with self.assertRaises(RuntimeError):
            wrong.save("letters", self.path, loaded)
        self.assertEqual(self.path.read_bytes(), before)
        wrong.close()

    def test_unset_key_keeps_plaintext(self):
        store = Store(self.dir, crypto=SealedCrypto(None))
        store.save("letters", self.path, self.data)
        self.assertIn("sealed words", self.path.read_text())
        self.assertEqual(store.load("letters", self.path, {}), self.data)
        store.close()


class TestVectors(unittest.TestCase):
    def _records(self):
        data = {"memories": [
            logic.make_memory_entry(
                author_id=A, author_name="Person A", caption=caption,
                attachment_url="https://cdn.example/x.jpg",
                message_id=100 + i, channel_id=1, guild_id=2,
                created_iso="2026-12-01T10:00:00+00:00", attachment_id=200 + i)
            for i, caption in enumerate([
                "beach sunset picnic blanket",
                "beach towel",
                "mountain snow cabin"])]}
        records, _ = records_mod.extract_records("memories", data)
        for record in records:
            record["_haystack"] = record["search_text"].lower()
        return records

    def test_tfidf_cosine(self):
        index = TfidfIndex(self._records())
        hits = index.query(["beach", "sunset", "picnic"])
        self.assertTrue(hits)
        best = max(hits.items(), key=lambda kv: kv[1][0])
        self.assertIn("beach", best[1][1])

    def test_search_blend_explains_similar_words(self):
        results = records_mod.search_records(
            self._records(), "beach picnic blanket", requester_id=A)
        self.assertTrue(results)
        reasons = " ".join(results[0]["reasons"])
        self.assertIn("similar words", reasons)

    def test_sealed_body_never_indexed(self):
        data = {"letters": [{
            "id": "L1", "author_id": A, "author_name": "Person A",
            "text": "zebraunicorn secret", "sealed": True,
            "allowed_ids": [A, B], "created_at": "2026-12-01T10:00:00+00:00"}]}
        records, _ = records_mod.extract_records("letters", data)
        index = TfidfIndex(records)
        self.assertEqual(index.query(["zebraunicorn"]), {})


class TestMetricsExport(unittest.TestCase):
    def test_snapshot_bounded_and_private_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            metrics = Metrics()
            metrics.command("vault")
            for _ in range(5):
                path = metrics.write_snapshot(Path(tmp), keep=3)
            snapshots = sorted((Path(tmp) / "metrics").glob("metrics-*.json"))
            self.assertLessEqual(len(snapshots), 3)
            payload = json.loads(path.read_text())
            self.assertEqual(payload["commands_total"], 1)
            self.assertNotIn("text", json.dumps(payload).lower().replace(
                "commands_top", ""))


class TestChannelRouting(unittest.TestCase):
    def _guild(self, channels):
        guild = SimpleNamespace(id=444, text_channels=channels,
                                categories=[], members=[])
        guild.get_channel = lambda cid: next(
            (c for c in channels if c.id == cid), None)
        return guild

    def test_renamed_channel_found_by_id(self):
        renamed = SimpleNamespace(name="our-photos", id=700)
        guild = self._guild([renamed])
        with mock.patch.object(bot, "_CHANNEL_ID_CACHE",
                               {"444": {"memories": 700}}):
            self.assertIs(bot.memories_channel(guild), renamed)

    def test_name_fallback_backfills_id(self):
        channel = SimpleNamespace(name="memories", id=701)
        guild = self._guild([channel])
        with mock.patch.object(bot, "_CHANNEL_ID_CACHE", {}), \
                mock.patch.object(bot, "save_channels_store") as save:
            self.assertIs(bot.memories_channel(guild), channel)
            save.assert_called_once()
            saved = save.call_args[0][0]
            self.assertEqual(saved["guilds"]["444"]["memories"], 701)


class TestHealthExportOption(unittest.TestCase):
    def test_health_has_export_option(self):
        command = bot.bot.tree.get_command("health")
        self.assertIn("export", {p.name for p in command.parameters})

    def test_new_commands_registered(self):
        self.assertIsNotNone(bot.bot.tree.get_command("onboard"))
        remind = bot.bot.tree.get_command("remind")
        self.assertEqual({c.name for c in remind.commands},
                         {"add", "list", "cancel"})


if __name__ == "__main__":
    unittest.main()

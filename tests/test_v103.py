"""v10.3 tests: two-person lock (seeded by hash), photo cards,
weekly backup, multi-photo, scheduled letters, daily posts,
album export, duplicates, countdowns, repair, new channels,
daily quran + recitation, plain channel renames, deen hub,
evening check-in, deen goals vs nikah prep boards/charts.

Offline fakes only; fake clocks where time matters. Fake ids are
short/obviously fake; seed tests hash them.
"""

import hashlib
import io
import os
import random
import sys
import tempfile
import unittest
import zipfile
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="keepsake-v103-")
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"  # fake users; seed tested directly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bot  # noqa: E402
import logic  # noqa: E402
from keepsake import goals as goals_mod  # noqa: E402
from keepsake import v103 as v103  # noqa: E402
from keepsake.httpclient import fetch_bytes  # noqa: E402

A, B, C = 111, 222, 999
NOW = datetime(2027, 1, 4, 12, 0, tzinfo=timezone.utc)  # a Monday


def locked_state():
    state = v103.new_state()
    v103.set_lock(state, A, "Elijah", B, "Amina", 444)
    return state


class TestLock(unittest.TestCase):
    def test_picked_pair_only(self):
        state = locked_state()
        self.assertTrue(v103.lock_allows(state, A))
        self.assertTrue(v103.lock_allows(state, B))
        self.assertFalse(v103.lock_allows(state, C))

    def test_seed_hash_lock(self):
        with mock.patch.object(v103, "SEED_OWNER_HASH",
                               hashlib.sha256(b"111").hexdigest()), \
                mock.patch.object(v103, "SEED_SECOND_HASH",
                                  hashlib.sha256(b"222").hexdigest()):
            state = v103.new_state()
            self.assertTrue(v103.is_locked(state))
            self.assertTrue(v103.lock_allows(state, A))
            self.assertTrue(v103.lock_allows(state, B))
            self.assertFalse(v103.lock_allows(state, C))
            self.assertEqual(v103.seed_role(A), "owner")
            # Reset overrides the seed and persists.
            v103.clear_lock(state)
            self.assertIsNone(v103.lock_allows(state, C))
            # Picking a pair overrides the seed.
            v103.set_lock(state, A, "Elijah", C, "Other", 444)
            self.assertTrue(v103.lock_allows(state, C))
            self.assertFalse(v103.lock_allows(state, B))

    def test_bot_auth_third_refused(self):
        with mock.patch.object(bot, "load_v103", return_value=locked_state()):
            self.assertTrue(bot.is_authorized(A))
            self.assertTrue(bot.is_authorized(B))
            self.assertFalse(bot.is_authorized(C))
            guild = SimpleNamespace(owner_id=A, members=[])
            self.assertEqual(bot.human_member_ids(guild), [A, B])


class FakeChannel:
    _next = 700

    def __init__(self, name, guild=None, cid=None):
        FakeChannel._next += 1
        self.name = name
        self.guild = guild
        self.id = cid or FakeChannel._next
        self.mention = f"#{name}"
        self.sent = []
        self.edited = []
        self.messages = {}

    async def send(self, content=None, embed=None, view=None, file=None,
                   files=None, **kwargs):
        message = SimpleNamespace(
            id=9000 + len(self.sent), channel=self, content=content,
            embed=embed, view=view, file=file, attachments=[],
            author=SimpleNamespace(id=1, bot=True))
        async def _edit(embed=None, attachments=None, view=None):
            self.edited.append({"embed": embed, "attachments": attachments})
            message.embed = embed
            return message
        message.edit = _edit
        self.sent.append(message)
        self.messages[message.id] = message
        return message

    async def fetch_message(self, message_id):
        if message_id in self.messages:
            return self.messages[message_id]
        raise Exception("gone")

    async def edit(self, name=None):
        self.edited.append({"rename": name})
        self.name = name
        self.mention = f"#{name}"

    def permissions_for(self, me):
        return SimpleNamespace(send_messages=True, embed_links=True,
                               attach_files=True)


class FakeGuild:
    def __init__(self, channel_names=()):
        self.id = 444
        self.owner_id = A
        self.members = [SimpleNamespace(id=A, display_name="Elijah", bot=False),
                        SimpleNamespace(id=B, display_name="Amina", bot=False)]
        self.text_channels = [FakeChannel(n, self) for n in channel_names]
        self.categories = []
        self.me = SimpleNamespace(
            guild_permissions=SimpleNamespace(manage_channels=True))

    def get_channel(self, cid):
        return next((c for c in self.text_channels if c.id == cid), None)

    async def create_category(self, name):
        category = SimpleNamespace(name=name)
        self.categories.append(category)
        return category

    async def create_text_channel(self, name, category=None):
        channel = FakeChannel(name, self)
        self.text_channels.append(channel)
        return channel

    def channel(self, name):
        return next(c for c in self.text_channels if c.name == name)


class TestSetupRename(unittest.IsolatedAsyncioTestCase):
    async def test_old_channels_renamed_not_duplicated(self):
        guild = FakeGuild(["memories", "journal", "letters", "love-notes",
                           "future-home", "pets", "dua-list"])
        old_ids = {c.name: c.id for c in guild.text_channels}
        with mock.patch.object(bot, "_channel_ids", return_value={}), \
                mock.patch.object(bot, "_persist_channel_ids"):
            result = await bot.do_setup(guild)
        names = [c.name for c in guild.text_channels]
        self.assertEqual(sorted(names), sorted(bot.CHANNEL_NAMES.values()))
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(guild.channel("notes").id, old_ids["love-notes"])
        self.assertEqual(guild.channel("home").id, old_ids["future-home"])
        self.assertEqual(guild.channel("duas").id, old_ids["dua-list"])
        self.assertIn("#deen", result["created"])
        self.assertIn("#adhan", result["created"])
        self.assertIn("#quran", result["created"])
        self.assertIn("#countdowns", result["created"])
        self.assertTrue(result["renamed"])

    async def test_setup_idempotent(self):
        guild = FakeGuild(list(bot.CHANNEL_NAMES.values()))
        with mock.patch.object(bot, "_channel_ids", return_value={}), \
                mock.patch.object(bot, "_persist_channel_ids"):
            result = await bot.do_setup(guild)
        self.assertEqual(result["created"], [])
        self.assertEqual(result["renamed"], [])


class TestPhotoCards(unittest.IsolatedAsyncioTestCase):
    def entry(self, i):
        return logic.make_memory_entry(
            A, "Elijah", f"beach {i}", f"https://cdn.example/{i}.jpg",
            1000 + i, 700, 444, f"2026-12-{i + 1:02d}T10:00:00+00:00",
            attachment_id=2000 + i)

    async def test_card_shows_image_and_pages(self):
        entries = [self.entry(i) for i in range(3)]
        async def fake_refresh(items):
            return [dict(e, url="https://cdn.example/fresh.jpg",
                         url_refreshed=True) for e in items]
        with mock.patch.object(bot, "refresh_entries", side_effect=fake_refresh):
            embed, view = await bot.photo_cards("memories", entries, A)
        self.assertEqual(embed.image.url, "https://cdn.example/fresh.jpg")
        self.assertIn("beach 2", embed.description)  # newest first
        self.assertIn("Elijah", embed.description)
        self.assertIsNone(embed.colour.value if embed.colour else None)
        view.index = 1
        self.assertIn("beach 1", view.embed().description)

    async def test_search_photo_result_shows_image_text_stays(self):
        record = {"kind": "memory", "title": "beach", "body": "beach",
                  "date": "2026-12-02", "author_name": "Elijah",
                  "jump_url": "https://discord.com/channels/1/2/3",
                  "url": "https://cdn.example/x.jpg", "dedupe_key": "k1",
                  "channel_id": 2, "message_id": 3}
        view = bot.SearchView("beach", [{"record": record, "reasons": []}], A)
        self.assertEqual(view.embed().image.url, "https://cdn.example/x.jpg")
        record2 = dict(record, kind="letter", url="")
        view2 = bot.SearchView("x", [{"record": record2, "reasons": []}], A)
        self.assertFalse(view2.embed().image.url)


class TestDuplicatesAndMulti(unittest.IsolatedAsyncioTestCase):
    def test_hash_identical_vs_different(self):
        self.assertEqual(v103.content_hash(b"same"), v103.content_hash(b"same"))
        self.assertNotEqual(v103.content_hash(b"a"), v103.content_hash(b"b"))
        entries = [{"content_hash": v103.content_hash(b"same"),
                    "jump_url": "https://discord.com/channels/1/2/3",
                    "date": "2026-12-02", "caption": "beach"}]
        found = v103.find_duplicate(entries, v103.content_hash(b"same"))
        self.assertIsNotNone(found)
        self.assertIn("already saved", v103.duplicate_text(found))
        self.assertIsNone(v103.find_duplicate(entries, v103.content_hash(b"new")))

    async def test_multi_photo_partial_failure(self):
        async def add_one(photo):
            if photo == "bad":
                return False, "could not save"
            if photo == "dupe":
                return False, "already saved"
            return True, "link"
        results = await v103.process_multi_photo(
            ["ok1", "bad", "ok2", "dupe", "ok3"], add_one)
        self.assertEqual([r["ok"] for r in results],
                         [True, False, True, False, True])
        self.assertIn("Saved 3 of 5", v103.multi_photo_summary(results))

    async def test_channel_post_duplicate_warned_not_saved(self):
        guild = FakeGuild(["memories"])
        channel = guild.channel("memories")
        existing = [dict(logic.make_memory_entry(
            A, "Elijah", "beach", "https://cdn.example/a.jpg", 500, channel.id,
            444, "2026-12-02T10:00:00+00:00", attachment_id=600),
            content_hash=v103.content_hash(b"jpeg"))]
        attachment = SimpleNamespace(
            filename="a.jpg", content_type="image/jpeg", size=4, id=601,
            url="https://cdn.example/a2.jpg",
            read=mock.AsyncMock(return_value=b"jpeg"))
        message = SimpleNamespace(
            id=501, channel=channel, guild=guild, content="again",
            attachments=[attachment],
            author=SimpleNamespace(id=A, display_name="Elijah", bot=False),
            created_at=datetime(2026, 12, 3, tzinfo=timezone.utc))
        added = await bot._index_channel_photos(message, existing, "memories")
        self.assertFalse(added)
        self.assertEqual(len(existing), 1)
        self.assertEqual(len(channel.sent), 1)
        self.assertIn("already saved", channel.sent[0].embed.description)


class TestScheduledLetter(unittest.TestCase):
    def test_date_gate(self):
        letter = logic.make_letter("x", A, "Elijah", "hi", None, [A, B],
                                   "2026-12-02", open_on="2027-02-14")
        self.assertIsNotNone(v103.letter_open_block(letter, date(2027, 2, 13)))
        self.assertIn("feb 14", v103.letter_open_block(letter, date(2027, 2, 13)))
        self.assertIsNone(v103.letter_open_block(letter, date(2027, 2, 14)))
        self.assertIsNone(v103.letter_open_block(letter, date(2027, 3, 1)))

    def test_parse_open_on(self):
        self.assertEqual(v103.parse_open_on("2027-02-14"), ("2027-02-14", None))
        self.assertEqual(v103.parse_open_on(None), (None, None))
        self.assertIsNotNone(v103.parse_open_on("tomorrow")[1])


class TestDailyClaims(unittest.TestCase):
    def test_daily_exactly_once_fake_clock(self):
        state = v103.new_state()
        before = datetime(2027, 1, 4, 7, 59, tzinfo=timezone.utc)
        at = datetime(2027, 1, 4, 8, 0, tzinfo=timezone.utc)
        self.assertIsNone(v103.daily_due(state, "quran", before, "UTC"))
        key = v103.daily_due(state, "quran", at, "UTC")
        self.assertEqual(key, "2027-01-04")
        self.assertTrue(v103.claim_once(state, "quran", key, at.isoformat()))
        self.assertFalse(v103.claim_once(state, "quran", key, at.isoformat()))
        self.assertIsNone(v103.daily_due(state, "quran", at, "UTC"))
        tomorrow = at + timedelta(days=1)
        self.assertEqual(v103.daily_due(state, "quran", tomorrow, "UTC"),
                         "2027-01-05")

    def test_weekly_backup_once_per_week_and_toggle(self):
        state = v103.new_state()
        monday_8 = datetime(2027, 1, 4, 8, 0, tzinfo=timezone.utc)
        monday_9 = datetime(2027, 1, 4, 9, 0, tzinfo=timezone.utc)
        self.assertIsNone(v103.weekly_backup_due(state, monday_8, "UTC"))
        week = v103.weekly_backup_due(state, monday_9, "UTC")
        self.assertIsNotNone(week)
        state["weekly_backup"]["last_week"] = week
        wednesday = monday_9 + timedelta(days=2)
        self.assertIsNone(v103.weekly_backup_due(state, wednesday, "UTC"))
        state["weekly_backup"]["enabled"] = False
        state["weekly_backup"]["last_week"] = None
        self.assertIsNone(v103.weekly_backup_due(state, monday_9, "UTC"))

    def test_countdown_advance_reminders(self):
        dates = [{"date": "2026-01-11", "label": "anniversary"},
                 {"date": "2026-01-05", "label": "tomorrow thing"},
                 {"date": "2025-01-04", "label": "today thing"}]
        body, ping = v103.countdown_text(dates, date(2027, 1, 4))
        self.assertTrue(ping)
        self.assertIn("in 7 days", body)
        self.assertIn("tomorrow", body)
        self.assertIn("today", body)
        body2, ping2 = v103.countdown_text(
            [{"date": "2026-06-01", "label": "later"}], date(2027, 1, 4))
        self.assertFalse(ping2)
        self.assertIn("days", body2)
        self.assertEqual(v103.countdown_text([], date(2027, 1, 4)), ("", False))


class TestAdhanWindow(unittest.TestCase):
    def test_due_late_and_expired(self):
        timings = {"Fajr": "05:12", "Dhuhr": "12:00", "Isha": "19:00"}
        now = datetime(2027, 1, 4, 5, 15, tzinfo=timezone.utc)
        due, expired = v103.adhan_due_window(
            timings, "UTC", "2027-01-04", now, set())
        self.assertEqual(due, ["Fajr"])  # restart 3 min late still posts
        self.assertEqual(expired, [])
        later = datetime(2027, 1, 4, 13, 0, tzinfo=timezone.utc)
        due, expired = v103.adhan_due_window(
            timings, "UTC", "2027-01-04", later, {"Fajr"})
        self.assertEqual(due, [])
        self.assertEqual(expired, ["Dhuhr"])  # long past: never repost
        due, _ = v103.adhan_due_window(
            timings, "UTC", "2027-01-04", now, {"Fajr"})
        self.assertEqual(due, [])  # already posted: exactly once


class TestDailyAyah(unittest.IsolatedAsyncioTestCase):
    def test_no_recent_repeat(self):
        recent = [logic.quran_index_to_key(i) for i in range(100)]
        rng = random.Random(7)
        for _ in range(50):
            key = v103.pick_ayah_key(recent, rng, logic.QURAN_TOTAL_VERSES,
                                     logic.quran_index_to_key)
            self.assertNotIn(key, recent)

    async def test_audio_failure_still_posts_text(self):
        guild = FakeGuild(["quran"])
        state = v103.new_state()
        verse = {"key": "2:152", "surah": 2, "ayah": 152,
                 "arabic": "arabic", "transliteration": "translit",
                 "translation": "translation", "juz": 2, "page": 23,
                 "audio_url": "https://verses.example/002152.mp3"}
        with mock.patch.object(bot, "quran_channel",
                               return_value=guild.channel("quran")), \
                mock.patch.object(bot, "load_quran", return_value={}), \
                mock.patch.object(bot, "fetch_quran",
                                  new=mock.AsyncMock(return_value={"verse": {}})), \
                mock.patch.object(bot.logic, "parse_quran_verse",
                                  return_value=verse), \
                mock.patch.object(bot, "fetch_bytes",
                                  new=mock.AsyncMock(return_value=None)), \
                mock.patch.object(bot, "save_v103"):
            ok = await bot.daily_quran_post(guild, state, "2027-01-04")
        self.assertTrue(ok)
        sent = guild.channel("quran").sent
        self.assertEqual(len(sent), 1)
        self.assertIn("could not be attached", sent[0].embed.description)
        self.assertIn("Quran.com", sent[0].embed.description)
        self.assertEqual(state["recent_ayahs"], ["2:152"])

    async def test_fetch_bytes_cap_and_failure(self):
        def opener(url, timeout):
            return 200, b"x" * 100, {}
        self.assertIsNone(await fetch_bytes(
            "https://example.com/a.mp3", max_bytes=10, opener=opener))
        data = await fetch_bytes("https://example.com/a.mp3",
                                 max_bytes=200, opener=opener)
        self.assertEqual(len(data), 100)


class TestAlbum(unittest.IsolatedAsyncioTestCase):
    async def test_album_zip_with_failures(self):
        entries = [
            {"caption": "beach", "date": "2026-12-02",
             "created_at": "2026-12-02", "url": "https://cdn.example/a.jpg"},
            {"caption": "gone", "date": "2026-12-03",
             "created_at": "2026-12-03", "url": "https://cdn.example/b.jpg"},
            {"caption": "huge", "date": "2026-12-04",
             "created_at": "2026-12-04", "url": "https://cdn.example/c.png"},
        ]
        async def download(entry):
            if entry["caption"] == "gone":
                return None
            if entry["caption"] == "huge":
                return b"x" * 1000
            return b"jpegbytes"
        result = await v103.build_album_zip(
            entries, "2026-12", download, max_total=500)
        self.assertEqual(len(result["included"]), 1)
        self.assertEqual(len(result["failed"]), 2)
        archive = zipfile.ZipFile(io.BytesIO(result["zip_bytes"]))
        self.assertIn("index.txt", archive.namelist())
        self.assertTrue(any(n.endswith(".jpg") for n in archive.namelist()))


class TestGoals(unittest.TestCase):
    def people(self):
        return [{"id": A, "name": "Elijah"}, {"id": B, "name": "Amina"}]

    def test_lifecycle_grid_streaks_finish(self):
        goal = goals_mod.make_goal("deen", "pray fajr", date(2027, 1, 1),
                                   3, self.people(), created_by=A)
        goals_mod.log_day(goal, A, date(2027, 1, 1), goals_mod.DONE)
        goals_mod.log_day(goal, B, date(2027, 1, 1), goals_mod.DONE)
        goals_mod.log_day(goal, A, date(2027, 1, 2), goals_mod.DONE)
        # B no reply on jan 2 -> missed when jan 3 arrives.
        filled = goals_mod.backfill_missed(goal, date(2027, 1, 3))
        self.assertEqual(filled, 1)
        text = goals_mod.board_text(goal, date(2027, 1, 3))
        self.assertIn("Elijah", text)
        self.assertIn("streak 2", text)
        self.assertIn("days left", text)
        self.assertFalse(goals_mod.refresh_status(goal, date(2027, 1, 3)))
        self.assertTrue(goals_mod.refresh_status(goal, date(2027, 1, 4)))
        self.assertEqual(goal["status"], "complete")
        final = goals_mod.board_text(goal, date(2027, 1, 4))
        self.assertIn("finished", final)
        self.assertIn("best streak", final)
        self.assertIn("together:", final)

    def test_chart_is_valid_png(self):
        goal = goals_mod.make_goal("deen", "read quran", date(2027, 1, 1),
                                   14, self.people())
        goals_mod.log_day(goal, A, date(2027, 1, 1), goals_mod.DONE)
        png = goals_mod.chart_png(goal, date(2027, 1, 2))
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertGreater(len(png), 500)

    def test_nikahprep_separate_and_migration(self):
        state = goals_mod.new_state()
        active = {"goal": "read Quran daily together",
                  "start_date": "2026-12-31", "end_date": "2027-01-14",
                  "set_by_id": A, "done_by": [A],
                  "done_by_names": ["Elijah"]}
        board = goals_mod.migrate_nikahprep(state, active, self.people())
        self.assertEqual(board["kind"], "nikahprep")
        self.assertEqual(board["end"], "2027-01-14")
        self.assertEqual(board["migrated_done_by"], ["Elijah"])
        again = goals_mod.migrate_nikahprep(state, active, self.people())
        self.assertIs(again, board)
        deen = goals_mod.make_goal("deen", "fajr", date(2027, 1, 1), 7,
                                   self.people())
        state["goals"].append(deen)
        self.assertEqual(len(goals_mod.active_goals(state, "deen")), 1)
        self.assertEqual(len(goals_mod.active_goals(state, "nikahprep")), 1)
        self.assertNotEqual(deen["id"], board["id"])

    def test_multiple_goals_independent_logs(self):
        g1 = goals_mod.make_goal("deen", "one", date(2027, 1, 1), 7,
                                 self.people())
        g2 = goals_mod.make_goal("deen", "two", date(2027, 1, 1), 7,
                                 self.people())
        goals_mod.log_day(g1, A, date(2027, 1, 1), goals_mod.DONE)
        self.assertEqual(goals_mod.person_stats(g1, A, date(2027, 1, 1))["done"], 1)
        self.assertEqual(goals_mod.person_stats(g2, A, date(2027, 1, 1))["done"], 0)


class TestCheckin(unittest.IsolatedAsyncioTestCase):
    async def test_skip_when_nothing_open(self):
        guild = FakeGuild(["deen"])
        state = v103.new_state()
        with mock.patch.object(bot, "load_v103", return_value=state), \
                mock.patch.object(bot, "checkin_items", return_value=[]), \
                mock.patch.object(bot, "user_tz_name", return_value="UTC"):
            sent = await bot.send_checkin(
                guild, A, datetime(2027, 1, 4, 21, 0, tzinfo=timezone.utc))
        self.assertFalse(sent)
        self.assertEqual(state["posted"], {})  # not claimed, can send later

    async def test_exactly_once_and_button_logs_goal(self):
        guild = FakeGuild(["deen"])
        goal = goals_mod.make_goal(
            "deen", "fajr", date(2027, 1, 4), 7,
            [{"id": A, "name": "Elijah"}, {"id": B, "name": "Amina"}])
        goals_state = {"goals": [goal]}
        state = v103.new_state()
        items = [{"id": f"goal:{goal['id']}", "kind": "goal",
                  "goal_id": goal["id"], "label": "deen goal — fajr"}]
        dm_user = SimpleNamespace(send=mock.AsyncMock())
        with mock.patch.object(bot, "load_v103", return_value=state), \
                mock.patch.object(bot, "save_v103"), \
                mock.patch.object(bot, "checkin_items", return_value=items), \
                mock.patch.object(bot, "user_tz_name", return_value="UTC"), \
                mock.patch.object(bot.bot, "get_user", return_value=dm_user):
            now = datetime(2027, 1, 4, 21, 0, tzinfo=timezone.utc)
            self.assertTrue(await bot.send_checkin(guild, A, now))
            self.assertFalse(await bot.send_checkin(guild, A, now))
        self.assertEqual(dm_user.send.call_count, 1)

        # Tapping done logs the day and updates the board in #deen.
        with mock.patch.object(bot, "load_v103", return_value=state), \
                mock.patch.object(bot, "save_v103"), \
                mock.patch.object(bot, "load_goals", return_value=goals_state), \
                mock.patch.object(bot, "save_goals"), \
                mock.patch.object(bot, "_today_local",
                                  return_value=date(2027, 1, 4)):
            user = SimpleNamespace(id=A, display_name="Elijah")
            await bot.apply_checkin(guild, user, items[0], "done")
        self.assertEqual(goal["log"]["2027-01-04"][str(A)], "done")
        self.assertEqual(len(guild.channel("deen").sent), 1)  # board posted
        board_msg = guild.channel("deen").sent[0]
        self.assertIn("fajr", board_msg.embed.description)


class TestDeenRouting(unittest.IsolatedAsyncioTestCase):
    async def test_post_to_deen(self):
        guild = FakeGuild(["deen", "memories"])
        await bot.post_to_deen(guild, bot.keepsake_embed("surah", "Al-Ikhlas"))
        self.assertEqual(len(guild.channel("deen").sent), 1)
        self.assertEqual(len(guild.channel("memories").sent), 0)


class TestPlainCopy(unittest.TestCase):
    def test_no_corny_nikahprep_copy(self):
        source = open(os.path.join(os.path.dirname(__file__), "..", "bot.py")).read()
        self.assertNotIn("Goal for the next 14 days", source)
        self.assertNotIn("Runs until", source)
        self.assertNotIn("Mark your part done", source)

    def test_human_dates(self):
        self.assertEqual(v103.human_date("2027-01-14"), "jan 14")


if __name__ == "__main__":
    unittest.main()

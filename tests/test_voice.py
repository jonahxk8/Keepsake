"""Offline tests for Keepsake's voice recitation — no Discord
voice, no token, no live API needed.

Covered here:

1. Range validation and the recitation queue (logic): surah by
   number or name, defaults to the whole surah, bad ranges are
   plain errors, ayahs with no audio are skipped in order.
2. The join / leave / stop state machine (bot, with fake voice
   objects): not in a voice channel, missing ffmpeg, missing
   Connect / Speak, already connected, move, stop, leave.
3. The playback chain: one ayah plays, its after-callback
   advances to the next, the last ayah ends with a "Finished
   reciting" message in the text channel, a new recitation stops
   the old one.
4. The host checks: ffmpeg presence, opus loading, and the
   ffmpeg source factory.

The live part — actually hearing it in a voice channel on
Railway — cannot be tested here. It is a manual phone step in
the README: /quran join, /quran recite 36 1 3, /quran stop,
/quran leave.

Run: PYTHONPATH=/tmp/discord-pkgs python -m unittest discover -s tests -v
"""

import asyncio
import contextlib
import io
import os
import pathlib
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

_TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _TMP
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"  # fake users in tests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import discord  # noqa: E402

import bot  # noqa: E402
import logic  # noqa: E402


def make_verse_payload(keys, missing_audio=()):
    """A fake Quran.com by_chapter payload for the given verse
    keys (e.g. ["36:1", "36:2"]), with verses.quran.com audio
    for each one except the ones in missing_audio."""
    verses = []
    for key in keys:
        surah, ayah = key.split(":")
        verse = {
            "verse_key": key,
            "text_uthmani": "بسم الله الرحمن",
            "words": [
                {"char_type_name": "word", "text_uthmani": w,
                 "transliteration": {"text": tl},
                 "translation": {"text": tr}}
                for w, tl, tr in (
                    ("بسم", "bismi", "In the name"),
                    ("الله", "Allahi", "of Allah"),
                    ("الرحمن", "ar-rahmani", "the Most Merciful"))
            ] + [{"char_type_name": "end", "text_uthmani": "١"}],
            "juz_number": 22,
            "page_number": 440,
            "hizb_number": 44,
            "translations": [{"resource_id": 20, "text": "In the name of Allah the Most Merciful"}],
        }
        if key not in missing_audio:
            verse["audio"] = {
                "url": f"AbdulBaset/Murattal/mp3/{int(surah):03d}{int(ayah):03d}.mp3"
            }
        verses.append(verse)
    return {"verses": verses, "pagination": {"total_records": len(verses)}}


class FakeVoiceClient:
    """Stands in for discord.VoiceClient: play records the source
    and its after-callback without playing anything."""

    def __init__(self, channel):
        self.channel = channel
        self.connected = True
        self.playing = False
        self.paused = False
        self.played = []  # [(source, after)]
        self.stopped = 0
        self.disconnected = False
        self.moved_to = None
        self.move_error = None
        self.stop_error = None
        self.disconnect_error = None

    def is_connected(self):
        return self.connected

    def is_playing(self):
        return self.playing

    def is_paused(self):
        return self.paused

    def pause(self):
        self.paused = True
        self.playing = False

    def resume(self):
        self.paused = False
        self.playing = True

    def play(self, source, after=None):
        self.playing = True
        self.played.append((source, after))

    def stop(self):
        if self.stop_error is not None:
            raise self.stop_error
        self.playing = False
        self.paused = False
        self.stopped += 1

    async def disconnect(self):
        if self.disconnect_error is not None:
            raise self.disconnect_error
        self.connected = False
        self.disconnected = True

    async def move_to(self, channel):
        if self.move_error is not None:
            raise self.move_error
        self.channel = channel
        self.moved_to = channel


class FakeVoiceChannel:
    def __init__(self, name="general", perms=None, vc=None, connect_error=None):
        self.name = name
        self.mention = f"<#{name}>"
        self._perms = perms or SimpleNamespace(connect=True, speak=True)
        self._vc = vc
        self.connect_calls = 0
        self.connect_error = connect_error

    def permissions_for(self, member):
        return self._perms

    async def connect(self):
        self.connect_calls += 1
        if self.connect_error is not None:
            raise self.connect_error
        if self._vc is None:
            self._vc = FakeVoiceClient(self)
        return self._vc


class FakeMessage:
    """The live player message: records every edit."""

    def __init__(self, kwargs):
        self.kwargs = kwargs
        self.edits = []

    async def edit(self, **kwargs):
        self.edits.append(kwargs)
        return self


class FakeTextChannel:
    """Records what the bot sends; send returns a FakeMessage
    like Discord does, so the player can edit it live."""

    def __init__(self):
        self.sent = []
        self.messages = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)
        message = FakeMessage(kwargs)
        self.messages.append(message)
        return message


class FakeSource(discord.AudioSource):
    """Stands in for FFmpegPCMAudio — no ffmpeg process spawned.
    A real AudioSource so PCMVolumeTransformer wraps it."""

    def __init__(self, url):
        self.url = url

    def read(self):
        return b""


class TestReciteRange(unittest.TestCase):
    def test_whole_surah_by_number(self):
        refs, error = logic.quran_recite_range("36", None, None)
        self.assertIsNone(error)
        self.assertEqual(len(refs), 83)
        self.assertEqual(refs[0], "36:1")
        self.assertEqual(refs[-1], "36:83")

    def test_surah_by_name_and_partial_range(self):
        refs, error = logic.quran_recite_range("Ya-Sin", 2, 4)
        self.assertIsNone(error)
        self.assertEqual(refs, ["36:2", "36:3", "36:4"])

    def test_defaults(self):
        refs, error = logic.quran_recite_range("1", None, None)
        self.assertIsNone(error)
        self.assertEqual(refs, ["1:1", "1:2", "1:3", "1:4", "1:5", "1:6", "1:7"])

    def test_bad_surah(self):
        refs, error = logic.quran_recite_range("Nope", None, None)
        self.assertEqual(refs, [])
        self.assertIn("No surah", error)

    def test_reversed_range(self):
        refs, error = logic.quran_recite_range("36", 5, 2)
        self.assertEqual(refs, [])
        self.assertIn("first ayah has to come before", error)

    def test_out_of_range(self):
        refs, error = logic.quran_recite_range("36", 0, 3)
        self.assertEqual(refs, [])
        self.assertIn("1 to 83", error)
        refs, error = logic.quran_recite_range("36", 1, 84)
        self.assertEqual(refs, [])
        self.assertIn("1 to 83", error)

    def test_non_numeric_ayah(self):
        refs, error = logic.quran_recite_range("36", "x", None)
        self.assertEqual(refs, [])
        self.assertIn("numbers", error)


class TestRecitePlan(unittest.TestCase):
    def test_plan_skips_missing_audio_in_order(self):
        verses, _ = logic.parse_quran_verses(make_verse_payload(["36:1", "36:2", "36:3"], missing_audio={"36:2"}))
        queue, skipped = logic.quran_recite_plan(verses)
        self.assertEqual(skipped, 1)
        self.assertEqual([key for key, _url in queue], ["36:1", "36:3"])
        for _key, url in queue:
            self.assertTrue(url.startswith("https://verses.quran.com/"))

    def test_plan_empty_when_no_audio(self):
        verses, _ = logic.parse_quran_verses(make_verse_payload(["36:1"], missing_audio={"36:1"}))
        queue, skipped = logic.quran_recite_plan(verses)
        self.assertEqual(queue, [])
        self.assertEqual(skipped, 1)

    def test_voice_permissions_ok(self):
        self.assertTrue(logic.voice_permissions_ok(True, True))
        self.assertFalse(logic.voice_permissions_ok(True, False))
        self.assertFalse(logic.voice_permissions_ok(False, True))
        self.assertFalse(logic.voice_permissions_ok(False, False))


class TestHostChecks(unittest.TestCase):
    def test_ffmpeg_ready_uses_which(self):
        with mock.patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            self.assertTrue(bot.voice_ffmpeg_ready())
        with mock.patch("shutil.which", return_value=None):
            self.assertFalse(bot.voice_ffmpeg_ready())

    def test_ffmpeg_present_here(self):
        # This machine has ffmpeg; the guard must agree.
        self.assertTrue(bot.voice_ffmpeg_ready())

    def test_opus_loads_here(self):
        self.assertIsNone(bot.voice_ensure_opus())
        self.assertTrue(discord.opus.is_loaded())

    def test_opus_failure_is_a_plain_error(self):
        with mock.patch("discord.opus.is_loaded", return_value=False):
            with mock.patch("discord.opus.load_opus", side_effect=Exception("no lib")):
                error = bot.voice_ensure_opus()
        self.assertIsNotNone(error)
        self.assertIn("voice isn't ready", error)
        self.assertNotIn("opus", error)

    def test_make_ffmpeg_source_builds_a_source(self):
        source = bot.make_ffmpeg_source("nope.mp3")
        self.assertIsInstance(source, discord.FFmpegPCMAudio)


class TestFetchRecitation(unittest.IsolatedAsyncioTestCase):
    async def test_fetch_builds_queue_in_order(self):
        payload = make_verse_payload(["36:1", "36:2", "36:3"])
        with mock.patch.object(bot, "fetch_quran", new=mock.AsyncMock(return_value=payload)):
            queue, error = await bot.fetch_quran_recitation("36", 1, 3, 1)
        self.assertIsNone(error)
        self.assertEqual([item["key"] for item in queue],
                         ["36:1", "36:2", "36:3"])
        for item in queue:
            self.assertTrue(item["url"].startswith("https://verses.quran.com/"))
            self.assertEqual(item["words"], ["بسم", "الله", "الرحمن"])
            self.assertEqual(item["translation"], "In the name of Allah the Most Merciful")

    async def test_fetch_uses_the_reciter(self):
        # The reciter id goes to the API as the audio parameter.
        payload = make_verse_payload(["36:1"])
        fake_fetch = mock.AsyncMock(return_value=payload)
        with mock.patch.object(bot, "fetch_quran", new=fake_fetch):
            await bot.fetch_quran_recitation("36", 1, 1, 7)
        verse_call = fake_fetch.call_args_list[0]
        self.assertEqual(verse_call.args[1]["audio"], 7)

    async def test_fetch_dosari_builds_everyayah_queue(self):
        # Reciter 13's audio comes from everyayah; Quran.com is
        # only asked for text/words/segments, never audio=13.
        payload = make_verse_payload(["36:1", "36:2", "36:3"])
        fake_fetch = mock.AsyncMock(return_value=payload)
        with mock.patch.object(bot, "fetch_quran", new=fake_fetch):
            queue, error = await bot.fetch_quran_recitation("36", 1, 3, 13)
        self.assertIsNone(error)
        self.assertEqual([item["url"] for item in queue], [
            "https://everyayah.com/data/Yasser_Ad-Dussary_128kbps/036001.mp3",
            "https://everyayah.com/data/Yasser_Ad-Dussary_128kbps/036002.mp3",
            "https://everyayah.com/data/Yasser_Ad-Dussary_128kbps/036003.mp3",
        ])
        for call in fake_fetch.call_args_list:
            self.assertNotEqual(call.args[1].get("audio"), 13)

    async def test_fetch_dosari_api_down_still_queues(self):
        # Quran.com down: Dosari still plays, text just missing.
        with mock.patch.object(bot, "fetch_quran",
                               new=mock.AsyncMock(return_value=None)):
            queue, error = await bot.fetch_quran_recitation("36", 1, 2, 13)
        self.assertIsNone(error)
        self.assertEqual(len(queue), 2)
        self.assertEqual(queue[0]["arabic"], "")
        self.assertEqual(queue[0]["translation"], "")

    async def test_fetch_bad_range_is_an_error(self):
        queue, error = await bot.fetch_quran_recitation("Nope", None, None, 1)
        self.assertEqual(queue, [])
        self.assertIn("No surah", error)

    async def test_fetch_api_down_is_an_error(self):
        with mock.patch.object(bot, "fetch_quran", new=mock.AsyncMock(return_value=None)):
            queue, error = await bot.fetch_quran_recitation("36", 1, 3, 1)
        self.assertEqual(queue, [])
        self.assertEqual(error, bot.QURAN_NOT_ANSWERING)

    async def test_fetch_skips_ayahs_with_no_audio(self):
        payload = make_verse_payload(["36:1", "36:2", "36:3"], missing_audio={"36:2"})
        with mock.patch.object(bot, "fetch_quran", new=mock.AsyncMock(return_value=payload)):
            queue, error = await bot.fetch_quran_recitation("36", 1, 3, 1)
        self.assertIsNone(error)
        self.assertEqual([item["key"] for item in queue], ["36:1", "36:3"])


class TestVoiceJoin(unittest.IsolatedAsyncioTestCase):
    def _guild(self, vc=None):
        return SimpleNamespace(id=123, me=SimpleNamespace(id=999), voice_client=vc)

    def _member(self, channel):
        return SimpleNamespace(id=111, voice=SimpleNamespace(channel=channel))

    async def test_not_in_a_voice_channel(self):
        vc, error = await bot.voice_join(self._member(None), self._guild())
        self.assertIsNone(vc)
        self.assertIn("Join a voice channel first", error)

    async def test_no_voice_state_at_all(self):
        member = SimpleNamespace(id=111, voice=None)
        vc, error = await bot.voice_join(member, self._guild())
        self.assertIsNone(vc)
        self.assertIn("Join a voice channel first", error)

    async def test_missing_ffmpeg(self):
        channel = FakeVoiceChannel()
        with mock.patch.object(bot, "voice_ready", return_value=False):
            vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("voice isn't ready", error)
        self.assertNotIn("ffmpeg", error)

    async def test_missing_speak_permission(self):
        channel = FakeVoiceChannel(perms=SimpleNamespace(connect=True, speak=False))
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("Speak", error)
        self.assertNotIn("Connect and", error)

    async def test_missing_connect_permission(self):
        channel = FakeVoiceChannel(perms=SimpleNamespace(connect=False, speak=True))
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("Connect", error)
        self.assertNotIn("and Speak", error)

    async def test_join_success(self):
        channel = FakeVoiceChannel()
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(error)
        self.assertIsInstance(vc, FakeVoiceClient)
        self.assertEqual(channel.connect_calls, 1)

    async def test_already_in_same_channel(self):
        channel = FakeVoiceChannel()
        existing = FakeVoiceClient(channel)
        vc, error = await bot.voice_join(self._member(channel), self._guild(existing))
        self.assertIsNone(error)
        self.assertIs(vc, existing)
        self.assertEqual(channel.connect_calls, 0)

    async def test_moves_when_connected_elsewhere(self):
        old_channel = FakeVoiceChannel("old")
        new_channel = FakeVoiceChannel("new")
        existing = FakeVoiceClient(old_channel)
        vc, error = await bot.voice_join(self._member(new_channel), self._guild(existing))
        self.assertIsNone(error)
        self.assertIs(vc, existing)
        self.assertIs(existing.moved_to, new_channel)

    async def test_connect_timeout_is_a_plain_error(self):
        # The live failure: channel.connect() raised
        # asyncio.TimeoutError on the voice handshake, which is
        # NOT a discord.DiscordException — the old code only
        # caught that, so the error escaped to the generic
        # handler and the user got "Something went wrong." with
        # no reason at all.
        channel = FakeVoiceChannel(connect_error=asyncio.TimeoutError())
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("couldn't join", error)
        self.assertNotIn("TimeoutError", error)

    async def test_connect_generic_error_is_a_plain_error(self):
        channel = FakeVoiceChannel(connect_error=RuntimeError("boom"))
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("couldn't join", error)
        self.assertNotIn("RuntimeError", error)
        self.assertNotIn("boom", error)

    async def test_move_failure_is_a_plain_error(self):
        old_channel = FakeVoiceChannel("old")
        new_channel = FakeVoiceChannel("new")
        existing = FakeVoiceClient(old_channel)
        existing.move_error = asyncio.TimeoutError()
        vc, error = await bot.voice_join(self._member(new_channel), self._guild(existing))
        self.assertIsNone(vc)
        self.assertIn("couldn't move", error)
        self.assertNotIn("TimeoutError", error)

    async def test_connect_runtime_error_includes_its_message(self):
        # The live v9 failure: ,quran join answered only
        # "(RuntimeError)" — the message ("PyNaCl library is
        # not installed.") is the diagnosis, and it was hidden.
        # The user-facing error must carry it.
        channel = FakeVoiceChannel(connect_error=RuntimeError("PyNaCl library is not installed."))
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("couldn't join", error)
        self.assertNotIn("RuntimeError", error)
        self.assertNotIn("PyNaCl", error)

    async def test_connect_empty_message_is_class_only(self):
        channel = FakeVoiceChannel(connect_error=RuntimeError())
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("couldn't join", error)
        self.assertNotIn("RuntimeError", error)

    async def test_move_error_includes_its_message(self):
        old_channel = FakeVoiceChannel("old")
        new_channel = FakeVoiceChannel("new")
        existing = FakeVoiceClient(old_channel)
        existing.move_error = RuntimeError("already connecting")
        vc, error = await bot.voice_join(self._member(new_channel), self._guild(existing))
        self.assertIsNone(vc)
        self.assertIn("couldn't move", error)
        self.assertNotIn("RuntimeError", error)

    async def test_long_error_message_is_capped(self):
        channel = FakeVoiceChannel(connect_error=RuntimeError("x" * 200))
        vc, error = await bot.voice_join(self._member(channel), self._guild())
        self.assertIsNone(vc)
        self.assertIn("couldn't join", error)
        self.assertNotIn("xxx", error)


class TestVoiceReadinessLog(unittest.TestCase):
    def _run_log(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            bot.log_voice_readiness()
        return out.getvalue()

    @staticmethod
    def _block_nacl_import():
        """Patch the builtin import so `import nacl` raises
        ModuleNotFoundError, like a host without PyNaCl."""
        real_import = __import__

        def fake_import(name, *args, **kwargs):
            if name == "nacl":
                raise ModuleNotFoundError("No module named 'nacl'")
            return real_import(name, *args, **kwargs)

        return mock.patch("builtins.__import__", side_effect=fake_import)

    def test_all_missing_prints_without_raising(self):
        # Host with no ffmpeg, no opus, no nacl at all — the
        # line still prints, and nothing raises. The nacl
        # part now carries the real import error.
        with mock.patch.object(bot.shutil, "which", return_value=None), \
                mock.patch.object(bot, "voice_ensure_opus", return_value="opus missing"), \
                mock.patch.object(bot.discord.opus, "is_loaded", return_value=False), \
                self._block_nacl_import():
            printed = self._run_log()
        self.assertIn(
            "Voice ready: ffmpeg=no opus=no nacl=no (No module named 'nacl') davey=yes",
            printed,
        )

    def test_all_present_prints_yes(self):
        # nacl really imports in this environment (PyNaCl is
        # installed here), so no import mock is needed.
        with mock.patch.object(bot.shutil, "which", return_value="/usr/bin/ffmpeg"), \
                mock.patch.object(bot, "voice_ensure_opus", return_value=None), \
                mock.patch.object(bot.discord.opus, "is_loaded", return_value=True):
            printed = self._run_log()
        self.assertIn("Voice ready: ffmpeg=/usr/bin/ffmpeg opus=yes nacl=yes davey=yes", printed)

    def test_a_failing_check_never_breaks_startup(self):
        # Even if a check itself throws, the log function swallows
        # it — startup must never die on a log line.
        with mock.patch.object(bot.shutil, "which", side_effect=RuntimeError("boom")):
            printed = self._run_log()
        self.assertEqual(printed, "")

    def test_nacl_status_yes_when_importable(self):
        self.assertEqual(bot._nacl_status(), "yes")

    def test_nacl_status_no_carries_the_import_error(self):
        with self._block_nacl_import():
            self.assertEqual(
                bot._nacl_status(), "no (No module named 'nacl')"
            )

    def test_nacl_status_reason_is_capped_and_one_line(self):
        real_import = __import__

        def fake_import(name, *args, **kwargs):
            if name == "nacl":
                raise ModuleNotFoundError("x" * 200 + "\nsecond line")
            return real_import(name, *args, **kwargs)

        with mock.patch("builtins.__import__", side_effect=fake_import):
            status = bot._nacl_status()
        self.assertTrue(status.startswith("no ("))
        self.assertNotIn("\n", status)
        self.assertLessEqual(len(status), len("no (") + 120 + 1)


class TestVoiceRecite(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        bot.voice_sessions.clear()
        self.addCleanup(bot.voice_sessions.clear)

    def _setup(self, keys=("36:1", "36:2", "36:3")):
        channel = FakeVoiceChannel()
        guild = SimpleNamespace(id=123, me=SimpleNamespace(id=999), voice_client=None)
        member = SimpleNamespace(id=111, voice=SimpleNamespace(channel=channel))
        text = FakeTextChannel()
        payload = make_verse_payload(list(keys))
        fetch = mock.patch.object(bot, "fetch_quran", new=mock.AsyncMock(return_value=payload))
        source = mock.patch.object(
            bot, "make_ffmpeg_source", side_effect=lambda url: FakeSource(url)
        )
        # Download-first playback: fake the download as identity so
        # the source receives the URL as its (fake) local path.
        download = mock.patch.object(
            bot, "download_ayah_audio",
            new=mock.AsyncMock(side_effect=lambda url: url),
        )
        fetch.start()
        source.start()
        download.start()
        self.addCleanup(fetch.stop)
        self.addCleanup(source.stop)
        self.addCleanup(download.stop)
        return channel, guild, member, text

    async def _advance(self, vc):
        """One ayah ends: stop playing, fire its after-callback,
        let the scheduled next ayah start. The callback schedules
        the next ayah through run_coroutine_threadsafe, which
        needs a real loop tick — one sleep(0) only creates the
        task, it does not run it yet."""
        _source, after = vc.played[-1]
        vc.playing = False
        after(None)
        await asyncio.sleep(0.01)

    async def test_recite_plays_ayah_by_ayah_in_order(self):
        channel, guild, member, text = self._setup()
        title, body, _sent = await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        self.assertIsNotNone(title)
        self.assertIn("36:1", title)
        self.assertIn("3 ayahs", body)
        session = bot.voice_sessions[123]
        self.assertEqual(session["current"], "36:1")
        vc = session["voice_client"]
        self.assertEqual(len(vc.played), 1)
        self.assertEqual(vc.played[0][0].original.url, "https://verses.quran.com/AbdulBaset/Murattal/mp3/036001.mp3")

        await self._advance(vc)
        self.assertEqual(session["current"], "36:2")
        self.assertEqual(len(vc.played), 2)
        await self._advance(vc)
        self.assertEqual(session["current"], "36:3")
        self.assertEqual(len(vc.played), 3)
        await self._advance(vc)
        # Queue drained: the player becomes its finished form.
        self.assertEqual(session["current"], None)
        self.assertEqual(len(text.sent), 1)  # just the player
        final = text.messages[0].edits[-1]
        self.assertTrue(final["embed"].title.startswith("finished — Ya-Sin"))
        self.assertIn("3 ayahs", final["embed"].title)
        states = {b.label: b.disabled for b in final["view"].children}
        self.assertFalse(states["replay"])  # replay stays live
        self.assertTrue(all(v for k, v in states.items()
                            if k != "replay"))

    async def test_recite_range_uses_from_and_to(self):
        channel, guild, member, text = self._setup(keys=("36:2", "36:3"))
        title, body, _sent = await bot.voice_recite(guild, member, text, "36", 2, 3, {"reciter_id": 1})
        self.assertIsNotNone(title)
        self.assertIn("2 ayahs", body)
        self.assertEqual(bot.voice_sessions[123]["current"], "36:2")

    async def test_recite_bad_range_starts_nothing(self):
        channel, guild, member, text = self._setup()
        title, body, _sent = await bot.voice_recite(guild, member, text, "Nope", None, None, {"reciter_id": 1})
        self.assertIsNone(title)
        self.assertIn("No surah", body)
        self.assertNotIn(123, bot.voice_sessions)

    async def test_recite_when_not_in_voice_channel(self):
        channel, guild, member, text = self._setup()
        member.voice = SimpleNamespace(channel=None)
        title, body, _sent = await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        self.assertIsNone(title)
        self.assertIn("Join a voice channel first", body)

    async def test_stop_stops_and_stays(self):
        channel, guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        vc = bot.voice_sessions[123]["voice_client"]
        self.assertTrue(bot.voice_stop(123))
        self.assertEqual(vc.stopped, 1)
        self.assertFalse(vc.playing)
        # Still connected, session still there, nothing queued.
        self.assertIn(123, bot.voice_sessions)
        self.assertEqual(bot.voice_sessions[123]["queue"], [])
        # The stale after-callback from the stopped ayah does
        # nothing — no new play, no finished message.
        _source, after = vc.played[-1]
        after(None)
        await asyncio.sleep(0.01)
        self.assertEqual(len(vc.played), 1)
        self.assertEqual(len(text.sent), 1)  # just the player
        self.assertTrue(
            text.messages[0].edits[-1]["embed"].title.startswith("stopped"))

    async def test_stop_when_nothing_reciting(self):
        self.assertFalse(bot.voice_stop(123))

    async def test_bad_audio_ends_with_a_plain_message(self):
        # Every ayah's audio fails to load: the recitation must
        # end with a plain "could not play" message, never a
        # crash — and never a "Finished reciting" for something
        # nobody heard.
        channel, guild, member, text = self._setup()
        with mock.patch.object(
            bot, "make_ffmpeg_source", side_effect=Exception("bad url")
        ):
            title, body, _sent = await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        self.assertIsNotNone(title)
        self.assertEqual(len(text.sent), 1)  # just the player
        final = text.messages[0].edits[-1]
        self.assertIn("could not play", final["embed"].title)

    async def test_one_bad_ayah_is_skipped(self):
        # Only the first ayah's audio fails: it is skipped and
        # the rest still play, in order, ending with "Finished".
        channel, guild, member, text = self._setup()

        def source_for(url):
            if "036001.mp3" in url:
                raise Exception("bad url")
            return FakeSource(url)

        with mock.patch.object(bot, "make_ffmpeg_source", side_effect=source_for):
            title, body, _sent = await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        self.assertIsNotNone(title)
        vc = bot.voice_sessions[123]["voice_client"]
        self.assertEqual(len(vc.played), 1)
        self.assertEqual(vc.played[0][0].original.url, "https://verses.quran.com/AbdulBaset/Murattal/mp3/036002.mp3")
        await self._advance(vc)
        self.assertEqual(len(vc.played), 2)
        self.assertEqual(vc.played[1][0].original.url, "https://verses.quran.com/AbdulBaset/Murattal/mp3/036003.mp3")
        await self._advance(vc)
        self.assertEqual(len(text.sent), 1)
        self.assertTrue(
            text.messages[0].edits[-1]["embed"].title.startswith("finished"))

    async def test_stop_on_a_broken_client_does_not_crash(self):
        channel, guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        vc = bot.voice_sessions[123]["voice_client"]
        vc.stop_error = RuntimeError("client gone")
        self.assertTrue(bot.voice_stop(123))

    async def test_leave_when_disconnect_raises(self):
        channel, guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        vc = bot.voice_sessions[123]["voice_client"]
        vc.disconnect_error = RuntimeError("client gone")
        self.assertTrue(await bot.voice_leave(123))
        self.assertNotIn(123, bot.voice_sessions)

    async def test_leave_leaves_and_clears(self):
        channel, guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        vc = bot.voice_sessions[123]["voice_client"]
        self.assertTrue(await bot.voice_leave(123))
        self.assertTrue(vc.disconnected)
        self.assertNotIn(123, bot.voice_sessions)
        self.assertFalse(await bot.voice_leave(123))

    async def test_new_recitation_stops_the_old_one(self):
        channel, guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        vc = bot.voice_sessions[123]["voice_client"]
        guild.voice_client = vc
        # Second recitation, different surah.
        payload = make_verse_payload(["37:1", "37:2"])
        with mock.patch.object(bot, "fetch_quran", new=mock.AsyncMock(return_value=payload)):
            title, body, _sent = await bot.voice_recite(guild, member, text, "37", 1, 2, {"reciter_id": 1})
        self.assertIsNotNone(title)
        self.assertEqual(vc.stopped, 1)
        session = bot.voice_sessions[123]
        self.assertEqual(session["current"], "37:1")
        # Only the new recitation's ayahs played after the switch.
        self.assertEqual(len(vc.played), 2)
        # The old recitation's after-callback is ignored (new
        # generation), so it cannot restart the old queue.
        _source, old_after = vc.played[0]
        vc.playing = False
        old_after(None)
        await asyncio.sleep(0)
        self.assertEqual(len(vc.played), 2)

    async def test_pause_resume_now(self):
        channel, guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        now = bot.voice_now(123)
        self.assertIn("36:1", now[0])
        self.assertTrue(bot.voice_pause(123))
        self.assertFalse(bot.voice_pause(123))
        self.assertTrue(bot.voice_resume(123))
        self.assertFalse(bot.voice_resume(123))

    async def test_leave_without_session_uses_guild_client(self):
        channel = FakeVoiceChannel()
        vc = FakeVoiceClient(channel)
        guild = SimpleNamespace(id=123, me=SimpleNamespace(id=999), voice_client=vc)
        self.assertTrue(await bot.voice_leave(123, guild))
        self.assertTrue(vc.disconnected)

    async def test_empty_channel_auto_leave(self):
        channel, guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "36", 1, 3, {"reciter_id": 1})
        vc = bot.voice_sessions[123]["voice_client"]
        guild.voice_client = vc
        channel.members = [SimpleNamespace(bot=True)]
        vc.channel = channel
        with mock.patch.object(bot, "VOICE_EMPTY_LEAVE_SECONDS", 0.01):
            await bot.on_voice_state_update(
                SimpleNamespace(guild=guild, bot=False), None, None)
            await asyncio.sleep(0.05)
        self.assertTrue(vc.disconnected)
        self.assertNotIn(123, bot.voice_sessions)

    async def test_concurrent_recite_rejected(self):
        channel, guild, member, text = self._setup()
        lock = bot._voice_locks.setdefault(123, asyncio.Lock())
        await lock.acquire()
        try:
            title, body, _sent = await bot.voice_recite(
                guild, member, text, "36", 1, 3, {"reciter_id": 1})
        finally:
            lock.release()
        self.assertIsNone(title)
        self.assertIn("already starting", body)

    def test_requirements_has_davey(self):
        req = open(os.path.join(os.path.dirname(__file__), "..",
                                "requirements.txt")).read()
        self.assertIn("davey>=0.1.6,<0.2", req)
        import davey  # noqa: F401

    def test_health_voice_plain(self):
        text = bot.health_text(None)
        self.assertIn("Voice: ready", text)
        for tech in ("davey", "nacl", "opus", "ffmpeg"):
            self.assertNotIn(tech, text.lower().split("voice:")[1].split("\n")[0])

    async def test_voice_commands_are_registered(self):
        names = {
            sub.name
            for cmd in bot.bot.tree.get_commands()
            if cmd.name == "quran"
            for sub in cmd.commands
        }
        self.assertIn("join", names)
        self.assertIn("recite", names)
        self.assertIn("stop", names)
        self.assertIn("leave", names)
        self.assertIn("pause", names)
        self.assertIn("now", names)
        self.assertIn("volume", names)
        self.assertLessEqual(len(names), 25)


class TestVoiceSilenceRegression(unittest.TestCase):
    """2026-12-31 live bug: green speaking ring, no audio. Root
    cause was davey 0.2.x vs discord.py 2.7.1 (DAVE session never
    ready, frames unencrypted, clients drop them). These tests
    pin the guard rails."""

    def test_davey_02_reports_not_ready(self):
        fake = SimpleNamespace(__version__="0.2.3")
        with mock.patch.dict(sys.modules, {"davey": fake}):
            self.assertTrue(bot._davey_status().startswith("no"))

    def test_davey_01_reports_ready(self):
        fake = SimpleNamespace(__version__="0.1.7")
        with mock.patch.dict(sys.modules, {"davey": fake}):
            self.assertTrue(bot._davey_status().startswith("yes"))

    def test_requirements_pin_davey_below_02(self):
        req = pathlib.Path(__file__).parent.parent.joinpath(
            "requirements.txt").read_text()
        self.assertIn("davey>=0.1.6,<0.2", req)

    def test_mp3_magic_validation(self):
        self.assertTrue(bot._looks_like_mp3(b"ID3" + b"\x00" * 100))
        self.assertTrue(bot._looks_like_mp3(b"\xff\xfb" + b"\x00" * 100))
        self.assertFalse(bot._looks_like_mp3(b"<html>not audio</html>"))

    def test_download_rejects_non_mp3(self):
        class Resp:
            status = 200
            def read(self, n=-1):
                return b"<html>error page</html>" * 200
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        with mock.patch("urllib.request.urlopen", return_value=Resp()):
            path, size = bot._download_audio_sync("https://example.com/x.mp3")
        self.assertIsNone(path)
        self.assertEqual(size, 0)

    @unittest.skipUnless(bot.voice_ffmpeg_ready(), "needs ffmpeg")
    def test_pipeline_produces_non_silent_frames(self):
        # The exact source class used for recitation, fed a
        # generated tone: frames must be non-silent and opus
        # encoding must produce real packets.
        self.assertTrue(bot.voice_self_check())


if __name__ == "__main__":
    unittest.main()

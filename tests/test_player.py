"""Offline tests for the live recitation player (v10.5).

Word timing (real Quran.com segments + duration estimate),
underline rendering with RTL text intact, edit throttle/coalesce
with a fake clock, pause/resume elapsed tracking, volume clamp +
persistence, button auth, ayah-advance player updates, and the
translation-missing fallback. No Discord, no live API.
"""

import asyncio
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

_TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _TMP
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import discord  # noqa: E402

import bot  # noqa: E402
import logic  # noqa: E402
from tests.test_voice import (  # noqa: E402
    FakeTextChannel, FakeVoiceChannel, make_verse_payload,
)

WORDS = ["تَبَـٰرَكَ", "ٱلَّذِى", "بِيَدِهِ", "ٱلْمُلْكُ"]


class TestWordTimings(unittest.TestCase):
    def test_parse_segments_rebased_to_ayah_start(self):
        payload = {"audio_file": {"timestamps": [
            {"verse_key": "67:1", "timestamp_from": 7390,
             "timestamp_to": 15340,
             "segments": [[1, 7390, 8330], [2, 8350, 8960]]},
            {"verse_key": "67:2", "timestamp_from": 15740,
             "segments": []},
        ]}}
        segments = logic.parse_word_segments(payload)
        self.assertEqual(set(segments), {"67:1"})
        self.assertAlmostEqual(segments["67:1"][0][0], 0.0)
        self.assertAlmostEqual(segments["67:1"][0][1], 0.94)
        self.assertAlmostEqual(segments["67:1"][1][0], 0.96)

    def test_parse_segments_junk_is_empty(self):
        self.assertEqual(logic.parse_word_segments(None), {})
        self.assertEqual(logic.parse_word_segments({"audio_file": {}}), {})
        bad = {"audio_file": {"timestamps": [
            {"verse_key": "1:1", "segments": [["x"]]}]}}
        self.assertEqual(logic.parse_word_segments(bad), {})

    def test_estimate_weights_longer_words_longer(self):
        words = ["a", "abcdefghij"]
        timings = logic.estimate_word_timings(words, 11.0, lead_in=0.0)
        self.assertEqual(len(timings), 2)
        first = timings[0][1] - timings[0][0]
        second = timings[1][1] - timings[1][0]
        self.assertGreater(second, first * 5)
        self.assertAlmostEqual(timings[-1][1], 11.0 * 0.98, places=2)

    def test_estimate_without_duration_still_covers_words(self):
        timings = logic.estimate_word_timings(WORDS, None)
        self.assertEqual(len(timings), len(WORDS))
        self.assertGreater(timings[-1][1], timings[0][0])

    def test_real_segments_used_only_when_count_matches(self):
        segments = [(0.0, 1.0), (1.0, 2.0), (2.0, 3.0), (3.0, 4.0)]
        self.assertEqual(
            logic.word_timings_for(WORDS, 99.0, segments), segments)
        # Mismatched count would underline the wrong word: estimate.
        estimated = logic.word_timings_for(WORDS, 8.0, segments[:2])
        self.assertEqual(len(estimated), len(WORDS))
        self.assertNotEqual(estimated, segments[:2])

    def test_word_index_at(self):
        timings = [(0.0, 1.0), (1.0, 2.5), (2.5, 4.0)]
        self.assertEqual(logic.word_index_at(timings, 0.0), 0)
        self.assertEqual(logic.word_index_at(timings, 0.9), 0)
        self.assertEqual(logic.word_index_at(timings, 1.0), 1)
        self.assertEqual(logic.word_index_at(timings, 3.9), 2)
        self.assertEqual(logic.word_index_at(timings, 99.0), 2)
        self.assertIsNone(logic.word_index_at([], 1.0))

    def test_dosari_has_chapter_reciter_for_segments(self):
        self.assertEqual(logic.CHAPTER_RECITER_IDS[13], 97)
        self.assertNotIn(11, logic.CHAPTER_RECITER_IDS)  # Tablawi: estimate


class TestUnderlineRendering(unittest.TestCase):
    def test_current_word_underlined_rtl_intact(self):
        rendered = logic.render_underlined_arabic(WORDS, 1)
        self.assertEqual(
            rendered, f"{WORDS[0]} __{WORDS[1]}__ {WORDS[2]} {WORDS[3]}")
        # Logical order preserved: stripping markers gives the ayah.
        self.assertEqual(rendered.replace("__", ""), " ".join(WORDS))

    def test_no_index_no_underline(self):
        self.assertEqual(
            logic.render_underlined_arabic(WORDS, None), " ".join(WORDS))

    def test_no_words_falls_back_to_ayah_text(self):
        self.assertEqual(
            logic.render_underlined_arabic([], 0, "بسم الله"), "بسم الله")
        self.assertEqual(logic.render_underlined_arabic([], None), "")


class TestEditThrottle(unittest.TestCase):
    def test_min_interval_and_coalesce(self):
        throttle = logic.EditThrottle(min_interval=1.2)
        self.assertEqual(throttle.offer("a", 0.0), "a")
        throttle.mark_sent("a", 0.0)
        self.assertIsNone(throttle.offer("b", 0.5))
        self.assertIsNone(throttle.offer("c", 0.8))  # coalesced over b
        self.assertIsNone(throttle.due(1.0))
        self.assertEqual(throttle.due(1.2), "c")
        throttle.mark_sent("c", 1.2)
        self.assertIsNone(throttle.due(5.0))

    def test_unchanged_text_never_resent(self):
        throttle = logic.EditThrottle()
        throttle.mark_sent("same", 0.0)
        self.assertIsNone(throttle.offer("same", 100.0, force=True))

    def test_force_bypasses_interval(self):
        throttle = logic.EditThrottle(min_interval=1.2)
        throttle.mark_sent("a", 0.0)
        self.assertEqual(throttle.offer("b", 0.1, force=True), "b")

    def test_rate_limit_backs_off(self):
        throttle = logic.EditThrottle(min_interval=0.1)
        throttle.mark_sent("a", 0.0)
        throttle.mark_rate_limited(0.0, retry_after=3.0)
        self.assertIsNone(throttle.offer("b", 1.0))
        self.assertIsNone(throttle.due(2.9))
        self.assertEqual(throttle.due(3.0), "b")


class TestPlaybackClock(unittest.TestCase):
    def test_pause_freezes_and_resume_continues(self):
        clock = logic.PlaybackClock()
        clock.start(100.0)
        self.assertAlmostEqual(clock.elapsed(103.0), 3.0)
        clock.pause(103.0)
        self.assertTrue(clock.paused)
        self.assertAlmostEqual(clock.elapsed(110.0), 3.0)
        clock.resume(110.0)
        self.assertFalse(clock.paused)
        self.assertAlmostEqual(clock.elapsed(112.0), 5.0)

    def test_double_pause_resume_are_safe(self):
        clock = logic.PlaybackClock()
        clock.start(0.0)
        clock.pause(1.0)
        clock.pause(2.0)
        clock.resume(5.0)
        clock.resume(6.0)
        self.assertAlmostEqual(clock.elapsed(7.0), 3.0)


class TestVolume(unittest.TestCase):
    def test_clamp(self):
        self.assertEqual(logic.clamp_volume(0), 0)
        self.assertEqual(logic.clamp_volume(150), 150)
        self.assertEqual(logic.clamp_volume(999), 150)
        self.assertEqual(logic.clamp_volume(-5), 0)
        self.assertEqual(logic.clamp_volume("loud"), 100)
        self.assertEqual(logic.clamp_volume(None), 100)

    def test_step(self):
        self.assertEqual(logic.volume_step(100, 10), 110)
        self.assertEqual(logic.volume_step(150, 10), 150)
        self.assertEqual(logic.volume_step(0, -10), 0)

    def test_volume_persists_in_quran_state(self):
        bot.voice_sessions.clear()
        self.assertEqual(bot.voice_set_volume(999, 80), 80)
        self.assertEqual(bot.load_quran()["volume"], 80)
        self.assertEqual(bot.voice_set_volume(999, 500), 150)
        self.assertEqual(bot.load_quran()["volume"], 150)
        bot.voice_set_volume(999, 100)


class TestPlayerBody(unittest.TestCase):
    def test_body_shape_and_meta(self):
        body = logic.format_player_body(
            arabic="__بسم__ الله", translation="In the name of Allah",
            translation_name="Saheeh International",
            label="Al-Mulk 67:1–67:30", position=1, total=30,
            reciter="Yasser Al-Dosari", volume=100, paused=False)
        lines = body.split("\n")
        self.assertEqual(lines[0], "__بسم__ الله")
        self.assertIn("In the name of Allah", body)
        self.assertIn("ayah 1 of 30", body)
        self.assertIn("Yasser Al-Dosari", body)
        self.assertIn("volume 100%", body)
        self.assertIn("playing", body)
        self.assertIn("translation: Saheeh International", body)

    def test_missing_translation_plain_note_arabic_still_shows(self):
        body = logic.format_player_body(
            arabic="بسم الله", translation="",
            translation_name="Saheeh International",
            label="Al-Fatihah 1:1–1:7", position=1, total=7,
            reciter="Yasser Al-Dosari", volume=100, paused=True)
        self.assertIn("بسم الله", body)
        self.assertIn("translation didn't load", body)
        self.assertIn("paused", body)

    def test_long_translation_truncated_arabic_never_cut(self):
        arabic = " ".join(WORDS * 20)
        body = logic.format_player_body(
            arabic=arabic, translation="word " * 2000,
            translation_name="Saheeh International",
            label="Al-Baqarah 2:282–2:282", position=1, total=1,
            reciter="x", volume=100, paused=False)
        self.assertLessEqual(len(body), 4096)
        self.assertIn(arabic, body)


class FakeInteraction:
    def __init__(self, user_id=111, guild_id=123):
        self.user = SimpleNamespace(id=user_id, display_name="Elijah")
        self.guild_id = guild_id
        self.message = SimpleNamespace(edits=[])

        async def edit(**kwargs):
            self.message.edits.append(kwargs)
        self.message.edit = edit
        self.responses = []
        self.deferred = False
        outer = self

        class Response:
            async def send_message(self, **kwargs):
                outer.responses.append(kwargs)

            async def defer(self):
                outer.deferred = True

            def is_done(self):
                return bool(outer.responses) or outer.deferred

        self.response = Response()


class TestPlayerSession(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        bot.voice_sessions.clear()
        self.addCleanup(bot.voice_sessions.clear)

    def _setup(self, keys=("67:1", "67:2")):
        channel = FakeVoiceChannel()
        guild = SimpleNamespace(id=123, me=SimpleNamespace(id=999),
                                voice_client=None)
        member = SimpleNamespace(id=111, voice=SimpleNamespace(channel=channel))
        text = FakeTextChannel()
        payload = make_verse_payload(list(keys))
        patches = [
            mock.patch.object(bot, "fetch_quran",
                              new=mock.AsyncMock(return_value=payload)),
            mock.patch.object(bot, "make_ffmpeg_source",
                              side_effect=lambda path: _FakeSource(path)),
            mock.patch.object(bot, "download_ayah_audio",
                              new=mock.AsyncMock(side_effect=lambda url: url)),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return guild, member, text

    async def test_player_message_and_ayah_advance(self):
        guild, member, text = self._setup()
        title, _body, sent = await bot.voice_recite(
            guild, member, text, "67", 1, 2, {"reciter_id": 13, "volume": 90})
        self.assertTrue(sent)
        self.assertIn("67:1", title)
        self.assertEqual(len(text.messages), 1)
        first = text.messages[0].kwargs["embed"]
        self.assertEqual(first.title, "now reciting — 67:1")
        self.assertIn("__بسم__", first.description)
        self.assertIn("__bismi__ Allahi ar-rahmani", first.description)
        self.assertIn("__In the name__ of Allah", first.description)
        self.assertIn("ayah 1 of 2", first.description)
        self.assertIn("volume 90%", first.description)
        labels = [b.label for b in text.messages[0].kwargs["view"].children]
        self.assertEqual(labels, ["pause", "next", "replay", "stop",
                                  "volume −", "volume +"])
        session = bot.voice_sessions[123]
        vc = session["voice_client"]
        # Ayah 1 ends -> player edits to ayah 2.
        _source, after = vc.played[-1]
        vc.playing = False
        after(None)
        await asyncio.sleep(0.05)
        self.assertEqual(session["current"], "67:2")
        titles = [e["embed"].title for e in text.messages[0].edits]
        self.assertIn("now reciting — 67:2", titles)
        bot.voice_stop(123)
        await asyncio.sleep(0.05)

    async def test_pause_button_toggles_and_freezes(self):
        guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "67", 1, 2,
                               {"reciter_id": 13})
        session = bot.voice_sessions[123]
        interaction = FakeInteraction()
        await bot._player_button(interaction, "pause")
        self.assertTrue(session["paused"])
        self.assertTrue(session["clock"].paused)
        await asyncio.sleep(0.05)
        labels = [b.label for b in
                  text.messages[0].edits[-1]["view"].children]
        self.assertEqual(labels[0], "play")
        await bot._player_button(FakeInteraction(), "pause")
        self.assertFalse(session["paused"])
        bot.voice_stop(123)
        await asyncio.sleep(0.05)

    async def test_volume_buttons_apply_live_and_persist(self):
        guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "67", 1, 2,
                               {"reciter_id": 13, "volume": 100})
        session = bot.voice_sessions[123]
        await bot._player_button(FakeInteraction(), "vol_up")
        self.assertEqual(session["volume"], 110)
        self.assertAlmostEqual(session["source"].volume, 1.1)
        self.assertEqual(bot.load_quran()["volume"], 110)
        await bot._player_button(FakeInteraction(), "vol_down")
        self.assertEqual(session["volume"], 100)
        bot.voice_stop(123)
        await asyncio.sleep(0.05)

    async def test_button_auth_refuses_third_person(self):
        guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "67", 1, 2,
                               {"reciter_id": 13})
        session = bot.voice_sessions[123]
        with mock.patch.object(bot, "is_authorized", return_value=False):
            interaction = FakeInteraction(user_id=555)
            await bot._player_button(interaction, "pause")
        self.assertFalse(session["paused"])
        self.assertTrue(interaction.responses)
        self.assertIn("private", interaction.responses[0]["embed"].description)
        bot.voice_stop(123)
        await asyncio.sleep(0.05)

    async def test_button_after_session_ended_is_plain(self):
        interaction = FakeInteraction()
        await bot._player_button(interaction, "pause")
        self.assertIn("ended", interaction.responses[0]["embed"].description)

    async def test_skip_advances(self):
        guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "67", 1, 2,
                               {"reciter_id": 13})
        session = bot.voice_sessions[123]
        vc = session["voice_client"]
        self.assertTrue(bot.voice_skip(123))
        vc.playing = False
        _source, after = vc.played[-1]
        after(None)
        await asyncio.sleep(0.05)
        self.assertEqual(session["current"], "67:2")
        bot.voice_stop(123)
        await asyncio.sleep(0.05)


    async def test_replay_mid_play_paused_and_finished(self):
        guild, member, text = self._setup()
        await bot.voice_recite(guild, member, text, "67", 1, 2,
                               {"reciter_id": 13})
        session = bot.voice_sessions[123]
        vc = session["voice_client"]
        # Advance to ayah 2, then replay mid-play.
        vc.playing = False
        vc.played[-1][1](None)
        await asyncio.sleep(0.05)
        self.assertEqual(session["current"], "67:2")
        await bot._player_button(FakeInteraction(), "replay")
        self.assertEqual(session["current"], "67:1")
        self.assertEqual(session["position"], 1)
        self.assertFalse(session["ended"])
        # Pause, then replay while paused.
        await bot._player_button(FakeInteraction(), "pause")
        self.assertTrue(session["paused"])
        await bot._player_button(FakeInteraction(), "replay")
        self.assertFalse(session["paused"])
        self.assertEqual(session["current"], "67:1")
        # Play to the end: finished message keeps replay enabled.
        for _ in range(2):
            vc.playing = False
            vc.played[-1][1](None)
            await asyncio.sleep(0.05)
        self.assertTrue(session["ended"])
        final_view = text.messages[0].edits[-1]["view"]
        states = {b.label: b.disabled for b in final_view.children}
        self.assertFalse(states["replay"])
        self.assertTrue(states["pause"])
        self.assertTrue(states["stop"])
        # Replay from finished restarts ayah 1, same message.
        await bot._player_button(FakeInteraction(), "replay")
        self.assertFalse(session["ended"])
        self.assertEqual(session["current"], "67:1")
        self.assertEqual(len(text.messages), 1)
        bot.voice_stop(123)
        await asyncio.sleep(0.05)

    async def test_replay_auth_and_no_session(self):
        interaction = FakeInteraction()
        await bot._player_button(interaction, "replay")
        self.assertTrue(interaction.responses or interaction.deferred)


class TestEnglishUnderline(unittest.TestCase):
    def test_transliteration_sync(self):
        words = ["bismi", "Allahi", "ar-rahmani"]
        self.assertEqual(logic.render_underlined_words(words, 1),
                         "bismi __Allahi__ ar-rahmani")
        self.assertEqual(logic.render_underlined_words([], 0), "")
        self.assertEqual(logic.render_underlined_words(words, None),
                         "bismi Allahi ar-rahmani")

    def test_translation_gloss_mapping(self):
        translation = "In the name of Allah, the Most Merciful"
        glosses = ["In the name", "of Allah", "the Most Merciful"]
        self.assertEqual(
            logic.render_underlined_translation(
                translation, glosses, 1, total_words=3),
            "In the name __of Allah__, the Most Merciful")
        self.assertIn("__the Most Merciful__",
                      logic.render_underlined_translation(
                          translation, glosses, 2, total_words=3))

    def test_translation_proportional_fallback(self):
        out = logic.render_underlined_translation(
            "one two three four five six", [], 2, total_words=3)
        self.assertIn("__", out)
        self.assertEqual(out.replace("__", ""),
                         "one two three four five six")
        # Missing everything: unchanged, no crash.
        self.assertEqual(
            logic.render_underlined_translation("", [], 0), "")
        self.assertEqual(
            logic.render_underlined_translation("text", [], None),
            "text")

    def test_player_body_three_lines_within_limit(self):
        body = logic.format_player_body(
            arabic="__بسم__ الله الرحمن",
            transliteration="__bismi__ Allahi ar-rahmani",
            translation="__In the name__ of Allah the Most Merciful",
            translation_name="Saheeh International",
            label="Al-Mulk 67:1–67:30", position=1, total=30,
            reciter="Yasser Al-Dosari", volume=100, paused=False)
        lines = body.split("\n\n")
        self.assertIn("__بسم__", lines[0])
        self.assertIn("__bismi__", lines[1])
        self.assertIn("__In the name__", lines[2])
        self.assertLessEqual(len(body), 4096)


class _FakeSource(discord.AudioSource):
    def __init__(self, path):
        self.url = path

    def read(self):
        return b""


if __name__ == "__main__":
    unittest.main()

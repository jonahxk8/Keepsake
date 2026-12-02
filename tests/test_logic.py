"""Offline tests for Keepsake logic — no Discord, no token needed.

Run: python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logic


def mem(mid=1, caption="beach day", author="Amina", date="2026-12-02T10:00:00+00:00"):
    return logic.make_memory_entry(
        author_id=111, author_name=author, caption=caption,
        attachment_url="https://cdn.discordapp.com/x.jpg",
        message_id=mid, channel_id=222, guild_id=333, created_iso=date,
    )


class TestMonthParsing(unittest.TestCase):
    def test_month_from_iso(self):
        self.assertEqual(logic.month_key_from_iso("2026-12-02T10:00:00+00:00"), "2026-12")

    def test_month_from_iso_bad(self):
        self.assertEqual(logic.month_key_from_iso("not-a-date"), "")

    def test_month_from_iso_empty(self):
        self.assertEqual(logic.month_key_from_iso(None), "")

    def test_parse_month_ok(self):
        self.assertEqual(logic.parse_month_input("2026-12"), "2026-12")

    def test_parse_month_from_date(self):
        self.assertEqual(logic.parse_month_input("2026-12-02"), "2026-12")

    def test_parse_month_slash(self):
        self.assertEqual(logic.parse_month_input("2026/12"), "2026-12")

    def test_parse_month_bad_month(self):
        self.assertIsNone(logic.parse_month_input("2026-13"))

    def test_parse_month_word(self):
        self.assertIsNone(logic.parse_month_input("december"))

    def test_parse_month_none(self):
        self.assertIsNone(logic.parse_month_input(None))


class TestMessageLinks(unittest.TestCase):
    def test_link(self):
        self.assertEqual(
            logic.parse_message_link_or_id(
                "https://discord.com/channels/333/222/123456789012345678"
            ),
            123456789012345678,
        )

    def test_link_channel(self):
        self.assertEqual(
            logic.parse_message_link("https://discord.com/channels/333/222/123456789012345678"),
            (222, 123456789012345678),
        )

    def test_bare_id(self):
        self.assertEqual(logic.parse_message_link_or_id("123456789012345678"), 123456789012345678)

    def test_bad_link(self):
        self.assertIsNone(logic.parse_message_link_or_id("hello"))

    def test_short_id(self):
        self.assertIsNone(logic.parse_message_link_or_id("123"))


class TestImages(unittest.TestCase):
    def test_jpg(self):
        self.assertTrue(logic.is_image_filename("photo.jpg"))

    def test_png_upper(self):
        self.assertTrue(logic.is_image_filename("PHOTO.PNG"))

    def test_content_type(self):
        self.assertTrue(logic.is_image_filename("file", "image/png"))

    def test_not_image(self):
        self.assertFalse(logic.is_image_filename("notes.txt"))

    def test_webp(self):
        self.assertTrue(logic.is_image_filename("a.webp"))


class TestMemories(unittest.TestCase):
    def test_make_entry_fields(self):
        e = mem()
        self.assertEqual(e["month"], "2026-12")
        self.assertEqual(e["date"], "2026-12-02")
        self.assertIn("333/222/1", e["jump_url"])

    def test_add_and_dedup(self):
        store = []
        self.assertTrue(logic.add_memory(store, mem(1)))
        self.assertFalse(logic.add_memory(store, mem(1)))
        self.assertEqual(len(store), 1)

    def test_add_empty_rejected(self):
        self.assertFalse(logic.add_memory([], {}))

    def test_group_by_month(self):
        store = [mem(1, date="2026-12-02T10:00:00+00:00"), mem(2, date="2026-11-05T10:00:00+00:00")]
        grouped = logic.group_by_month(store)
        self.assertEqual(list(grouped.keys()), ["2026-12", "2026-11"])
        self.assertEqual(len(grouped["2026-12"]), 1)

    def test_latest_month(self):
        store = [mem(1, date="2026-11-05T10:00:00+00:00"), mem(2, date="2026-12-02T10:00:00+00:00")]
        self.assertEqual(logic.latest_month(store), "2026-12")

    def test_latest_month_empty(self):
        self.assertIsNone(logic.latest_month([]))

    def test_search_caption(self):
        store = [mem(1, caption="beach day"), mem(2, caption="cooking night")]
        self.assertEqual([m["message_id"] for m in logic.search_memories(store, "beach")], [1])

    def test_search_case_insensitive(self):
        store = [mem(1, caption="Beach Day")]
        self.assertEqual(len(logic.search_memories(store, "BEACH")), 1)

    def test_search_author(self):
        store = [mem(1, author="Amina"), mem(2, author="Elijah")]
        self.assertEqual(len(logic.search_memories(store, "amina")), 1)

    def test_search_month(self):
        store = [mem(1, date="2026-12-02T10:00:00+00:00"), mem(2, date="2026-11-05T10:00:00+00:00")]
        self.assertEqual(len(logic.search_memories(store, "2026-12")), 1)

    def test_search_day(self):
        store = [mem(1, date="2026-12-02T10:00:00+00:00"), mem(2, date="2026-12-03T10:00:00+00:00")]
        self.assertEqual(len(logic.search_memories(store, "2026-12-02")), 1)

    def test_search_no_match(self):
        self.assertEqual(logic.search_memories([mem(1)], "zzz"), [])

    def test_search_empty(self):
        self.assertEqual(logic.search_memories([mem(1)], ""), [])

    def test_format_line(self):
        line = logic.format_memory_line(mem(1, caption="beach day"))
        self.assertIn("beach day", line)
        self.assertIn("Amina", line)
        self.assertIn("2026-12-02", line)

    def test_export_text(self):
        store = [mem(1), mem(2, caption="second")]
        text = logic.export_month_text(store, "2026-12")
        self.assertIn("2026-12", text)
        self.assertIn("beach day", text)
        self.assertIn("second", text)

    def test_export_empty_month(self):
        self.assertIn("0 photos", logic.export_month_text([mem(1)], "2026-11"))


class TestJournal(unittest.TestCase):
    def test_add_and_fetch(self):
        notes = []
        entry = logic.make_journal_entry(99, 111, "Amina", "our first beach day", "2026-12-02T10:00:00+00:00")
        self.assertTrue(logic.add_journal(notes, entry))
        found = logic.notes_for_photo(notes, 99)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["note"], "our first beach day")

    def test_empty_note_rejected(self):
        self.assertFalse(logic.add_journal([], logic.make_journal_entry(99, 111, "A", "   ", "2026-12-02")))

    def test_notes_for_other_photo_empty(self):
        notes = [logic.make_journal_entry(99, 111, "A", "hi", "2026-12-02")]
        self.assertEqual(logic.notes_for_photo(notes, 100), [])

    def test_multiple_notes_oldest_first(self):
        notes = [
            logic.make_journal_entry(99, 111, "A", "second", "2026-12-03T10:00:00+00:00"),
            logic.make_journal_entry(99, 111, "A", "first", "2026-12-02T10:00:00+00:00"),
        ]
        self.assertEqual([n["note"] for n in logic.notes_for_photo(notes, 99)], ["first", "second"])


class TestLetters(unittest.TestCase):
    def make_letter(self):
        return logic.make_letter(
            "abc", 111, "Elijah", "thinking of you", None, [111, 222], "2026-12-02T10:00:00+00:00"
        )

    def test_sealed_by_default(self):
        self.assertTrue(self.make_letter()["sealed"])
        self.assertEqual(self.make_letter()["opened_by"], [])

    def test_author_can_open(self):
        self.assertTrue(logic.can_open_letter(self.make_letter(), 111))

    def test_other_member_can_open(self):
        self.assertTrue(logic.can_open_letter(self.make_letter(), 222))

    def test_stranger_cannot_open(self):
        self.assertFalse(logic.can_open_letter(self.make_letter(), 999))

    def test_mark_opened_unseals(self):
        letter = self.make_letter()
        self.assertTrue(logic.mark_opened(letter, 222))
        self.assertFalse(letter["sealed"])
        self.assertEqual(letter["opened_by"], [222])

    def test_mark_opened_twice_by_same_person(self):
        letter = self.make_letter()
        logic.mark_opened(letter, 222)
        self.assertFalse(logic.mark_opened(letter, 222))

    def test_stranger_open_fails(self):
        letter = self.make_letter()
        self.assertFalse(logic.mark_opened(letter, 999))
        self.assertTrue(letter["sealed"])

    def test_letter_with_photo(self):
        letter = logic.make_letter("x", 111, "E", "hi", 555, [111, 222], "2026-12-02")
        self.assertEqual(letter["photo_message_id"], 555)


class TestStats(unittest.TestCase):
    def test_backup_stats(self):
        stats = logic.backup_stats(
            [mem(1), mem(2, date="2026-11-05T10:00:00+00:00")],
            [logic.make_journal_entry(1, 111, "A", "hi", "2026-12-02")],
            [logic.make_letter("a", 111, "E", "hi", None, [111, 222], "2026-12-02"),
             logic.make_letter("b", 111, "E", "hi", None, [111, 222], "2026-12-02")],
        )
        self.assertEqual(stats["photos"], 2)
        self.assertEqual(stats["months"], 2)
        self.assertEqual(stats["journal_notes"], 1)
        self.assertEqual(stats["letters"], 2)
        self.assertEqual(stats["letters_sealed"], 2)
        self.assertEqual(stats["letters_opened"], 0)


class TestPickSessions(unittest.TestCase):
    def test_add_entry(self):
        session = logic.new_pick_session()
        self.assertTrue(logic.add_pick_entry(session, 111, "Elijah", "picnic", "2026-12-02"))
        self.assertEqual(logic.pick_pool(session)[0]["choice"], "picnic")

    def test_empty_choice_rejected(self):
        session = logic.new_pick_session()
        self.assertFalse(logic.add_pick_entry(session, 111, "E", "   ", "2026-12-02"))
        self.assertEqual(logic.pick_pool(session), [])

    def test_duplicate_choice_rejected(self):
        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "picnic", "2026-12-02")
        self.assertFalse(logic.add_pick_entry(session, 111, "E", "Picnic", "2026-12-02"))
        self.assertEqual(len(logic.pick_pool(session)), 1)

    def test_one_person_can_add_many(self):
        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "picnic", "2026-12-02")
        logic.add_pick_entry(session, 111, "E", "cook together", "2026-12-02")
        self.assertEqual(len(logic.pick_pool(session)), 2)
        self.assertFalse(logic.pick_ready(session))

    def test_pick_blocked_until_both_entered(self):
        session = logic.new_pick_session()
        self.assertIsNone(logic.random_pick(session))
        logic.add_pick_entry(session, 111, "E", "picnic", "2026-12-02")
        self.assertIsNone(logic.random_pick(session))
        logic.add_pick_entry(session, 222, "A", "movie", "2026-12-02")
        self.assertTrue(logic.pick_ready(session))

    def test_pick_only_from_combined_pool(self):
        import random

        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "picnic", "2026-12-02")
        logic.add_pick_entry(session, 111, "E", "cook together", "2026-12-02")
        logic.add_pick_entry(session, 222, "A", "stargazing", "2026-12-02")
        rng = random.Random(1)
        picked = logic.random_pick(session, rng=rng)
        self.assertIn(picked["choice"], {"picnic", "cook together", "stargazing"})
        self.assertIn(picked["user_name"], {"E", "A"})

    def test_record_pick_saves_history_and_clears_session(self):
        import random

        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "picnic", "2026-12-02")
        logic.add_pick_entry(session, 222, "A", "movie", "2026-12-02")
        picked = logic.random_pick(session, rng=random.Random(0))
        history_entry = logic.record_pick(session, picked, "2026-12-02T20:00:00+00:00")
        self.assertEqual(history_entry["choice"], picked["choice"])
        self.assertEqual(len(session["history"]), 1)
        self.assertEqual(session["entries"], {})
        self.assertFalse(logic.pick_ready(session))
        self.assertIsNone(logic.random_pick(session))

    def test_format_pick_entries(self):
        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "picnic", "2026-12-02")
        logic.add_pick_entry(session, 222, "A", "movie", "2026-12-02")
        text = logic.format_pick_entries(session)
        self.assertIn("E: picnic", text)
        self.assertIn("A: movie", text)


class TestMovieRatings(unittest.TestCase):
    def make_picked(self):
        import random

        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "Dune", "2026-12-02")
        logic.add_pick_entry(session, 222, "A", "Spirited Away", "2026-12-02")
        picked = logic.random_pick(session, rng=random.Random(0))
        logic.record_pick(session, picked, "2026-12-02T20:00:00+00:00")
        return session

    def test_rating_saved_on_last_pick(self):
        session = self.make_picked()
        self.assertTrue(
            logic.add_movie_rating(session, 111, "E", 5, "loved it", "2026-12-02T22:00:00+00:00")
        )
        self.assertEqual(session["history"][-1]["ratings"][0]["rating"], 5)
        self.assertEqual(session["history"][-1]["ratings"][0]["note"], "loved it")

    def test_rating_out_of_range_rejected(self):
        session = self.make_picked()
        self.assertFalse(logic.add_movie_rating(session, 111, "E", 0, "", "2026-12-02"))
        self.assertFalse(logic.add_movie_rating(session, 111, "E", 6, "", "2026-12-02"))
        self.assertEqual(session["history"][-1]["ratings"], [])

    def test_rating_with_no_pick_rejected(self):
        self.assertFalse(
            logic.add_movie_rating(logic.new_pick_session(), 111, "E", 5, "", "2026-12-02")
        )

    def test_rating_again_replaces(self):
        session = self.make_picked()
        logic.add_movie_rating(session, 111, "E", 3, "okay", "2026-12-02")
        self.assertTrue(logic.add_movie_rating(session, 111, "E", 5, "better on rewatch", "2026-12-03"))
        self.assertEqual(len(session["history"][-1]["ratings"]), 1)
        self.assertEqual(session["history"][-1]["ratings"][0]["rating"], 5)


class TestLoveNotes(unittest.TestCase):
    def test_text_note_saved(self):
        notes = []
        entry = logic.make_love_note_text(111, "Elijah", "thinking of you", "2026-12-02T10:00:00+00:00")
        self.assertTrue(logic.add_love_note(notes, entry))
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["kind"], "text")

    def test_empty_text_note_rejected(self):
        self.assertFalse(
            logic.add_love_note(
                [], logic.make_love_note_text(111, "E", "   ", "2026-12-02")
            )
        )

    def test_voice_note_indexed(self):
        notes = []
        entry = logic.make_love_note_voice(
            222, "Amina", "https://cdn.discordapp.com/voice.ogg", "goodnight",
            777, 888, 999, "2026-12-02T22:00:00+00:00",
        )
        self.assertTrue(logic.add_love_note(notes, entry))
        self.assertEqual(notes[0]["kind"], "voice")
        self.assertEqual(notes[0]["audio_url"], "https://cdn.discordapp.com/voice.ogg")
        self.assertIn("999/888/777", notes[0]["jump_url"])

    def test_voice_note_without_audio_rejected(self):
        notes = []
        entry = logic.make_love_note_voice(222, "A", "", "", 777, 888, 999, "2026-12-02")
        self.assertFalse(logic.add_love_note(notes, entry))

    def test_same_voice_message_not_saved_twice(self):
        notes = []
        entry = logic.make_love_note_voice(
            222, "A", "https://cdn/x.ogg", "", 777, 888, 999, "2026-12-02"
        )
        self.assertTrue(logic.add_love_note(notes, entry))
        again = logic.make_love_note_voice(
            222, "A", "https://cdn/x.ogg", "", 777, 888, 999, "2026-12-02"
        )
        self.assertFalse(logic.add_love_note(notes, again))
        self.assertEqual(len(notes), 1)

    def test_is_audio(self):
        self.assertTrue(logic.is_audio_filename("voice-message.ogg"))
        self.assertTrue(logic.is_audio_filename("note.mp3"))
        self.assertTrue(logic.is_audio_filename("file", "audio/ogg"))
        self.assertFalse(logic.is_audio_filename("photo.jpg"))
        self.assertFalse(logic.is_audio_filename("notes.txt"))

    def test_format_voice_line(self):
        entry = logic.make_love_note_voice(
            222, "Amina", "https://cdn/x.ogg", "goodnight",
            777, 888, 999, "2026-12-02T22:00:00+00:00",
        )
        line = logic.format_love_note_line(entry)
        self.assertIn("voice note", line)
        self.assertIn("Amina", line)
        self.assertIn("https://cdn/x.ogg", line)

    def test_format_text_line(self):
        entry = logic.make_love_note_text(111, "Elijah", "thinking of you", "2026-12-02")
        self.assertIn("thinking of you", logic.format_love_note_line(entry))

    def test_backup_stats_includes_new_counts(self):
        stats = logic.backup_stats(
            [mem(1)], [], [],
            love_notes=[logic.make_love_note_text(111, "E", "hi", "2026-12-02")],
            date_history=[{"choice": "picnic"}],
            movie_history=[],
        )
        self.assertEqual(stats["love_notes"], 1)
        self.assertEqual(stats["date_nights_picked"], 1)
        self.assertEqual(stats["movies_picked"], 0)


class TestCookPick(unittest.TestCase):
    def test_both_entered_pick(self):
        import random

        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "pasta", "2026-12-02")
        self.assertIsNone(logic.random_pick(session))
        logic.add_pick_entry(session, 222, "A", "tacos", "2026-12-02")
        picked = logic.random_pick(session, rng=random.Random(0))
        self.assertIn(picked["choice"], {"pasta", "tacos"})
        entry = logic.record_pick(session, picked, "2026-12-02T18:00:00+00:00")
        self.assertEqual(entry["choice"], picked["choice"])
        self.assertEqual(session["entries"], {})

    def test_attach_photo_needs_pick(self):
        session = logic.new_pick_session()
        self.assertFalse(
            logic.attach_cook_photo(session, 111, "E", "https://cdn/x.jpg", 5, "https://discord.com/x", "2026-12-02")
        )

    def test_attach_photo_to_pick(self):
        import random

        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "pasta", "2026-12-02")
        logic.add_pick_entry(session, 222, "A", "tacos", "2026-12-02")
        picked = logic.random_pick(session, rng=random.Random(0))
        logic.record_pick(session, picked, "2026-12-02T18:00:00+00:00")
        self.assertTrue(
            logic.attach_cook_photo(session, 111, "E", "https://cdn/x.jpg", 5, "https://discord.com/x", "2026-12-02T19:00:00+00:00")
        )
        self.assertEqual(len(session["history"][-1]["photos"]), 1)

    def test_attach_same_photo_twice_rejected(self):
        import random

        session = logic.new_pick_session()
        logic.add_pick_entry(session, 111, "E", "pasta", "2026-12-02")
        logic.add_pick_entry(session, 222, "A", "tacos", "2026-12-02")
        logic.record_pick(session, logic.random_pick(session, rng=random.Random(0)), "2026-12-02T18:00:00+00:00")
        logic.attach_cook_photo(session, 111, "E", "https://cdn/x.jpg", 5, "https://discord.com/x", "2026-12-02")
        self.assertFalse(
            logic.attach_cook_photo(session, 111, "E", "https://cdn/x.jpg", 5, "https://discord.com/x", "2026-12-02")
        )


class TestReadingTimer(unittest.TestCase):
    def test_start_and_expired(self):
        state = logic.new_reading_state()
        ok, err = logic.start_reading(state, 111, "E", 30, None, 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T18:30:00+00:00")
        self.assertTrue(ok)
        self.assertEqual(err, "")
        self.assertFalse(logic.reading_expired(state, "2026-12-02T18:29:59+00:00"))
        self.assertTrue(logic.reading_expired(state, "2026-12-02T18:30:00+00:00"))

    def test_second_start_rejected(self):
        state = logic.new_reading_state()
        logic.start_reading(state, 111, "E", 30, None, 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T18:30:00+00:00")
        ok, err = logic.start_reading(state, 222, "A", 30, None, 10, 20, "2026-12-02T18:01:00+00:00", "2026-12-02T18:31:00+00:00")
        self.assertFalse(ok)
        self.assertIn("already running", err)

    def test_minutes_out_of_range(self):
        state = logic.new_reading_state()
        ok, _ = logic.start_reading(state, 111, "E", 0, None, 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T18:00:00+00:00")
        self.assertFalse(ok)
        ok, _ = logic.start_reading(state, 111, "E", 181, None, 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T21:01:00+00:00")
        self.assertFalse(ok)

    def test_line_before_timer_rings_rejected(self):
        state = logic.new_reading_state()
        logic.start_reading(state, 111, "E", 30, None, 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T18:30:00+00:00")
        status, _ = logic.add_reading_line(state, 111, "E", "a line", "2026-12-02T18:10:00+00:00")
        self.assertEqual(status, "not_collecting")

    def test_both_lines_complete_session(self):
        state = logic.new_reading_state()
        logic.start_reading(state, 111, "E", 30, "Dune", 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T18:30:00+00:00")
        self.assertIsNotNone(logic.finish_reading_timer(state))
        status, done = logic.add_reading_line(state, 111, "E", "fear is the mind-killer", "2026-12-02T18:31:00+00:00")
        self.assertEqual(status, "ok")
        self.assertIsNone(done)
        self.assertIsNotNone(state["active"])
        status, done = logic.add_reading_line(state, 222, "A", "the spice must flow", "2026-12-02T18:31:30+00:00")
        self.assertEqual(status, "ok")
        self.assertIsNotNone(done)
        self.assertEqual(done["book"], "Dune")
        self.assertEqual(done["minutes"], 30)
        self.assertEqual(len(done["lines"]), 2)
        self.assertIsNone(state["active"])
        self.assertEqual(len(state["history"]), 1)

    def test_same_person_line_twice_rejected(self):
        state = logic.new_reading_state()
        logic.start_reading(state, 111, "E", 30, None, 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T18:30:00+00:00")
        logic.finish_reading_timer(state)
        logic.add_reading_line(state, 111, "E", "first", "2026-12-02T18:31:00+00:00")
        status, _ = logic.add_reading_line(state, 111, "E", "second", "2026-12-02T18:31:30+00:00")
        self.assertEqual(status, "already")
        self.assertIsNotNone(state["active"])

    def test_cancel(self):
        state = logic.new_reading_state()
        self.assertFalse(logic.cancel_reading(state))
        logic.start_reading(state, 111, "E", 30, None, 10, 20, "2026-12-02T18:00:00+00:00", "2026-12-02T18:30:00+00:00")
        self.assertTrue(logic.cancel_reading(state))
        self.assertIsNone(state["active"])

    def test_format_entry(self):
        entry = {"date": "2026-12-02", "minutes": 30, "book": "Dune",
                 "lines": [{"user_name": "E", "line": "fear is the mind-killer"},
                           {"user_name": "A", "line": "the spice must flow"}]}
        text = logic.format_reading_entry(entry)
        self.assertIn("2026-12-02", text)
        self.assertIn("Dune", text)
        self.assertIn("fear is the mind-killer", text)


class TestFutureHomeSeparation(unittest.TestCase):
    def test_vault_and_home_are_separate_lists(self):
        vault = []
        home = []
        logic.add_memory(vault, mem(1, caption="beach day"))
        logic.add_memory(home, mem(2, caption="our kitchen"))
        self.assertEqual(len(logic.search_memories(vault, "kitchen")), 0)
        self.assertEqual(len(logic.search_memories(home, "kitchen")), 1)
        self.assertEqual(len(logic.search_memories(home, "beach")), 0)

    def test_home_photo_dedup(self):
        home = []
        self.assertTrue(logic.add_memory(home, mem(2, caption="our kitchen")))
        self.assertFalse(logic.add_memory(home, mem(2, caption="our kitchen")))
        self.assertEqual(len(home), 1)


class TestPets(unittest.TestCase):
    def test_pet_entry_keeps_photo_and_name(self):
        entry = logic.make_pet_entry(mem(7, caption="sleepy pup"), "Milo")
        self.assertEqual(entry["message_id"], 7)
        self.assertEqual(entry["pet_name"], "Milo")
        self.assertIn("Milo", logic.format_pet_line(entry))

    def test_pet_entry_without_name(self):
        entry = logic.make_pet_entry(mem(7, caption="sleepy pup"))
        self.assertIsNone(entry["pet_name"])
        self.assertIn("sleepy pup", logic.format_pet_line(entry))

    def test_pet_dedup_by_message(self):
        pets = []
        self.assertTrue(logic.add_memory(pets, logic.make_pet_entry(mem(7))))
        self.assertFalse(logic.add_memory(pets, logic.make_pet_entry(mem(7))))
        self.assertEqual(len(pets), 1)


class TestSunsets(unittest.TestCase):
    def test_one_person_is_not_complete(self):
        days = logic.new_sunsets()
        logic.add_sunset(days, 111, "E", "https://cdn/a.jpg", 1, "https://discord.com/a", "roof", "2026-12-02", "2026-12-02T18:00:00+00:00")
        day = days["days"]["2026-12-02"]
        self.assertFalse(logic.sunset_day_complete(day))
        self.assertIn("Waiting for the other", logic.format_sunset_day(day))

    def test_two_people_complete_the_pair(self):
        days = logic.new_sunsets()
        logic.add_sunset(days, 111, "E", "https://cdn/a.jpg", 1, "https://discord.com/a", "roof", "2026-12-02", "2026-12-02T18:00:00+00:00")
        logic.add_sunset(days, 222, "A", "https://cdn/b.jpg", 2, "https://discord.com/b", "window", "2026-12-02", "2026-12-02T18:05:00+00:00")
        day = days["days"]["2026-12-02"]
        self.assertTrue(logic.sunset_day_complete(day))
        text = logic.format_sunset_day(day)
        self.assertIn("E", text)
        self.assertIn("A", text)
        self.assertNotIn("Waiting for the other", text)

    def test_same_person_replaces_not_dupes(self):
        days = logic.new_sunsets()
        self.assertEqual(
            logic.add_sunset(days, 111, "E", "https://cdn/a.jpg", 1, "https://discord.com/a", None, "2026-12-02", "2026-12-02T18:00:00+00:00"),
            "added",
        )
        self.assertEqual(
            logic.add_sunset(days, 111, "E", "https://cdn/a2.jpg", 3, "https://discord.com/a2", None, "2026-12-02", "2026-12-02T18:10:00+00:00"),
            "replaced",
        )
        self.assertEqual(len(days["days"]["2026-12-02"]["entries"]), 1)
        self.assertEqual(days["days"]["2026-12-02"]["entries"][0]["url"], "https://cdn/a2.jpg")

    def test_days_are_separate(self):
        days = logic.new_sunsets()
        logic.add_sunset(days, 111, "E", "https://cdn/a.jpg", 1, "https://discord.com/a", None, "2026-12-02", "2026-12-02T18:00:00+00:00")
        logic.add_sunset(days, 111, "E", "https://cdn/b.jpg", 2, "https://discord.com/b", None, "2026-12-03", "2026-12-03T18:00:00+00:00")
        self.assertEqual(len(days["days"]), 2)
        self.assertFalse(logic.sunset_day_complete(days["days"]["2026-12-03"]))

    def test_backup_stats_includes_new_counts(self):
        stats = logic.backup_stats(
            [mem(1)], [], [],
            cook_history=[{"choice": "pasta"}],
            reading_history=[{"date": "2026-12-02"}],
            future_home=[mem(2)],
            pets=[mem(3)],
            sunset_days={"2026-12-02": {"date": "2026-12-02", "entries": []}},
        )
        self.assertEqual(stats["dishes_picked"], 1)
        self.assertEqual(stats["reading_sessions"], 1)
        self.assertEqual(stats["future_home_photos"], 1)
        self.assertEqual(stats["pet_photos"], 1)
        self.assertEqual(stats["sunset_days"], 1)


if __name__ == "__main__":
    unittest.main()

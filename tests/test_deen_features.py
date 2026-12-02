"""Offline tests for Keepsake's deen features — no Discord, no token.

Shared dua list, Allah's Names, biweekly nikah deen prep, and the
surah challenge. Dates are passed in as strings, so the 14-day
nikah-prep interval is tested with mocked dates, not real waiting.
Run: python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logic


ELIJAH = 111
AMINA = 222


def dua_entry(mid=1, text="Please heal my grandmother.", author=ELIJAH, name="Elijah"):
    return logic.make_dua_list_entry(
        author, name, text, mid, 222, 333, "2026-12-02T10:00:00+00:00"
    )


class TestDuaList(unittest.TestCase):
    def test_add_and_dedupe(self):
        duas = []
        self.assertTrue(logic.add_dua_list_entry(duas, dua_entry()))
        self.assertFalse(logic.add_dua_list_entry(duas, dua_entry()))
        self.assertEqual(len(duas), 1)

    def test_empty_not_saved(self):
        duas = []
        self.assertFalse(logic.add_dua_list_entry(duas, dua_entry(text="   ")))

    def test_search_by_word_and_author(self):
        duas = []
        logic.add_dua_list_entry(duas, dua_entry(1, "Please heal my grandmother."))
        logic.add_dua_list_entry(duas, dua_entry(2, "Help me pass my exam.", AMINA, "Amina"))
        self.assertEqual(len(logic.search_dua_list(duas, "heal")), 1)
        self.assertEqual(len(logic.search_dua_list(duas, "amina")), 1)
        self.assertEqual(logic.search_dua_list(duas, "nothing here"), [])

    def test_answered(self):
        duas = []
        logic.add_dua_list_entry(duas, dua_entry())
        self.assertTrue(logic.mark_dua_answered(duas, 1, "2026-12-05T10:00:00+00:00"))
        self.assertTrue(duas[0]["answered"])
        self.assertEqual(duas[0]["answered_at"], "2026-12-05T10:00:00+00:00")
        # Already answered, and unknown ids, do not mark again.
        self.assertFalse(logic.mark_dua_answered(duas, 1, "2026-12-06T10:00:00+00:00"))
        self.assertFalse(logic.mark_dua_answered(duas, 999, "2026-12-06T10:00:00+00:00"))

    def test_format_shows_answered(self):
        entry = dua_entry()
        entry["answered"] = True
        self.assertIn("answered", logic.format_dua_list_line(entry))
        self.assertIn("grandmother", logic.format_dua_list_line(entry))

    def test_separate_from_sealed_duas(self):
        # The shared list and the sealed duas are different shapes and
        # different files — a shared entry has no sealed flag at all.
        entry = dua_entry()
        self.assertNotIn("sealed", entry)
        self.assertIn("answered", entry)


class TestAllahNames(unittest.TestCase):
    def test_99_names(self):
        self.assertEqual(len(logic.ALLAH_NAMES), 99)

    def test_order(self):
        self.assertEqual(logic.ALLAH_NAMES[0], ("Ar-Rahman", "The Most Gracious"))
        self.assertEqual(logic.ALLAH_NAMES[1], ("Ar-Rahim", "The Most Merciful"))
        self.assertEqual(logic.ALLAH_NAMES[98], ("Allah", "God"))

    def test_no_duplicates_by_name(self):
        names = [n for n, _ in logic.ALLAH_NAMES]
        self.assertEqual(len(names), len(set(names)))

    def test_today_is_first_then_next(self):
        state = logic.new_names()
        first = logic.start_name(state)
        self.assertEqual(first["number"], 1)
        self.assertEqual(first["name"], "Ar-Rahman")
        # Calling today again returns the same pending Name.
        self.assertEqual(logic.start_name(state)["name"], "Ar-Rahman")

    def test_learn_needs_both(self):
        state = logic.new_names()
        logic.start_name(state)
        status, done = logic.add_name_reflection(
            state, ELIJAH, "Elijah", "Ar-Rahman", "He gives even when I forget to ask.",
            "2026-12-02T10:00:00+00:00",
        )
        self.assertEqual(status, "ok")
        self.assertIsNone(done)
        status, done = logic.add_name_reflection(
            state, AMINA, "Amina", "ar rahman", "His mercy covers everything.",
            "2026-12-02T10:05:00+00:00",
        )
        self.assertEqual(status, "ok")
        self.assertIsNotNone(done)
        self.assertEqual(done["name"], "Ar-Rahman")
        self.assertEqual(len(state["learned"]), 1)
        self.assertIsNone(state["pending"])
        # Next Name is now the second one.
        self.assertEqual(logic.start_name(state)["name"], "Ar-Rahim")

    def test_wrong_name_rejected(self):
        state = logic.new_names()
        logic.start_name(state)
        status, _ = logic.add_name_reflection(
            state, ELIJAH, "Elijah", "Al-Malik", "The King.", "2026-12-02T10:00:00+00:00"
        )
        self.assertEqual(status, "wrong_name")

    def test_no_name_open(self):
        state = logic.new_names()
        status, _ = logic.add_name_reflection(
            state, ELIJAH, "Elijah", "Ar-Rahman", "Mercy.", "2026-12-02T10:00:00+00:00"
        )
        self.assertEqual(status, "no_name")

    def test_empty_and_already(self):
        state = logic.new_names()
        logic.start_name(state)
        status, _ = logic.add_name_reflection(
            state, ELIJAH, "Elijah", "Ar-Rahman", "   ", "2026-12-02T10:00:00+00:00"
        )
        self.assertEqual(status, "empty")
        logic.add_name_reflection(state, ELIJAH, "Elijah", "Ar-Rahman", "Mercy.", "2026-12-02T10:00:00+00:00")
        status, _ = logic.add_name_reflection(
            state, ELIJAH, "Elijah", "Ar-Rahman", "Again.", "2026-12-02T10:01:00+00:00"
        )
        self.assertEqual(status, "already")

    def test_all_99_learned(self):
        state = logic.new_names()
        for number in range(1, 100):
            logic.start_name(state)
            name = logic.ALLAH_NAMES[number - 1][0]
            logic.add_name_reflection(state, ELIJAH, "Elijah", name, "r", "2026-12-02T10:00:00+00:00")
            logic.add_name_reflection(state, AMINA, "Amina", name, "r", "2026-12-02T10:00:00+00:00")
        self.assertEqual(len(state["learned"]), 99)
        self.assertIsNone(logic.start_name(state))


class TestNikahPrep(unittest.TestCase):
    def test_set_14_day_window(self):
        state = logic.new_nikahprep()
        status, entry = logic.set_nikahprep_goal(
            state, ELIJAH, "Elijah", "Pray Fajr on time together", "2026-12-02T10:00:00+00:00"
        )
        self.assertEqual(status, "ok")
        self.assertEqual(entry["start_date"], "2026-12-02")
        self.assertEqual(entry["end_date"], "2026-12-16")
        self.assertEqual(logic.nikahprep_days_left(entry, "2026-12-02T10:00:00+00:00"), 14)
        self.assertEqual(logic.nikahprep_days_left(entry, "2026-12-09T10:00:00+00:00"), 7)
        self.assertEqual(logic.nikahprep_days_left(entry, "2026-12-16T10:00:00+00:00"), 0)

    def test_set_blocked_while_active(self):
        state = logic.new_nikahprep()
        logic.set_nikahprep_goal(state, ELIJAH, "Elijah", "Fajr on time", "2026-12-02T10:00:00+00:00")
        status, existing = logic.set_nikahprep_goal(
            state, AMINA, "Amina", "Read one page a day", "2026-12-05T10:00:00+00:00"
        )
        self.assertEqual(status, "active")
        self.assertEqual(existing["goal"], "Fajr on time")

    def test_empty_goal(self):
        state = logic.new_nikahprep()
        status, _ = logic.set_nikahprep_goal(state, ELIJAH, "Elijah", "   ", "2026-12-02T10:00:00+00:00")
        self.assertEqual(status, "empty")

    def test_done_needs_both(self):
        state = logic.new_nikahprep()
        logic.set_nikahprep_goal(state, ELIJAH, "Elijah", "Fajr on time", "2026-12-02T10:00:00+00:00")
        status, done = logic.mark_nikahprep_done(state, ELIJAH, "Elijah", "2026-12-10T10:00:00+00:00")
        self.assertEqual(status, "ok")
        self.assertIsNone(done)
        self.assertIsNotNone(state["active"])
        status, done = logic.mark_nikahprep_done(state, AMINA, "Amina", "2026-12-10T10:05:00+00:00")
        self.assertEqual(status, "ok")
        self.assertIsNotNone(done)
        self.assertTrue(done["completed"])
        self.assertIsNone(state["active"])
        self.assertEqual(len(state["history"]), 1)

    def test_done_twice_and_no_goal(self):
        state = logic.new_nikahprep()
        self.assertEqual(logic.mark_nikahprep_done(state, ELIJAH, "Elijah", "2026-12-02T10:00:00+00:00")[0], "none")
        logic.set_nikahprep_goal(state, ELIJAH, "Elijah", "Fajr on time", "2026-12-02T10:00:00+00:00")
        logic.mark_nikahprep_done(state, ELIJAH, "Elijah", "2026-12-03T10:00:00+00:00")
        self.assertEqual(logic.mark_nikahprep_done(state, ELIJAH, "Elijah", "2026-12-03T10:01:00+00:00")[0], "already")

    def test_expired_goal_frees_a_new_one(self):
        state = logic.new_nikahprep()
        logic.set_nikahprep_goal(state, ELIJAH, "Elijah", "Fajr on time", "2026-12-02T10:00:00+00:00")
        # Day 15: past the end date, so the old goal expires uncompleted.
        status, entry = logic.set_nikahprep_goal(
            state, AMINA, "Amina", "Read one page a day", "2026-12-17T10:00:00+00:00"
        )
        self.assertEqual(status, "ok")
        self.assertEqual(entry["goal"], "Read one page a day")
        self.assertEqual(len(state["history"]), 1)
        self.assertFalse(state["history"][0]["completed"])
        self.assertEqual(state["history"][0]["goal"], "Fajr on time")

    def test_cancel_frees_a_new_one(self):
        state = logic.new_nikahprep()
        logic.set_nikahprep_goal(state, ELIJAH, "Elijah", "Fajr on time", "2026-12-02T10:00:00+00:00")
        self.assertTrue(logic.cancel_nikahprep(state))
        self.assertFalse(logic.cancel_nikahprep(state))
        status, _ = logic.set_nikahprep_goal(state, AMINA, "Amina", "Read one page", "2026-12-03T10:00:00+00:00")
        self.assertEqual(status, "ok")


class TestSurahChallenge(unittest.TestCase):
    def test_start_and_block_second(self):
        state = logic.new_surah()
        status, entry = logic.start_surah_challenge(
            state, ELIJAH, "Elijah", "Al-Ikhlas", "2026-12-02T10:00:00+00:00"
        )
        self.assertEqual(status, "ok")
        self.assertEqual(entry["surah"], "Al-Ikhlas")
        status, existing = logic.start_surah_challenge(
            state, AMINA, "Amina", "Al-Falaq", "2026-12-02T10:01:00+00:00"
        )
        self.assertEqual(status, "active")
        self.assertEqual(existing["surah"], "Al-Ikhlas")

    def test_empty_name(self):
        state = logic.new_surah()
        status, _ = logic.start_surah_challenge(state, ELIJAH, "Elijah", "   ", "2026-12-02T10:00:00+00:00")
        self.assertEqual(status, "empty")

    def test_progress(self):
        state = logic.new_surah()
        logic.start_surah_challenge(state, ELIJAH, "Elijah", "Al-Mulk", "2026-12-02T10:00:00+00:00")
        self.assertEqual(logic.update_surah_progress(state, ELIJAH, "Elijah", 5), ("ok", 5))
        self.assertEqual(logic.update_surah_progress(state, ELIJAH, "Elijah", 8), ("ok", 8))
        self.assertEqual(logic.update_surah_progress(state, AMINA, "Amina", 3), ("ok", 3))
        self.assertEqual(logic.update_surah_progress(state, ELIJAH, "Elijah", -1), ("bad", None))
        self.assertEqual(state["active"]["progress"]["111"]["verses"], 8)

    def test_progress_without_challenge(self):
        state = logic.new_surah()
        self.assertEqual(logic.update_surah_progress(state, ELIJAH, "Elijah", 2), ("none", None))

    def test_done_needs_both(self):
        state = logic.new_surah()
        logic.start_surah_challenge(state, ELIJAH, "Elijah", "Al-Ikhlas", "2026-12-02T10:00:00+00:00")
        status, done = logic.mark_surah_done(state, ELIJAH, "Elijah", "2026-12-05T10:00:00+00:00")
        self.assertEqual(status, "ok")
        self.assertIsNone(done)
        self.assertIsNotNone(state["active"])
        status, done = logic.mark_surah_done(state, AMINA, "Amina", "2026-12-05T10:05:00+00:00")
        self.assertEqual(status, "ok")
        self.assertIsNotNone(done)
        self.assertTrue(done["completed"])
        self.assertEqual(done["surah"], "Al-Ikhlas")
        self.assertIsNone(state["active"])
        self.assertEqual(len(state["history"]), 1)

    def test_done_twice_and_no_challenge(self):
        state = logic.new_surah()
        self.assertEqual(logic.mark_surah_done(state, ELIJAH, "Elijah", "2026-12-02T10:00:00+00:00")[0], "none")
        logic.start_surah_challenge(state, ELIJAH, "Elijah", "Al-Ikhlas", "2026-12-02T10:00:00+00:00")
        logic.mark_surah_done(state, ELIJAH, "Elijah", "2026-12-03T10:00:00+00:00")
        self.assertEqual(logic.mark_surah_done(state, ELIJAH, "Elijah", "2026-12-03T10:01:00+00:00")[0], "already")

    def test_new_challenge_after_done(self):
        state = logic.new_surah()
        logic.start_surah_challenge(state, ELIJAH, "Elijah", "Al-Ikhlas", "2026-12-02T10:00:00+00:00")
        logic.mark_surah_done(state, ELIJAH, "Elijah", "2026-12-03T10:00:00+00:00")
        logic.mark_surah_done(state, AMINA, "Amina", "2026-12-03T10:00:00+00:00")
        status, entry = logic.start_surah_challenge(
            state, AMINA, "Amina", "Al-Falaq", "2026-12-04T10:00:00+00:00"
        )
        self.assertEqual(status, "ok")
        self.assertEqual(entry["surah"], "Al-Falaq")

    def test_format(self):
        state = logic.new_surah()
        logic.start_surah_challenge(state, ELIJAH, "Elijah", "Al-Mulk", "2026-12-02T10:00:00+00:00")
        logic.update_surah_progress(state, ELIJAH, "Elijah", 5)
        text = logic.format_surah_challenge(state["active"])
        self.assertIn("Al-Mulk", text)
        self.assertIn("5 verses", text)


if __name__ == "__main__":
    unittest.main()

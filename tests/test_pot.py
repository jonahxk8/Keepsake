"""Offline tests for Keepsake's photo pot and game pot — no Discord, no token.

One command per pot draws one random idea out of that pot, and both
people have to do it before the next draw. The pots are categories 4
(Photos & memories, items 151-200) and 6 (Fun & games for two, items
251-300) of the 500-ideas list, copied exactly into logic.py.
Run: python -m unittest discover -s tests -v
"""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logic

ELIJAH = 111
AMINA = 222


def fresh_store():
    return logic.new_pot_store()


def complete_active(store, kind, rng=None):
    """Mark both people done on the active challenge; returns its entry."""
    status, entry = logic.mark_pot_done(store, kind, ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
    assert status == "ok", status
    status, entry = logic.mark_pot_done(store, kind, AMINA, "Amina", "2026-12-02T00:00:00+00:00")
    assert status == "done", status
    return entry


class TestPotLists(unittest.TestCase):
    def test_fifty_each(self):
        self.assertEqual(len(logic.PHOTO_POT), 50)
        self.assertEqual(len(logic.GAME_POT), 50)

    def test_titles_unique_within_each_pot(self):
        self.assertEqual(len({i["title"] for i in logic.PHOTO_POT}), 50)
        self.assertEqual(len({i["title"] for i in logic.GAME_POT}), 50)

    def test_every_idea_has_title_and_text(self):
        for pot in (logic.PHOTO_POT, logic.GAME_POT):
            for idea in pot:
                self.assertTrue(idea["title"].strip())
                self.assertTrue(idea["text"].strip())

    def test_first_and_last_match_the_500_ideas_file(self):
        # Spot checks against keepsake-500-ideas.md items 151, 200, 251, 300.
        self.assertEqual(logic.PHOTO_POT[0], {
            "title": "Photo of your shoes", "text": "photo your shoes today"})
        self.assertEqual(logic.PHOTO_POT[-1], {
            "title": "Photo of the day, both", "text": "both share one photo from today"})
        self.assertEqual(logic.GAME_POT[0], {
            "title": "Two truths and a lie", "text": "play two truths and a lie"})
        self.assertEqual(logic.GAME_POT[-1], {
            "title": "Checkers by chat", "text": "play a simple board game by chat"})

    def test_pots_do_not_share_ideas(self):
        photo_titles = {i["title"] for i in logic.PHOTO_POT}
        game_titles = {i["title"] for i in logic.GAME_POT}
        self.assertFalse(photo_titles & game_titles)

    def test_bad_kind(self):
        with self.assertRaises(ValueError):
            logic.pot_state(fresh_store(), "wrong")
        with self.assertRaises(ValueError):
            logic.draw_pot(fresh_store(), "wrong", "2026-12-02T00:00:00+00:00")


class TestPotDraw(unittest.TestCase):
    def test_draw_comes_from_the_right_pot_only(self):
        store = fresh_store()
        status, entry = logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(1))
        self.assertEqual(status, "ok")
        self.assertEqual(
            {"title": entry["title"], "text": entry["text"]},
            logic.PHOTO_POT[entry["index"]],
        )
        status, entry = logic.draw_pot(store, "game", "2026-12-02T00:00:00+00:00", rng=random.Random(1))
        self.assertEqual(status, "ok")
        self.assertIn(
            {"title": entry["title"], "text": entry["text"]}, logic.GAME_POT
        )

    def test_same_seed_draws_the_same_idea(self):
        first, _ = logic.draw_pot(fresh_store(), "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(7))
        second, _ = logic.draw_pot(fresh_store(), "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(7))
        self.assertEqual(first, second)

    def test_blocked_while_one_is_active(self):
        store = fresh_store()
        status, first = logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(2))
        self.assertEqual(status, "ok")
        status, second = logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(3))
        self.assertEqual(status, "active")
        self.assertEqual(second, first)
        # The other pot is not blocked by this one.
        status, _ = logic.draw_pot(store, "game", "2026-12-02T00:00:00+00:00", rng=random.Random(3))
        self.assertEqual(status, "ok")

    def test_no_repeats_until_the_pot_is_empty(self):
        store = fresh_store()
        rng = random.Random(42)
        seen = []
        for _ in range(50):
            status, entry = logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=rng)
            self.assertEqual(status, "ok")
            seen.append(entry["index"])
            complete_active(store, "photo")
        self.assertEqual(len(set(seen)), 50)
        self.assertEqual(sorted(seen), list(range(50)))
        self.assertEqual(len(store["photo"]["history"]), 50)
        self.assertEqual(store["photo"]["remaining"], [])

    def test_reshuffle_after_exhaustion(self):
        store = fresh_store()
        rng = random.Random(9)
        for _ in range(50):
            status, _ = logic.draw_pot(store, "game", "2026-12-02T00:00:00+00:00", rng=rng)
            self.assertEqual(status, "ok")
            complete_active(store, "game")
        # The 51st draw refills the pot and draws again.
        status, entry = logic.draw_pot(store, "game", "2026-12-02T00:00:00+00:00", rng=rng)
        self.assertEqual(status, "ok")
        self.assertIn({"title": entry["title"], "text": entry["text"]}, logic.GAME_POT)
        self.assertEqual(len(store["game"]["remaining"]), 49)

    def test_draw_refills_an_empty_remaining_list(self):
        store = fresh_store()
        store["photo"]["remaining"] = []
        status, entry = logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(4))
        self.assertEqual(status, "ok")
        self.assertIn({"title": entry["title"], "text": entry["text"]}, logic.PHOTO_POT)


class TestPotDone(unittest.TestCase):
    def test_one_person_done_alone_does_not_complete_it(self):
        store = fresh_store()
        logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        status, active = logic.mark_pot_done(store, "photo", ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
        self.assertEqual(status, "ok")
        self.assertIsNotNone(store["photo"]["active"])
        self.assertEqual(store["photo"]["history"], [])
        self.assertEqual(logic.pot_done_names(active), ["Elijah"])

    def test_same_person_twice_does_not_count_twice(self):
        store = fresh_store()
        logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        logic.mark_pot_done(store, "photo", ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
        status, _ = logic.mark_pot_done(store, "photo", ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
        self.assertEqual(status, "already")
        self.assertIsNotNone(store["photo"]["active"])

    def test_second_person_completes_it_and_frees_the_pot(self):
        store = fresh_store()
        _, drawn = logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        logic.mark_pot_done(store, "photo", ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
        status, finished = logic.mark_pot_done(store, "photo", AMINA, "Amina", "2026-12-02T01:00:00+00:00")
        self.assertEqual(status, "done")
        self.assertEqual(finished["title"], drawn["title"])
        self.assertEqual(finished["done_by_names"], ["Elijah", "Amina"])
        self.assertEqual(finished["completed_at"], "2026-12-02T01:00:00+00:00")
        self.assertIsNone(store["photo"]["active"])
        self.assertEqual(len(store["photo"]["history"]), 1)
        # The next draw works now.
        status, _ = logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(6))
        self.assertEqual(status, "ok")

    def test_mark_done_with_nothing_active(self):
        status, entry = logic.mark_pot_done(fresh_store(), "game", ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
        self.assertEqual(status, "none")
        self.assertIsNone(entry)

    def test_attach_and_find_by_message(self):
        store = fresh_store()
        logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        self.assertIsNone(logic.find_pot_by_message(store, 100, 200))
        self.assertTrue(logic.attach_pot_message(store, "photo", 100, 200))
        self.assertEqual(logic.find_pot_by_message(store, 100, 200), "photo")
        self.assertIsNone(logic.find_pot_by_message(store, 100, 201))
        self.assertIsNone(logic.find_pot_by_message(store, 101, 200))

    def test_attach_with_nothing_active(self):
        self.assertFalse(logic.attach_pot_message(fresh_store(), "photo", 100, 200))

    def test_reaction_and_reply_use_the_same_mark(self):
        # A ✅ reaction and a reply both call mark_pot_done: one marks
        # Elijah done, the other marks Amina done, and it completes.
        store = fresh_store()
        logic.draw_pot(store, "game", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        logic.attach_pot_message(store, "game", 100, 200)
        self.assertEqual(logic.find_pot_by_message(store, 100, 200), "game")
        status, _ = logic.mark_pot_done(store, "game", ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
        self.assertEqual(status, "ok")
        status, finished = logic.mark_pot_done(store, "game", AMINA, "Amina", "2026-12-02T00:00:00+00:00")
        self.assertEqual(status, "done")
        self.assertEqual(finished["done_by_names"], ["Elijah", "Amina"])


class TestPotStatus(unittest.TestCase):
    def test_no_challenge_yet(self):
        title, description = logic.pot_status_text(fresh_store(), "photo")
        self.assertEqual(title, "Photo pot")
        self.assertIn("No challenge yet", description)
        self.assertIn("Finished together: 0", description)

    def test_waiting_for_the_other_person(self):
        store = fresh_store()
        logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        _, description = logic.pot_status_text(store, "photo")
        self.assertIn("waiting for both of you", description)
        logic.mark_pot_done(store, "photo", ELIJAH, "Elijah", "2026-12-02T00:00:00+00:00")
        _, description = logic.pot_status_text(store, "photo")
        self.assertIn("Done: Elijah", description)
        self.assertIn("waiting for the other person", description)

    def test_finished_count_grows(self):
        store = fresh_store()
        logic.draw_pot(store, "photo", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        complete_active(store, "photo")
        _, description = logic.pot_status_text(store, "photo")
        self.assertIn("Finished together: 1", description)
        self.assertEqual(logic.pot_completed_count(store), 1)
        logic.draw_pot(store, "game", "2026-12-02T00:00:00+00:00", rng=random.Random(5))
        complete_active(store, "game")
        self.assertEqual(logic.pot_completed_count(store), 2)

    def test_format_entry(self):
        self.assertEqual(
            logic.format_pot_entry({"title": "Photo of a cat", "text": "photo a cat you saw"}),
            "Photo of a cat — photo a cat you saw",
        )
        self.assertEqual(logic.format_pot_entry(None), "")

    def test_backup_stats_counts_pots(self):
        stats = logic.backup_stats([], [], [], pot_done=3)
        self.assertEqual(stats["pots_done"], 3)
        stats = logic.backup_stats([], [], [])
        self.assertEqual(stats["pots_done"], 0)


if __name__ == "__main__":
    unittest.main()

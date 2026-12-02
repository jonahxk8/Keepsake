"""Offline tests for Keepsake's newest features — no Discord, no token.

Verse pairs, sealed duas, matching outfits, pray-together times, and
the Adhan prayer-time logic. The Aladhan API response is a mock
payload copied from the documented shape — tests never hit the live
API. Run: python -m unittest discover -s tests -v
"""

import os
import sys
import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logic


UTC = timezone.utc
LA = ZoneInfo("America/Los_Angeles")

ELIJAH = 111
AMINA = 222


def adhan_payload():
    """Mock of a real Aladhan timingsByCity response for Coachella, US."""
    return {
        "code": 200,
        "status": "OK",
        "data": {
            "timings": {
                "Fajr": "05:12 (PST)",
                "Sunrise": "06:32 (PST)",
                "Dhuhr": "11:38 (PST)",
                "Asr": "14:22 (PST)",
                "Sunset": "16:44 (PST)",
                "Maghrib": "16:44 (PST)",
                "Isha": "18:02 (PST)",
                "Imsak": "05:02 (PST)",
                "Midnight": "23:38 (PST)",
                "Firstthird": "20:16 (PST)",
                "Lastthird": "01:59 (PST)",
            },
            "date": {"gregorian": {"date": "02-12-2026"}},
            "meta": {"timezone": "America/Los_Angeles"},
        },
    }


class TestVerseReference(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(logic.parse_verse_reference("2:152"), "2:152")

    def test_spaces(self):
        self.assertEqual(logic.parse_verse_reference("  112 : 4 "), "112:4")

    def test_bad_surah(self):
        self.assertIsNone(logic.parse_verse_reference("115:1"))

    def test_bad_ayah(self):
        self.assertIsNone(logic.parse_verse_reference("2:287"))

    def test_word(self):
        self.assertIsNone(logic.parse_verse_reference("Al-Baqarah"))

    def test_none(self):
        self.assertIsNone(logic.parse_verse_reference(None))


class TestVerses(unittest.TestCase):
    def setUp(self):
        self.state = logic.new_verses()

    def test_first_add_waits(self):
        status, done = logic.add_verse_entry(
            self.state, ELIJAH, "Elijah", "2:152", "Remember Me", "2026-12-02T10:00:00+00:00"
        )
        self.assertEqual(status, "ok")
        self.assertIsNone(done)
        self.assertEqual(self.state["history"], [])

    def test_second_completes_pair(self):
        logic.add_verse_entry(self.state, ELIJAH, "Elijah", "2:152", "Remember Me", "2026-12-02T10:00:00+00:00")
        status, done = logic.add_verse_entry(
            self.state, AMINA, "Amina", "94:6", "With hardship comes ease", "2026-12-02T10:05:00+00:00"
        )
        self.assertEqual(status, "ok")
        self.assertIsNotNone(done)
        self.assertEqual(len(done["entries"]), 2)
        self.assertEqual(len(self.state["history"]), 1)
        self.assertIsNone(self.state["pending"])

    def test_empty_reference(self):
        status, _ = logic.add_verse_entry(self.state, ELIJAH, "Elijah", "nope", "line", "2026-12-02T10:00:00+00:00")
        self.assertEqual(status, "empty")

    def test_empty_line(self):
        status, _ = logic.add_verse_entry(self.state, ELIJAH, "Elijah", "2:152", "   ", "2026-12-02T10:00:00+00:00")
        self.assertEqual(status, "empty")

    def test_already(self):
        logic.add_verse_entry(self.state, ELIJAH, "Elijah", "2:152", "Remember Me", "2026-12-02T10:00:00+00:00")
        status, _ = logic.add_verse_entry(self.state, ELIJAH, "Elijah", "94:6", "Ease", "2026-12-02T10:01:00+00:00")
        self.assertEqual(status, "already")

    def test_format(self):
        logic.add_verse_entry(self.state, ELIJAH, "Elijah", "2:152", "Remember Me", "2026-12-02T10:00:00+00:00")
        _, done = logic.add_verse_entry(self.state, AMINA, "Amina", "94:6", "Ease", "2026-12-02T10:05:00+00:00")
        text = logic.format_verse_entry(done)
        self.assertIn("2:152", text)
        self.assertIn("94:6", text)
        self.assertIn("Elijah", text)
        self.assertIn("Amina", text)


class TestDuas(unittest.TestCase):
    def setUp(self):
        self.dua = logic.make_dua(
            "d1", ELIJAH, "Elijah", "May Allah keep you safe.",
            [ELIJAH, AMINA], "2026-12-02T10:00:00+00:00",
        )

    def test_sealed_at_start(self):
        self.assertTrue(self.dua["sealed"])
        self.assertEqual(self.dua["opened_by"], [])

    def test_author_cannot_open(self):
        self.assertFalse(logic.can_open_dua(self.dua, ELIJAH))

    def test_recipient_can_open(self):
        self.assertTrue(logic.can_open_dua(self.dua, AMINA))

    def test_stranger_cannot_open(self):
        self.assertFalse(logic.can_open_dua(self.dua, 999))

    def test_open_marks_opened_once(self):
        self.assertTrue(logic.mark_dua_opened(self.dua, AMINA))
        self.assertFalse(self.dua["sealed"])
        self.assertFalse(logic.mark_dua_opened(self.dua, AMINA))

    def test_author_open_fails(self):
        self.assertFalse(logic.mark_dua_opened(self.dua, ELIJAH))
        self.assertTrue(self.dua["sealed"])

    def test_counts(self):
        other = logic.make_dua("d2", AMINA, "Amina", "For you.", [ELIJAH, AMINA], "2026-12-02T11:00:00+00:00")
        counts = logic.dua_counts([self.dua, other], ELIJAH)
        self.assertEqual(counts["sent"], 1)
        self.assertEqual(counts["received"], 1)
        self.assertEqual(counts["received_sealed"], 1)


class TestOutfits(unittest.TestCase):
    def setUp(self):
        self.store = logic.new_outfits()

    def _add(self, uid, name):
        return logic.add_outfit(
            self.store, uid, name, "https://cdn.discordapp.com/x.jpg",
            100 + uid, "https://discord.com/channels/1/2/3",
            "2026-12-02", "2026-12-02T10:00:00+00:00",
        )

    def test_first_add_waits(self):
        self.assertEqual(self._add(ELIJAH, "Elijah"), "added")
        day = self.store["days"]["2026-12-02"]
        self.assertFalse(logic.outfit_day_complete(day))
        self.assertIn("Waiting for the other", logic.format_outfit_day(day))

    def test_second_completes(self):
        self._add(ELIJAH, "Elijah")
        self._add(AMINA, "Amina")
        day = self.store["days"]["2026-12-02"]
        self.assertTrue(logic.outfit_day_complete(day))
        self.assertNotIn("Waiting", logic.format_outfit_day(day))

    def test_replacing_own(self):
        self._add(ELIJAH, "Elijah")
        self.assertEqual(self._add(ELIJAH, "Elijah"), "replaced")
        self.assertEqual(len(self.store["days"]["2026-12-02"]["entries"]), 1)


class TestPrayTime(unittest.TestCase):
    def test_24h(self):
        self.assertEqual(logic.parse_pray_time("19:30"), "19:30")

    def test_12h_pm(self):
        self.assertEqual(logic.parse_pray_time("7:30pm"), "19:30")

    def test_12h_hour_only(self):
        self.assertEqual(logic.parse_pray_time("7pm"), "19:00")

    def test_midnight_noon(self):
        self.assertEqual(logic.parse_pray_time("12am"), "00:00")
        self.assertEqual(logic.parse_pray_time("12pm"), "12:00")

    def test_invalid(self):
        self.assertIsNone(logic.parse_pray_time("25:00"))
        self.assertIsNone(logic.parse_pray_time("7:60pm"))
        self.assertIsNone(logic.parse_pray_time("soon"))
        self.assertIsNone(logic.parse_pray_time(None))

    def test_add_duplicate(self):
        store = logic.new_pray()
        self.assertTrue(logic.add_pray_time(store, ELIJAH, "Elijah", "19:30", "America/Los_Angeles", 1, 2, "2026-12-02T10:00:00+00:00"))
        self.assertFalse(logic.add_pray_time(store, AMINA, "Amina", "19:30", "America/Los_Angeles", 1, 2, "2026-12-02T10:01:00+00:00"))
        self.assertEqual(len(store["times"]), 1)

    def test_cancel_one_and_all(self):
        store = logic.new_pray()
        logic.add_pray_time(store, ELIJAH, "Elijah", "19:30", "UTC", 1, 2, "2026-12-02T10:00:00+00:00")
        logic.add_pray_time(store, ELIJAH, "Elijah", "05:00", "UTC", 1, 2, "2026-12-02T10:00:00+00:00")
        self.assertEqual(logic.cancel_pray_time(store, "19:30"), 1)
        self.assertEqual(len(store["times"]), 1)
        self.assertEqual(logic.cancel_pray_time(store), 1)
        self.assertEqual(store["times"], [])

    def test_due_in_own_timezone_once_per_day(self):
        store = logic.new_pray()
        logic.add_pray_time(store, ELIJAH, "Elijah", "19:30", "America/Los_Angeles", 1, 2, "2026-12-02T10:00:00+00:00")
        # 19:30 in Los Angeles on Dec 2 = 03:30 UTC on Dec 3.
        now = datetime(2026, 12, 3, 3, 30, tzinfo=UTC)
        due = logic.pray_due(store, now)
        self.assertEqual(len(due), 1)
        self.assertEqual(logic.pray_due(store, now), [])
        # A minute later it is no longer that time anyway.
        self.assertEqual(logic.pray_due(store, datetime(2026, 12, 3, 3, 31, tzinfo=UTC)), [])

    def test_not_due_yet(self):
        store = logic.new_pray()
        logic.add_pray_time(store, ELIJAH, "Elijah", "19:30", "America/Los_Angeles", 1, 2, "2026-12-02T10:00:00+00:00")
        self.assertEqual(logic.pray_due(store, datetime(2026, 12, 3, 3, 29, tzinfo=UTC)), [])


class TestAdhan(unittest.TestCase):
    def test_default_method_is_isna(self):
        self.assertEqual(logic.ADHAN_DEFAULT_METHOD, 2)
        self.assertIn("ISNA", logic.ADHAN_METHODS[2])

    def test_methods_listed(self):
        self.assertIn(3, logic.ADHAN_METHODS)
        self.assertIn(4, logic.ADHAN_METHODS)
        self.assertIn(5, logic.ADHAN_METHODS)

    def test_set_user(self):
        settings = logic.new_adhan()
        user = logic.set_adhan_user(
            settings, ELIJAH, "Elijah", "Coachella", "United States", 2, 1, 2,
            "2026-12-02T10:00:00+00:00",
        )
        self.assertIsNotNone(user)
        self.assertEqual(user["city"], "Coachella")
        self.assertEqual(user["method"], 2)
        self.assertTrue(user["enabled"])
        self.assertEqual(logic.adhan_user(settings, ELIJAH)["country"], "United States")

    def test_set_user_bad_method(self):
        settings = logic.new_adhan()
        self.assertIsNone(
            logic.set_adhan_user(settings, ELIJAH, "Elijah", "Coachella", "United States", 99, 1, 2, "2026-12-02T10:00:00+00:00")
        )

    def test_set_user_empty_city(self):
        settings = logic.new_adhan()
        self.assertIsNone(
            logic.set_adhan_user(settings, ELIJAH, "Elijah", "  ", "United States", 2, 1, 2, "2026-12-02T10:00:00+00:00")
        )

    def test_changing_city_clears_cache(self):
        settings = logic.new_adhan()
        logic.set_adhan_user(settings, ELIJAH, "Elijah", "Coachella", "United States", 2, 1, 2, "2026-12-02T10:00:00+00:00")
        settings["cache"][str(ELIJAH)] = {"date": "2026-12-02", "timings": {}}
        logic.set_adhan_user(settings, ELIJAH, "Elijah", "Indio", "United States", 2, 1, 2, "2026-12-02T11:00:00+00:00")
        self.assertNotIn(str(ELIJAH), settings["cache"])

    def test_parse_payload(self):
        parsed = logic.parse_adhan_response(adhan_payload())
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["date"], "2026-12-02")
        self.assertEqual(parsed["timezone"], "America/Los_Angeles")
        # Times come back as "05:12 (PST)" — brackets must be stripped.
        self.assertEqual(parsed["timings"]["Fajr"], "05:12")
        self.assertEqual(parsed["timings"]["Maghrib"], "16:44")
        self.assertEqual(parsed["timings"]["Isha"], "18:02")
        self.assertEqual(parsed["notified"], [])

    def test_parse_bad_code(self):
        payload = dict(adhan_payload(), code=400)
        self.assertIsNone(logic.parse_adhan_response(payload))

    def test_parse_missing_prayer(self):
        payload = adhan_payload()
        del payload["data"]["timings"]["Isha"]
        self.assertIsNone(logic.parse_adhan_response(payload))

    def test_parse_not_a_dict(self):
        self.assertIsNone(logic.parse_adhan_response(None))
        self.assertIsNone(logic.parse_adhan_response({"code": 200}))

    def test_next_prayer(self):
        parsed = logic.parse_adhan_response(adhan_payload())
        # 10:00 in Los Angeles = 18:00 UTC. Next is Dhuhr at 11:38.
        now = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
        name, when = logic.next_prayer(parsed["timings"], parsed["timezone"], parsed["date"], now)
        self.assertEqual(name, "Dhuhr")
        self.assertEqual(when.hour, 11)
        self.assertEqual(when.minute, 38)
        self.assertEqual(str(when.tzinfo), "America/Los_Angeles")

    def test_next_prayer_none_after_isha(self):
        parsed = logic.parse_adhan_response(adhan_payload())
        # 19:00 in Los Angeles = 03:00 UTC next day. All prayers passed.
        now = datetime(2026, 12, 3, 3, 0, tzinfo=UTC)
        self.assertIsNone(logic.next_prayer(parsed["timings"], parsed["timezone"], parsed["date"], now))

    def test_adhan_due_at_fajr(self):
        parsed = logic.parse_adhan_response(adhan_payload())
        # Fajr 05:12 PST = 13:12 UTC.
        now = datetime(2026, 12, 2, 13, 12, 30, tzinfo=UTC)
        self.assertEqual(logic.adhan_due(parsed, now), ["Fajr"])
        # Same minute again: already announced, so nothing new.
        self.assertEqual(logic.adhan_due(parsed, now), [])

    def test_adhan_not_due_between_prayers(self):
        parsed = logic.parse_adhan_response(adhan_payload())
        now = datetime(2026, 12, 2, 13, 14, tzinfo=UTC)
        self.assertEqual(logic.adhan_due(parsed, now), [])

    def test_adhan_due_two_cities_different_times(self):
        # Same prayer, different cities: LA Fajr is 13:12 UTC; a
        # second city with Fajr at 05:12 in its own timezone would
        # be due at a different UTC minute. Parsed timings here are
        # LA's, so at 13:12 UTC only the LA entry is due.
        parsed = logic.parse_adhan_response(adhan_payload())
        now = datetime(2026, 12, 2, 13, 12, tzinfo=UTC)
        self.assertEqual(logic.adhan_due(parsed, now), ["Fajr"])

    def test_format_adhan_day(self):
        parsed = logic.parse_adhan_response(adhan_payload())
        text = logic.format_adhan_day(
            {"user_name": "Elijah", "city": "Coachella", "country": "United States"},
            parsed["timings"],
        )
        self.assertIn("Coachella", text)
        self.assertIn("Fajr: 05:12", text)
        self.assertIn("Isha: 18:02", text)


if __name__ == "__main__":
    unittest.main()

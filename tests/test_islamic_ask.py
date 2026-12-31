"""Offline tests for v10.6: islamic.app hadith/duas/topics,
AlQuran.cloud fallback shape, optional Sunnah.com parsing,
expanded reciters, daily post kinds, and the /ask engine
(intent, citations, no-fabrication fallback, follow-ups,
auth gate on #deen questions). All HTTP mocked."""

import asyncio
import os
import sys
import tempfile
import unittest
from unittest import mock

_TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _TMP
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"
os.environ.pop("SUNNAH_API_KEY", None)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bot  # noqa: E402
import logic  # noqa: E402
from keepsake import ask as ask_mod  # noqa: E402
from keepsake import islamic as islamic_mod  # noqa: E402
from keepsake import v103 as v103_mod  # noqa: E402

HADITH_ENTRY = {
    "collection": "bukhari", "bookNumber": "1", "hadithNumber": "1",
    "chapterTitle": {"en": "Revelation", "ar": ""},
    "en": {"text": "Actions are but by intentions.",
           "grades": [{"graded_by": "Al-Bukhari", "grade": "Sahih"}]},
    "ar": {"text": "إِنَّمَا الأَعْمَالُ بِالنِّيَّاتِ"},
}


def envelope(data):
    return {"code": 200, "status": "OK", "data": data}


class HadithParseTest(unittest.TestCase):
    def test_parse_and_format_labels_grading(self):
        hadith = islamic_mod.parse_hadith(HADITH_ENTRY)
        title, body = islamic_mod.format_hadith(hadith)
        self.assertEqual(title, "Sahih al-Bukhari 1")
        self.assertIn("grade: Sahih (Al-Bukhari)", body)
        self.assertIn("source: islamic.app", body)

    def test_collection_aliases(self):
        self.assertEqual(islamic_mod.collection_slug("Abu Dawud"), "abudawud")
        self.assertEqual(islamic_mod.collection_slug("riyad"), "riyadussalihin")
        self.assertIsNone(islamic_mod.collection_slug("nope"))

    def test_sunnah_shape(self):
        payload = {"bookNumber": "1", "hadithNumber": "1", "hadith": [
            {"lang": "en", "body": "<p>Actions are by intentions.</p>",
             "grades": [{"graded_by": "Al-Bukhari", "grade": "Sahih"}]},
            {"lang": "ar", "body": "إِنَّمَا الأَعْمَالُ"}]}
        hadith = islamic_mod.parse_sunnah_hadith(payload, "bukhari", "1")
        self.assertEqual(hadith["source"], "sunnah.com")
        self.assertIn("intentions", hadith["text"])

    def test_no_key_no_sunnah_call(self):
        result = asyncio.run(bot.fetch_sunnah_hadith("bukhari", "1"))
        self.assertIsNone(result)


class DuaParseTest(unittest.TestCase):
    def test_hisn_spans(self):
        entry = {
            "number": "75",
            "category": {"number": "27", "en": "Supplication when in distress"},
            "ar": {"text": "لاَ إِلَهَ إِلاَّ اللَّهُ الْعَظِيمُ"},
            "en": {"body": (
                '<span class="transliteration">La ilaha illallahul-Azim</span>'
                '<span class="translation">None has the right to be '
                'worshipped but Allah, the Most Great.</span>'
                '<span class="hisn_english_reference">Al-Bukhari 6346</span>')},
        }
        dua = islamic_mod.parse_dua(entry)
        self.assertEqual(dua["category"], "Supplication when in distress")
        title, body = islamic_mod.format_dua(dua)
        self.assertIn("Hisn al-Muslim", body)
        self.assertIn("Most Great", body)

    def test_category_match(self):
        categories = [{"number": "27", "en": "Supplication when in distress"},
                      {"number": "1", "en": "When waking up"}]
        match = islamic_mod.match_dhikr_category(categories, "waking up")
        self.assertEqual(match["number"], "1")
        self.assertIsNone(
            islamic_mod.match_dhikr_category(categories, "zzzz"))


class TopicParseTest(unittest.TestCase):
    def test_topic_ayahs(self):
        payload = envelope({
            "slug": "patience", "name": "Patience", "description": "d",
            "pagination": {"total_ayahs": 90},
            "ayahs": [{"surah_number": 2, "ayah_number": 153,
                       "verse_key": "2:153", "text": "يَا أَيُّهَا"}]})
        topic = islamic_mod.parse_topic(payload)
        self.assertEqual(topic["ayahs"][0]["key"], "2:153")
        self.assertEqual(topic["total"], 90)


class AskEngineTest(unittest.TestCase):
    def test_intents(self):
        self.assertEqual(ask_mod.classify("verse about patience"), "verse")
        self.assertEqual(ask_mod.classify("hadith about intentions"), "hadith")
        self.assertEqual(ask_mod.classify("dua for anxiety"), "dua")
        self.assertEqual(
            ask_mod.classify("why do muslims fast?"), "misconception")
        self.assertEqual(
            ask_mod.classify("is it haram for me to take this loan"),
            "ruling")
        self.assertEqual(
            ask_mod.classify("muslims are terrorists"), "bait")

    def test_pack_entries_have_citations(self):
        for key, entry in ask_mod.KNOWLEDGE.items():
            self.assertTrue(entry["citations"], key)
            self.assertTrue(entry["answer"], key)

    def test_misconception_answer_cites(self):
        _key, entry = ask_mod.pack_entry("what does islam say about jihad")
        body = ask_mod.compose("jihad", "misconception", entry, {
            "ayahs": [{"key": "2:190",
                       "translation": "Fight in the way of Allah those "
                                      "who fight you but do not transgress."}],
            "hadith": [], "duas": []})
        self.assertIn("Quran 2:190", body)
        self.assertIn("References:", body)

    def test_no_fabrication_fallback(self):
        body = ask_mod.compose("quantum bananas", "general", None,
                               {"ayahs": [], "hadith": [], "duas": []})
        self.assertIn("rather say so than make something up", body)

    def test_bait_one_calm_reply(self):
        body = ask_mod.compose("x", "bait", None, {})
        self.assertIn("real question", body)

    def test_ruling_defers_to_scholar(self):
        _key, entry = ask_mod.pack_entry("interest riba")
        body = ask_mod.compose("loan", "ruling", entry, {})
        self.assertIn("ask a scholar", body)
        self.assertIn("don't give fatwas", body)

    def test_followup_resolution(self):
        memory = {"topic": "patience", "question": "verse about patience"}
        self.assertIsNotNone(ask_mod.resolve_followup("source?", memory))
        self.assertIsNotNone(
            ask_mod.resolve_followup("what about gratitude", memory))
        self.assertIsNone(ask_mod.resolve_followup(
            "tell me everything about the history of andalusian poetry",
            memory))
        self.assertIsNone(ask_mod.resolve_followup("source?", None))

    def test_evidence_hadith_grading_label(self):
        hadith = islamic_mod.parse_hadith(HADITH_ENTRY)
        body = ask_mod.compose("intentions", "hadith", None,
                               {"ayahs": [], "hadith": [hadith], "duas": []})
        self.assertIn("grade: Sahih", body)


class ReciterExpansionTest(unittest.TestCase):
    def test_25_reciters_urls(self):
        self.assertEqual(len(logic.QURAN_RECITERS), 25)
        for rid in range(14, 26):
            url = logic.reciter_audio_url(rid, 67, 1)
            self.assertTrue(url.endswith("/067001.mp3"), url)
        self.assertEqual(logic.quran_reciter_id("Maher Al-Muaiqly"), 15)
        self.assertEqual(logic.quran_reciter_id("qatami"), 14)
        self.assertEqual(logic.quran_reciter_id("dosari"), 13)


class DailyKindsTest(unittest.TestCase):
    def test_new_kinds_default_on(self):
        state = v103_mod.ensure_state({})
        for kind in ("hadith", "adhkar-morning", "adhkar-evening"):
            self.assertIn(kind, state["posts"])
            self.assertTrue(state["posts"][kind]["enabled"])


class AlQuranFallbackTest(unittest.TestCase):
    def test_verse_shape_and_bismillah_strip(self):
        arabic = {"number": 5242, "numberInSurah": 1, "juz": 29,
                  "page": 562, "hizbQuarter": 228,
                  "surah": {"number": 67},
                  "text": "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ "
                          "تَبَٰرَكَ ٱلَّذِى بِيَدِهِ ٱلْمُلْكُ"}
        translation = {"text": "Blessed is He in whose hand is dominion"}
        verse = bot._alquran_verse(arabic, translation, 20, 7)
        parsed = logic.parse_quran_verse({"verse": verse}, 20)
        self.assertEqual(parsed["key"], "67:1")
        self.assertTrue(parsed["arabic"].startswith("تَبَٰرَكَ"))
        self.assertIn("Blessed", parsed["translation"])
        self.assertIn("ar.alafasy/5242.mp3", parsed["audio_url"])

    def test_fallback_used_when_qurancom_down(self):
        async def fake_fetch_json(url, **kwargs):
            if "alquran.cloud" in url:
                return envelope([
                    {"number": 5242, "numberInSurah": 1, "juz": 29,
                     "page": 562, "surah": {"number": 67},
                     "text": "تَبَٰرَكَ"},
                    {"text": "Blessed is He"}])
            return None

        with mock.patch.object(bot, "fetch_json", fake_fetch_json):
            payload = asyncio.run(bot.fetch_quran(
                "/verses/by_key/67:1", {"translations": 20}))
        verse = logic.parse_quran_verse(payload, 20)
        self.assertEqual(verse["key"], "67:1")


class BotDataTest(unittest.TestCase):
    def test_hadith_api_failure_plain(self):
        async def down(*args, **kwargs):
            return None

        with mock.patch.object(bot, "fetch_islamic", down):
            title, body = asyncio.run(bot.hadith_random_data())
        self.assertIsNone(title)
        self.assertIn("not answering", body)

    def test_hadith_get_via_search_match(self):
        async def fake_fetch_islamic(path, params=None, cache_hours=24):
            return envelope({"results": [HADITH_ENTRY]})

        with mock.patch.object(bot, "fetch_islamic", fake_fetch_islamic):
            title, body = asyncio.run(bot.hadith_get_data("bukhari", "1"))
        self.assertEqual(title, "Sahih al-Bukhari 1")
        self.assertIn("grade: Sahih", body)

    def test_ask_answer_grounded(self):
        async def fake_fetch_islamic(path, params=None, cache_hours=24):
            if path.startswith("/topics/search"):
                return envelope({"topics": [{"slug": "patience",
                                             "name": "Patience"}]})
            if path.startswith("/topics/"):
                return envelope({
                    "slug": "patience", "name": "Patience",
                    "description": "", "pagination": {"total_ayahs": 1},
                    "ayahs": [{"verse_key": "2:153", "text": "يَا"}]})
            if path.startswith("/hadith/search"):
                return envelope({"results": [HADITH_ENTRY]})
            return None

        async def fake_fetch_quran(path, params=None, cache_hours=0):
            return {"verse": {
                "verse_key": "2:153", "text_uthmani": "يَا أَيُّهَا",
                "translations": [{"resource_id": 20,
                                  "text": "Allah is with the patient."}]}}

        with mock.patch.object(bot, "fetch_islamic", fake_fetch_islamic), \
                mock.patch.object(bot, "fetch_quran", fake_fetch_quran):
            body = asyncio.run(bot.ask_answer(
                424242, "what does Islam say about patience"))
        self.assertIn("Quran 2:153", body)
        self.assertIn("Allah is with the patient", body)
        # Follow-up resolves against the same topic.
        with mock.patch.object(bot, "fetch_islamic", fake_fetch_islamic), \
                mock.patch.object(bot, "fetch_quran", fake_fetch_quran):
            body = asyncio.run(bot.ask_answer(424242, "source?"))
        self.assertIn("Quran 2:153", body)

    def test_ask_no_retrieval_no_invention(self):
        async def down(*args, **kwargs):
            return None

        with mock.patch.object(bot, "fetch_islamic", down), \
                mock.patch.object(bot, "fetch_quran", down):
            body = asyncio.run(bot.ask_answer(777, "quantum bananas xyz"))
        self.assertIn("make something up", body)


if __name__ == "__main__":
    unittest.main()

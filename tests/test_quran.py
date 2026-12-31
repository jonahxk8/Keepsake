"""Offline tests for Keepsake's Quran.com integration — no Discord, no token.

Every mocked payload below is copied from the shape of a real
Quran.com API v4 response, fetched live on 2026-12-02:
  - /verses/by_key/2:152 (translations 20 + 57, audio, text_uthmani)
  - /verses/by_chapter/36 (page 1, per_page 5)
  - /verses/by_juz/1 (page 1, per_page 3)
  - /search?q=mercy (size 3)
  - /verses/random
  - /chapters/36/info
  - /verses/by_key/2:152?words=true
Tests never hit the live API. Run: python -m unittest discover -s tests -v
"""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logic


def verse_2_152_payload():
    """Real shape of /verses/by_key/2:152 with translations 20, 57
    and audio=1 (AbdulBaset Mujawwad)."""
    return {
        "verse": {
            "id": 159,
            "verse_number": 152,
            "verse_key": "2:152",
            "hizb_number": 3,
            "rub_el_hizb_number": 9,
            "ruku_number": 19,
            "manzil_number": 1,
            "sajdah_number": None,
            "text_uthmani": "فَٱذْكُرُونِىٓ أَذْكُرْكُمْ وَٱشْكُرُوا۟ لِى وَلَا تَكْفُرُونِ",
            "page_number": 23,
            "juz_number": 2,
            "audio": {
                "url": "AbdulBaset/Mujawwad/mp3/002152.mp3",
                "segments": [[0, 1, 1050, 3930]],
            },
            "translations": [
                {
                    "id": 97508,
                    "resource_id": 20,
                    "text": "So remember Me; I will remember you. And be grateful to Me and do not deny Me.",
                },
                {
                    "id": 331731,
                    "resource_id": 57,
                    "text": "Fathkuroonee athkurkum wash kuroo lee wala takfuroon",
                },
            ],
        }
    }


def by_chapter_36_payload():
    """Real shape of /verses/by_chapter/36, page 1, per_page 5."""
    return {
        "verses": [
            {
                "id": 3706,
                "verse_number": 1,
                "verse_key": "36:1",
                "text_uthmani": "يسٓ",
                "page_number": 440,
                "juz_number": 22,
                "translations": [
                    {"id": 99066, "resource_id": 20, "text": "Yā, Seen."},
                    {"id": 330217, "resource_id": 57, "text": "Ya-seen"},
                ],
            },
            {
                "id": 3707,
                "verse_number": 2,
                "verse_key": "36:2",
                "text_uthmani": "وَٱلْقُرْءَانِ ٱلْحَكِيمِ",
                "page_number": 440,
                "juz_number": 22,
                "translations": [
                    {"id": 99078, "resource_id": 20, "text": "By the wise Qur’ān,"},
                    {"id": 333071, "resource_id": 57, "text": "Walqur-ani alhakeem"},
                ],
            },
            {
                "id": 3708,
                "verse_number": 3,
                "verse_key": "36:3",
                "text_uthmani": "إِنَّكَ لَمِنَ ٱلْمُرْسَلِينَ",
                "page_number": 440,
                "juz_number": 22,
                "translations": [
                    {"id": 99090, "resource_id": 20, "text": "Indeed you are from among the messengers,"},
                    {"id": 330194, "resource_id": 57, "text": "Innaka lamina almursaleen"},
                ],
            },
            {
                "id": 3709,
                "verse_number": 4,
                "verse_key": "36:4",
                "text_uthmani": "عَلَىٰ صِرَٰطٍ مُّسْتَقِيمٍ",
                "page_number": 440,
                "juz_number": 22,
                "translations": [
                    {"id": 99102, "resource_id": 20, "text": "On a straight path."},
                    {"id": 330181, "resource_id": 57, "text": "AAala siratin mustaqeem"},
                ],
            },
            {
                "id": 3710,
                "verse_number": 5,
                "verse_key": "36:5",
                "text_uthmani": "تَنزِيلَ ٱلْعَزِيزِ ٱلرَّحِيمِ",
                "page_number": 440,
                "juz_number": 22,
                "translations": [
                    {"id": 99058, "resource_id": 20, "text": "[This is] a revelation of the Exalted in Might, the Merciful,"},
                    {"id": 330169, "resource_id": 57, "text": "Tanzeela alAAazeezi arraheem"},
                ],
            },
        ],
        "pagination": {
            "per_page": 5,
            "current_page": 1,
            "next_page": 2,
            "total_pages": 17,
            "total_records": 83,
        },
    }


def search_mercy_payload():
    """Real shape of /search?q=mercy, size 3 (first result only)."""
    return {
        "search": {
            "query": "mercy",
            "total_results": 2156,
            "current_page": 1,
            "total_pages": 719,
            "results": [
                {
                    "verse_key": "7:151",
                    "verse_id": 1105,
                    "text": "قَالَ رَبِّ ٱغْفِرْ لِى وَلِأَخِى وَأَدْخِلْنَا فِى رَحْمَتِكَ",
                    "translations": [
                        {
                            "text": "He said: My Lord! Have *mercy* on me and on my brother.",
                            "resource_id": 19,
                            "name": "M. Pickthall",
                            "language_name": "english",
                        },
                        {
                            "text": "Moses said, ‘My Lord, forgive me and my brother and enter us into Your *mercy*.’",
                            "resource_id": 85,
                            "name": "M.A.S. Abdel Haleem",
                            "language_name": "english",
                        },
                    ],
                }
            ],
        }
    }


def chapter_info_36_payload():
    """Real shape of /chapters/36/info (trimmed)."""
    return {
        "chapter_info": {
            "id": 36,
            "chapter_id": 36,
            "language_name": "english",
            "short_text": "The Surah takes its name from the two letters of the alphabet with which it begins.",
            "source": "Sayyid Abul Ala Maududi - Tafhim al-Qur'an",
            "text": "## Name\n\nThe Surah takes its name from the two letters of the alphabet with which it begins.\n\n## Period of Revelation\n\nIt was sent down during the last stage of the middle Makkan period.\n",
        }
    }


def words_2_152_payload():
    """Real shape of /verses/by_key/2:152?words=true (trimmed)."""
    return {
        "verse": {
            "id": 159,
            "verse_key": "2:152",
            "words": [
                {
                    "id": 80663,
                    "position": 1,
                    "audio_url": "wbw/002_152_001.mp3",
                    "char_type_name": "word",
                    "text_uthmani": "فَٱذْكُرُونِىٓ",
                    "translation": {"text": "So remember Me", "language_name": "english"},
                    "transliteration": {"text": "fa-udh'kurūnī", "language_name": "english"},
                },
                {
                    "id": 80664,
                    "position": 2,
                    "audio_url": "wbw/002_152_002.mp3",
                    "char_type_name": "word",
                    "text_uthmani": "أَذْكُرْكُمْ",
                    "translation": {"text": "I will remember you", "language_name": "english"},
                    "transliteration": {"text": "adhkur'kum", "language_name": "english"},
                },
                {
                    "id": 80669,
                    "position": 7,
                    "audio_url": None,
                    "char_type_name": "end",
                    "text_uthmani": "١٥٢",
                    "translation": {"text": "(152)", "language_name": "english"},
                    "transliteration": {"text": None, "language_name": "english"},
                },
            ],
        }
    }


class TestSurahTable(unittest.TestCase):
    def test_114_surahs_6236_verses(self):
        self.assertEqual(len(logic.SURAH_INFO), 114)
        self.assertEqual([r["id"] for r in logic.SURAH_INFO], list(range(1, 115)))
        self.assertEqual(logic.QURAN_TOTAL_VERSES, 6236)
        for row in logic.SURAH_INFO:
            self.assertTrue(row["name_simple"])
            self.assertTrue(row["name_arabic"])
            self.assertGreater(row["verses_count"], 0)
            self.assertIn(row["revelation_place"], ("makkah", "madinah"))


class TestChapterLookup(unittest.TestCase):
    def test_by_number(self):
        self.assertEqual(logic.quran_chapter_by_number(1)["name_simple"], "Al-Fatihah")
        self.assertEqual(logic.quran_chapter_by_number(114)["name_simple"], "An-Nas")
        self.assertIsNone(logic.quran_chapter_by_number(0))
        self.assertIsNone(logic.quran_chapter_by_number(115))
        self.assertIsNone(logic.quran_chapter_by_number(None))

    def test_by_name(self):
        self.assertEqual(logic.quran_chapter_by_name("36")["name_simple"], "Ya-Sin")
        self.assertEqual(logic.quran_chapter_by_name("surah 36")["name_simple"], "Ya-Sin")
        self.assertEqual(logic.quran_chapter_by_name("Ya-Sin")["id"], 36)
        self.assertEqual(logic.quran_chapter_by_name("yasin")["id"], 36)
        self.assertEqual(logic.quran_chapter_by_name("Baqarah")["id"], 2)
        self.assertEqual(logic.quran_chapter_by_name("Al-Baqarah")["id"], 2)
        self.assertEqual(logic.quran_chapter_by_name("The Cow")["id"], 2)
        self.assertEqual(logic.quran_chapter_by_name("Al-Ikhlas")["id"], 112)
        self.assertEqual(logic.quran_chapter_by_name("An-Nas")["id"], 114)
        self.assertIsNone(logic.quran_chapter_by_name("nope"))
        self.assertIsNone(logic.quran_chapter_by_name(""))
        self.assertIsNone(logic.quran_chapter_by_name(None))


class TestVerseReference(unittest.TestCase):
    def test_validate(self):
        key, error = logic.quran_validate_ref("2:152")
        self.assertEqual(key, "2:152")
        self.assertIsNone(error)
        key, error = logic.quran_validate_ref(" 2 : 152 ")
        self.assertEqual(key, "2:152")
        key, error = logic.quran_validate_ref("1:8")
        self.assertIsNone(key)
        self.assertIn("7 verses", error)
        key, error = logic.quran_validate_ref("112:5")
        self.assertIsNone(key)
        self.assertIn("4 verses", error)
        for bad in ("abc", "115:1", "2:0", "2:287", "", None):
            key, error = logic.quran_validate_ref(bad)
            self.assertIsNone(key, bad)
            self.assertTrue(error, bad)


class TestIndexMapping(unittest.TestCase):
    def test_roundtrip(self):
        self.assertEqual(logic.quran_key_to_index("1:1"), 0)
        self.assertEqual(logic.quran_key_to_index("114:6"), 6235)
        self.assertEqual(logic.quran_key_to_index("2:152"), 158)
        self.assertEqual(logic.quran_index_to_key(0), "1:1")
        self.assertEqual(logic.quran_index_to_key(6235), "114:6")
        self.assertEqual(logic.quran_index_to_key(158), "2:152")
        self.assertIsNone(logic.quran_index_to_key(6236))
        self.assertIsNone(logic.quran_index_to_key(-1))
        self.assertIsNone(logic.quran_key_to_index("1:8"))
        self.assertIsNone(logic.quran_key_to_index("nope"))


class TestDailyAndRandom(unittest.TestCase):
    def test_daily_deterministic(self):
        key = logic.quran_daily_key("2026-12-02")
        self.assertEqual(key, "39:47")
        self.assertEqual(logic.quran_daily_key("2026-12-02"), key)
        other = logic.quran_daily_key("2026-12-03")
        self.assertIsNotNone(other)
        self.assertNotEqual(other, key)

    def test_random_seeded(self):
        first = logic.quran_random_key(random.Random(1))
        second = logic.quran_random_key(random.Random(1))
        self.assertEqual(first, second)
        self.assertIsNotNone(logic.quran_validate_ref(first)[0])


class TestParseVerse(unittest.TestCase):
    def test_full_payload(self):
        verse = logic.parse_quran_verse(verse_2_152_payload(), 20)
        self.assertEqual(verse["key"], "2:152")
        self.assertEqual(verse["surah"], 2)
        self.assertEqual(verse["ayah"], 152)
        self.assertTrue(verse["arabic"].startswith("فَٱذْكُرُونِىٓ"))
        self.assertEqual(
            verse["translation"],
            "So remember Me; I will remember you. And be grateful to Me and do not deny Me.",
        )
        self.assertTrue(verse["transliteration"].startswith("Fathkuroonee"))
        self.assertEqual(verse["juz"], 2)
        self.assertEqual(verse["page"], 23)
        self.assertEqual(
            verse["audio_url"],
            "https://verses.quran.com/AbdulBaset/Mujawwad/mp3/002152.mp3",
        )

    def test_translation_falls_back(self):
        payload = {
            "verse": {
                "verse_key": "2:152",
                "text_uthmani": "فَٱذْكُرُونِىٓ",
                "translations": [
                    {"resource_id": 19, "text": "So remember Me."},
                ],
            }
        }
        verse = logic.parse_quran_verse(payload, 20)
        self.assertEqual(verse["translation"], "So remember Me.")

    def test_bad_payloads(self):
        self.assertIsNone(logic.parse_quran_verse(None))
        self.assertIsNone(logic.parse_quran_verse({}))
        self.assertIsNone(logic.parse_quran_verse({"verse": {}}))
        self.assertIsNone(logic.parse_quran_verse({"verse": {"verse_key": "nope"}}))


class TestParseVersesList(unittest.TestCase):
    def test_by_chapter(self):
        verses, pagination = logic.parse_quran_verses(by_chapter_36_payload(), 20)
        self.assertEqual(len(verses), 5)
        self.assertEqual(verses[0]["key"], "36:1")
        self.assertEqual(verses[0]["translation"], "Yā, Seen.")
        self.assertEqual(verses[0]["transliteration"], "Ya-seen")
        self.assertEqual(pagination["total_pages"], 17)
        self.assertEqual(pagination["total_records"], 83)

    def test_empty(self):
        verses, pagination = logic.parse_quran_verses({"verses": []}, 20)
        self.assertEqual(verses, [])
        self.assertIsNone(pagination)
        verses, pagination = logic.parse_quran_verses(None, 20)
        self.assertEqual(verses, [])


class TestParseSearch(unittest.TestCase):
    def test_mercy(self):
        results, total = logic.parse_quran_search(search_mercy_payload())
        self.assertEqual(total, 2156)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["key"], "7:151")
        self.assertNotIn("*", results[0]["translation"])
        self.assertIn("mercy", results[0]["translation"])
        self.assertEqual(results[0]["translation_name"], "M. Pickthall")

    def test_empty(self):
        results, total = logic.parse_quran_search(None)
        self.assertEqual((results, total), ([], 0))
        results, total = logic.parse_quran_search({"search": {"results": [], "total_results": 0}})
        self.assertEqual((results, total), ([], 0))


class TestParseChapterInfo(unittest.TestCase):
    def test_info(self):
        info = logic.parse_quran_chapter_info(chapter_info_36_payload())
        self.assertEqual(info["id"], 36)
        self.assertIn("two letters", info["short_text"])
        self.assertNotIn("##", info["text"])
        self.assertIn("Makkan period", info["text"])
        self.assertIn("Maududi", info["source"])
        self.assertIsNone(logic.parse_quran_chapter_info(None))
        self.assertIsNone(logic.parse_quran_chapter_info({}))


class TestParseTafsir(unittest.TestCase):
    def test_old_shape(self):
        text = logic.parse_quran_tafsir(
            {"tafsir": {"resource_id": 169, "text": "<p>Allah reminds His servants.</p>"}}, 169
        )
        self.assertEqual(text, "Allah reminds His servants.")

    def test_verse_tafsirs_shape_prefers_match(self):
        payload = {
            "verse": {
                "verse_key": "2:152",
                "tafsirs": [
                    {"resource_id": 168, "text": "Maarif text here."},
                    {"resource_id": 169, "text": "Ibn Kathir text here."},
                ],
            }
        }
        self.assertEqual(logic.parse_quran_tafsir(payload, 169), "Ibn Kathir text here.")
        self.assertEqual(logic.parse_quran_tafsir(payload, 168), "Maarif text here.")

    def test_none_when_no_text(self):
        self.assertIsNone(logic.parse_quran_tafsir(None, 169))
        self.assertIsNone(logic.parse_quran_tafsir({}, 169))
        self.assertIsNone(logic.parse_quran_tafsir({"verse": {"tafsirs": []}}, 169))

    def test_truncates(self):
        long_text = "word " * 500
        text = logic.parse_quran_tafsir({"tafsir": {"text": long_text}}, 169)
        self.assertLessEqual(len(text), 1501)
        self.assertTrue(text.endswith("…"))


class TestTextCleaning(unittest.TestCase):
    def test_clean_translation(self):
        self.assertEqual(
            logic.clean_translation("<p>So remember Me;<sup>1</sup> I will remember you.</p>"),
            "So remember Me; I will remember you.",
        )
        self.assertEqual(logic.clean_translation("  two   spaces  "), "two spaces")
        self.assertEqual(logic.clean_translation(None), "")

    def test_strip_html_entities(self):
        self.assertEqual(logic.strip_html("a &amp; b"), "a & b")
        self.assertEqual(logic.strip_html("<a href='x'>link</a>"), "link")

    def test_truncate(self):
        self.assertEqual(logic.truncate_text("short", 100), "short")
        cut = logic.truncate_text("one two three four five", 10)
        self.assertTrue(cut.endswith("…"))
        self.assertLessEqual(len(cut), 11)


class TestUrls(unittest.TestCase):
    def test_audio_url(self):
        self.assertEqual(
            logic.quran_audio_url("AbdulBaset/Mujawwad/mp3/002152.mp3"),
            "https://verses.quran.com/AbdulBaset/Mujawwad/mp3/002152.mp3",
        )
        self.assertEqual(
            logic.quran_audio_url("https://example.com/a.mp3"),
            "https://example.com/a.mp3",
        )
        self.assertIsNone(logic.quran_audio_url(None))
        self.assertIsNone(logic.quran_audio_url(""))

    def test_site_urls(self):
        self.assertEqual(logic.quran_verse_url("2:152"), "https://quran.com/2/152")
        self.assertEqual(logic.quran_chapter_url(36), "https://quran.com/36")
        self.assertEqual(
            logic.quran_tafsir_url("2:152", 169),
            "https://quran.com/2/152/tafsirs/en-tafisr-ibn-kathir",
        )
        self.assertEqual(
            logic.quran_tafsir_url("2:152", 168),
            "https://quran.com/2/152/tafsirs/en-tafsir-maarif-ul-quran",
        )


class TestLookups(unittest.TestCase):
    def test_translation_id(self):
        self.assertEqual(logic.quran_translation_id(20), 20)
        self.assertEqual(logic.quran_translation_id("Saheeh International"), 20)
        self.assertEqual(logic.quran_translation_id("sahih"), 20)
        self.assertEqual(logic.quran_translation_id("pickthall"), 19)
        self.assertEqual(logic.quran_translation_id("Yusuf Ali"), 22)
        self.assertIsNone(logic.quran_translation_id(57))
        self.assertIsNone(logic.quran_translation_id(999))
        self.assertIsNone(logic.quran_translation_id("urdu"))
        self.assertIsNone(logic.quran_translation_id(None))

    def test_reciter_id(self):
        self.assertEqual(logic.quran_reciter_id(7), 7)
        self.assertEqual(logic.quran_reciter_id("Afasy"), 7)
        self.assertEqual(logic.quran_reciter_id("Sudais"), 3)
        self.assertEqual(logic.quran_reciter_id("AbdulBaset"), 1)
        self.assertIsNone(logic.quran_reciter_id("nobody"))
        self.assertIsNone(logic.quran_reciter_id(99))
        # Yasser Al-Dosari, however it is spelled.
        for name in ("dosari", "dossari", "dussary", "yasser",
                     "Yasser Al-Dosari", "Yasser Al Dossari", 13, "13"):
            self.assertEqual(logic.quran_reciter_id(name), 13, name)
        self.assertEqual(logic.QURAN_RECITERS[13], "Yasser Al-Dosari")

    def test_everyayah_audio_url(self):
        self.assertEqual(
            logic.reciter_audio_url(13, 1, 1),
            "https://everyayah.com/data/Yasser_Ad-Dussary_128kbps/001001.mp3")
        self.assertEqual(
            logic.reciter_audio_url(13, 36, 83),
            "https://everyayah.com/data/Yasser_Ad-Dussary_128kbps/036083.mp3")
        self.assertEqual(
            logic.reciter_audio_url(13, 114, 6),
            "https://everyayah.com/data/Yasser_Ad-Dussary_128kbps/114006.mp3")
        # Quran.com reciters have no direct URL; bad input is None.
        self.assertIsNone(logic.reciter_audio_url(7, 36, 1))
        self.assertIsNone(logic.reciter_audio_url(13, 0, 1))
        self.assertIsNone(logic.reciter_audio_url(13, "x", 1))
        self.assertEqual(logic.reciter_source(13), "everyayah.com")
        self.assertEqual(logic.reciter_source(7), "Quran.com")
        # Quran.com never receives audio=13.
        self.assertEqual(logic.quran_api_audio_id(13), 1)
        self.assertEqual(logic.quran_api_audio_id(7), 7)

    def test_tafsir_id(self):
        self.assertEqual(logic.quran_tafsir_id(169), 169)
        self.assertEqual(logic.quran_tafsir_id("ibn-kathir"), 169)
        self.assertEqual(logic.quran_tafsir_id("kathir"), 169)
        self.assertEqual(logic.quran_tafsir_id("maarif"), 168)
        self.assertIsNone(logic.quran_tafsir_id("tabari"))
        self.assertIsNone(logic.quran_tafsir_id(14))


class TestSettings(unittest.TestCase):
    def test_setters(self):
        state = logic.new_quran()
        self.assertEqual(state["translation_id"], 20)
        self.assertEqual(state["reciter_id"], 1)
        self.assertEqual(state["tafsir_id"], 169)
        self.assertTrue(logic.set_quran_translation(state, "pickthall"))
        self.assertEqual(state["translation_id"], 19)
        self.assertFalse(logic.set_quran_translation(state, "urdu"))
        self.assertEqual(state["translation_id"], 19)
        self.assertTrue(logic.set_quran_reciter(state, "Afasy"))
        self.assertEqual(state["reciter_id"], 7)
        self.assertFalse(logic.set_quran_reciter(state, "nobody"))
        self.assertTrue(logic.set_quran_tafsir(state, "maarif"))
        self.assertEqual(state["tafsir_id"], 168)
        self.assertFalse(logic.set_quran_tafsir(state, "tabari"))


class TestBookmarks(unittest.TestCase):
    def test_add_list_remove(self):
        state = logic.new_quran()
        status, entry = logic.add_quran_bookmark(state, "2:152", "remember", 111, "Elijah", "2026-12-02T00:00:00")
        self.assertEqual(status, "ok")
        self.assertEqual(entry["key"], "2:152")
        status, _ = logic.add_quran_bookmark(state, "2:152", "again", 222, "Amina", "2026-12-02T00:00:00")
        self.assertEqual(status, "already")
        status, _ = logic.add_quran_bookmark(state, "1:8", "", 111, "Elijah", "2026-12-02T00:00:00")
        self.assertEqual(status, "bad")
        self.assertEqual(len(state["bookmarks"]), 1)
        line = logic.format_quran_bookmark(state["bookmarks"][0])
        self.assertIn("2:152", line)
        self.assertIn("remember", line)
        self.assertTrue(logic.remove_quran_bookmark(state, "2:152"))
        self.assertEqual(state["bookmarks"], [])
        self.assertFalse(logic.remove_quran_bookmark(state, "2:152"))

    def test_full_at_30(self):
        state = logic.new_quran()
        refs = [f"1:{n}" for n in range(1, 8)] + [f"2:{n}" for n in range(1, 24)]
        self.assertEqual(len(refs), 30)
        for ref in refs:
            status, _ = logic.add_quran_bookmark(state, ref, "", 111, "Elijah", "2026-12-02T00:00:00")
            self.assertEqual(status, "ok", ref)
        status, _ = logic.add_quran_bookmark(state, "2:24", "", 111, "Elijah", "2026-12-02T00:00:00")
        self.assertEqual(status, "full")


class TestPlan(unittest.TestCase):
    def test_no_plan(self):
        state = logic.new_quran()
        self.assertEqual(logic.quran_plan_day(state, "2026-12-02"), (None, None, False))

    def test_thirty_days(self):
        state = logic.new_quran()
        state["plan_start"] = "2026-12-01"
        self.assertEqual(logic.quran_plan_day(state, "2026-12-01"), (1, 1, False))
        self.assertEqual(logic.quran_plan_day(state, "2026-12-15"), (15, 15, False))
        self.assertEqual(logic.quran_plan_day(state, "2026-12-30"), (30, 30, False))
        day, juz, finished = logic.quran_plan_day(state, "2026-12-31")
        self.assertEqual((day, juz, finished), (31, None, True))
        self.assertEqual(logic.quran_plan_day(state, "2026-11-30"), (1, 1, False))
        self.assertEqual(logic.quran_plan_day(state, "not-a-date"), (None, None, False))


class TestCache(unittest.TestCase):
    def test_put_get_expiry(self):
        cache = {}
        logic.quran_cache_put(cache, "u1", {"a": 1}, "2026-12-02T10:00:00+00:00")
        self.assertEqual(logic.quran_cache_get(cache, "u1", 24, "2026-12-02T11:00:00+00:00"), {"a": 1})
        self.assertIsNone(logic.quran_cache_get(cache, "u1", 1, "2026-12-02T12:00:00+00:00"))
        self.assertIsNone(logic.quran_cache_get(cache, "missing", 24, "2026-12-02T11:00:00+00:00"))

    def test_eviction_cap(self):
        cache = {}
        for n in range(205):
            logic.quran_cache_put(cache, f"u{n}", n, "2026-12-02T10:00:00+00:00")
        self.assertEqual(len(cache), 200)
        self.assertNotIn("u0", cache)
        self.assertIn("u204", cache)


class TestFormatting(unittest.TestCase):
    def test_format_verse(self):
        verse = logic.parse_quran_verse(verse_2_152_payload(), 20)
        text = logic.format_quran_verse(verse)
        lines = text.split("\n")
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("فَٱذْكُرُونِىٓ"))
        self.assertIn("So remember Me", lines[2])
        bare = {"arabic": "يسٓ", "transliteration": "", "translation": "Yā, Seen."}
        self.assertEqual(logic.format_quran_verse(bare).split("\n"), ["يسٓ", "Yā, Seen."])

    def test_format_list_respects_limit(self):
        verses, _ = logic.parse_quran_verses(by_chapter_36_payload(), 20)
        text, shown = logic.format_quran_verse_list(verses)
        self.assertEqual(shown, 5)
        self.assertIn("36:1", text)
        long_verse = {
            "key": "2:282",
            "arabic": "x",
            "transliteration": "",
            "translation": "word " * 400,
        }
        text, shown = logic.format_quran_verse_list([long_verse, verses[0]], limit=200)
        self.assertEqual(shown, 1)

    def test_paginate(self):
        self.assertEqual(logic.quran_paginate(17, 99), (17, 17))
        self.assertEqual(logic.quran_paginate(17, 0), (1, 17))
        self.assertEqual(logic.quran_paginate(17, "abc"), (1, 17))
        self.assertEqual(logic.quran_paginate(None, 1), (1, 1))
        self.assertEqual(logic.quran_paginate(5, 3), (3, 5))


class TestWords(unittest.TestCase):
    def test_parse_words(self):
        words = logic.parse_quran_verse_words(words_2_152_payload())
        self.assertEqual(len(words), 2)
        self.assertEqual(words[0]["arabic"], "فَٱذْكُرُونِىٓ")
        self.assertEqual(words[0]["transliteration"], "fa-udh'kurūnī")
        self.assertEqual(words[0]["translation"], "So remember Me")
        self.assertEqual(words[0]["audio_url"], "https://verses.quran.com/wbw/002_152_001.mp3")
        self.assertEqual(logic.parse_quran_verse_words(None), [])
        self.assertEqual(logic.parse_quran_verse_words({}), [])


if __name__ == "__main__":
    unittest.main()

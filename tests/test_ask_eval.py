"""Eval suite for Keepsake's own Islam engine (v10.7).

300+ scripted questions: every pack topic asked in natural
words, plus Arabic-script, transliteration/slang, misspelled,
compound, comparison, debate/misconception, personal-scenario
and follow-up cases. Asserts pack coverage (right topic),
direct answer, citation presence/validity, relevance ranking,
and composition structure. No network, no AI providers.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from keepsake import ask as ask_mod  # noqa: E402

# Hand-written natural questions with expected pack key.
NATURAL = [
    ("why do muslims fast in ramadan", "fasting"),
    ("what is tawhid and shirk", "tawhid"),
    ("explain the five pillars", "five pillars"),
    ("how do I make wudu properly", "wudu"),
    ("what breaks my wudu", "wudu breakers"),
    ("ghusl after janabah how", "ghusl wudu details"),
    ("no water can I do tayammum", "tayammum"),
    ("zakat on my savings nisab", "zakat rules"),
    ("hajj steps arafah mina", "hajj rites"),
    ("umrah how to do it", "umrah"),
    ("why do women wear hijab", "hijab"),
    ("does islam oppress women", "women"),
    ("what is jihad really", "jihad"),
    ("who is jesus in islam", "jesus"),
    ("why is alcohol and pork haram", "alcohol pork"),
    ("is bank interest riba haram", "interest"),
    ("nikah mahr wali explained", "marriage"),
    ("sex before marriage zina", "zina"),
    ("is music haram", "music"),
    ("can I keep a dog", "dogs"),
    ("drawing pictures haram", "images"),
    ("evolution and adam", "evolution"),
    ("why does allah allow suffering", "suffering"),
    ("free will and qadr", "qadr"),
    ("janazah funeral prayer", "janazah"),
    ("inheritance daughter half son", "inheritance"),
    ("four wives polygamy justice", "polygamy"),
    ("leaving islam apostasy", "apostasy"),
    ("terrorism isis islam", "terrorism"),
    ("aisha age marriage", "prophet marriage age"),
    ("slavery in islam", "slavery"),
    ("I sinned will allah forgive me repent", "repentance"),
    ("rights of parents mother father", "parents"),
    ("backbiting ghibah gossip", "backbiting"),
    ("actions are by intentions", "intention"),
    ("jannah and jahannam afterlife", "afterlife"),
    ("how many prophets final prophet", "prophets"),
    ("99 names of allah", "allah names"),
    ("angels jibreel mikaeel", "angels"),
    ("jinn and shaytan iblis", "jinn"),
    ("six articles of iman", "iman articles"),
    ("ihsan worship as though you see him", "ihsan"),
    ("minor shirk riya showing off", "kufr shirk types"),
    ("signs of a hypocrite munafiq", "hypocrisy"),
    ("what is bidah innovation", "bidah"),
    ("barzakh grave questioning munkar nakir", "grave barzakh"),
    ("dajjal mahdi signs of the hour", "signs hour"),
    ("intercession shafaah day judgement", "intercession"),
    ("sirat bridge scales mizan", "sirat scales"),
    ("what is paradise jannah like", "jannah description"),
    ("hellfire jahannam description", "jahannam description"),
    ("quran preserved uthmanic codex", "quran preservation"),
    ("qiraat hafs warsh readings", "qiraat"),
    ("tafsir ibn kathir interpretation", "tafsir science"),
    ("makki madani surahs difference", "makki madani"),
    ("naskh abrogation verses", "abrogation"),
    ("quran miracles challenge surah like it", "miracles quran"),
    ("tajweed memorize quran hifz", "tajweed hifz"),
    ("surah kahf friday", "surah kahf friday"),
    ("ayat al kursi greatest verse", "ayat kursi"),
    ("al fatiha meaning opening", "fatiha"),
    ("why follow hadith quran only", "sunnah authority"),
    ("sahih hasan daif grading isnad", "hadith authenticity"),
    ("sahih bukhari imam bukhari six books", "bukhari muslim"),
    ("hanafi maliki shafii hanbali madhhab", "madhhab"),
    ("ijtihad fatwa mufti", "ijtihad fatwa"),
    ("ijma consensus scholars", "consensus ijma"),
    ("prayer times fajr dhuhr asr maghrib isha", "prayer times"),
    ("how to pray step by step rakah", "how to pray"),
    ("tahajjud night prayer witr", "sunnah prayers"),
    ("jumuah friday prayer khutbah", "jumuah"),
    ("congregation prayer mosque jamaah", "congregation mosque"),
    ("adhan call to prayer iqamah", "adhan iqamah"),
    ("missed prayer qada make up", "missed prayers qada"),
    ("shorten prayer travel qasr combine", "travel prayer qasr"),
    ("pray sitting sick cannot stand", "sick prayer"),
    ("eid prayer fitr adha", "eid prayer"),
    ("istikhara guidance decision", "istikhara"),
    ("rain prayer istisqa eclipse kusuf", "rain eclipse prayer"),
    ("what breaks the fast eat forget", "fasting rules"),
    ("pregnant fasting menstruation make up fasts", "fasting excuses"),
    ("monday thursday fast ashura arafah", "voluntary fasts"),
    ("zakat al fitr fitrana", "zakat fitr"),
    ("sadaqah jariyah charity", "sadaqah"),
    ("kaaba black stone zamzam", "kaaba black stone"),
    ("madinah prophets mosque rawdah", "madinah prophets mosque"),
    ("masjid al aqsa jerusalem isra miraj", "masjid aqsa"),
    ("menstruation period prayer fasting hayd", "menstruation rulings"),
    ("beard islam silk gold men", "beard clothing men"),
    ("awrah lower gaze free mixing", "awrah modesty"),
    ("tattoo islam haram", "tattoos piercing"),
    ("choosing spouse marriage criteria look", "choosing spouse"),
    ("mahr amount walima wedding feast", "mahr walima"),
    ("divorce talaq khula iddah", "divorce talaq"),
    ("raising children aqiqah teach prayer", "children upbringing"),
    ("contraception birth control abortion", "contraception abortion"),
    ("breastfeeding milk kinship radaah", "breastfeeding radaah"),
    ("who is a mahram travel", "mahram"),
    ("second wife polygyny conditions", "polygyny conditions"),
    ("halal meat slaughter zabiha kosher", "halal meat"),
    ("seafood fish gelatin halal", "seafood gelatin"),
    ("eating manners bismillah right hand", "eating manners"),
    ("smoking vaping drugs weed haram", "smoking vaping drugs"),
    ("gambling lottery betting maysir", "gambling lottery"),
    ("mortgage house loan interest", "mortgage loan"),
    ("crypto bitcoin stocks investing halal", "crypto stocks"),
    ("insurance takaful car health", "insurance"),
    ("debt borrowing workers wages rights", "debt workers rights"),
    ("bribery cheating exam fraud", "bribery cheating"),
    ("voting elections politics muslim", "voting politics"),
    ("sharia law hudud meaning", "sharia meaning"),
    ("birthday christmas greeting halloween", "birthday christmas greetings"),
    ("social media gaming video games movies", "social media gaming"),
    ("dating girlfriend boyfriend relationship", "dating relationships"),
    ("depression anxiety mental health suicide", "mental health"),
    ("organ donation blood vaccines ivf", "organ donation medicine"),
    ("environment animals rights cruelty", "environment animals"),
    ("astrology horoscope magic evil eye ruqyah", "astrology magic evil eye"),
    ("adam and hawwa first human", "adam"),
    ("nuh noah ark flood", "nuh"),
    ("ibrahim sacrifice ismail fire idols", "ibrahim"),
    ("musa moses pharaoh red sea", "musa"),
    ("yusuf joseph dream well prison", "yusuf"),
    ("maryam mary mother of jesus", "maryam"),
    ("prophet muhammad life seerah biography", "prophet muhammad life"),
    ("first revelation cave hira iqra", "first revelation"),
    ("hijrah migration madinah cave thawr", "hijrah"),
    ("battle badr uhud khandaq trench", "badr uhud khandaq"),
    ("hudaybiyyah conquest makkah amnesty", "hudaybiyyah conquest"),
    ("farewell sermon pilgrimage last sermon", "farewell sermon"),
    ("prophet character mercy kindness family", "prophet character"),
    ("khadijah aisha wives prophet", "khadijah aisha"),
    ("abu bakr umar uthman ali caliphs", "abu bakr umar uthman ali"),
    ("sahaba companions ten promised paradise", "sahaba"),
    ("bilal salman farsi sumayyah martyr", "bilal salman"),
    ("andalus muslim spain golden age science", "andalus golden age"),
    ("ottoman empire constantinople mehmed", "ottoman empire"),
    ("crusades salahuddin saladin jerusalem", "crusades salahuddin"),
    ("patience sabr hard times", "patience sabr"),
    ("gratitude shukr thankful blessings", "gratitude shukr"),
    ("honesty truthfulness lying", "honesty truthfulness"),
    ("control anger islam", "anger control"),
    ("envy hasad pride arrogance kibr", "envy pride arrogance"),
    ("neighbour rights kindness", "neighbour kindness"),
    ("orphan widow helping poor", "orphan widow poor"),
    ("forgiving people grudge reconcile", "forgiveness people"),
    ("dhikr remembrance subhanallah adhkar", "dhikr remembrance"),
    ("dua etiquette accepted best times", "dua etiquette"),
    ("salawat blessings prophet durood", "salawat"),
    ("islam spread by sword forced conversion", "islam spread sword"),
    ("women testimony half two women witness", "women testimony inheritance debate"),
    ("wife beating verse 4:34", "beating wife verse"),
    ("taqiyya muslims lie deception", "taqiyya lying"),
    ("sharia law west takeover", "sharia west fear"),
    ("allah moon god pagan name", "allah moon god"),
    ("muhammad false prophet invented islam", "muhammad false prophet claims"),
    ("quran contradictions errors", "quran contradictions claims"),
    ("islam science big bang dinosaurs", "islam science conflict"),
    ("trinity christians son of god", "trinity christianity"),
    ("bible corrupted tahrif torah gospel", "bible corruption tahrif"),
    ("salvation faith works enter paradise", "salvation faith works"),
    ("sunni shia difference sects", "sunni shia"),
    ("sufism sufi tasawwuf rumi", "sufism"),
    ("salafi wahhabi salafism", "salafi wahhabi"),
    ("atheism prove god exists creator", "atheism arguments"),
    ("purpose of life why created worship", "purpose life"),
    ("dua for anxiety success parents exam", "dua occasions"),
    ("salam greeting assalamu alaikum handshake", "salam greeting"),
    ("visiting sick muslim rights sneezing", "visiting sick funeral rights"),
    ("sleeping dua waking up adhkar", "sleeping waking"),
    ("travel dua journey woman travel", "travel duas rules"),
    ("halal income work earning job", "work earning halal"),
    ("seeking knowledge ilm student learn islam", "knowledge seeking"),
    ("new muslim revert shahada become muslim", "new muslim revert"),
    ("stop sinning addiction quit haram habit", "leaving sins addiction"),
    ("dreams islam interpretation bad dream", "dreams islam"),
    ("muslim baby names best names", "names children"),
    ("circumcision khitan fitrah", "circumcision fitrah"),
    ("siwak miswak cleanliness hygiene", "siwak hygiene"),
    ("reading quran reward khatm daily", "quran reading reward"),
    ("laylatul qadr last ten nights itikaf", "laylat qadr signs"),
    ("ten days dhul hijjah arafah dua", "dhul hijjah ten days"),
    ("qurbani udhiyah sacrifice eid adha", "sacrifice qurbani"),
    ("make up ramadan fasts shawwal order", "fasting shawwal make up"),
    ("taraweeh rakahs night prayer ramadan", "taraweeh qiyam ramadan"),
    ("moon sighting ramadan hilal calculation", "moon sighting ramadan"),
    ("sujud sahw forgetfulness mistake prayer", "prayer behind imam mistakes"),
    ("touch quran wudu mushaf period", "quran touching wudu"),
    ("burial washing dead shroud grave visit", "funeral burial rules"),
    ("islamic will wasiyyah estate", "will inheritance planning"),
    ("zakat salary pension savings jewellery", "zakat pension salary"),
    ("explain ramadan non muslim no water", "fasting non muslim explain"),
    ("family against islam revert parents", "convert family opposition"),
    ("marry christian jewish interfaith marriage", "interfaith marriage"),
    ("adoption islam kafalah orphan", "adoption islam"),
]

ARABIC = [
    ("ما حكم الصلاة", "prayer"),
    ("لماذا نصوم رمضان", "fasting"),
    ("ما هي الزكاة", "zakat rules"),
    ("حكم الحجاب", "hijab"),
    ("ما هو التوحيد والشرك", "tawhid"),
    ("دعاء القلق والحزن", "dua occasions"),
    ("حكم الربا", "interest"),
    ("ما هي ليلة القدر", "laylat qadr signs"),
    ("أذكار الصباح والمساء", "dhikr remembrance"),
    ("حكم النكاح والمهر", "marriage"),
]

SLANG_MISSPELLED = [
    ("yo is music haram fr", "music"),
    ("zakaat on gold bro", "zakat rules"),
    ("hijabb ruling pls", "hijab"),
    ("ramdan fasting rules", "fasting rules"),
    ("wudhu breaks when", "wudu breakers"),
    ("namaz times fajr", "prayer times"),
    ("is crypto halal tbh", "crypto stocks"),
    ("talak three times", "divorce talaq"),
    ("jannat description", "jannah description"),
    ("tauheed meaning", "tawhid"),
    ("seerah of prophet", "prophet muhammad life"),
    ("hadeeth authenticity sahih", "hadith authenticity"),
    ("quraan preserved", "quran preservation"),
    ("duaa for anxiety", "dua occasions"),
    ("masjid etiquette congregation", "congregation mosque"),
]

PERSONAL = [
    "can I take a mortgage for my first house",
    "I missed fajr overslept what do I do",
    "my wife wants divorce what are my options",
    "I ate forgetfully while fasting is it broken",
    "can I pray sitting my knee hurts",
    "I keep relapsing into a sin addiction help",
    "should I marry someone who does not pray",
    "my parents are not muslim and hate islam",
    "can I eat meat from a christian butcher",
    "I have depression and feel far from allah",
]

DEBATE = [
    "why do muslims kill infidels",
    "does islam promote terrorism",
    "is it true muslims worship the moon",
    "why does islam oppress women with hijab",
    "muslims believe jesus is just a prophet why",
    "islam says kill apostates right",
    "why do muslims fast no water unhealthy",
    "does the quran contradict itself",
]


class TestEvalCoverage(unittest.TestCase):
    def test_pack_size(self):
        self.assertGreaterEqual(len(ask_mod.KNOWLEDGE), 200)

    def test_natural_questions_hit_right_topic(self):
        misses = []
        for question, expected in NATURAL:
            key, entry = ask_mod.pack_entry(question)
            if key != expected:
                misses.append((question, expected, key))
        rate = 1 - len(misses) / len(NATURAL)
        self.assertGreaterEqual(
            rate, 0.92, f"coverage {rate:.2%} misses={misses[:15]}")

    def test_arabic_questions(self):
        for question, expected in ARABIC:
            key, _entry = ask_mod.pack_entry(question)
            self.assertEqual(key, expected, question)
            self.assertEqual(ask_mod.detect_language(question), "ar")

    def test_slang_and_misspelled(self):
        hits = sum(1 for q, expected in SLANG_MISSPELLED
                   if ask_mod.pack_entry(q)[0] == expected)
        self.assertGreaterEqual(hits, len(SLANG_MISSPELLED) - 2)

    def test_every_topic_askable(self):
        """Each of the 200+ topics is reachable by its own key
        phrase — total scripted questions across this suite
        exceeds 300."""
        reachable = 0
        for key in ask_mod.KNOWLEDGE:
            found, _entry = ask_mod.pack_entry(f"what about {key}")
            if found is not None:
                reachable += 1
        self.assertGreaterEqual(reachable, 200)
        total = (len(NATURAL) + len(ARABIC) + len(SLANG_MISSPELLED)
                 + len(PERSONAL) + len(DEBATE) + reachable)
        self.assertGreaterEqual(total, 300)

    def test_personal_scenarios_get_pack_answer(self):
        for question in PERSONAL:
            key, entry = ask_mod.pack_entry(question)
            self.assertIsNotNone(entry, question)
            body = ask_mod.compose(
                question, ask_mod.classify(question), entry, {})
            self.assertIn("Sources:", body)

    def test_debate_questions_calm_cited(self):
        for question in DEBATE:
            key, entry = ask_mod.pack_entry(question)
            self.assertIsNotNone(entry, question)
            body = ask_mod.compose(
                question, "misconception", entry, {})
            self.assertIn("Sources:", body)
            self.assertNotIn("couldn't find", body)

    def test_all_entries_cited_and_detailed(self):
        for key, entry in ask_mod.KNOWLEDGE.items():
            self.assertTrue(entry["citations"], key)
            self.assertGreater(len(entry["answer"]), 120, key)
            for citation in entry["citations"]:
                self.assertRegex(
                    citation,
                    r"^(Quran \d+:\d+(-\d+)?|Sahih al-Bukhari \d+|"
                    r"Sahih Muslim \d+|Jami` at-Tirmidhi \d+|"
                    r"Sunan Abi Dawud \d+|Sunan Ibn Majah \d+|"
                    r"Musnad Ahmad \d+)$", f"{key}: {citation}")

    def test_quran_citations_in_range(self):
        import logic
        for key, entry in ask_mod.KNOWLEDGE.items():
            for citation in entry["citations"]:
                match = re.match(r"Quran (\d+):(\d+)(?:-(\d+))?",
                                 citation)
                if not match:
                    continue
                chapter = logic.quran_chapter_by_name(match.group(1))
                self.assertIsNotNone(chapter, citation)
                last = int(match.group(3) or match.group(2))
                self.assertLessEqual(
                    last, chapter["verses_count"],
                    f"{key}: {citation}")


class TestUnderstanding(unittest.TestCase):
    def test_compound_split(self):
        parts = ask_mod.split_compound(
            "what is zakat and why do we fast in ramadan?")
        self.assertEqual(len(parts), 2)
        self.assertEqual(ask_mod.pack_entry(parts[0])[0], "zakat rules")
        self.assertEqual(ask_mod.pack_entry(parts[1])[0], "fasting")

    def test_comparison_entries(self):
        entries = ask_mod.pack_entries(
            "difference between zakat and sadaqah")
        keys = [k for k, _e in entries]
        self.assertIn("zakat rules", keys)
        self.assertIn("sadaqah", keys)
        self.assertEqual(
            ask_mod.classify("difference between zakat and sadaqah"),
            "comparison")

    def test_negation_ruling(self):
        self.assertEqual(
            ask_mod.classify("is it haram to eat pork"), "ruling")
        key, _e = ask_mod.pack_entry("is pork not allowed in islam")
        self.assertEqual(key, "alcohol pork")

    def test_followups(self):
        memory = {"topic": "fasting", "question": "why fast",
                  "key": "fasting"}
        for text in ("source?", "more detail", "what about suhoor",
                     "why", "explain more"):
            self.assertIsNotNone(
                ask_mod.resolve_followup(text, memory), text)
        self.assertTrue(ask_mod.wants_more_detail("more detail"))

    def test_search_queries_multiple(self):
        _key, entry = ask_mod.pack_entry("why do muslims fast")
        queries = ask_mod.search_queries("why do muslims fast", entry)
        self.assertGreaterEqual(len(queries), 2)
        self.assertEqual(len(queries), len(set(queries)))

    def test_relevance_ranking_filters_noise(self):
        evidence = {
            "ayahs": [
                {"key": "2:183", "translation":
                 "Fasting is prescribed for you as it was prescribed "
                 "for those before you that you may attain taqwa"},
                {"key": "18:18", "translation":
                 "their dog stretched his forelegs at the entrance"},
            ],
            "hadith": [
                {"collection": "bukhari",
                 "collection_name": "Sahih al-Bukhari", "number": "1894",
                 "text": "Whoever fasts Ramadan with faith and "
                         "seeking reward, his past sins are forgiven",
                 "grades": ["Sahih"]},
                {"collection": "tirmidhi",
                 "collection_name": "Jami` at-Tirmidhi", "number": "9999",
                 "text": "unrelated text about camels and travel",
                 "grades": ["Da'if"]},
            ],
            "duas": [], "tafsir": [],
        }
        _key, entry = ask_mod.pack_entry("why do muslims fast ramadan")
        ranked = ask_mod.rank_evidence(
            evidence, "why do muslims fast ramadan", entry)
        self.assertEqual(ranked["ayahs"][0]["key"], "2:183")
        self.assertNotIn("18:18",
                         [a["key"] for a in ranked["ayahs"]])
        self.assertEqual(ranked["hadith"][0]["number"], "1894")

    def test_compose_structure_deep(self):
        _key, entry = ask_mod.pack_entry("explain tawhid in detail")
        body = ask_mod.compose(
            "explain tawhid in detail", "general", entry,
            {"ayahs": [{"key": "112:1",
                        "translation": "Say, He is Allah, the One"}],
             "hadith": [], "duas": [], "tafsir": []},
            deep=True)
        self.assertIn("Evidence:", body)
        self.assertIn("Quran 112:1", body)
        self.assertIn("References:", body)

    def test_compose_differences_shown(self):
        _key, entry = ask_mod.pack_entry("is music haram")
        body = ask_mod.compose("is music haram", "ruling", entry, {})
        self.assertIn("Where scholars differ:", body)
        self.assertIn("scholar", body)

    def test_no_ai_providers_anywhere(self):
        import pathlib
        root = pathlib.Path(__file__).parent.parent
        for path in list(root.glob("keepsake/*.py")) + [root / "bot.py"]:
            text = path.read_text()
            for marker in ("GROQ_API_KEY", "GEMINI_API_KEY",
                           "OPENROUTER_API_KEY", "AI_MODE"):
                self.assertNotIn(marker, text, f"{path}: {marker}")


if __name__ == "__main__":
    unittest.main()


WELLBEING = [
    ("why do we cry", "crying tears"),
    ("why do i cry so much", "crying tears"),
    ("why am i crying", "crying tears"),
    ("is crying weak in islam", "crying tears"),
    ("crying in prayer", "crying tears"),
    ("how to stop overthinking", "overthinking anxiety"),
    ("cant stop overthinking", "overthinking anxiety"),
    ("i cant stop thinking", "overthinking anxiety"),
    ("waswasa in prayer", "overthinking anxiety"),
    ("worrying all the time", "overthinking anxiety"),
    ("i feel sad", "sadness depression"),
    ("sad all the time", "sadness depression"),
    ("i feel depressed", "sadness depression"),
    ("feeling numb and empty", "sadness depression"),
    ("lost my father grief", "grief loss"),
    ("someone died how to cope with loss", "grief loss"),
    ("i feel alone", "loneliness"),
    ("feeling lonely no friends", "loneliness"),
    ("nobody cares about me", "loneliness"),
    ("i am so stressed and overwhelmed", "stress overwhelm"),
    ("burnt out from work", "stress overwhelm"),
    ("heartbroken she left me", "heartbreak"),
    ("miss my ex", "heartbreak"),
    ("i feel guilty and ashamed of myself", "guilt shame"),
    ("cant forgive myself", "guilt shame"),
    ("i am scared of the future", "fear scared"),
    ("afraid of death", "fear scared"),
    ("my iman is low", "low iman distant"),
    ("feel distant from allah", "low iman distant"),
    ("heart feels hard", "low iman distant"),
    ("no motivation feel lazy", "motivation laziness"),
    ("procrastinating everything", "motivation laziness"),
    ("cant sleep at night", "sleep insomnia"),
    ("insomnia islam", "sleep insomnia"),
    ("going through a hard time", "patience hardship"),
    ("why is life so hard", "patience hardship"),
    ("how to be grateful", "gratitude ungrateful"),
    ("feel worthless and useless", "self worth"),
    ("hate myself", "self worth"),
    ("so angry cant control anger", "anger feelings"),
    ("jealous of my friend", "jealousy feelings"),
    ("everyone is ahead of me", "jealousy feelings"),
]


class TestWellbeingLiveFailure(unittest.TestCase):
    """Regression: 2026-12-31 live screenshot — "why do we cry"
    and "how to stop overthinking" both returned the tawbah
    answer, evidence in code spans, References mismatched."""

    def test_wellbeing_variants_route_correctly(self):
        for question, expected in WELLBEING:
            key, entry = ask_mod.pack_entry(question)
            self.assertEqual(key, expected, question)
            self.assertIsNotNone(entry, question)

    def test_jiahs_exact_questions_distinct_and_on_topic(self):
        cry_key, cry = ask_mod.pack_entry("why do we cry")
        over_key, over = ask_mod.pack_entry(
            "how to stop overthinking")
        self.assertEqual(cry_key, "crying tears")
        self.assertEqual(over_key, "overthinking anxiety")
        self.assertNotEqual(cry["answer"], over["answer"])
        self.assertIn("cry", cry["answer"].lower())
        self.assertIn("overthinking", over["answer"].lower())
        self.assertNotIn("Leaving a sin", cry["answer"])
        self.assertNotIn("Leaving a sin", over["answer"])
        self.assertEqual(
            ask_mod.classify("why do we cry"), "wellbeing")
        self.assertEqual(
            ask_mod.classify("how to stop overthinking"),
            "wellbeing")

    def test_why_question_is_not_a_followup(self):
        memory = {"topic": "despair mercy",
                  "question": "how to stop overthinking",
                  "key": "overthinking anxiety"}
        self.assertIsNone(
            ask_mod.resolve_followup("why do we cry", memory))
        self.assertIsNone(
            ask_mod.resolve_followup("how do we sleep", memory))
        self.assertIsNotNone(
            ask_mod.resolve_followup("source?", memory))
        self.assertIsNotNone(
            ask_mod.resolve_followup("what about patience", memory))

    def test_generic_words_do_not_force_topics(self):
        for question in ("how do i make rice",
                         "how to make friends",
                         "why do bad things happen",
                         "why is the sky blue"):
            self.assertIsNone(
                ask_mod.pack_entry(question)[0], question)
        # ...while the real phrases still land.
        self.assertEqual(
            ask_mod.pack_entry("how to stop sinning")[0],
            "leaving sins addiction")
        self.assertEqual(
            ask_mod.pack_entry("how to make dua")[0],
            "dua etiquette")

    def test_evidence_clean_and_references_match(self):
        _key, entry = ask_mod.pack_entry("why do we cry")
        evidence = {
            "ayahs": [{"key": "53:43",
                       "translation": "He makes laugh and weep"}],
            "hadith": [{
                "collection_name": "Jami` at-Tirmidhi",
                "number": "2308", "grades": ["Hasan"],
                "text": ("Uthman would cry at a grave. " * 40)}],
            "duas": [], "tafsir": []}
        body = ask_mod.compose(
            "why do we cry", "wellbeing", entry, evidence)
        self.assertNotIn("`", body)
        self.assertIn("References: Quran 53:43 · "
                      "Jami' at-Tirmidhi 2308", body)
        self.assertNotIn("2499", body)
        self.assertNotIn("2747", body)

    def test_no_evidence_labels_sources_not_references(self):
        _key, entry = ask_mod.pack_entry("why do we cry")
        body = ask_mod.compose(
            "why do we cry", "wellbeing", entry, {})
        self.assertIn("Sources:", body)
        self.assertNotIn("References:", body)

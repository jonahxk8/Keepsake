"""Keepsake's own Islamic knowledge pack — no AI, no providers.

Every entry: match phrases, a direct detailed answer written as
paraphrase (never quoted scripture from memory), live-verified
citations, and a retrieval query so real ayah/hadith text is
fetched and quoted from source at answer time. Optional
``detail`` (deeper explanation, shown for deep questions and
"more detail") and ``differences`` (real scholarly disagreement,
presented fairly) fields.
"""

from __future__ import annotations


def _e(match, answer, citations, search, detail=None, differences=None):
    entry = {"match": match, "answer": answer,
             "citations": citations, "search": search}
    if detail:
        entry["detail"] = detail
    if differences:
        entry["differences"] = differences
    return entry


KNOWLEDGE_EXTRA = {
    # ---------------------------------------------------------- aqidah
    "allah names": _e(
        ["names of allah", "99 names", "asma ul husna", "allah names",
         "ar rahman", "al ghafur"],
        "Allah has the most beautiful names — ar-Rahman (the Most "
        "Merciful), al-Ghafur (the All-Forgiving), al-Hakim (the "
        "All-Wise) and many more — and Muslims call on Him by them. "
        "The famous list of 99 comes from a hadith in Sahih Muslim; "
        "the Quran itself says Allah's names are not limited to a "
        "number, and the Prophet ﷺ mentioned names Allah kept with "
        "Himself in the unseen.",
        ["Quran 7:180", "Quran 59:22-24", "Sahih Muslim 2677"],
        "Allah most beautiful names call Him",
        detail="Knowing the names is meant to change how you worship: "
               "you ask al-Ghafur for forgiveness, ar-Razzaq for "
               "provision, ash-Shafi for healing. The last verses of "
               "Surah al-Hashr (59:22-24) gather many names in one "
               "place and are recited morning and evening in the "
               "adhkar."),
    "angels": _e(
        ["angels", "malaika", "jibreel", "gabriel", "mikaeel",
         "israfeel", "angel of death"],
        "Angels are created from light, obey Allah completely, and "
        "carry out His commands: Jibreel brings revelation, Mikaeel "
        "is over rain and provision, Israfeel will blow the Trumpet, "
        "and the Angel of Death takes souls. Belief in the angels is "
        "one of the six articles of iman, and two angels record "
        "every person's deeds.",
        ["Quran 2:285", "Quran 66:6", "Quran 82:10-12",
         "Sahih Muslim 2996"],
        "angels created light obey Allah",
        detail="Unlike humans, angels have no free will to disobey. "
               "The Quran names some by role — the bearers of the "
               "Throne, the guardians of Paradise and Hell, Munkar "
               "and Nakir who question in the grave — and describes "
               "Jibreel as having 600 wings in the hadith of the "
               "Prophet's ﷺ seeing him in his true form."),
    "jinn": _e(
        ["jinn", "djinn", "genies", "shaytan", "iblis", "satan",
         "devil"],
        "Jinn are a creation of Allah made from smokeless fire, with "
        "free will like humans — some believe, some disbelieve. "
        "Iblis (Shaytan) is a jinn who refused to bow to Adam out of "
        "arrogance and swore to mislead mankind; he has no power "
        "over a believer except whispering, and Allah says his "
        "plot is weak. A whole surah, al-Jinn (72), is named for "
        "them and records jinn who heard the Quran and believed.",
        ["Quran 55:15", "Quran 18:50", "Quran 4:76", "Quran 72:1-2"],
        "jinn created fire Iblis refused bow",
        detail="Muslims protect themselves from Shaytan the way the "
               "Quran teaches: seeking refuge with Allah (a'udhu "
               "billah), Ayat al-Kursi, the last two verses of "
               "al-Baqarah, al-Mu'awwidhat (113-114), and morning/"
               "evening adhkar. Possession and harm are real in the "
               "texts but exaggerated in folklore; ruqyah with Quran "
               "is the prophetic treatment, not charms or fortune "
               "tellers."),
    "iman articles": _e(
        ["articles of faith", "six articles", "iman", "pillars of iman",
         "belief in allah angels"],
        "Iman has six articles, from the hadith of Jibreel: belief in "
        "Allah, His angels, His books, His messengers, the Last Day, "
        "and divine decree (qadr), its good and its bad. Islam is "
        "the outward submission, iman the inward belief, and ihsan "
        "— worshipping Allah as though you see Him — the highest "
        "level.",
        ["Sahih Muslim 8", "Quran 2:285"],
        "believe Allah angels books messengers Last Day decree",
        detail="In that hadith Jibreel came in human form and asked "
               "the Prophet ﷺ about Islam, iman and ihsan in front "
               "of the companions, then the Prophet ﷺ said: that was "
               "Jibreel, he came to teach you your religion. It is "
               "one of the most foundational hadith in Islam."),
    "ihsan": _e(
        ["ihsan", "worship as though you see him", "excellence worship"],
        "Ihsan is the highest level of the religion: to worship "
        "Allah as though you see Him, and though you do not see "
        "Him, He sees you. It turns prayer, work and family life "
        "into worship done with presence and excellence, not just "
        "motions.",
        ["Sahih Muslim 8", "Quran 2:195"],
        "worship Allah though you see Him sees you"),
    "kufr shirk types": _e(
        ["kufr", "disbelief", "major shirk", "minor shirk", "riya",
         "showing off worship"],
        "Kufr is disbelief or rejection of the truth after it reaches "
        "a person. Shirk is directing worship to other than Allah: "
        "major shirk (calling on idols, the dead, or others besides "
        "Allah) nullifies Islam, while minor shirk — like riya, "
        "doing worship to be seen by people — corrupts deeds "
        "without leaving Islam. The Prophet ﷺ called riya the thing "
        "he feared most for his ummah.",
        ["Quran 4:48", "Quran 18:110", "Musnad Ahmad 23630"],
        "shirk associate Allah worship showing off",
        differences="Scholars distinguish major kufr (leaving Islam) "
                    "from minor kufr (ingratitude or grave sins "
                    "described as kufr in texts, like fighting a "
                    "Muslim), which does not expel a person from "
                    "Islam. Declaring a specific Muslim a kafir "
                    "(takfir) is a grave matter with strict "
                    "conditions — not something done casually."),
    "hypocrisy": _e(
        ["hypocrite", "munafiq", "nifaq", "hypocrisy"],
        "Nifaq (hypocrisy) is of two kinds: major nifaq — outwardly "
        "Muslim while inwardly disbelieving, the hypocrites of "
        "Madinah the Quran warns about at length — and the traits "
        "of hypocrisy in a believer: lying when speaking, breaking "
        "promises, betraying trusts, and breaking covenants, from "
        "the famous hadith. The second does not leave Islam but is "
        "a disease to fight.",
        ["Quran 63:1-4", "Sahih al-Bukhari 33", "Sahih Muslim 59"],
        "hypocrites signs lying promise betray trust"),
    "bidah": _e(
        ["bidah", "bid'a", "innovation religion", "new practices islam"],
        "Bid'ah is introducing into the religion a worship practice "
        "Allah and His Messenger ﷺ did not legislate. The Prophet ﷺ "
        "said every newly invented matter in the religion is "
        "rejected. New worldly means (microphones, apps, printing "
        "the Quran) are not bid'ah — the issue is inventing acts of "
        "worship and treating them as religion.",
        ["Sahih al-Bukhari 2697", "Sahih Muslim 1718", "Quran 5:3"],
        "newly invented matter religion rejected",
        differences="Scholars discuss categories: some divide bid'ah "
                    "into good/bad based on Umar's words about "
                    "taraweeh ('what a good bid'ah'), understood by "
                    "others as reviving a sunnah, not inventing one. "
                    "The agreed core: worship needs evidence."),
    "grave barzakh": _e(
        ["barzakh", "grave life", "punishment grave", "questioning grave",
         "munkar nakir", "life after death grave"],
        "Between death and resurrection is al-Barzakh, the barrier "
        "life in the grave. The deceased is questioned by two "
        "angels — Who is your Lord? What is your religion? Who is "
        "this man sent among you? — and the grave becomes either a "
        "garden of Paradise or a pit of the Fire, according to the "
        "hadith. The Prophet ﷺ sought refuge from the punishment of "
        "the grave in every prayer.",
        ["Quran 23:100", "Sahih al-Bukhari 1372", "Sahih Muslim 2867"],
        "barzakh barrier resurrection grave questioning",
        detail="The martyr, the one who dies of stomach illness, and "
               "whoever recites Surah al-Mulk nightly are among those "
               "the texts mention regarding protection from the "
               "grave's trial. Visiting graves is recommended to "
               "remember death and make dua for the dead — not to "
               "ask the dead for help."),
    "signs hour": _e(
        ["signs of the hour", "signs day judgement", "dajjal", "mahdi",
         "yajuj majuj", "gog magog", "end times", "return of isa",
         "jesus return"],
        "The major signs of the Hour include the appearance of the "
        "Dajjal (the false messiah, the greatest trial), the descent "
        "of Isa (Jesus) who will kill the Dajjal and rule with "
        "justice, Ya'juj and Ma'juj breaking out, the sun rising "
        "from the west, and the Beast. The Mahdi, a righteous leader "
        "from the Prophet's ﷺ family, is also in the hadith. Minor "
        "signs — widespread killing, time passing quickly, "
        "competition in tall buildings — many have already occurred.",
        ["Sahih Muslim 2937", "Sahih Muslim 155", "Quran 18:94-99",
         "Sahih al-Bukhari 7121"],
        "Dajjal false messiah signs Hour descent Jesus",
        detail="The Prophet ﷺ taught the opening of Surah al-Kahf as "
               "protection from the Dajjal's trial and described him "
               "in detail so believers recognise him: one-eyed, with "
               "'kafir' written between his eyes, claiming divinity "
               "while Allah is not one-eyed. Knowing the signs is "
               "for preparation and deeds, not date-setting — the "
               "Hour's time is Allah's knowledge alone (Quran 7:187)."),
    "intercession": _e(
        ["intercession", "shafaah", "shafa'a", "prophet intercede"],
        "Intercession (shafa'ah) on the Day of Judgement is real and "
        "belongs to Allah: nobody intercedes except by His "
        "permission, for whom He approves. The Prophet ﷺ will have "
        "the greatest intercession — for judgement to begin, and "
        "for sinners of his ummah to leave the Fire. It is asked "
        "from Allah, not by calling on the dead in this world.",
        ["Quran 2:255", "Quran 21:28", "Sahih al-Bukhari 7510"],
        "intercede permission Allah approves"),
    "sirat scales": _e(
        ["sirat", "bridge hell", "scales deeds", "mizan", "records deeds",
         "book of deeds"],
        "On the Day of Judgement deeds are weighed on the Mizan "
        "(scales) with perfect justice — even a mustard seed's "
        "weight is brought forth — records are given in the right "
        "hand or left/behind the back, and everyone crosses the "
        "Sirat, a bridge over Jahannam finer than a hair and "
        "sharper than a sword, at speeds matching their deeds, "
        "while the prophets pray: O Allah, keep them safe.",
        ["Quran 21:47", "Quran 69:19-25", "Sahih Muslim 183"],
        "scales justice mustard seed weight deeds"),
    "jannah description": _e(
        ["jannah description", "paradise description", "rivers paradise",
         "hoor", "houris", "what is paradise like"],
        "Jannah is what no eye has seen, no ear has heard, and no "
        "heart has imagined: rivers of water, milk, honey and wine "
        "that does not intoxicate, gardens, palaces, spouses "
        "purified, no grief, no death, no ageing — and above every "
        "pleasure, seeing Allah, which the Quran calls 'more' "
        "(ziyadah). Its lowest inhabitant gets ten times this "
        "world.",
        ["Quran 47:15", "Quran 10:26", "Sahih al-Bukhari 3244",
         "Sahih Muslim 2824"],
        "gardens rivers beneath Paradise pleasure",
        detail="The descriptions use the best of this world as "
               "pointers because human language has nothing else; "
               "the reality exceeds them. The people of Jannah are "
               "described as 33 years old, beardless, with hearts "
               "like one heart — no hatred between them (Quran "
               "15:47)."),
    "jahannam description": _e(
        ["jahannam description", "hell description", "hellfire",
         "punishment hell"],
        "Jahannam is a real fire whose fuel is people and stones, "
        "with levels, chains, scalding water and the tree of "
        "Zaqqum; its lightest punishment is sandals of fire that "
        "boil the brain. Muslims are taught to fear it, seek refuge "
        "from it daily, and never despair of Allah's mercy — the "
        "two held together. Sinners of the ummah who enter it will "
        "eventually leave by Allah's mercy and intercession; "
        "eternity in it is for disbelief.",
        ["Quran 2:24", "Quran 37:62-68", "Sahih al-Bukhari 6562",
         "Quran 4:48"],
        "fire fuel people stones Hell punishment"),
    # --------------------------------------------------- quran sciences
    "quran preservation": _e(
        ["quran preserved", "quran changed", "quran corruption",
         "uthmanic codex", "quran compiled", "who compiled quran"],
        "The Quran was memorised by thousands and written down in "
        "the Prophet's ﷺ lifetime; Abu Bakr had it collected into "
        "one mushaf after the battle of Yamamah, and Uthman "
        "standardised the official copies sent to the provinces — "
        "the Uthmanic codex every printed Quran follows today. "
        "Allah promised: 'We sent down the Reminder and We will "
        "guard it.' Manuscript evidence (e.g. the Birmingham "
        "fragments, radiocarbon-dated to the Prophet's ﷺ era) "
        "matches the text recited today.",
        ["Quran 15:9", "Sahih al-Bukhari 4986", "Sahih al-Bukhari 4987"],
        "We sent down Reminder guard it preserve",
        detail="Preservation is both written and oral: an unbroken "
               "chain of memorisers (huffaz) in every generation, "
               "with ijazah chains back to the Prophet ﷺ. Variant "
               "readings (qira'at) are transmitted recitations "
               "within the Uthmanic script, not different Qurans."),
    "qiraat": _e(
        ["qiraat", "qira'at", "seven ahruf", "variant readings",
         "hafs warsh", "different readings quran"],
        "The Quran was revealed in seven ahruf (modes) as an ease "
        "for the Arabs' dialects, and the canonical qira'at — Hafs "
        "(most of the world), Warsh (North/West Africa) and others "
        "— are mass-transmitted recitations of the same text within "
        "the Uthmanic script, differing in pronunciation and a "
        "small number of word forms that complement, never "
        "contradict, the meaning.",
        ["Sahih al-Bukhari 4992", "Sahih Muslim 818"],
        "Quran revealed seven modes recite"),
    "tafsir science": _e(
        ["tafsir", "interpretation quran", "ibn kathir", "exegesis"],
        "Tafsir is explaining the Quran: by the Quran itself first, "
        "then the Prophet's ﷺ sunnah, then the companions' "
        "understanding, then Arabic language and context of "
        "revelation (asbab an-nuzul). Ibn Kathir's tafsir is the "
        "most widely used classical one; as-Sa'di's is a clear "
        "modern summary. A translation is not the Quran — it is one "
        "translator's understanding of its meanings.",
        ["Quran 16:44", "Quran 3:7"],
        "explain people revealed clarification",
        detail="Verses are of two kinds: muhkam (clear, the "
               "foundation) and mutashabih (allegorical/ambiguous). "
               "The people of knowledge refer the ambiguous back to "
               "the clear; those with deviation chase the ambiguous "
               "to sow discord (Quran 3:7) — the classic method for "
               "every misconception verse."),
    "asbab nuzul": _e(
        ["asbab an nuzul", "reason revelation", "context verse revealed",
         "occasion revelation"],
        "Asbab an-nuzul are the occasions verses were revealed — a "
        "question asked, an event, a ruling needed. Knowing them "
        "prevents ripping verses from context: fighting verses "
        "about specific aggressors, or verses about the hypocrites "
        "of Madinah. The wording is general even when the occasion "
        "is specific, which is how the scholars apply verses beyond "
        "their first audience.",
        ["Quran 2:190", "Quran 60:8"],
        "fight those who fight you context"),
    "makki madani": _e(
        ["makki madani", "meccan medinan surahs", "makkah madinah revelation"],
        "Makki surahs (revealed before the Hijrah) focus on tawhid, "
        "the afterlife, prophethood and moral foundations, usually "
        "short and powerful. Madani surahs (after the Hijrah) add "
        "law: prayer details, fasting, zakat, family, finance and "
        "community — because a state now existed to apply them. "
        "Faith first, then legislation: the order itself is a "
        "lesson.",
        ["Quran 17:106", "Sahih al-Bukhari 4993"],
        "Quran revealed stages recite people"),
    "abrogation": _e(
        ["naskh", "abrogation", "abrogated verses", "verse replaced"],
        "Naskh is Allah replacing a ruling with another during the "
        "revelation period — famously alcohol's gradual prohibition "
        "in stages, and the qibla change from Jerusalem to the "
        "Kaaba. It is not contradiction: the Lawgiver eased a "
        "community into rulings, and the final ruling is what "
        "applies. Scholars carefully identify the few abrogated "
        "rulings; most claimed cases are specification or context, "
        "not abrogation.",
        ["Quran 2:106", "Quran 2:144", "Quran 5:90"],
        "abrogate verse bring better similar"),
    "miracles quran": _e(
        ["quran miracles", "scientific miracles", "quran challenge",
         "produce surah like it", "i'jaz"],
        "The Quran's standing miracle is itself: Allah challenges "
        "mankind and jinn to produce even one surah like it, and "
        "1400 years of Arabic masters have not. Its preservation, "
        "its effect on hearts, its accurate accounts of the unseen "
        "and past nations, and verses describing natural phenomena "
        "(embryonic stages, expanding universe, barrier between "
        "seas) are cited by Muslims — carefully, since the Quran "
        "is guidance first, not a science textbook, and tying it to "
        "every theory is a mistake scholars warn against.",
        ["Quran 2:23", "Quran 17:88", "Quran 23:12-14"],
        "produce surah like it challenge"),
    "tajweed hifz": _e(
        ["tajweed", "memorize quran", "hifz", "recitation rules",
         "learn quran recitation"],
        "Tajweed is reciting the Quran as it was revealed — correct "
        "pronunciation points and rules — because changing a letter "
        "can change meaning. Memorising (hifz) the whole Quran is a "
        "beloved tradition; the Prophet ﷺ said the best of you are "
        "those who learn the Quran and teach it, and the "
        "memoriser's parents are crowned on the Day of Judgement. "
        "Start with al-Fatihah and the short surahs, little and "
        "daily, with a teacher to correct you.",
        ["Quran 73:4", "Sahih al-Bukhari 5027", "Sunan Abi Dawud 1453"],
        "recite Quran measured recitation learn teach"),
    "surah kahf friday": _e(
        ["surah kahf", "kahf friday", "read kahf"],
        "Reading Surah al-Kahf (18) on Friday is recommended: light "
        "for the reader between the two Fridays, and its opening "
        "verses protect from the Dajjal's trial. Its four stories — "
        "the cave youths, the garden owner, Musa and al-Khidr, "
        "Dhul-Qarnayn — each answer a trial: faith, wealth, "
        "knowledge, power.",
        ["Sahih Muslim 809", "Quran 18:1-8"],
        "surah cave light Friday protection"),
    "ayat kursi": _e(
        ["ayat al kursi", "ayatul kursi", "verse throne", "2:255"],
        "Ayat al-Kursi (2:255) is the greatest verse in the Quran: "
        "Allah, none worthy of worship but Him, the Ever-Living, "
        "the Sustainer, whom neither drowsiness nor sleep "
        "overtakes, Owner of all in heavens and earth, whose Kursi "
        "extends over them. Whoever recites it at night has a "
        "guardian from Allah until morning, and after each prayer "
        "nothing stands between them and Paradise except death.",
        ["Quran 2:255", "Sahih al-Bukhari 2311"],
        "Allah no god but He Ever Living Sustainer throne"),
    "fatiha": _e(
        ["al fatiha", "fatiha meaning", "opening surah", "umm al kitab"],
        "Al-Fatihah is the Opening, the Mother of the Book, and a "
        "pillar of every rak'ah — no prayer for whoever does not "
        "recite it. In seven verses: praise of Allah, Lord of the "
        "worlds, the Most Merciful, Master of the Day of "
        "Judgement; worship and seeking help; and the dua every "
        "Muslim repeats at least 17 times a day — guide us along "
        "the straight path. Allah answers it verse by verse, per "
        "the hadith qudsi.",
        ["Quran 1:1-7", "Sahih al-Bukhari 756", "Sahih Muslim 395"],
        "praise Allah Lord worlds guide straight path"),
    # --------------------------------------------------- hadith sciences
    "sunnah authority": _e(
        ["sunnah authority", "why follow hadith", "hadith reject",
         "quran only", "quranists", "obey messenger"],
        "The Quran itself commands obeying the Messenger ﷺ and "
        "taking what he gives: 'Whatever the Messenger gives you, "
        "take it; whatever he forbids, abstain.' Prayer times, "
        "rak'ahs, zakat rates, Hajj rites — the Quran commands them "
        "and the sunnah explains them; 'pray as you have seen me "
        "pray.' Rejecting hadith wholesale makes practising Islam "
        "as the Quran commands impossible.",
        ["Quran 59:7", "Quran 4:59", "Sahih al-Bukhari 631"],
        "obey Allah obey Messenger take gives"),
    "hadith authenticity": _e(
        ["hadith authenticity", "sahih hasan daif", "grading hadith",
         "isnad", "chain narration", "weak hadith"],
        "Hadith are graded by their chain (isnad) and text: sahih "
        "(authentic — connected chain of precise, upright narrators, "
        "no hidden defect), hasan (good, slightly less precision), "
        "da'if (weak — a break or unreliable narrator), and mawdu' "
        "(fabricated). Bukhari and Muslim applied the strictest "
        "conditions and are the most authentic books after the "
        "Quran. The science of narrator criticism (rijal) checked "
        "each transmitter's memory, honesty and meetings — a "
        "verification system with no parallel in ancient history.",
        ["Sahih al-Bukhari 1", "Quran 49:6"],
        "verify news truthful report intentions",
        detail="A hadith can be sahih in chain but its application "
               "still needs context: general vs specific, absolute "
               "vs qualified, abrogated vs abrogating. That is why "
               "scholars, not raw search results, derive rulings — "
               "and why Keepsake always shows collection, number "
               "and grading so you can check."),
    "bukhari muslim": _e(
        ["sahih bukhari", "sahih muslim", "bukhari book", "imam bukhari",
         "six books", "kutub sitta"],
        "Imam al-Bukhari (d. 256 AH) travelled the Muslim world "
        "collecting hadith, selecting ~7,500 (with repetitions) from "
        "600,000 by the strictest conditions; his Sahih is the most "
        "authentic book after the Quran. Muslim ibn al-Hajjaj, his "
        "student, compiled the second Sahih, arranged by topic. "
        "With Abu Dawud, at-Tirmidhi, an-Nasa'i and Ibn Majah they "
        "form the six canonical books.",
        ["Sahih al-Bukhari 1", "Sahih Muslim 8"],
        "actions intentions revelation"),
    "madhhab": _e(
        ["madhhab", "madhab", "hanafi maliki shafii hanbali",
         "schools of thought", "four imams", "follow madhhab"],
        "The four madhhabs — Hanafi, Maliki, Shafi'i, Hanbali — are "
        "schools of fiqh: methodologies for deriving rulings from "
        "Quran, sunnah, consensus and analogy, named after great "
        "imams. They agree on the foundations and most rulings, "
        "differing in branches where evidence allows interpretation. "
        "Following a madhhab is following qualified scholarship, "
        "not blind imitation of a man; picking and mixing rulings "
        "by desire is what scholars warn against.",
        ["Quran 16:43", "Quran 4:59"],
        "ask people knowledge if you do not know",
        detail="The imams themselves said: if a hadith is authentic, "
               "that is my madhhab — and differed with each other "
               "respectfully, praying behind one another. Madhhab "
               "fanaticism and declaring other schools deviant "
               "contradicts the imams' own manners."),
    "ijtihad fatwa": _e(
        ["ijtihad", "fatwa", "mufti", "scholar opinion", "ask scholar"],
        "Ijtihad is a qualified scholar exerting full effort to "
        "derive a ruling where texts need interpretation; a fatwa "
        "is that scholar's answer for a questioner. The Prophet ﷺ "
        "said a judge who strives and is right gets two rewards, "
        "and if wrong, one — sincere qualified effort is rewarded "
        "even in error, which is why valid differences exist. "
        "Unqualified fatwas are a serious harm the Prophet ﷺ warned "
        "about.",
        ["Sahih al-Bukhari 7352", "Quran 16:43"],
        "judge strives right reward wrong"),
    "consensus ijma": _e(
        ["ijma", "consensus scholars", "scholarly consensus"],
        "Ijma is the consensus of qualified scholars of an age on a "
        "ruling — the third source after Quran and sunnah. The "
        "Prophet ﷺ said his ummah will not agree upon error. "
        "Established consensus (five prayers, Ramadan fast, "
        "prohibition of alcohol) is not open to reinterpretation; "
        "claims of consensus are themselves checked by scholars.",
        ["Jami` at-Tirmidhi 2167", "Quran 4:115"],
        "community will not agree error consensus"),
}

KNOWLEDGE_EXTRA.update({
    # -------------------------------------------------- worship: prayer
    "prayer times": _e(
        ["prayer times", "salah times", "fajr dhuhr asr maghrib isha",
         "when pray", "five prayers names"],
        "The five prayers: Fajr (dawn, 2 rak'ahs), Dhuhr (midday, "
        "4), Asr (afternoon, 4), Maghrib (sunset, 3), Isha (night, "
        "4). Their times are tied to the sun's position, taught by "
        "Jibreel over two days marking the start and end of each "
        "window. Praying on time is the deed Allah loves most after "
        "iman, and deliberately missing a prayer until its time "
        "exits is a major sin; whoever sleeps through or forgets "
        "prays when they remember.",
        ["Quran 4:103", "Quran 17:78", "Sahih Muslim 612",
         "Sahih al-Bukhari 597"],
        "prayer prescribed times believers establish",
        differences="Asr's start: Hanafi school uses shadow twice "
                    "the object's length, the majority once. Isha "
                    "and Fajr angles at high latitudes are calculated "
                    "by different conventions — follow your local "
                    "mosque's timetable."),
    "how to pray": _e(
        ["how to pray", "pray step by step", "rakah how", "salah how to",
         "teach me prayer"],
        "Stand facing qibla, intend the prayer, say Allahu Akbar, "
        "recite al-Fatihah and some Quran, bow (ruku') saying "
        "Subhana Rabbiyal-Azeem, rise, prostrate (sujud) saying "
        "Subhana Rabbiyal-A'la, sit, prostrate again — that is one "
        "rak'ah. After every two rak'ahs sit for tashahhud; end "
        "with tasleem (as-salamu alaykum) right and left. The "
        "Prophet ﷺ said: pray as you have seen me pray — learn it "
        "practically from someone, it takes one sitting.",
        ["Sahih al-Bukhari 631", "Sahih Muslim 397", "Quran 22:77"],
        "bow prostrate worship Lord pray seen me"),
    "wudu breakers": _e(
        ["what breaks wudu", "breaks my wudu", "wudu breaks", "breaks wudu", "nullifiers wudu", "wudu invalid",
         "fart wudu", "sleep wudu"],
        "Wudu is broken by: anything exiting the private parts "
        "(urine, stool, wind), deep sleep where awareness is lost, "
        "loss of consciousness, and touching the private part "
        "directly according to many scholars. Doubt does not break "
        "it — the Prophet ﷺ said do not leave prayer unless you "
        "hear a sound or smell something; certainty is not removed "
        "by doubt.",
        ["Sahih al-Bukhari 137", "Sahih Muslim 361", "Quran 5:6"],
        "ablution wash prayer nullify doubt",
        differences="Bleeding, vomiting and touching a woman: "
                    "schools differ on whether these break wudu. "
                    "Hanafis: flowing blood breaks it. Shafi'is: "
                    "skin contact with a non-mahram woman breaks it. "
                    "Follow your school consistently."),
    "sunnah prayers": _e(
        ["sunnah prayers", "rawatib", "nafl prayer", "tahajjud",
         "night prayer", "qiyam", "witr", "duha"],
        "Beyond the five obligatory prayers: the rawatib (12 rak'ahs "
        "around the obligatory ones — whoever prays them, Allah "
        "builds him a house in Paradise), Witr at night (the "
        "Prophet ﷺ never left it), Tahajjud in the last third of "
        "the night when Allah descends and asks who is calling on "
        "Him, and Duha in the forenoon. Voluntary prayers also "
        "patch deficiencies in the obligatory ones on Judgement "
        "Day.",
        ["Sahih Muslim 728", "Sahih al-Bukhari 1145",
         "Jami` at-Tirmidhi 413"],
        "twelve rakahs house Paradise night prayer"),
    "jumuah": _e(
        ["jumuah", "friday prayer", "jummah", "khutbah"],
        "Jumu'ah is the Friday congregational prayer replacing "
        "Dhuhr: two rak'ahs after the imam's khutbah, obligatory "
        "for resident adult men. Allah commands leaving trade when "
        "called to it. Its etiquettes: ghusl, best clothes, "
        "perfume, arriving early, reading al-Kahf, sending salawat "
        "on the Prophet ﷺ, and seeking the hour when dua is "
        "answered. Talking during the khutbah nullifies its reward.",
        ["Quran 62:9", "Sahih al-Bukhari 881", "Sahih Muslim 857"],
        "Friday prayer called leave trade remembrance"),
    "congregation mosque": _e(
        ["congregation prayer", "jamaah", "pray mosque", "imam prayer",
         "masjid etiquette"],
        "Praying in congregation is 27 times better than praying "
        "alone. Rows are straightened, the imam is followed without "
        "preceding him, and the mosque is entered with the right "
        "foot and a dua for mercy, left with the left foot asking "
        "Allah's bounty. Mosques are Allah's houses — kept clean, "
        "no buying/selling or lost-item announcements inside.",
        ["Sahih al-Bukhari 645", "Sahih Muslim 713", "Quran 9:18"],
        "congregation twenty seven degrees mosque"),
    "adhan iqamah": _e(
        ["adhan", "azan", "call to prayer", "iqamah", "muezzin"],
        "The adhan announces prayer time: Allahu Akbar, the "
        "shahada, come to prayer, come to success. The listener "
        "repeats after the muezzin, then sends salawat and asks "
        "Allah to grant the Prophet ﷺ al-Wasilah — earning his "
        "intercession. Between adhan and iqamah dua is not "
        "rejected. The muezzins will have the longest necks on "
        "Judgement Day, an honour.",
        ["Sahih Muslim 384", "Sunan Abi Dawud 521", "Quran 62:9"],
        "call prayer success muezzin repeat"),
    "missed prayers qada": _e(
        ["missed prayer", "qada prayer", "make up prayers",
         "forgot prayer", "overslept fajr"],
        "Whoever forgets a prayer or sleeps through it prays it "
        "when they remember — there is no expiation except that. "
        "Deliberately missed prayers: repent sincerely and make "
        "them up according to the majority; some scholars say "
        "repentance plus abundant voluntary prayers for years of "
        "deliberate abandonment. Either way, start praying now and "
        "do not let the backlog stop you.",
        ["Sahih Muslim 684", "Sahih al-Bukhari 597"],
        "forgets prayer sleeps pray remembers",
        differences="Majority: make up every missed prayer. Ibn "
                    "Taymiyyah and others: deliberate abandonment "
                    "cannot be made up, only repented from with "
                    "much voluntary prayer. Both agree: repentance "
                    "and praying from today are non-negotiable."),
    "travel prayer qasr": _e(
        ["qasr", "shorten prayer travel", "travel prayer", "combine prayers",
         "jam prayers", "musafir"],
        "The traveller shortens four-rak'ah prayers to two (qasr) — "
        "a charity from Allah, accept His charity — and may combine "
        "Dhuhr with Asr and Maghrib with Isha. Allah mentions "
        "shortening in the Quran even without fear of enemies. "
        "Fajr and Maghrib are never shortened.",
        ["Quran 4:101", "Sahih Muslim 686"],
        "travel shorten prayer no blame",
        differences="Distance and duration that count as travel "
                    "differ by school (roughly 80km; Hanafi 15 days "
                    "intention, others 4). Combining without travel "
                    "for genuine hardship is allowed by some "
                    "scholars citing Ibn Abbas's hadith."),
    "sick prayer": _e(
        ["pray sitting", "sick prayer", "pray in bed", "cannot stand prayer"],
        "Pray standing; if you cannot, sitting; if you cannot, on "
        "your side — the Prophet's ﷺ instruction to Imran ibn "
        "Husayn. Islam never drops prayer from the conscious "
        "believer; it adjusts its form to ability. Allah does not "
        "burden a soul beyond its capacity.",
        ["Sahih al-Bukhari 1117", "Quran 2:286"],
        "pray standing sitting side capacity"),
    "eid prayer": _e(
        ["eid prayer", "eid al fitr", "eid al adha", "takbir eid"],
        "Eid al-Fitr (1 Shawwal, after Ramadan) and Eid al-Adha "
        "(10 Dhul-Hijjah, during Hajj) begin with a two-rak'ah "
        "congregational prayer with extra takbirs, then a khutbah. "
        "Eat dates before Fitr prayer, after Adha prayer from the "
        "sacrifice; wear your best, take different routes, greet "
        "people. Zakat al-Fitr is due before the Fitr prayer.",
        ["Sahih al-Bukhari 953", "Sahih Muslim 889", "Quran 108:2"],
        "eid prayer sacrifice Lord"),
    "istikhara": _e(
        ["istikhara", "guidance prayer", "decision dua", "istikharah"],
        "Istikhara is the prayer for guidance in a decision: pray "
        "two rak'ahs, then the dua asking Allah — who knows and we "
        "do not — to decree the matter if good for your religion, "
        "life and end, or turn it away. Then consult people, decide, "
        "and move; istikhara is not waiting for a dream, though "
        "inclination of the heart after it is a sign.",
        ["Sahih al-Bukhari 1166", "Quran 3:159"],
        "consult decide trust Allah guidance"),
    "janazah prayer detail": _e(
        ["salat janazah how", "funeral prayer how", "pray janazah steps"],
        "Janazah prayer: stand, four takbirs — after the first, "
        "al-Fatihah; after the second, salawat on the Prophet ﷺ; "
        "after the third, dua for the deceased; after the fourth, "
        "a short dua, then tasleem. No bowing or prostration. "
        "Whoever prays it gets a qirat of reward, whoever also "
        "attends burial gets two — like two great mountains.",
        ["Sahih al-Bukhari 1325", "Sahih Muslim 945"],
        "funeral prayer reward qirat mountains"),
    "rain eclipse prayer": _e(
        ["rain prayer", "istisqa", "eclipse prayer", "kusuf"],
        "At drought, istisqa: the community goes out humbly, prays "
        "two rak'ahs and makes dua for rain, as the Prophet ﷺ did. "
        "At a solar or lunar eclipse, kusuf prayer: long recitation "
        "and bowing in congregation, with charity and dua — the "
        "Prophet ﷺ said the sun and moon are signs of Allah, not "
        "eclipsed for anyone's death, so pray when you see them.",
        ["Sahih al-Bukhari 1044", "Sahih al-Bukhari 1027"],
        "eclipse signs Allah pray rain dua"),
    # -------------------------------------------------- fasting / zakat
    "fasting rules": _e(
        ["fasting rules", "what breaks fast", "breaks the fast", "invalidates fast",
         "eat forget fasting", "suhoor iftar"],
        "The fast is abstaining from food, drink and marital "
        "relations from dawn (Fajr) to sunset (Maghrib) with "
        "intention. Eating forgetfully does not break it — Allah "
        "fed you; continue. Intentionally eating, drinking or "
        "intercourse breaks it; intercourse requires expiation "
        "(kaffarah). Suhoor is blessed even if a sip of water; "
        "hastening iftar at sunset is the sunnah.",
        ["Quran 2:187", "Sahih al-Bukhari 1933", "Sahih Muslim 1095"],
        "eat drink dawn sunset fast complete night",
        differences="Injections, inhalers, eye drops, blood tests: "
                    "contemporary scholars mostly permit non-nutritive "
                    "medical routes; nutritive IV breaks the fast. "
                    "Vomiting unintentionally does not break it."),
    "fasting excuses": _e(
        ["who exempt fasting", "pregnant fasting", "sick fasting",
         "menstruation fasting", "make up fasts", "fidyah"],
        "The sick and travellers may break the fast and make up the "
        "days later; menstruating and postnatal women must not fast "
        "and make up the days (not the prayers). The permanently "
        "unable elderly feed a poor person per day (fidyah). "
        "Pregnant/breastfeeding women who fear harm may break it — "
        "schools differ on make-up vs feeding. Allah intends ease, "
        "not hardship.",
        ["Quran 2:184-185", "Sahih al-Bukhari 321"],
        "sick travelling days ease hardship fast"),
    "voluntary fasts": _e(
        ["monday thursday fast", "ashura fast", "arafah fast",
         "white days fast", "shawwal fast", "voluntary fasting"],
        "Beloved voluntary fasts: Mondays and Thursdays (deeds are "
        "presented), the white days (13th-15th lunar), six of "
        "Shawwal after Ramadan (like fasting the year), Ashura "
        "(10 Muharram, expiates the past year) with a day before or "
        "after, and Arafah (9 Dhul-Hijjah, expiates past and coming "
        "year — for non-pilgrims). Fasting every day is discouraged; "
        "Dawud's alternate-day fast is the peak.",
        ["Sahih Muslim 1162", "Sahih Muslim 1164",
         "Jami` at-Tirmidhi 747"],
        "fast Monday Thursday deeds presented expiates"),
    "zakat rules": _e(
        ["zakat", "what is zakat", "zakat rules", "nisab", "zakat on gold", "zakat gold", "zakat money",
         "who receives zakat", "zakat calculator"],
        "Zakat is due on money, gold, silver and trade goods held a "
        "lunar year above nisab (85g gold equivalent), at 2.5%. It "
        "goes only to Allah's eight categories: the poor, needy, "
        "its administrators, hearts to reconcile, freeing captives, "
        "debtors, in Allah's path, and the stranded traveller. It "
        "is not given to one's own dependents or (per majority) to "
        "build mosques. Withholding it is threatened severely in "
        "the Quran; paying it purifies wealth.",
        ["Quran 9:60", "Quran 9:34-35", "Sahih al-Bukhari 1403"],
        "zakat poor needy debtors categories wealth",
        differences="Zakat on women's worn gold jewellery: Hanafis "
                    "require it, majority exempt jewellery worn for "
                    "adornment. Modern assets (stocks, pensions, "
                    "crypto) are zakatable by their trade value per "
                    "most contemporary scholars."),
    "zakat fitr": _e(
        ["zakat al fitr", "fitrana", "sadaqat al fitr"],
        "Zakat al-Fitr is due from every Muslim who has food beyond "
        "the day's need, for themselves and dependents: a sa' "
        "(~2.5-3kg) of staple food given to the poor before the Eid "
        "prayer, purifying the fast from idle talk and feeding the "
        "needy on Eid. Given after the prayer it counts as ordinary "
        "charity.",
        ["Sahih al-Bukhari 1503", "Sunan Abi Dawud 1609"],
        "zakat fitr food poor Eid purification"),
    "sadaqah": _e(
        ["sadaqah", "charity islam", "sadaqah jariyah", "giving charity"],
        "Sadaqah is voluntary charity beyond zakat — and broader "
        "than money: a smile, removing harm from a road, a kind "
        "word are all sadaqah. Sadaqah jariyah keeps rewarding "
        "after death: a well dug, knowledge taught, a righteous "
        "child praying for you. Charity does not decrease wealth; "
        "it extinguishes sin as water extinguishes fire.",
        ["Quran 2:261", "Sahih Muslim 1631", "Jami` at-Tirmidhi 614"],
        "charity grain seven ears Allah multiplies"),
    # -------------------------------------------------- hajj / umrah
    "umrah": _e(
        ["umrah", "lesser pilgrimage", "umrah how"],
        "Umrah: enter ihram at the miqat, tawaf seven circuits "
        "around the Kaaba, sa'i seven lengths between Safa and "
        "Marwah, then shave or trim the hair. It can be done any "
        "time of year; Umrah in Ramadan equals a Hajj in reward "
        "with the Prophet ﷺ. Umrah to Umrah expiates sins between "
        "them.",
        ["Sahih al-Bukhari 1773", "Sahih Muslim 1349", "Quran 2:196"],
        "umrah pilgrimage complete Allah"),
    "hajj rites": _e(
        ["hajj rites", "hajj steps", "arafah", "mina", "muzdalifah",
         "stoning jamarat", "ihram"],
        "Hajj (8-13 Dhul-Hijjah): ihram and Mina on the 8th; the "
        "9th at Arafah — 'Hajj is Arafah' — standing in dua until "
        "sunset; night at Muzdalifah; the 10th: stoning Jamrat "
        "al-Aqabah, sacrifice, shaving, tawaf al-ifadah; days of "
        "tashreeq in Mina stoning the three jamarat; farewell "
        "tawaf. An accepted Hajj has no reward but Paradise, and "
        "the pilgrim returns as the day their mother bore them.",
        ["Sahih al-Bukhari 1521", "Jami` at-Tirmidhi 889",
         "Quran 2:197-200"],
        "hajj arafah pilgrimage rites remember Allah"),
    "kaaba black stone": _e(
        ["kaaba", "black stone", "hajar al aswad", "kiswah", "zamzam"],
        "The Kaaba is the first house established for mankind's "
        "worship, raised by Ibrahim and Isma'il; Muslims face it in "
        "prayer worldwide (qibla). The Black Stone is kissed or "
        "pointed to in tawaf following the Prophet ﷺ — Umar said: "
        "you are a stone that neither harms nor benefits; had I not "
        "seen the Prophet ﷺ kiss you I would not. Zamzam water is "
        "blessed; the Prophet ﷺ called it food that nourishes and "
        "a cure for illness.",
        ["Quran 3:96", "Quran 2:127", "Sahih al-Bukhari 1597",
         "Sahih Muslim 2473"],
        "first house mankind Bakkah blessed guidance"),
    "madinah prophets mosque": _e(
        ["madinah", "prophets mosque", "masjid nabawi", "rawdah",
         "visit madinah"],
        "Al-Masjid an-Nabawi in Madinah: a prayer there is better "
        "than a thousand elsewhere except al-Masjid al-Haram. The "
        "Rawdah, between the Prophet's ﷺ house and minbar, is a "
        "garden of Paradise. Visiting Madinah, praying in his "
        "mosque and greeting him at his grave with salam is "
        "beloved — while worship and dua are directed to Allah "
        "alone.",
        ["Sahih al-Bukhari 1190", "Sahih Muslim 1394"],
        "prayer mosque thousand Rawdah garden Paradise"),
    "masjid aqsa": _e(
        ["masjid al aqsa", "al aqsa", "jerusalem islam", "dome rock",
         "isra miraj"],
        "Al-Masjid al-Aqsa in Jerusalem is Islam's third holiest "
        "mosque, the first qibla, and the destination of the "
        "Prophet's ﷺ night journey (Isra) before his ascension "
        "(Mi'raj), where the five prayers were prescribed. Prayer "
        "there is multiplied; journeying for worship is only to "
        "three mosques: al-Haram, an-Nabawi and al-Aqsa.",
        ["Quran 17:1", "Sahih al-Bukhari 1189", "Sahih Muslim 162"],
        "night journey Sacred Mosque farthest mosque blessed"),
    # -------------------------------------------------- purity / dress
    "ghusl wudu details": _e(
        ["ghusl how", "ghusl after janabah", "bath janabah steps", "full bath islam"],
        "Ghusl: intention, wash hands, wash private parts, perform "
        "wudu, pour water over the head three times reaching the "
        "roots, then wash the whole body right side then left. The "
        "minimum that lifts major impurity is water covering the "
        "entire body. Required after janabah, and after "
        "menstruation/postnatal bleeding ends, before prayer.",
        ["Quran 5:6", "Sahih al-Bukhari 248", "Sahih Muslim 316"],
        "wash body purification janabah water"),
    "menstruation rulings": _e(
        ["menstruation islam", "period prayer", "hayd", "praying period",
         "fasting period"],
        "During menstruation a woman does not pray or fast; she "
        "makes up the fasts but not the prayers — Aisha's explicit "
        "report. She can make dhikr, dua, listen to Quran, and "
        "attend Eid gatherings without praying. Intercourse is "
        "prohibited during it (Quran 2:222), other intimacy is "
        "allowed. It is a natural state Allah decreed for the "
        "daughters of Adam, never a shame or impurity of the "
        "person.",
        ["Quran 2:222", "Sahih al-Bukhari 321", "Sahih Muslim 335"],
        "menstruation keep away wives purity"),
    "beard clothing men": _e(
        ["beard islam", "grow beard", "men clothing", "silk gold men",
         "isbal trousers"],
        "The Prophet ﷺ commanded letting the beard grow and trimming "
        "the moustache, differing from the polytheists. Gold and "
        "silk are prohibited for men, permitted for women. Garments "
        "dragging below the ankles out of pride are threatened; "
        "scholars differ on without pride. Modesty and cleanliness "
        "are the dress code's spirit for both sexes.",
        ["Sahih al-Bukhari 5892", "Sunan Abi Dawud 4057",
         "Sahih al-Bukhari 5787"],
        "beard grow moustache trim gold silk men",
        differences="Beard obligation: majority hold growing it "
                    "obligatory and shaving haram; some Shafi'i "
                    "scholars hold it recommended. Trimming beyond "
                    "a fistful is reported from Ibn Umar."),
    "awrah modesty": _e(
        ["awrah", "modesty men women", "lower gaze", "free mixing",
         "ikhtilat"],
        "Awrah is what must be covered: for men navel to knees "
        "(majority), for women before non-mahram men everything "
        "except face and hands (majority; some include face). Both "
        "sexes are commanded to lower the gaze and guard chastity "
        "before dress is mentioned. Unnecessary free mixing and "
        "being alone with a non-mahram (khalwa) are prohibited as "
        "doors to zina; normal respectful interaction for need — "
        "work, study, trade — happened in the Prophet's ﷺ society.",
        ["Quran 24:30-31", "Quran 33:59", "Sahih al-Bukhari 3006"],
        "lower gaze guard chastity believing men women",
        differences="Face covering (niqab): obligatory per many "
                    "Hanbali and some other scholars, recommended "
                    "per majority. Both sides cite 24:31 and 33:59; "
                    "it is a respected difference, not a loyalty "
                    "test."),
    "tattoos piercing": _e(
        ["tattoo islam", "tattoos haram", "piercing islam",
         "eyebrow plucking"],
        "Tattooing is prohibited in explicit hadith — the Prophet ﷺ "
        "cursed the tattooer and the one tattooed — as changing "
        "Allah's creation permanently. Ear piercing for women was "
        "present in the Prophet's ﷺ time and is permitted by "
        "majority; other body piercings and eyebrow plucking are "
        "disputed/prohibited in texts. A revert's old tattoos need "
        "no removal if harmful or costly; repentance suffices.",
        ["Sahih al-Bukhari 5931", "Quran 4:119"],
        "tattoo curse change creation Allah"),
})

KNOWLEDGE_EXTRA.update({
    # -------------------------------------------------- family
    "choosing spouse": _e(
        ["choosing spouse", "marriage criteria", "look at spouse",
         "engagement islam", "khitbah"],
        "Choose for religion and character first — the Prophet ﷺ "
        "warned that refusing such a suitor spreads corruption. "
        "Looking at a prospective spouse is recommended (he told a "
        "companion to look, it is more likely to create lasting "
        "affection), with a mahram present. Engagement (khitbah) is "
        "a promise, not a contract: the couple remain non-mahram "
        "until nikah.",
        ["Jami` at-Tirmidhi 1084", "Jami` at-Tirmidhi 1087",
         "Sahih al-Bukhari 5090"],
        "marry religion character choose spouse look"),
    "mahr walima": _e(
        ["mahr amount", "dowry islam", "walima", "wedding feast"],
        "Mahr is the bride's exclusive right, agreed in the "
        "contract, prompt or deferred; the best marriages are the "
        "easiest in cost, and the Prophet ﷺ married with mahr as "
        "simple as teaching Quran or an iron ring. Walima, the "
        "wedding feast by the groom, is a confirmed sunnah — even "
        "with one sheep — and invitations should include the poor.",
        ["Quran 4:4", "Sahih al-Bukhari 5155", "Sahih Muslim 1427"],
        "mahr women gift walima feast sheep"),
    "divorce talaq": _e(
        ["divorce islam", "talaq", "khula", "iddah", "waiting period",
         "three talaq"],
        "Divorce is permitted but the most hated of permitted "
        "things to Allah. Talaq is pronounced in a period of purity "
        "without intercourse, one at a time, with iddah (waiting "
        "period — three menstrual cycles, or until delivery if "
        "pregnant) during which she stays in the home and "
        "reconciliation is possible; after a third, irrevocable. "
        "Khula is the wife seeking release, typically returning "
        "mahr, when she cannot remain. Arbiters from both families "
        "are Allah's first prescription when breach is feared.",
        ["Quran 2:229-232", "Quran 65:1-4", "Quran 4:35",
         "Sunan Abi Dawud 2178"],
        "divorce twice retain kindness release waiting",
        differences="Three talaqs in one sitting: majority count "
                    "three; Ibn Taymiyyah/Ibn al-Qayyim and many "
                    "contemporary fatwa bodies count one. Anger, "
                    "joking and writing talaq have detailed rulings "
                    "— a real case needs a scholar with the exact "
                    "words and state."),
    "children upbringing": _e(
        ["children islam", "raising kids", "parenting islam",
         "teach children prayer", "aqiqah"],
        "Children are a trust (amanah): name them well, aqiqah on "
        "the seventh day (two sheep for a boy, one for a girl), "
        "teach prayer at seven and discipline for it at ten, "
        "instil Quran and manners before the world does. The "
        "Prophet ﷺ kissed children, played with them, shortened "
        "prayer hearing a baby cry, and said whoever does not show "
        "mercy will not be shown mercy. Justice between children in "
        "gifts is commanded.",
        ["Sunan Abi Dawud 495", "Sahih al-Bukhari 5997",
         "Sahih al-Bukhari 2587", "Quran 66:6"],
        "children prayer seven teach family fire"),
    "contraception abortion": _e(
        ["contraception islam", "birth control", "abortion islam",
         "family planning"],
        "Contraception ('azl and modern reversible methods) is "
        "permitted by majority with both spouses' consent, for "
        "spacing and health. Permanent sterilisation is generally "
        "prohibited except medical necessity. Abortion: after "
        "ensoulment (120 days, per the hadith of creation stages) "
        "it is prohibited except to save the mother's life; before "
        "that schools differ, from permitted with excuse to "
        "prohibited — a grave matter for a scholar and doctor "
        "together, never casual.",
        ["Sahih al-Bukhari 5207", "Sahih Muslim 2643", "Quran 17:31"],
        "contraception children poverty provision soul"),
    "breastfeeding radaah": _e(
        ["breastfeeding islam", "radaah", "milk kinship", "wet nurse"],
        "Breastfeeding creates milk kinship: a child nursed by a "
        "woman (five known feedings, majority) within the first two "
        "years becomes her milk-child, unmarriageable to her and "
        "her children like blood relations. The Quran lists "
        "milk-mothers and milk-sisters among prohibited marriages. "
        "Mothers are encouraged to nurse two full years if they "
        "wish, with the father providing support.",
        ["Quran 4:23", "Quran 2:233", "Sahih Muslim 1452"],
        "mothers suckle children two years milk"),
    "mahram": _e(
        ["mahram", "who is mahram", "non mahram", "travel woman mahram"],
        "A mahram is a close relative one can never marry — father, "
        "brother, son, uncle, grandfather, father-in-law, milk "
        "relatives — before whom a woman need not observe hijab and "
        "with whom she may travel and be alone. A husband's brother "
        "is famously not a mahram: 'the in-law is death,' the "
        "Prophet ﷺ warned about casual seclusion. Cousins are not "
        "mahrams.",
        ["Quran 24:31", "Sahih al-Bukhari 5232", "Sahih Muslim 1341"],
        "mahram travel woman brother in law death"),
    "polygyny conditions": _e(
        ["second wife", "polygyny conditions", "wife permission polygamy"],
        "A man may marry up to four if he can do justice in "
        "provision, housing and nights; emotional equality is "
        "beyond human capacity and Allah excuses it while warning "
        "against inclining completely to one. The first wife's "
        "permission is not a classical condition, but honesty, "
        "kindness and her right to stipulate in her contract are "
        "real considerations scholars discuss; secret second "
        "marriages that wrong the first wife violate the spirit "
        "and often the letter.",
        ["Quran 4:3", "Quran 4:129", "Sunan Abi Dawud 2133"],
        "justice wives incline one fear cannot"),
    # -------------------------------------------------- food
    "halal meat": _e(
        ["halal meat", "slaughter islam", "dhabihah", "zabiha",
         "meat people book", "kosher"],
        "Halal meat: an animal slaughtered with Allah's name, "
        "cutting the throat vessels, blood drained, animal treated "
        "kindly — sharpen the knife, spare it seeing others "
        "slaughtered. The food of the People of the Book is lawful "
        "(Quran 5:5), which scholars apply differently to modern "
        "industrial slaughter in Christian-majority countries; "
        "many require hand slaughter with tasmiyah, others accept "
        "kosher and certified methods. Carrion, blood, pork and "
        "what is dedicated to other than Allah are prohibited.",
        ["Quran 5:3", "Quran 5:5", "Sahih Muslim 1955"],
        "food People Book lawful slaughter name Allah",
        differences="Machine slaughter, stunning, and meat in the "
                    "West are live contemporary differences. The "
                    "agreed core: tasmiyah, a real cut, blood "
                    "drained, no pork/carrion. Follow a scholar/"
                    "certification you trust rather than arguing "
                    "at the table."),
    "seafood gelatin": _e(
        ["seafood halal", "fish islam", "gelatin halal", "shellfish",
         "prawns halal"],
        "Sea game is lawful in the Quran and the sea's dead are "
        "halal per hadith; majority permit all fish and seafood, "
        "Hanafis restrict to fish (excluding shellfish and others). "
        "Gelatin: from halal-slaughtered or fish sources is fine; "
        "pork gelatin is prohibited by majority, with a minority "
        "view of transformation (istihalah) permitting it — check "
        "labels, alternatives are common now.",
        ["Quran 5:96", "Sunan Abi Dawud 83"],
        "sea game lawful food water pure dead halal"),
    "eating manners": _e(
        ["eating manners", "bismillah eating", "eat right hand",
         "food etiquette islam"],
        "Say bismillah, eat with the right hand, eat from what is "
        "in front of you, do not criticise food, share — food for "
        "two suffices three — and praise Allah after. The Prophet "
        "ﷺ ate sitting humbly, licked his fingers, and taught that "
        "a third of the stomach for food, a third for drink, a "
        "third for breath. Feeding others is among the best deeds.",
        ["Sahih al-Bukhari 5376", "Sahih Muslim 2052",
         "Jami` at-Tirmidhi 2380"],
        "eat right hand bismillah food share"),
    "smoking vaping drugs": _e(
        ["smoking islam", "cigarettes haram", "vaping islam",
         "drugs islam", "weed marijuana", "shisha hookah"],
        "Smoking is prohibited by the overwhelming majority of "
        "contemporary scholars: it harms the body Allah entrusted, "
        "wastes wealth, and harms others — 'no harm and no "
        "reciprocating harm.' The same applies to vaping and "
        "shisha. Intoxicating drugs fall under khamr's prohibition: "
        "every intoxicant is haram, whatever its form. Addiction "
        "is treated with repentance, help and patience, not shame "
        "alone.",
        ["Quran 2:195", "Sunan Ibn Majah 2340", "Sahih Muslim 2003"],
        "do not throw hands destruction harm intoxicant"),
    "gambling lottery": _e(
        ["gambling islam", "lottery haram", "betting", "casino",
         "maysir"],
        "Gambling (maysir) is prohibited alongside alcohol in the "
        "Quran as filth from Shaytan's work, sowing enmity and "
        "turning from prayer. Lotteries, betting, casino games and "
        "prize draws where you pay for a chance are gambling; a "
        "free prize with no entry cost is not. Wealth must come "
        "from trade, work and lawful means, not others' losses.",
        ["Quran 5:90-91", "Quran 2:219"],
        "gambling intoxicants filth Satan enmity"),
    # -------------------------------------------------- finance
    "mortgage loan": _e(
        ["mortgage islam", "house loan", "buy house interest",
         "student loan", "credit card islam"],
        "Interest-based loans are riba, prohibited — including "
        "mortgages and credit cards where interest is paid. "
        "Alternatives scholars approve: murabaha (cost-plus sale), "
        "diminishing musharakah (shared ownership rent-to-own), "
        "ijarah leasing, saving, family loans. Some contemporary "
        "scholars permit a conventional mortgage under necessity "
        "for a first home in the West; the majority position "
        "remains prohibition. A credit card paid in full monthly "
        "without interest is permitted by many scholars, with "
        "caution about the contract clause.",
        ["Quran 2:275", "Quran 2:278-279", "Sahih Muslim 1598"],
        "riba interest trade permitted forbidden loan",
        differences="This is a real contemporary difference. The "
                    "European Council for Fatwa permitted mortgages "
                    "under conditions; most scholars and fatwa "
                    "bodies do not. Nobody permits riba for "
                    "investment or luxury — the dispute is only "
                    "necessity housing."),
    "crypto stocks": _e(
        ["crypto islam", "bitcoin halal", "stocks islam", "investing halal",
         "trading islam", "forex"],
        "Investing in halal businesses is permitted: shares are "
        "ownership, profit from real trade is lawful. Screens "
        "scholars use: core business halal (no alcohol, gambling, "
        "conventional banking/insurance), low interest-bearing "
        "debt, purify dividends of any interest portion. Crypto: "
        "scholars differ — some permit established coins as digital "
        "assets/currency, others prohibit due to gharar (excessive "
        "uncertainty), gambling-like speculation and no intrinsic "
        "backing. Day-trading leverage and margin involve riba and "
        "gambling elements most scholars prohibit.",
        ["Quran 2:275", "Quran 4:29"],
        "trade mutual consent wealth unjustly",
        differences="Crypto is genuinely unsettled among qualified "
                    "scholars. Agreed: fraud, rug pulls, leveraged "
                    "gambling and interest products are haram "
                    "regardless. Invest only what you can lose, "
                    "without debt."),
    "insurance": _e(
        ["insurance islam", "car insurance", "health insurance",
         "life insurance", "takaful"],
        "Conventional commercial insurance is prohibited by the "
        "majority of contemporary scholars due to gharar "
        "(uncertainty), gambling-like exchange and riba in "
        "investments; takaful (cooperative risk-sharing) is the "
        "approved alternative. Where insurance is legally required "
        "(car liability, employer health cover) scholars permit "
        "taking the minimum required. Life insurance is the most "
        "disputed; takaful family cover exists.",
        ["Quran 5:2", "Sahih Muslim 1513"],
        "cooperate righteousness piety uncertainty sale"),
    "debt workers rights": _e(
        ["debt islam", "debt borrowing", "workers wages", "borrowing money", "workers rights", "wages islam",
         "employer rights"],
        "Debt is serious: the martyr is forgiven everything except "
        "debt, and the Prophet ﷺ sought refuge from it. Lending "
        "interest-free is charity; giving a debtor respite or "
        "forgiving is greatly rewarded. Workers: pay the wage "
        "before the sweat dries; withholding wages is among the "
        "sins Allah Himself will dispute on Judgement Day. "
        "Contracts and trusts must be honoured in full.",
        ["Sahih Muslim 1886", "Sunan Ibn Majah 2443", "Quran 2:280",
         "Quran 5:1"],
        "debt respite hardship wage worker sweat"),
    "bribery cheating": _e(
        ["bribery islam", "cheating exam", "fraud islam", "scam",
         "stealing islam"],
        "Bribery (rishwah) is cursed in hadith — giver and taker. "
        "Cheating in exams, fraud, scams and theft are consuming "
        "wealth unjustly, prohibited in the Quran; the Prophet ﷺ "
        "said whoever cheats is not of us. Repentance requires "
        "restoring rights: return what was taken, or its value, "
        "and seek the person's pardon where possible.",
        ["Jami` at-Tirmidhi 1337", "Sahih Muslim 102", "Quran 4:29"],
        "cheats not of us wealth unjustly bribery"),
    # -------------------------------------------------- modern life
    "voting politics": _e(
        ["voting islam", "vote muslim", "politics islam",
         "democracy islam", "elections"],
        "Voting in non-Muslim countries: many contemporary scholars "
        "permit and even encourage it as choosing the lesser harm "
        "and protecting Muslim interests — a civic testimony and "
        "cooperation in good. Others abstain on principle. "
        "Supporting oppression, lying in campaigns, and tribal "
        "partisanship ('asabiyyah) are prohibited either way. "
        "Justice and public interest (maslahah) are the Quran's "
        "political compass.",
        ["Quran 4:135", "Quran 5:8", "Quran 42:38"],
        "stand justice witnesses Allah consultation affairs"),
    "sharia meaning": _e(
        ["sharia", "shariah law", "hudud", "islamic law",
         "sharia punishment"],
        "Sharia literally means the path to water — Allah's guidance "
        "for worship, family, finance, ethics and law, most of it "
        "personal practice (prayer, fasting, honesty) not courts. "
        "Hudud are a small set of fixed penalties for specific "
        "crimes with extremely strict evidence (e.g. four "
        "eyewitnesses for zina) and the principle of averting them "
        "by doubts; historically they were rare. Fiqh is human "
        "understanding of sharia, which is why schools differ.",
        ["Quran 45:18", "Jami` at-Tirmidhi 1424"],
        "path law religion follow desires avert hudud doubts"),
    "birthday christmas greetings": _e(
        ["birthday islam", "celebrate birthday", "merry christmas muslim",
         "halloween islam", "new year muslim", "valentines"],
        "The two Eids are Islam's festivals. Birthdays: scholars "
        "differ — many prohibit celebrating as imitation of "
        "religious festivals, others permit a simple family "
        "gathering without religious meaning. Greeting Christians "
        "at Christmas: a large body of contemporary scholars "
        "permits a kind greeting as good neighbourliness without "
        "affirming theology; classical stricter views prohibit "
        "congratulating religious festivals. Halloween and "
        "Valentine's celebrations are generally avoided. Kindness "
        "to neighbours and family is commanded regardless.",
        ["Quran 60:8", "Sahih al-Bukhari 6014"],
        "kindness justly neighbours good treatment",
        differences="These are ijtihad matters where sincere "
                    "scholars differ. Agreed: participating in "
                    "another religion's worship is not permitted; "
                    "kindness and family ties are."),
    "social media gaming": _e(
        ["social media islam", "gaming islam", "video games haram",
         "movies islam", "tv shows"],
        "Entertainment is judged by content and effect: games, "
        "films and social media that involve haram content "
        "(pornography, gambling mechanics, mocking religion), "
        "waste prayer time, or addict and harm are prohibited to "
        "that extent; clean recreation that refreshes is permitted "
        "— the Prophet ﷺ raced Aisha and watched Abyssinians "
        "perform in the mosque. Time is a trust you will be asked "
        "about.",
        ["Sahih al-Bukhari 454", "Jami` at-Tirmidhi 2417",
         "Quran 23:3"],
        "turn away idle talk time asked youth"),
    "dating relationships": _e(
        ["dating islam", "girlfriend boyfriend", "relationship before marriage",
         "talking stage", "haram relationship"],
        "Islam channels attraction into marriage: no dating, "
        "seclusion or physical contact before nikah, because Allah "
        "says do not approach zina — the steps toward it are "
        "blocked, not just the act. Getting to know a prospective "
        "spouse happens with family/mahram involved, purposefully "
        "and briefly. If feelings exist, the prophetic answer is "
        "marriage: 'We have not seen anything better for two who "
        "love each other than marriage.'",
        ["Quran 17:32", "Sunan Ibn Majah 1847", "Sahih al-Bukhari 5065"],
        "approach zina marriage young able"),
    "mental health": _e(
        ["depression islam", "anxiety islam", "mental health muslim",
         "suicide islam", "self harm", "therapy islam"],
        "Depression and anxiety are illnesses, not weak faith — the "
        "Prophet ﷺ himself grieved deeply in the Year of Sorrow, "
        "and Ya'qub wept until his eyes whitened. Islam commands "
        "seeking treatment: 'Allah has not sent down a disease "
        "without sending its cure.' Therapy, medication, dua, "
        "dhikr and community belong together. Suicide is "
        "prohibited — life is Allah's trust — and the person "
        "struggling is met with help and mercy, never condemnation; "
        "if you are in crisis, reach out to people and "
        "professionals immediately, that is part of the religion.",
        ["Sahih al-Bukhari 5678", "Quran 12:84", "Quran 13:28",
         "Quran 4:29"],
        "hearts find rest remembrance Allah cure disease"),
    "organ donation medicine": _e(
        ["organ donation islam", "blood donation", "vaccines islam",
         "medicine islam", "ivf islam"],
        "Seeking medical treatment is encouraged. Blood donation is "
        "permitted and charitable. Organ donation: most "
        "contemporary fatwa bodies permit it (living kidney, and "
        "deceased donation with consent) as saving life, which the "
        "Quran equates to saving mankind; a minority prohibit due "
        "to bodily sanctity. Vaccines are permitted by scholarly "
        "bodies, including those with trace porcine gelatin under "
        "necessity/transformation. IVF between spouses is "
        "permitted; donor sperm/eggs and surrogacy are prohibited "
        "by majority.",
        ["Quran 5:32", "Sahih al-Bukhari 5678"],
        "save life saved mankind cure treatment"),
    "environment animals": _e(
        ["environment islam", "animals rights islam", "cruelty animals",
         "planting trees", "hunting islam"],
        "Humans are stewards (khalifah) of the earth: waste is "
        "prohibited even in wudu at a river, planting a tree is "
        "charity for whatever eats from it, and cruelty to animals "
        "is punished — a woman entered the Fire over a cat she "
        "starved, a man was forgiven for watering a dog. Hunting "
        "for food with Allah's name is permitted; killing for sport "
        "and target practice on living creatures is prohibited.",
        ["Quran 2:30", "Sahih al-Bukhari 2320", "Sahih al-Bukhari 3318",
         "Quran 7:31"],
        "steward earth waste extravagant animals mercy"),
    "astrology magic evil eye": _e(
        ["astrology islam", "horoscope", "magic sihr", "evil eye",
         "ruqyah", "amulets", "fortune teller"],
        "Astrology and fortune-telling are prohibited: whoever "
        "visits a fortune teller and believes him has disbelieved "
        "in what was revealed to Muhammad ﷺ. Magic (sihr) is real "
        "and among the seven destructive sins; its treatment is "
        "ruqyah — reciting al-Fatihah, Ayat al-Kursi and "
        "al-Mu'awwidhat — not counter-magic. The evil eye is real; "
        "saying 'Allahumma barik' when admiring, and ruqyah, are "
        "the protection. Amulets and charms are shirk.",
        ["Sahih Muslim 2230", "Sahih al-Bukhari 2766",
         "Sahih Muslim 2188"],
        "fortune teller magic destructive sins evil eye true"),
})

KNOWLEDGE_EXTRA.update({
    # -------------------------------------------------- prophets
    "adam": _e(
        ["adam", "adam and hawwa", "eve islam", "creation adam",
         "first human"],
        "Adam, the first human and prophet, was created from clay, "
        "taught the names, and honoured by the angels' prostration; "
        "Iblis refused from arrogance. Adam and Hawwa (Eve) ate "
        "from the forbidden tree after Shaytan's whisper, repented "
        "with words Allah taught them, and were forgiven — Islam "
        "has no original sin inherited by children; every soul is "
        "born pure (fitrah) and accountable for itself.",
        ["Quran 2:30-37", "Quran 7:19-25", "Sahih Muslim 2658"],
        "Adam clay names angels prostrate repent"),
    "nuh": _e(
        ["nuh", "noah islam", "ark flood", "prophet nuh"],
        "Nuh (Noah) called his people 950 years; few believed. "
        "Allah commanded the ark, the flood came, and believers "
        "were saved while his own son who refused drowned — a "
        "lesson that lineage does not save, faith does. Nuh is "
        "among the five resolute messengers (Ulul-Azm).",
        ["Quran 11:36-48", "Quran 71:1-28", "Quran 29:14"],
        "Noah ark flood thousand years fifty"),
    "ibrahim": _e(
        ["ibrahim", "abraham islam", "ibrahim sacrifice", "ismail sacrifice",
         "khalilullah"],
        "Ibrahim, Khalilullah (Allah's close friend) and father of "
        "the prophets, smashed his people's idols, was thrown into "
        "fire that Allah made cool and safe, left Hajar and baby "
        "Isma'il in Makkah trusting Allah (the origin of sa'i and "
        "Zamzam), saw in a dream sacrificing his son and both "
        "submitted before Allah ransomed him with a great sacrifice "
        "— commemorated every Eid al-Adha — and raised the Kaaba's "
        "foundations with Isma'il.",
        ["Quran 21:51-70", "Quran 37:99-113", "Quran 2:127",
         "Quran 4:125"],
        "Abraham idols fire cool safe sacrifice son"),
    "musa": _e(
        ["musa", "moses islam", "pharaoh", "exodus islam", "red sea"],
        "Musa (Moses), Kalimullah who spoke with Allah, was raised "
        "in Pharaoh's palace, sent back to confront the tyrant with "
        "signs — staff, shining hand, plagues — led Bani Isra'il "
        "through the parted sea, received the Tawrah on the "
        "mountain, and endured his people's stubbornness (the calf, "
        "the cow, refusing the holy land). He is the most mentioned "
        "prophet in the Quran.",
        ["Quran 20:9-98", "Quran 26:10-68", "Quran 7:103-162"],
        "Moses Pharaoh staff sea signs"),
    "yusuf": _e(
        ["yusuf", "joseph islam", "surah yusuf", "yusuf dream"],
        "Yusuf (Joseph): thrown in a well by jealous brothers, sold "
        "in Egypt, resisted seduction choosing prison over sin, "
        "interpreted dreams, rose to treasurer of Egypt, forgave "
        "his brothers completely — 'no blame upon you today.' His "
        "surah is called the best of stories, a complete arc of "
        "patience, chastity, forgiveness and Allah's planning "
        "through hardship.",
        ["Quran 12:1-111", "Quran 12:92"],
        "Joseph dream well prison forgive brothers"),
    "maryam": _e(
        ["maryam", "mary islam", "mother jesus islam", "surah maryam"],
        "Maryam, the only woman named in the Quran, with a surah "
        "named for her: devoted to worship in the sanctuary, "
        "announced a son by Jibreel though no man touched her, "
        "bore Isa alone under a palm tree, and pointed to the baby "
        "who spoke in his cradle defending her. Allah chose her "
        "above the women of the worlds; she is among the four best "
        "women of Paradise in hadith.",
        ["Quran 3:42-47", "Quran 19:16-34", "Sahih al-Bukhari 3432"],
        "Mary chosen women worlds son spirit"),
    "prophet muhammad life": _e(
        ["prophet muhammad life", "seerah", "muhammad biography",
         "birth prophet", "year elephant"],
        "Muhammad ﷺ was born in Makkah in the Year of the Elephant "
        "(~570 CE), orphaned early, raised by grandfather then "
        "uncle Abu Talib, known as al-Amin (the Trustworthy) before "
        "prophethood, married Khadijah at 25, received revelation "
        "at 40 in cave Hira, preached 13 years in Makkah under "
        "persecution, migrated to Madinah (Hijrah, year 1 AH), "
        "built the first Muslim community and state, and died in "
        "Madinah in 11 AH after the Farewell Pilgrimage. His "
        "character, Aisha said, was the Quran walking.",
        ["Quran 33:21", "Quran 68:4", "Sahih Muslim 746"],
        "Messenger excellent example character great"),
    "first revelation": _e(
        ["first revelation", "cave hira", "iqra", "jibreel first",
         "laylat qadr revelation"],
        "At 40, in cave Hira during Ramadan, Jibreel came: 'Read!' "
        "— 'I cannot read.' Squeezed three times, then the first "
        "words of Surah al-Alaq: Read in the name of your Lord who "
        "created. Trembling, he went to Khadijah: cover me. She "
        "comforted him — Allah will never disgrace you, you keep "
        "ties, bear burdens, honour guests — and took him to "
        "Waraqah ibn Nawfal, who confirmed: this is the Namus "
        "(angel) sent to Musa.",
        ["Quran 96:1-5", "Sahih al-Bukhari 3"],
        "Read name Lord created man clot"),
    "hijrah": _e(
        ["hijrah", "migration madinah", "abu bakr cave", "thawr cave"],
        "After 13 years of persecution and the plot to kill him, "
        "the Prophet ﷺ migrated to Madinah with Abu Bakr, hiding "
        "three nights in cave Thawr while pursuers stood at its "
        "mouth: 'Do not grieve; Allah is with us.' Madinah received "
        "him with joy; he built the mosque, established brotherhood "
        "between Muhajirun and Ansar, and wrote the Charter of "
        "Madinah guaranteeing rights of its tribes including Jews. "
        "The Islamic calendar begins from this year.",
        ["Quran 9:40", "Sahih al-Bukhari 3905"],
        "cave companion do not grieve Allah with us"),
    "badr uhud khandaq": _e(
        ["battle badr", "battle uhud", "khandaq", "trench battle",
         "battles prophet"],
        "Badr (2 AH): 313 Muslims defeated ~1000 Quraysh, with "
        "angels' help; the Quran calls it the Day of Criterion. "
        "Uhud (3 AH): archers left their post for spoils, the "
        "Prophet ﷺ was wounded, Hamzah martyred — a lesson in "
        "obedience. Khandaq (5 AH): Salman al-Farsi's trench "
        "stopped the confederate armies besieging Madinah; a wind "
        "and internal division broke them. War in the seerah was "
        "defensive, bounded by rules: no killing women, children, "
        "monks, no mutilation, no burning crops.",
        ["Quran 3:123-127", "Quran 3:152", "Quran 33:9-25"],
        "Badr help angels Uhud archers trench"),
    "hudaybiyyah conquest": _e(
        ["hudaybiyyah", "conquest makkah", "fath makkah",
         "treaty hudaybiyyah"],
        "Hudaybiyyah (6 AH): a peace treaty that looked like "
        "concession — turning back from Umrah, harsh terms — which "
        "Allah called a clear victory; in its peace Islam spread "
        "faster than in all previous years. When Quraysh broke it, "
        "the Prophet ﷺ marched on Makkah (8 AH) and entered "
        "humbling himself on his camel, declaring general amnesty: "
        "'Go, you are free' — to the people who had persecuted him "
        "for two decades. Idols around the Kaaba were removed; "
        "nobody was forced into Islam.",
        ["Quran 48:1", "Quran 110:1-3", "Sahih al-Bukhari 2731"],
        "clear victory conquest forgiveness Makkah"),
    "farewell sermon": _e(
        ["farewell sermon", "farewell pilgrimage", "khutbatul wada",
         "last sermon"],
        "In the Farewell Pilgrimage (10 AH) the Prophet ﷺ declared: "
        "your blood and property are sacred; usury and blood feuds "
        "of Jahiliyyah are abolished; treat women well, they are "
        "your partners; no Arab is better than a non-Arab except by "
        "taqwa; I leave you the Book of Allah. Then the verse "
        "descended: 'Today I have perfected your religion for you.' "
        "He died months later in Madinah.",
        ["Quran 5:3", "Sahih Muslim 1218"],
        "perfected religion completed favour Islam"),
    "prophet character": _e(
        ["prophet character", "akhlaq prophet", "mercy prophet",
         "prophet kindness", "prophet family life"],
        "Allah describes him as a mercy to the worlds and on a "
        "great character. He served his family, mended his shoes, "
        "milked his goat, never struck a woman or servant, forgave "
        "personal wrongs, played with children, visited the sick "
        "including a Jewish boy who served him, and was the "
        "bravest in battle and gentlest at home. Anas served him "
        "ten years and never heard him say 'uff' or 'why did you "
        "do that.'",
        ["Quran 21:107", "Quran 68:4", "Sahih al-Bukhari 6038",
         "Sahih al-Bukhari 676"],
        "mercy worlds great character serve family"),
    "khadijah aisha": _e(
        ["khadijah", "aisha", "wives prophet", "ummahat mumineen",
         "mothers believers"],
        "Khadijah, first believer, supported the Prophet ﷺ with her "
        "wealth and heart through the hardest Makkan years; Jibreel "
        "sent her salam from Allah with glad tidings of a palace in "
        "Paradise. Aisha, scholar of the ummah, narrated over 2,000 "
        "hadith and taught senior companions; her innocence in the "
        "slander incident was declared by revelation (Surah an-Nur). "
        "The Prophet's ﷺ wives are Mothers of the Believers.",
        ["Quran 33:6", "Quran 24:11-20", "Sahih al-Bukhari 3820"],
        "wives mothers believers Khadijah Aisha"),
    "abu bakr umar uthman ali": _e(
        ["abu bakr", "umar ibn khattab", "uthman", "ali ibn abi talib",
         "khulafa rashidun", "rightly guided caliphs", "four caliphs"],
        "The rightly-guided caliphs: Abu Bakr as-Siddiq, first "
        "caliph, who held the ummah together after the Prophet's ﷺ "
        "death and collected the Quran; Umar al-Faruq, whose "
        "justice and administration built an empire and who "
        "established the Hijri calendar; Uthman Dhun-Nurayn, who "
        "standardised the mushaf and expanded the mosques, martyred "
        "reading Quran; Ali ibn Abi Talib, cousin and son-in-law, "
        "renowned for knowledge and courage, martyred in Kufah. "
        "The Prophet ﷺ commanded following their sunnah.",
        ["Sunan Abi Dawud 4607", "Sahih al-Bukhari 3673"],
        "caliphs rightly guided follow sunnah companions"),
    "sahaba": _e(
        ["sahaba", "companions prophet", "sahabah virtues",
         "ten promised paradise"],
        "The companions are the generation Allah praised: 'Allah is "
        "pleased with them and they with Him.' Ten were promised "
        "Paradise by name. They sacrificed wealth, homes and lives; "
        "the Prophet ﷺ said do not curse my companions — if one of "
        "you spent gold like Uhud it would not equal a handful of "
        "theirs. Their differences after his death are discussed "
        "with respect and silence about blame, per Ahl as-Sunnah.",
        ["Quran 9:100", "Sahih al-Bukhari 3673",
         "Jami` at-Tirmidhi 3747"],
        "companions pleased Allah foremost Muhajirun Ansar"),
    "bilal salman": _e(
        ["bilal", "salman farsi", "sumayyah", "first martyr",
         "early muslims persecuted"],
        "Bilal ibn Rabah, an Abyssinian slave tortured on Makkah's "
        "hot sand repeating 'Ahad, Ahad' (One, One), freed by Abu "
        "Bakr, became Islam's first muezzin. Sumayyah, mother of "
        "Ammar, was the first martyr. Salman al-Farsi travelled "
        "from Persia through churches seeking truth, recognised the "
        "Prophet ﷺ by signs, and suggested the trench. Islam's "
        "first community was slaves, women, foreigners and the poor "
        "alongside Quraysh nobility — worth by taqwa alone.",
        ["Quran 49:13", "Sahih al-Bukhari 3754"],
        "most noble sight Allah most righteous taqwa"),
    # -------------------------------------------------- history
    "andalus golden age": _e(
        ["andalus", "muslim spain", "golden age islam",
         "islamic science", "baghdad house wisdom"],
        "For centuries Muslim civilisation led the world in "
        "science: algebra (al-Khwarizmi), algorithms named for him, "
        "optics (Ibn al-Haytham), medicine (Ibn Sina's Canon taught "
        "in Europe 600 years), hospitals, universities (al-Qarawiyyin "
        "in Fes, founded 859 by Fatima al-Fihri — the oldest "
        "existing university), astronomy, chemistry, and preserved "
        "Greek works through Baghdad's House of Wisdom and "
        "Andalusian Cordoba, whose libraries held 400,000 books "
        "when Europe's largest held hundreds.",
        ["Quran 96:1-5", "Quran 39:9"],
        "read pen taught man knew not knowledge"),
    "ottoman empire": _e(
        ["ottoman", "ottoman empire", "constantinople conquest",
         "mehmed conqueror"],
        "The Ottomans ruled from 1299 to 1922 across three "
        "continents; Mehmed II conquered Constantinople in 1453, "
        "fulfilling a prophetic praise of its army and commander, "
        "and made it Istanbul. Suleiman the Lawgiver's era saw "
        "administration, architecture (Sinan) and law flourish. "
        "The caliphate's abolition in 1924 ended the last "
        "institution uniting the ummah politically.",
        ["Musnad Ahmad 18957", "Quran 30:1-4"],
        "Romans defeated nearest land victory"),
    "crusades salahuddin": _e(
        ["crusades", "salahuddin", "saladin", "jerusalem crusaders"],
        "Crusaders took Jerusalem in 1099 with a massacre of its "
        "Muslim and Jewish inhabitants. Salahuddin al-Ayyubi "
        "reunited Egypt and Syria, won at Hattin (1187) and retook "
        "Jerusalem with amnesty and ransom terms so merciful even "
        "Crusader chroniclers praised him — the opposite of 1099. "
        "He died giving away his wealth, leaving barely enough for "
        "his burial.",
        ["Quran 5:8", "Quran 60:8"],
        "justice hatred people not prevent fair"),
    "colonialism modern ummah": _e(
        ["colonialism muslim", "ummah today", "muslim population",
         "islam fastest growing"],
        "European colonialism carved Muslim lands (Sykes-Picot "
        "borders still map the Middle East), and the 20th century "
        "brought nation-states, oil, wars and occupation, notably "
        "Palestine. Today ~2 billion Muslims — a quarter of "
        "humanity — live in every country, Indonesia the largest "
        "Muslim population, and Islam is the fastest-growing "
        "religion by conversion and birth. The ummah's unity is "
        "spiritual and civilisational even where politics divides.",
        ["Quran 49:10", "Quran 21:92"],
        "believers brothers nation one worship"),
    # -------------------------------------------------- akhlaq
    "patience sabr": _e(
        ["patience", "sabr", "being patient", "hard times patience"],
        "Sabr is of three kinds: patience in obedience, patience "
        "away from sin, patience under calamity. Allah is with the "
        "patient, gives them reward without measure, and tests "
        "with fear, hunger and loss — 'give glad tidings to the "
        "patient, who when disaster strikes say: we belong to "
        "Allah and to Him we return.' Patience is not passivity: "
        "it is holding firm while taking means, as Ya'qub and "
        "Ayyub did.",
        ["Quran 2:153", "Quran 2:155-157", "Quran 39:10"],
        "Allah with patient reward without measure"),
    "gratitude shukr": _e(
        ["gratitude", "shukr", "thankful allah", "count blessings"],
        "Shukr is recognising blessings are from Allah, praising "
        "Him, and using them in obedience. Allah promises: if you "
        "are grateful I will increase you. The Prophet ﷺ prayed at "
        "night until his feet swelled and said: shall I not be a "
        "grateful servant? Gratitude to people is part of gratitude "
        "to Allah — whoever does not thank people has not thanked "
        "Allah.",
        ["Quran 14:7", "Sahih al-Bukhari 1130",
         "Jami` at-Tirmidhi 1954"],
        "grateful increase you blessings thank"),
    "honesty truthfulness": _e(
        ["honesty", "truthfulness", "sidq", "lying islam",
         "white lies"],
        "Truthfulness leads to righteousness and Paradise; lying "
        "leads to wickedness and the Fire. The believer may have "
        "many faults but the Prophet ﷺ negated lying and betrayal "
        "from faith's character. Joking lies are still lies. The "
        "narrow exceptions scholars discuss: reconciling people, "
        "war stratagem, and spouses' kind words — never fraud or "
        "harm.",
        ["Sahih al-Bukhari 6094", "Quran 9:119"],
        "truthful righteous lying wickedness fear Allah"),
    "anger control": _e(
        ["anger islam", "control anger", "angry what do"],
        "The strong is not who wrestles people down but who "
        "controls himself in anger. The Prophet's ﷺ prescription: "
        "seek refuge with Allah from Shaytan, stay silent, if "
        "standing sit, if sitting lie down, make wudu — anger is "
        "from Shaytan, created from fire, extinguished by water. "
        "Do not judge or divorce or decide while angry.",
        ["Sahih al-Bukhari 6114", "Sunan Abi Dawud 4782",
         "Quran 3:134"],
        "restrain anger pardon people strong controls"),
    "envy pride arrogance": _e(
        ["envy islam", "hasad", "pride islam", "arrogance kibr",
         "jealousy"],
        "Hasad (envy wishing another's blessing removed) eats good "
        "deeds as fire eats wood; ghibtah — wishing similar without "
        "their loss — is permitted in knowledge and charity. Kibr "
        "(arrogance) is rejecting truth and looking down on people; "
        "nobody with an atom of it enters Paradise, yet loving fine "
        "clothes is not arrogance — Allah is Beautiful and loves "
        "beauty.",
        ["Sunan Abi Dawud 4903", "Sahih Muslim 91", "Quran 4:54"],
        "envy people bounty Allah arrogance atom"),
    "neighbour kindness": _e(
        ["neighbour islam", "neighbour rights", "neighbor rights", "kindness neighbours"],
        "Jibreel kept advising the Prophet ﷺ about the neighbour "
        "until he thought neighbours would inherit. Whoever "
        "believes in Allah and the Last Day should honour his "
        "neighbour — Muslim or not; the Prophet ﷺ sent food to a "
        "Jewish neighbour and visited his sick servant. Harm to "
        "neighbours negates faith's completeness: by Allah he does "
        "not believe, repeated three times, whose neighbour is not "
        "safe from his harm.",
        ["Sahih al-Bukhari 6014", "Sahih al-Bukhari 6016",
         "Quran 4:36"],
        "neighbour kindness honour harm safe"),
    "orphan widow poor": _e(
        ["orphan islam", "widow islam", "helping poor", "feeding poor"],
        "Caring for the orphan places you beside the Prophet ﷺ in "
        "Paradise like two fingers. The one who strives for the "
        "widow and poor is like the mujahid or the night-prayer "
        "fasting person. Allah rebukes those who push away the "
        "orphan and do not urge feeding the poor (Surah al-Ma'un) "
        "while praying heedlessly. Sponsoring an orphan is among "
        "the most beloved charities.",
        ["Sahih al-Bukhari 6005", "Quran 107:1-3", "Quran 93:9"],
        "orphan do not oppress feeding poor"),
    "forgiveness people": _e(
        ["forgiving people", "forgive others islam", "forgive someone",
         "forgive others", "holding grudge",
         "reconcile muslims"],
        "Forgiving people is the character of the God-fearing: "
        "restrain anger, pardon people, Allah loves the doers of "
        "good. Whoever forgives, Allah raises his honour. "
        "Reconciling between people is charity and better than "
        "extra prayer and fasting in reward; boycotting a Muslim "
        "brother beyond three days is prohibited, the better of the "
        "two is who greets first.",
        ["Quran 3:134", "Sahih Muslim 2588", "Sahih al-Bukhari 6077"],
        "pardon people Allah loves good boycott three days"),
    "dhikr remembrance": _e(
        ["dhikr", "remembrance allah", "subhanallah alhamdulillah",
         "morning adhkar", "evening adhkar"],
        "Dhikr is remembering Allah with tongue and heart: "
        "SubhanAllah, Alhamdulillah, Allahu Akbar, La ilaha "
        "illallah, astaghfirullah. Two phrases light on the tongue, "
        "heavy in the scale, beloved to ar-Rahman: SubhanAllahi wa "
        "bihamdihi, SubhanAllahil-Azeem. Morning and evening adhkar "
        "are the believer's fortress; hearts find rest in Allah's "
        "remembrance. The Prophet ﷺ sought forgiveness 100 times a "
        "day though forgiven.",
        ["Quran 13:28", "Sahih al-Bukhari 6406", "Sahih Muslim 2702"],
        "hearts rest remembrance Allah light tongue heavy scale"),
    "dua etiquette": _e(
        ["dua etiquette", "make dua", "dua accepted", "dua not answered",
         "best times dua"],
        "Dua is worship itself. Its etiquette: begin with praise "
        "and salawat, raise hands, face qibla, ask with certainty "
        "and persistence, in ease and hardship, for others too — "
        "the angels say amin and 'for you the same.' Best times: "
        "last third of night, between adhan and iqamah, in sujud, "
        "Friday's hour, while fasting, Laylat al-Qadr. Dua is "
        "answered by giving, averting harm, or storing reward — "
        "never wasted; impatience ('I asked and got nothing') is "
        "what blocks it.",
        ["Quran 40:60", "Jami` at-Tirmidhi 3372", "Sahih Muslim 2735"],
        "call upon Me respond dua worship certainty"),
    "salawat": _e(
        ["salawat", "send blessings prophet", "durood", "sallallahu alayhi"],
        "Allah and His angels send blessings on the Prophet ﷺ; "
        "believers are commanded to do the same. Whoever sends one "
        "blessing, Allah sends ten upon him, erases ten sins and "
        "raises ten degrees. It is especially emphasised on Friday, "
        "in dua, and when his name is mentioned — 'may his nose be "
        "rubbed in dust who hears my name and does not send "
        "blessings.'",
        ["Quran 33:56", "Sahih Muslim 384", "Jami` at-Tirmidhi 3545"],
        "blessings Prophet angels believers send"),
})

KNOWLEDGE_EXTRA.update({
    # --------------------------------------- misconceptions / debate
    "islam spread sword": _e(
        ["islam spread sword", "forced conversion", "islam by sword",
         "convert or die"],
        "The claim fails history and text. The Quran: no compulsion "
        "in religion. Indonesia, Malaysia, West Africa and China "
        "became Muslim through traders and teachers, never armies. "
        "Conquered lands kept Christian/Jewish majorities for "
        "centuries under Muslim rule — Spain, Egypt, Syria, India "
        "— impossible under convert-or-die. Wars of the Prophet ﷺ "
        "and caliphs were political/military like every state's, "
        "bounded by rules protecting civilians and worship places.",
        ["Quran 2:256", "Quran 16:125", "Quran 60:8"],
        "no compulsion religion invite wisdom good preaching"),
    "women testimony inheritance debate": _e(
        ["women testimony half", "two women witness", "women deficient",
         "women intelligence religion"],
        "The two-women witness verse is specifically about "
        "financial contracts in a society where women rarely "
        "handled commerce — so one reminds the other; in other "
        "matters a woman's testimony stands alone (the Prophet ﷺ "
        "accepted women's testimony in nursing, menstruation, "
        "moon-sighting reports). The 'deficient in intellect and "
        "religion' hadith explains itself: testimony context and "
        "prayer/fasting exemption during menstruation — a legal "
        "description, not worth; the same Prophet ﷺ said women are "
        "the twin halves of men and took religion from Aisha.",
        ["Quran 2:282", "Sahih al-Bukhari 304", "Sunan Abi Dawud 236"],
        "witness two women remind contract debt"),
    "beating wife verse": _e(
        ["wife beating", "4:34", "hit wife islam", "qawwamun",
         "men maintainers women"],
        "Verse 4:34 addresses marital discord with steps: advice, "
        "separation in bed, then a word (daraba) classical scholars "
        "overwhelmingly restricted to a symbolic, non-injurious "
        "gesture — Ibn Abbas: with a siwak — never the face, never "
        "leaving a mark, never in anger. The Prophet ﷺ never struck "
        "a woman, said the best of you are best to their wives, "
        "and asked how a man beats his wife then embraces her at "
        "night. Domestic violence is abuse and oppression (zulm) "
        "with legal and religious consequences; a wife may seek "
        "khula/divorce and protection.",
        ["Quran 4:34", "Sahih Muslim 2328", "Jami` at-Tirmidhi 1162"],
        "men maintainers women kindness best wives"),
    "taqiyya lying": _e(
        ["taqiyya", "muslims lie", "taqiyyah deception"],
        "Taqiyya in Sunni Islam is concealing faith under lethal "
        "persecution — 'except one forced while his heart is secure "
        "in faith' (16:106), the case of Ammar under torture. It "
        "is not a licence to lie in daily life; lying is a sign of "
        "hypocrisy in the Prophet's ﷺ teaching, and treaties/"
        "contracts with non-Muslims were honoured scrupulously. "
        "The developed doctrine of taqiyya as a system is "
        "primarily Shi'a theology under historical persecution.",
        ["Quran 16:106", "Sahih al-Bukhari 33", "Quran 5:1"],
        "forced heart secure faith contracts fulfil"),
    "sharia west fear": _e(
        ["sharia law west", "sharia takeover", "muslims impose sharia"],
        "Muslims in the West overwhelmingly ask for what other "
        "faiths have: pray, fast, dress, eat halal, marry and "
        "divorce religiously alongside civil law, and use "
        "arbitration where the law allows it for everyone. Sharia "
        "for a Muslim in London or New York is personal practice "
        "plus obeying the law of the land — covenants and contracts "
        "are religious duties. Imposing law on others is neither "
        "taught nor sought by mainstream communities.",
        ["Quran 5:1", "Quran 4:59", "Quran 60:8"],
        "fulfil contracts kindness justice neighbours"),
    "allah moon god": _e(
        ["allah moon god", "allah pagan", "allah name origin",
         "different god muslims"],
        "Allah is simply Arabic for God — al-Ilah, the God — used "
        "by Arab Christians and Jews for God before and after "
        "Islam; Arabic Bibles say Allah. The moon-god claim comes "
        "from a discredited fringe theory with no scholarly "
        "standing. The crescent is a later cultural symbol, not "
        "worship; the Quran explicitly says do not prostrate to "
        "the sun or moon, prostrate to Allah who created them.",
        ["Quran 41:37", "Quran 29:46", "Quran 112:1"],
        "prostrate sun moon Allah created god one"),
    "muhammad false prophet claims": _e(
        ["muhammad false prophet", "muhammad invented islam",
         "muhammad epileptic", "muhammad copied bible"],
        "The historical Muhammad ﷺ was known for 40 years as "
        "al-Amin, refused wealth, kingship and women offered to "
        "stop preaching, lived in poverty while ruling Arabia, "
        "and produced a Quran in a literary form Arabs could not "
        "match, preserved verbatim. Claims of copying fail on "
        "content: the Quran corrects biblical narratives (no "
        "original sin, prophets protected from major sins, Jesus "
        "not crucified) in ways no copyist would, and an unlettered "
        "man in 7th-century Makkah had no access to the alleged "
        "sources. His own followers recorded his human moments, "
        "rebukes he received in revelation (80:1-10), and his "
        "death — not the profile of a fraud's legend.",
        ["Quran 29:48", "Quran 80:1-10", "Quran 68:4"],
        "unlettered prophet recite book before"),
    "quran contradictions claims": _e(
        ["quran contradictions", "quran errors", "quran inconsistent"],
        "Alleged contradictions dissolve with the Quran's own "
        "method: general and specific, absolute and qualified, "
        "Makki and Madani context, abrogation of rulings, and "
        "Arabic precision. 'Had it been from other than Allah, "
        "they would have found much discrepancy in it' is the "
        "Quran's own test, issued to hostile literary experts in "
        "its first audience who instead accused it of sorcery "
        "because they could not fault it. Specific claimed cases "
        "deserve specific answers — ask about the verse.",
        ["Quran 4:82", "Quran 3:7"],
        "reflect Quran discrepancy other than Allah"),
    "islam science conflict": _e(
        ["islam science", "religion science conflict", "big bang islam",
         "dinosaurs islam", "flat earth islam"],
        "Islam's first word was Read; seeking knowledge is worship, "
        "and Muslim civilisation built much of science's "
        "foundation. The Quran describes heavens and earth as a "
        "joined entity split apart and the universe expanding — "
        "verses Muslims note alongside cosmology without making "
        "the Quran a physics text. Dinosaurs and an ancient earth "
        "contradict nothing in the Quran, which gives no age of "
        "the earth; days of creation are Allah's measure. Flat "
        "earth is not Islamic doctrine — classical Muslim "
        "astronomers calculated Earth's circumference.",
        ["Quran 21:30", "Quran 51:47", "Quran 96:1"],
        "heavens earth joined split expanding universe"),
    "trinity christianity": _e(
        ["trinity", "trinity christians", "christians son of god", "christians believe god", "son of god debate",
         "ahl al kitab", "people of book"],
        "Muslims honour Christians and Jews as Ahl al-Kitab "
        "(People of the Book), permitted their food and marriage "
        "to chaste women of them, and dialogue 'in the best "
        "manner.' The theological difference: Islam insists Allah "
        "is absolutely One — not three, not begetting — and Jesus "
        "is His servant and messenger. The Quran addresses the "
        "Trinity directly: do not say Three; desist, it is better "
        "for you. Common ground is real: one Creator, prophets, "
        "morality, judgement — and the Quran invites to that common "
        "word.",
        ["Quran 4:171", "Quran 3:64", "Quran 5:5", "Quran 29:46"],
        "people book common word worship Allah alone three"),
    "bible corruption tahrif": _e(
        ["bible corrupted", "tahrif", "torah gospel changed",
         "previous scriptures"],
        "Muslims believe Allah revealed the Tawrah to Musa, Zabur "
        "to Dawud and Injil to Isa, and that over centuries human "
        "hands altered, added and lost parts — the Quran as final "
        "revelation confirms what remains true and corrects what "
        "changed. This is not contempt for the books: the Quran "
        "calls them guidance and light in origin. Textual history "
        "(anonymous gospels decades later, variant manuscripts, "
        "canon disputes) is discussed by Christian scholars "
        "themselves.",
        ["Quran 5:44-48", "Quran 2:79", "Quran 5:13"],
        "Torah guidance light Gospel confirm scripture"),
    "salvation faith works": _e(
        ["salvation islam", "how get paradise", "faith works",
         "enter jannah deeds"],
        "Nobody enters Paradise by deeds alone — not even the "
        "Prophet ﷺ — except by Allah's mercy. Faith (iman) is the "
        "root, deeds its fruit and proof; a faith that produces no "
        "prayer, honesty or mercy is questioned by the texts "
        "themselves. The balance: fear and hope, strive as if "
        "deeds matter (they are weighed) and trust as if only "
        "mercy saves (it does).",
        ["Sahih al-Bukhari 6463", "Quran 99:7-8", "Quran 39:53"],
        "deeds paradise mercy atom good evil"),
    "sunni shia": _e(
        ["sunni shia", "shia islam", "sects islam", "difference sunni shia"],
        "The split began over leadership after the Prophet's ﷺ "
        "death: Sunnis (the majority) accepted Abu Bakr's caliphate "
        "by consultation; Shi'a hold Ali was designated and "
        "imamate continues in his line. Differences developed in "
        "theology, law and hadith sources, while Quran, five "
        "prayers, Ramadan and Hajj are shared. Ahl as-Sunnah "
        "position: love of the Prophet's ﷺ family is faith, "
        "cursing companions is prohibited, and ordinary Shi'a are "
        "Muslims; extremist beliefs (divinity of imams, Quran "
        "alteration) are rejected by mainstream Shi'a scholars too. "
        "Sectarian killing is fitnah both sides' scholars condemn.",
        ["Quran 49:10", "Quran 3:103", "Sahih Muslim 2580"],
        "hold rope Allah together divided brothers"),
    "sufism": _e(
        ["sufism", "sufi islam", "tasawwuf", "whirling dervish",
         "ibn arabi rumi"],
        "Tasawwuf is the science of purifying the heart — ihsan "
        "applied: sincerity, humility, dhikr, detachment from "
        "dunya — rooted in the Prophet's ﷺ and companions' "
        "spirituality; Rumi and al-Ghazali are its famous names. "
        "Mainstream scholars accept this core and reject excesses "
        "where they appear: saint-worship, grave invocation, "
        "pantheist claims, abandoning sharia. Judge practices by "
        "Quran and sunnah, not labels.",
        ["Quran 91:9-10", "Quran 26:88-89", "Sahih Muslim 8"],
        "purifies soul succeeds sound heart ihsan"),
    "salafi wahhabi": _e(
        ["salafi", "wahhabi", "salafism", "muhammad ibn abdul wahhab"],
        "Salafis emphasise following the salaf (first generations) "
        "directly in creed and practice, opposing bid'ah and "
        "grave-related practices; the label Wahhabi is usually "
        "pejorative, from Muhammad ibn Abd al-Wahhab's 18th-century "
        "Najdi reform movement allied with the Saudi state. "
        "Mainstream Sunnis share the creed foundations and differ "
        "on some branches and methods; takfir of other Muslims and "
        "harshness are criticised from within and without. Judge "
        "claims by evidence and character, not team names.",
        ["Quran 9:100", "Sahih al-Bukhari 2652"],
        "best generation mine then next companions"),
    "atheism arguments": _e(
        ["atheism islam", "prove god exists", "god existence argument",
         "why believe god", "creator argument"],
        "The Quran argues from signs: were they created by nothing, "
        "or did they create themselves? Order, fine-tuning, "
        "consciousness, objective morality and the universe's "
        "beginning point to a necessary Creator; revelation then "
        "identifies Him. Islam does not ask blind faith — it "
        "commands reflection on creation, history and the self, "
        "and presents the Quran itself as the sign to examine. "
        "Honest doubt is answered with evidence and patience, not "
        "force: no compulsion in religion.",
        ["Quran 52:35-36", "Quran 3:190-191", "Quran 2:256"],
        "created nothing themselves signs heavens earth reflect"),
    "purpose life": _e(
        ["purpose of life", "purpose of life islam", "why created humans", "meaning life",
         "why worship allah"],
        "Allah states it: 'I did not create jinn and mankind "
        "except to worship Me' — worship broadly: knowing Him, "
        "obeying Him, and living righteously in every role. He "
        "needs nothing from it; we are the ones who need purpose, "
        "and the test of this life determines the eternal next. "
        "Work, family, beauty and joy are part of worship when "
        "intended rightly, not rivals to it.",
        ["Quran 51:56", "Quran 67:2", "Quran 2:30"],
        "created worship test deeds best steward earth"),
    "free will evil again": _e(
        ["why allah test us", "why suffering children", "innocent suffering"],
        "Children who die are in Paradise by Allah's mercy, and "
        "their parents who are patient are promised reunion and a "
        "house of praise. The world's suffering sits inside a test "
        "whose full wisdom is Allah's: human free will (most evil "
        "is human-made), natural law, expiation, elevation, and a "
        "Judgement where every atom is answered. The Prophet ﷺ "
        "lost six of his seven children and wept — grief and faith "
        "together, 'the eye weeps, the heart grieves, and we say "
        "only what pleases our Lord.'",
        ["Quran 2:155-157", "Sahih al-Bukhari 1303",
         "Sahih Muslim 2635"],
        "test fear hunger loss children paradise patience"),
    # --------------------------------------- more fiqh / daily life
    "dua occasions": _e(
        ["dua anxiety", "dua for anxiety", "dua for success", "dua for parents",
         "dua before exam", "dua protection"],
        "For anxiety the Prophet ﷺ taught: Allahumma inni a'udhu "
        "bika minal-hammi wal-hazan — O Allah I seek refuge in You "
        "from worry and grief (full text in Hisn al-Muslim). For "
        "parents: 'My Lord, have mercy on them as they raised me "
        "small' (17:24). For any need: pray two rak'ahs, praise "
        "Allah, send salawat, ask specifically and persistently. "
        "Use /dua find with the occasion and Keepsake brings the "
        "exact prophetic wording with translation.",
        ["Quran 17:24", "Sahih al-Bukhari 6369", "Quran 40:60"],
        "seek refuge worry grief mercy parents raised"),
    "salam greeting": _e(
        ["salam greeting", "assalamu alaikum meaning", "greet muslim",
         "handshake opposite gender"],
        "As-salamu alaykum means peace be upon you — a dua, not "
        "just hello; replying wa alaykum as-salam wa rahmatullah "
        "is obligatory and better. Spreading salam is a cause of "
        "love and Paradise. Handshaking non-mahram opposite sex: "
        "majority prohibit based on the Prophet's ﷺ practice (he "
        "never touched a non-mahram woman's hand); a respectful "
        "hand-on-heart with a smile is the common alternative, "
        "explained kindly without awkwardness.",
        ["Quran 4:86", "Sahih Muslim 54", "Sahih al-Bukhari 7214"],
        "greeting return better peace spread salam love"),
    "visiting sick funeral rights": _e(
        ["visiting sick", "muslim rights", "rights of muslim",
         "sneezing etiquette"],
        "A Muslim's rights over another: return salam, visit the "
        "sick, follow funerals, accept invitations, say yarhamukallah "
        "to one who sneezes and praises Allah, and give sincere "
        "advice. Visiting the sick earns 70,000 angels praying for "
        "you morning or evening. These small rights are the social "
        "fabric of the ummah.",
        ["Sahih Muslim 2162", "Jami` at-Tirmidhi 969"],
        "rights muslim visit sick funeral invitation"),
    "sleeping waking": _e(
        ["sleeping dua", "waking up dua", "sleep etiquette islam",
         "before sleep adhkar"],
        "Before sleep: wudu, dust the bed, lie on the right side, "
        "Ayat al-Kursi (a guardian until morning), last two verses "
        "of al-Baqarah (they suffice), al-Ikhlas and Mu'awwidhat "
        "blown into hands over the body, and 'Bismika Allahumma "
        "amutu wa ahya.' On waking: 'Alhamdulillahil-ladhi ahyana "
        "ba'da ma amatana wa ilayhin-nushur' — praise to Allah who "
        "gave us life after death, to Him is resurrection.",
        ["Sahih al-Bukhari 2311", "Sahih al-Bukhari 6324",
         "Sahih al-Bukhari 5010"],
        "sleep name Allah die live waking praise"),
    "travel duas rules": _e(
        ["travel dua", "dua journey", "travel islam rules",
         "woman travel alone"],
        "The traveller's dua is answered, prayer is shortened, "
        "fasting may be broken and made up. Say the travel dua "
        "mounting transport, make dua for those left behind, and "
        "return to family with gifts and gratitude. A woman "
        "travelling: classical majority require a mahram for "
        "journeys; contemporary scholars discuss safe modern "
        "travel, group travel and necessity — a differed matter "
        "to settle with a scholar and family, not slogans.",
        ["Sahih Muslim 1342", "Quran 4:101", "Sahih al-Bukhari 3006"],
        "travel glory subjected transport mahram journey"),
    "work earning halal": _e(
        ["halal income", "work islam", "earning money islam",
         "job haram industry"],
        "Earning halal is worship: the Prophet ﷺ said nobody ate "
        "better food than from his own hand's work; Dawud ate from "
        "his craft. A job directly in haram (selling alcohol, "
        "interest banking core roles, gambling) is prohibited; "
        "peripheral roles are assessed by involvement and "
        "necessity with a scholar. Excellence (itqan) in work, "
        "honesty in trade — the truthful merchant is with prophets "
        "and martyrs — and avoiding doubtful matters are the "
        "ethic.",
        ["Sahih al-Bukhari 2072", "Jami` at-Tirmidhi 1209",
         "Sahih al-Bukhari 52"],
        "eat work hand truthful merchant doubtful matters"),
    "knowledge seeking": _e(
        ["seeking knowledge", "ilm islam", "student knowledge",
         "learn islam start", "new muslim learn"],
        "Seeking knowledge is obligatory on every Muslim — first "
        "the essentials: purification, prayer, fasting, what is "
        "halal/haram in your life — then depth. Allah raises "
        "believers and those given knowledge in degrees; the "
        "angels lower wings for the student. Start: Quran with "
        "translation daily, a short hadith collection (40 Nawawi), "
        "a fiqh primer with a teacher or reliable course, and "
        "company of practicing Muslims. Little, consistent, "
        "applied beats binges.",
        ["Quran 58:11", "Sunan Ibn Majah 224", "Sahih Muslim 2699"],
        "knowledge degrees raise seeking path Paradise"),
    "new muslim revert": _e(
        ["new muslim", "revert islam", "converted islam", "shahada how",
         "become muslim"],
        "Becoming Muslim is the shahada with conviction: Ashhadu "
        "an la ilaha illallah wa ashhadu anna Muhammadan rasulullah "
        "— I testify none is worthy of worship except Allah and "
        "Muhammad is His Messenger. Past sins are wiped clean; "
        "ghusl is recommended. Then step by step: prayer first, "
        "learned practically; community; patience with family. "
        "Nobody expects perfection on day one — the companions "
        "were built over 23 years. Welcome home.",
        ["Sahih Muslim 121", "Quran 8:38", "Sahih al-Bukhari 8"],
        "testify none worthy worship Allah Messenger forgiven"),
    "leaving sins addiction": _e(
        ["stop sinning", "addiction islam", "quit haram habit",
         "relapse sin"],
        "Leaving a sin: sincere tawbah (stop, remorse, resolve, "
        "restore rights), cut the triggers and company, replace "
        "the habit with worship and people who pull you up, and "
        "expect slips — the Prophet ﷺ said every son of Adam errs, "
        "the best are those who repent. Allah loves the repentant "
        "and rejoices at return; despair is Shaytan's tool, not "
        "religion. For addiction, professional help is part of "
        "taking means.",
        ["Quran 39:53", "Jami` at-Tirmidhi 2499", "Sahih Muslim 2747"],
        "despair mercy forgive all sins repent best"),
    "dreams islam": _e(
        ["dreams islam", "dream interpretation", "bad dream",
         "seeing prophet dream"],
        "Dreams are of three kinds: from Allah (glad tidings), "
        "from Shaytan (distressing), and from one's own thoughts. "
        "Good dream: praise Allah, tell only those who love you. "
        "Bad dream: seek refuge, spit lightly left three times, "
        "change side, tell nobody — it will not harm you. Whoever "
        "sees the Prophet ﷺ in a dream has truly seen him; Shaytan "
        "cannot take his form. Dream interpretation is not a "
        "source of rulings.",
        ["Sahih al-Bukhari 6985", "Sahih Muslim 2263",
         "Sahih al-Bukhari 110"],
        "dream three kinds refuge Satan seen Prophet"),
    "names children": _e(
        ["muslim names", "baby names", "baby names islam", "best names allah",
         "name meaning"],
        "The most beloved names to Allah: Abdullah and Abdur-Rahman; "
        "prophets' names are recommended; names with bad meanings "
        "were changed by the Prophet ﷺ. Avoid names of exclusive "
        "divine attributes alone (e.g. ar-Rahman by itself) and "
        "names meaning servant of other than Allah. A good name is "
        "a child's first gift.",
        ["Sahih Muslim 2132", "Sunan Abi Dawud 4949"],
        "beloved names Abdullah Abdur Rahman"),
    "circumcision fitrah": _e(
        ["circumcision islam", "khitan", "fitrah acts"],
        "Circumcision is from the fitrah and the practice of "
        "Ibrahim, who was circumcised at 80. Majority of scholars "
        "hold it obligatory for males, recommended/timing flexible "
        "in childhood; female circumcision is not an Islamic "
        "requirement — the hadith cited are weak and the practice "
        "is cultural, with harm-based prohibition by contemporary "
        "bodies where it injures. Other fitrah acts: trimming "
        "moustache, nails, armpit/pubic hair, siwak.",
        ["Sahih al-Bukhari 5889", "Sahih Muslim 257"],
        "fitrah circumcision moustache nails siwak"),
    "siwak hygiene": _e(
        ["siwak", "miswak", "cleanliness islam", "hygiene islam"],
        "Purity is half of faith. The siwak purifies the mouth and "
        "pleases the Lord; the Prophet ﷺ would have commanded it "
        "with every prayer were it not hardship. Ghusl on Friday, "
        "trimming nails, perfume, clean clothes for mosque — "
        "Islam's cleanliness is worship, not vanity.",
        ["Sahih Muslim 223", "Sahih al-Bukhari 887"],
        "purity half faith siwak mouth pleasure Lord"),
    "quran reading reward": _e(
        ["reading quran reward", "khatm quran", "recite quran daily",
         "letters reward"],
        "Whoever reads a letter of Allah's Book gets a reward "
        "multiplied ten — alif lam mim is three letters, thirty "
        "rewards. The one who recites proficiently is with the "
        "noble angels; the one who struggles gets double reward. "
        "Read daily even a page with translation and reflection; "
        "the Quran will intercede for its companions on Judgement "
        "Day, and al-Baqarah's recitation drives Shaytan from the "
        "house.",
        ["Jami` at-Tirmidhi 2910", "Sahih Muslim 798",
         "Sahih Muslim 780"],
        "letter reward ten recite struggle double"),
    "laylat qadr signs": _e(
        ["laylat qadr", "laylatul qadr when", "night decree signs", "last ten nights",
         "itikaf"],
        "Seek Laylat al-Qadr in the odd nights of Ramadan's last "
        "ten; worship in it exceeds a thousand months. The Prophet "
        "ﷺ tightened his belt, prayed the nights, woke his family, "
        "and did i'tikaf (seclusion in mosque). Aisha asked what to "
        "say if she found it: Allahumma innaka afuwwun tuhibbul-"
        "afwa fa'fu anni — O Allah You are Pardoning and love "
        "pardon, so pardon me.",
        ["Quran 97:1-5", "Sahih al-Bukhari 2020",
         "Jami` at-Tirmidhi 3513"],
        "night decree better thousand months pardon"),
    "dhul hijjah ten days": _e(
        ["ten days dhul hijjah", "dhul hijjah deeds", "day arafah dua"],
        "No days are deeds more beloved to Allah than the ten of "
        "Dhul-Hijjah: takbir, tahmid, tahlil abundantly, fasting "
        "(especially Arafah for non-pilgrims), charity, Quran, "
        "and sacrifice on Eid for those able. Arafah's dua is the "
        "best dua; its fast expiates two years.",
        ["Sahih al-Bukhari 969", "Sahih Muslim 1162"],
        "ten days deeds beloved takbir arafah fast"),
    "sacrifice qurbani": _e(
        ["qurbani", "udhiyah", "sacrifice eid", "slaughter eid adha"],
        "Udhiyah is the Eid al-Adha sacrifice for those able: "
        "livestock of age, without major defects, slaughtered "
        "after Eid prayer until the days of tashreeq end, meat "
        "eaten, gifted and given to the poor. It commemorates "
        "Ibrahim's submission; neither meat nor blood reaches "
        "Allah — taqwa does. One sheep suffices a household.",
        ["Quran 22:37", "Sahih Muslim 1963", "Quran 108:2"],
        "sacrifice meat blood taqwa reaches Allah"),
    "fasting shawwal make up": _e(
        ["make up ramadan fasts", "qada fasts shawwal order",
         "missed fasts debt"],
        "Missed Ramadan fasts are a debt to Allah made up before "
        "next Ramadan; Aisha made hers up in Sha'ban. Six of "
        "Shawwal after completing Ramadan fasts earn the year's "
        "reward — scholars differ whether Shawwal six can precede "
        "make-ups; completing the obligatory first is safer and "
        "agreed. Delaying make-ups without excuse until next "
        "Ramadan adds feeding the poor per majority.",
        ["Sahih al-Bukhari 1950", "Sahih Muslim 1164"],
        "make up fasts shaban six shawwal year"),
    "taraweeh qiyam ramadan": _e(
        ["taraweeh", "taraweeh rakahs", "night prayer ramadan",
         "witr taraweeh"],
        "Taraweeh is Ramadan's night prayer in congregation, "
        "established by Umar gathering people behind one imam as "
        "the Prophet ﷺ had prayed it some nights. Eight or twenty "
        "rak'ahs are both practiced from early generations — the "
        "Prophet's ﷺ night prayer was eleven with long recitation; "
        "quality and presence matter more than counting disputes. "
        "Whoever prays with the imam until he finishes gets the "
        "reward of the whole night.",
        ["Sahih al-Bukhari 2010", "Jami` at-Tirmidhi 806"],
        "ramadan night prayer faith reward imam finishes"),
    "itikaf seclusion": _e(
        ["itikaf", "i'tikaf rules", "seclusion mosque ramadan"],
        "I'tikaf is secluding in the mosque for worship, "
        "especially Ramadan's last ten, leaving only for "
        "necessities. The Prophet ﷺ did it every Ramadan, and "
        "twenty days the year he died; his wives did it after him. "
        "Even short i'tikaf with intention when entering a mosque "
        "is rewarded by many scholars.",
        ["Quran 2:187", "Sahih al-Bukhari 2026"],
        "seclusion mosques ramadan last ten"),
    "moon sighting ramadan": _e(
        ["moon sighting", "ramadan start calculation", "hilal",
         "eid moon sighting"],
        "Ramadan begins by sighting the crescent or completing "
        "Sha'ban thirty days: fast when you see it, break fast "
        "when you see it. Communities differ: local sighting, "
        "global sighting, or astronomical calculation. The "
        "Prophet's ﷺ instruction ties worship to the visible "
        "moon; unity with your local community is a value scholars "
        "weigh heavily — do not fast Eid or eat Ramadan alone over "
        "method disputes.",
        ["Sahih al-Bukhari 1909", "Quran 2:189"],
        "crescents timekeeping people hajj sighting fast"),
    "prayer behind imam mistakes": _e(
        ["sujud sahw", "forgetfulness prostration", "mistake prayer",
         "extra rakah"],
        "Mistakes in prayer are repaired by sujud as-sahw, two "
        "prostrations of forgetfulness before or after tasleem "
        "depending on the error and school. Doubt in rak'ahs: "
        "build on certainty (the lesser), complete, then prostrate. "
        "The Prophet ﷺ himself forgot and taught the repair — "
        "perfection is not the condition of accepted prayer, "
        "presence and correction are.",
        ["Sahih Muslim 571", "Sahih al-Bukhari 401"],
        "forget prayer prostration doubt certainty"),
    "quran touching wudu": _e(
        ["touch quran wudu", "mushaf without wudu", "read quran period"],
        "Majority require wudu to touch the Arabic mushaf, citing "
        "'none touch it except the purified' and the Prophet's ﷺ "
        "letter to Yemen. Reading from memory or a phone app "
        "without wudu is permitted by most contemporary scholars; "
        "translation-only copies are treated differently. During "
        "menstruation, reading Quran is differed: majority "
        "prohibit recitation, many permit for teaching/need; "
        "listening and dhikr are agreed.",
        ["Quran 56:79", "Sunan Abi Dawud 172"],
        "touch purified Quran wudu"),
    "funeral burial rules": _e(
        ["burial islam", "washing dead", "shroud kafan", "grave visit",
         "mourning period"],
        "The dead are washed (odd times, with sidr/camphor), "
        "shrouded in white, prayed over, buried facing qibla "
        "without delay, grave simple without building over it. "
        "Mourning is three days except a widow's iddah of four "
        "months ten days. Visiting graves reminds of death and "
        "benefits the dead by dua; wailing loudly is prohibited, "
        "weeping is mercy. Cremation is not permitted; the body is "
        "a trust returned to earth.",
        ["Sahih al-Bukhari 1253", "Sahih Muslim 976", "Quran 2:234"],
        "wash dead shroud grave visit remember death"),
    "will inheritance planning": _e(
        ["will islam", "wasiyyah", "islamic will", "estate planning"],
        "A Muslim with anything to bequeath should not sleep two "
        "nights without a written will. Bequests are capped at a "
        "third and not for heirs already given shares; debts and "
        "funeral costs come before distribution; Allah's fixed "
        "shares in an-Nisa then apply. In non-Muslim countries, "
        "write a legally valid will that implements the Islamic "
        "shares — scholars and solicitors together.",
        ["Sahih al-Bukhari 2738", "Quran 4:11-12"],
        "will written two nights third bequest heirs"),
    "zakat pension salary": _e(
        ["zakat salary", "zakat pension", "zakat savings",
         "zakat gold jewellery"],
        "Zakat is on accumulated qualifying wealth at your zakat "
        "date, not gross salary as it arrives — though giving "
        "monthly estimates and reconciling yearly is practical. "
        "Pensions: scholars differ — zakat on accessible "
        "contributions now, or on receipt if locked. Savings above "
        "nisab for a lunar year: 2.5% including gold, cash, trade "
        "stock, minus immediate debts. When unsure, a scholar with "
        "your figures beats guessing.",
        ["Quran 9:60", "Sahih al-Bukhari 1403"],
        "zakat wealth year poor categories"),
    "halal travel tourism": _e(
        ["travel tourism islam", "holiday muslim", "visit non muslim country"],
        "Travel to see Allah's earth, learn, trade and visit family "
        "is encouraged in the Quran: travel and observe. Prayers "
        "shortened, food sought halal, modesty kept, and places of "
        "vice avoided. Visiting historical/religious sites of "
        "others for learning is permitted; participating in their "
        "worship is not.",
        ["Quran 29:20", "Quran 30:9"],
        "travel earth observe creation signs"),
    "fasting non muslim explain": _e(
        ["explain ramadan non muslim", "why fasting no water",
         "ramadan work school"],
        "Explaining Ramadan simply: a month of fasting dawn to "
        "sunset — no food or water — for God-consciousness, "
        "gratitude and empathy, with nights of prayer and charity "
        "and Eid at the end. At work/school, most places "
        "accommodate prayer breaks and Eid leave when asked early "
        "and politely; the fast itself usually impresses more than "
        "it inconveniences once explained.",
        ["Quran 2:183", "Quran 2:185"],
        "fasting prescribed taqwa month Quran guidance"),
    "convert family opposition": _e(
        ["family against islam", "parents non muslim", "revert family",
         "hide islam family"],
        "Kindness to non-Muslim parents remains obligatory — Allah "
        "commands accompanying them in this world with kindness "
        "even if they strive to make you associate partners, while "
        "not obeying in shirk. Asma asked about her polytheist "
        "mother visiting: yes, keep ties with your mother. Patience, "
        "service and character over time open more hearts than "
        "arguments; safety comes first where there is real danger.",
        ["Quran 31:15", "Sahih al-Bukhari 2620", "Quran 60:8"],
        "parents kindness accompany world good ties mother"),
    "interfaith marriage": _e(
        ["marry christian jewish", "interfaith marriage islam",
         "muslim woman marry non muslim"],
        "A Muslim man may marry a chaste woman of the People of "
        "the Book (Quran 5:5), though scholars discuss conditions "
        "and consequences for children and practice; a Muslim woman "
        "marrying a non-Muslim man is not permitted by consensus, "
        "the texts giving the believing husband's guardianship and "
        "the children's religion as the wisdom. Marrying a "
        "practicing Muslim remains the prophetic recommendation "
        "for both.",
        ["Quran 5:5", "Quran 2:221"],
        "marry women People Book chaste believing"),
    "adoption islam": _e(
        ["adoption islam", "adopt child", "kafalah", "orphan adoption"],
        "Islam encourages kafalah — sponsoring and raising an "
        "orphan in your home with full care — while the child "
        "keeps their birth name and lineage: 'call them by their "
        "fathers' names, that is more just with Allah.' Legal "
        "adoption that erases lineage and inheritance rules is "
        "adjusted accordingly; the reward for raising an orphan is "
        "companionship with the Prophet ﷺ in Paradise.",
        ["Quran 33:5", "Sahih al-Bukhari 6005"],
        "call adopted fathers names just orphan sponsor"),
})

# ------------------------------------------------------ wellbeing
# Emotional/personal questions get their own domain so they are
# never swallowed by a ruling topic (live failure 2026-12-31:
# "why do we cry" and "how to stop overthinking" both returned
# the tawbah answer). Warm tone, practical steps, cited.
KNOWLEDGE_EXTRA.update({
    "crying tears": _e(
        ["why do we cry", "why do i cry", "cry so much", "crying islam",
         "why am i crying", "tears islam", "weeping islam", "cry a lot",
         "crying in prayer", "tears in dua", "is crying weak",
         "crying is weakness", "men cry islam", "prophet cried"],
        "Crying is not weakness and it is not un-Islamic — it is "
        "part of how Allah made us: \"He is the One who makes you "
        "laugh and weep\" (Quran 53:43). The Prophet ﷺ cried openly: "
        "at the death of his son Ibrahim his eyes shed tears and he "
        "said the heart grieves and the eyes weep, but we say only "
        "what pleases our Lord. Ya'qub wept over Yusuf until his "
        "eyes whitened from grief, and he was still a prophet "
        "beloved to Allah. Tears come from mercy, grief, love, "
        "relief, exhaustion and awe of Allah — the Quran praises "
        "those who fall down weeping when His verses are recited. "
        "What Islam regulates is not tears but despair and wailing "
        "that rejects Allah's decree. If you are crying a lot "
        "lately, that is information, not failure: rest, talk to "
        "someone you trust, make dua in that soft state — a "
        "broken heart turning to Allah is close to Him — and if "
        "the sadness underneath does not lift, getting support "
        "or professional help is part of taking the means Allah "
        "gave us.",
        ["Quran 53:43", "Quran 12:84", "Sahih al-Bukhari 1303",
         "Quran 19:58"],
        "eyes shed tears heart grieves weep mercy",
        detail="There are different kinds of tears in the texts: "
               "tears of mercy (the Prophet ﷺ weeping over a dying "
               "child and saying Allah shows mercy to the merciful), "
               "tears of grief (Ya'qub, and the Prophet ﷺ at graves "
               "and at the deaths of Khadijah and Abu Talib in the "
               "Year of Sorrow), tears of fear and love of Allah "
               "(the seven shaded on the Day of Judgement include "
               "one who remembered Allah alone and his eyes flowed), "
               "and tears of joy and relief. None of these lower a "
               "person. What is prohibited is niyahah — loud wailing "
               "and tearing at oneself in rejection — not quiet "
               "tears. Practically: let yourself cry, then wash your "
               "face, make wudu, pray two rak'ahs and pour it out to "
               "Allah the way Ya'qub did: \"I only complain of my "
               "suffering and my grief to Allah\" (12:86)."),
    "overthinking anxiety": _e(
        ["overthinking", "stop overthinking", "cant stop thinking",
         "can't stop thinking", "thinking too much", "waswasa",
         "waswas", "anxious thoughts", "worrying all the time",
         "worry too much", "mind wont stop", "racing thoughts",
         "overthink everything", "how to stop worrying",
         "anxiety overthinking"],
        "Overthinking is usually the mind trying to protect you by "
        "rehearsing every outcome — and Islam treats that loop "
        "with both worship and practical means. Allah says hearts "
        "find rest in His remembrance (13:28), and the Prophet ﷺ "
        "taught a specific dua seeking refuge from anxiety, grief, "
        "incapacity and laziness. He also taught the mindset: "
        "strive for what benefits you, seek Allah's help, do not "
        "give up, and if something happens do not say \"if only I "
        "had…\" — that opens the door to Shaytan; say \"Allah "
        "decreed, and what He willed happened.\" Practically: name "
        "the worry in one sentence, ask what is actually in your "
        "control today, do that one step, then hand the rest to "
        "Allah in dua and deliberately move your body — walk, "
        "wudu, prayer, dhikr out loud. Waswasa (whispered doubts, "
        "especially in worship) is answered by seeking refuge, "
        "not engaging the thought, and continuing the act. If "
        "anxiety is constant, physical, or stopping you sleeping "
        "and functioning, therapy and medical help are not a lack "
        "of faith — seeking treatment is itself from the Sunnah.",
        ["Quran 13:28", "Sahih al-Bukhari 6369", "Quran 2:286"],
        "hearts rest remembrance Allah refuge anxiety grief",
        detail="A pattern that helps many people: (1) catch the "
               "loop early and say a'udhu billahi min ash-shaytan "
               "ir-rajim; (2) write the fear down — on paper it is "
               "usually one fear, not fifty; (3) separate qadr from "
               "responsibility: your job is the means, outcomes are "
               "Allah's (65:3 — whoever relies on Allah, He is "
               "enough for him); (4) set a worry window and outside "
               "it return to dhikr or the task in front of you; "
               "(5) guard sleep, caffeine and doom-scrolling, which "
               "feed the loop. The Prophet ﷺ himself sought refuge "
               "from anxiety regularly, so asking Allah about it is "
               "following him, not failing at faith."),
    "sadness depression": _e(
        ["i feel sad", "feeling sad", "sad all the time", "so sad",
         "depressed", "depression", "feel empty", "feeling numb",
         "no joy", "crying everyday", "why am i sad", "sadness islam",
         "feel down", "low mood", "hopeless"],
        "Sadness is not a faith defect. The Prophet ﷺ had a Year "
        "of Sorrow; Ya'qub grieved for years; and Surah ad-Duha "
        "was revealed to a Prophet ﷺ who felt abandoned: \"Your "
        "Lord has not forsaken you, nor does He hate you\" (93:3). "
        "Allah pairs hardship with ease twice over — \"indeed, "
        "with hardship comes ease\" (94:5-6) — meaning ease is "
        "inside the hardship, not only after it. What helps in "
        "the Sunnah pattern: complain to Allah like Ya'qub did "
        "(12:86), keep the five prayers even when they feel flat "
        "(they are the rope, not a reward for feeling good), "
        "morning/evening adhkar, sunlight, movement, people who "
        "love you, and small consistent deeds. Depression as an "
        "illness is real and treatable: the Prophet ﷺ said Allah "
        "sent down no disease without its cure, so therapy and "
        "medication sit alongside dua, not against it. If you "
        "ever feel you might harm yourself, please reach out "
        "right away to someone you trust or a professional — "
        "your life is an amanah and getting help is part of "
        "protecting it.",
        ["Quran 93:3", "Quran 94:5", "Quran 12:86",
         "Sahih al-Bukhari 5678"],
        "Lord not forsaken hardship ease complain grief Allah",
        detail="Distinguish a sad season from clinical depression: "
               "if low mood, loss of interest, broken sleep/appetite "
               "and exhaustion persist most days for weeks, treat it "
               "like any illness and get assessed. Spiritually, do "
               "not measure Allah's love by your feelings — feelings "
               "lag behind reality in illness. Keep worship small "
               "and unbroken rather than intense and abandoned: the "
               "most beloved deeds are the most consistent, even if "
               "small."),
    "grief loss": _e(
        ["grief islam", "lost someone", "someone died", "death of loved",
         "grieving", "miss someone who died", "bereavement",
         "lost my mother", "lost my father", "lost my friend",
         "how to cope with loss", "grief over death"],
        "Grief is the price of love, and Islam never asks you to "
        "pretend it does not hurt. The Prophet ﷺ lost Khadijah, "
        "Abu Talib, six of his seven children, and Hamzah, and he "
        "wept at graves and at deathbeds. What he taught is the "
        "frame around the pain: \"Indeed we belong to Allah, and "
        "indeed to Him we return\" (2:156), patience that does not "
        "mean silence, and a dua for calamity asking Allah to "
        "reward the affliction and replace the loss with something "
        "better. Allah promises the patient their reward without "
        "measure, and He tests with fear, hunger and loss "
        "specifically to honour those who endure (2:155). "
        "Practically: let people carry you for a while, give "
        "sadaqah for the one you lost, make dua for them by name, "
        "visit the grave if it softens your heart, and expect "
        "grief to come in waves rather than a straight line. "
        "Missing them is not weak iman; it is love with nowhere "
        "to go yet, and Allah knows exactly where they are.",
        ["Quran 2:155", "Quran 2:156", "Sahih al-Bukhari 1303"],
        "belong Allah return patient reward loss test"),
    "loneliness": _e(
        ["lonely", "feel alone", "feeling alone", "no friends",
         "loneliness islam", "nobody cares", "feel isolated",
         "all alone", "no one understands me"],
        "Feeling alone is painful, and the Quran speaks straight "
        "to it: Allah is closer to you than your jugular vein and "
        "knows what your soul whispers (50:16); when His servants "
        "ask about Him He says \"I am near; I respond to the call "
        "of the caller when he calls Me\" (2:186); and to the "
        "Prophet ﷺ in the cave, with an army searching for him, "
        "came the words \"do not grieve; indeed Allah is with us\" "
        "(9:40). Nearness to Allah is real even when people are "
        "absent — but Islam also builds community on purpose: "
        "congregational prayer, visiting, feeding people, keeping "
        "ties. Practically: anchor one daily point of contact "
        "(Fajr or Maghrib at the masjid, a class, a walking "
        "partner), message one person honestly instead of waiting "
        "to be chosen, and serve somebody — loneliness shrinks "
        "fastest when you are needed. You are not forgotten by "
        "the One who made you, and this season is not your whole "
        "story.",
        ["Quran 50:16", "Quran 2:186", "Quran 9:40"],
        "closer jugular vein near respond caller Allah with us"),
    "stress overwhelm": _e(
        ["stressed", "stress islam", "overwhelmed", "too much pressure",
         "cant cope", "burnt out", "burnout", "life is hard",
         "everything is too much", "pressure exams work"],
        "When everything piles up, the Quran's anchors are "
        "capacity and reliance: \"Allah does not burden a soul "
        "beyond what it can bear\" (2:286) — the load you are "
        "carrying is, by His measure, carryable, even when it "
        "does not feel that way; and \"whoever relies upon Allah, "
        "He is enough for him\" (65:3). The Prophet ﷺ sought "
        "refuge from anxiety and incapacity in dua, and he rested, "
        "delegated, and took means. Practically: dump everything "
        "onto paper, circle the one thing that matters today, do "
        "it in a small timed block, pray on time as your reset "
        "points, sleep like it is worship (because recovering to "
        "worship is), and tell someone the truth about how much "
        "you are carrying. Tawakkul is not doing nothing — it is "
        "doing your part and refusing to carry Allah's part too.",
        ["Quran 2:286", "Quran 65:3", "Sahih al-Bukhari 6369"],
        "not burden soul beyond capacity relies Allah enough"),
    "heartbreak": _e(
        ["heartbreak", "heartbroken", "broke my heart", "breakup islam",
         "she left me", "he left me", "rejected love", "unrequited",
         "miss my ex", "relationship ended"],
        "Heartbreak hurts in the body, not just the mind, and "
        "Islam does not mock that. Allah, who made hearts, says "
        "you may dislike a thing while it is good for you, and "
        "love a thing while it is bad for you — and Allah knows "
        "while you do not (2:216). That is not a cold dismissal; "
        "it is a promise that this closed door is seen by the One "
        "who sees the whole road. The Prophet ﷺ knew loss of "
        "people he loved deeply and grieved them honestly. What "
        "helps: cut the contact that reopens the wound, do not "
        "stalk their life online, pour the ache into dua at night "
        "instead of messages you will regret, keep prayer and "
        "routine, train your body, and let time plus Allah do "
        "what arguments cannot. Whoever leaves something for "
        "Allah, He replaces it with better — and sometimes the "
        "better is first a stronger, cleaner heart of your own.",
        ["Quran 2:216", "Quran 65:3", "Quran 94:5"],
        "dislike thing good love bad Allah knows hardship ease"),
    "guilt shame": _e(
        ["feel guilty", "guilt islam", "ashamed of myself", "shame sin",
         "hate myself for sin", "cant forgive myself",
         "feel like a bad muslim", "dirty from sin", "guilty conscience"],
        "Guilt that pushes you back to Allah is a mercy; shame "
        "that convinces you Allah is done with you is Shaytan's "
        "voice wearing religious clothes. Allah addresses the "
        "worst sinners directly: \"O My servants who have "
        "transgressed against themselves, do not despair of "
        "Allah's mercy; indeed Allah forgives all sins\" (39:53). "
        "And He promises that those who repent, believe and do "
        "righteous deeds have their evil deeds replaced with good "
        "(25:70) — replaced, not just erased. The Prophet ﷺ "
        "said Allah stretches out His hand at night for the one "
        "who sinned by day, and by day for the one who sinned by "
        "night. So the move is specific, not vague self-hatred: "
        "name the sin to Allah, stop it, regret it, resolve, "
        "restore anyone's rights, then do a good deed in the same "
        "place the sin lived. Your past is a chapter Allah can "
        "rewrite; it is not your name.",
        ["Quran 39:53", "Quran 25:70"],
        "do not despair mercy Allah forgives all sins replaced good"),
    "fear scared": _e(
        ["i am scared", "feeling scared", "fear future", "afraid islam",
         "scared of death", "fear of hell", "terrified", "frightened",
         "what if something bad happens"],
        "Fear is human — Musa felt it, the Prophet ﷺ in the cave "
        "said \"do not grieve, Allah is with us\" (9:40), and the "
        "angels greet the steadfast with \"do not fear and do not "
        "grieve\" (41:30). When the believers were told an army "
        "had gathered against them, fear increased their faith "
        "and they said: \"Hasbunallah wa ni'mal wakeel — Allah is "
        "enough for us, and He is the best Disposer of affairs\" "
        "(3:173). Fear becomes worship when it runs to Allah "
        "instead of away from Him. Practically: say hasbunallah "
        "slowly and mean it, make the specific dua for the "
        "specific fear, take the practical means in front of you, "
        "and limit the inputs feeding the fear. A healthy fear of "
        "Allah (khawf) balanced with hope (raja) is exactly the "
        "state of the believer — neither careless nor despairing.",
        ["Quran 3:173", "Quran 9:40", "Quran 41:30"],
        "Allah enough best disposer do not fear grieve angels"),
    "low iman distant": _e(
        ["low iman", "iman is low", "feel distant from allah",
         "far from allah", "lost my iman", "weak iman", "iman boost",
         "not feeling prayer", "prayer feels empty", "spiritually dead",
         "heart feels hard", "hard heart"],
        "Iman rises and falls — the companions themselves feared "
        "hypocrisy when their hearts felt different at home than "
        "with the Prophet ﷺ, and he reassured them. A hard or "
        "distant heart is a signal, not a verdict: Allah asks "
        "\"Has the time not come for those who believe that their "
        "hearts become humbled at the remembrance of Allah?\" "
        "(57:16) — an invitation, not a rejection. The way back "
        "is small and consistent, not dramatic: the five prayers "
        "on time even when flat, a page of Quran with meaning, "
        "morning adhkar, one sin deliberately left, one secret "
        "good deed, and company that reminds you of Allah. The "
        "Prophet ﷺ said the most beloved deeds to Allah are the "
        "most consistent, even if small. Feelings follow actions "
        "more often than actions follow feelings — start moving "
        "and let the heart catch up. And Allah is near (2:186) "
        "even when you cannot feel it; nearness is His promise, "
        "not your mood.",
        ["Quran 57:16", "Quran 2:186", "Sahih al-Bukhari 6464"],
        "hearts humbled remembrance near respond consistent deeds"),
    "motivation laziness": _e(
        ["no motivation", "feel lazy", "how to focus", "concentration",
         "laziness islam", "procrastinate",
         "procrastination", "cant get up", "no energy deen",
         "wasting time", "unproductive"],
        "The Prophet ﷺ sought refuge from incapacity and laziness "
        "by name, so struggling with motivation puts you in "
        "prophetic company, not outside the religion. Allah's "
        "pattern is movement then opening: \"When you have "
        "finished, stand up [for worship], and to your Lord turn "
        "your longing\" (94:7-8), and \"man has only what he "
        "strives for\" (53:39). Practically, shrink the step until "
        "it is almost silly — wudu only, one page, ten minutes — "
        "because starting is the hard part and momentum is real. "
        "Fix the physical first: sleep, phone in another room, "
        "morning light, movement. Tie the deed to an existing "
        "anchor (after Fajr, after Maghrib). Make the dua against "
        "laziness in your own words and mean it. And judge the "
        "day by one kept promise rather than a perfect schedule; "
        "consistency compounds.",
        ["Quran 94:7", "Quran 53:39", "Sahih al-Bukhari 6367"],
        "finished stand worship strives refuge incapacity laziness"),
    "sleep insomnia": _e(
        ["cant sleep", "can't sleep", "insomnia islam", "why do we sleep",
         "tired all the time", "trouble sleeping",
         "sleep problems", "wake up at night anxious", "bad dreams sleep"],
        "Allah made sleep a mercy and a sign: \"We made your sleep "
        "a means of rest\" (78:9) and the night a covering (25:47). "
        "The Prophet's ﷺ bedtime pattern is itself a treatment "
        "for a racing mind: wudu, dusting the bed, lying on the "
        "right side, Ayat al-Kursi, the last two verses of "
        "al-Baqarah, al-Mu'awwidhat blown into the hands, and "
        "\"Bismika Allahumma amutu wa ahya\" — in Your name, O "
        "Allah, I die and I live. Practically: screens off before "
        "bed, same wake time (Fajr anchors it), no caffeine late, "
        "write tomorrow's worries on paper and hand them to Allah "
        "in dua, and if you wake anxious, dhikr in the dark "
        "instead of the phone. Persistent insomnia deserves "
        "medical attention too — rest is part of the amanah of "
        "your body.",
        ["Quran 78:9", "Quran 25:47", "Sahih al-Bukhari 6324"],
        "sleep rest night covering name Allah die live"),
    "patience hardship": _e(
        ["going through hard time", "hardship islam", "trials islam",
         "why is life so hard", "tested by allah", "sabr hardship",
         "everything going wrong", "difficult time muslim"],
        "Hardship is not evidence Allah has left you; in the "
        "Quran it is the opposite — the tested are the addressed. "
        "\"We will surely test you with fear, hunger, loss of "
        "wealth, lives and fruits — and give glad tidings to the "
        "patient\" (2:155). The Prophet ﷺ said the affair of the "
        "believer is amazing: in ease he is grateful and it is "
        "good for him, in hardship he is patient and it is good "
        "for him. Sabr is not numbness: it is holding on to Allah "
        "while it hurts, complaining to Him rather than about "
        "Him, and refusing to let pain make you unjust or "
        "despairing. And the promise is doubled for emphasis: "
        "with hardship comes ease, with hardship comes ease "
        "(94:5-6). Name one ease already inside this hardship — "
        "there is always at least one — and let it carry you to "
        "the next prayer.",
        ["Quran 2:155", "Quran 94:5", "Quran 2:156"],
        "test fear hunger loss glad tidings patient hardship ease"),
    "gratitude ungrateful": _e(
        ["ungrateful", "gratitude islam", "how to be happy",
         "happiness islam", "take blessings for granted",
         "how to be grateful", "shukr", "compare my life others",
         "not content life"],
        "Gratitude is a door Allah Himself opens: \"If you are "
        "grateful, I will surely increase you\" (14:7), and \"So "
        "remember Me; I will remember you. Be grateful to Me and "
        "do not deny Me\" (2:152). Comparison is gratitude's "
        "thief — the Prophet ﷺ taught looking at those below you "
        "in worldly matters so you do not belittle Allah's "
        "blessings, while looking above you in worship. "
        "Practically: name three specific blessings out loud "
        "after Fajr (specific beats general — not \"family\" but "
        "\"my mother's voice on the phone\"), say alhamdulillah "
        "for the ordinary ones (water, safety, a body that "
        "works), and turn one blessing into service for someone "
        "else. Contentment is not pretending you want nothing; "
        "it is wanting from a full heart instead of an empty one.",
        ["Quran 14:7", "Quran 2:152"],
        "grateful increase remember grateful not deny"),
    "self worth": _e(
        ["worthless", "hate myself", "not good enough", "low self esteem",
         "self worth islam", "feel useless", "nobody loves me",
         "am i a bad person", "feel like failure"],
        "Your worth was settled before your performance: Allah "
        "created the human being \"in the best of stature\" (95:4) "
        "and \"honoured the children of Adam\" (17:70) — honour is "
        "the default, not a prize for the impressive. And the "
        "measure Allah uses is not wealth, looks or followers: "
        "\"the most noble of you in Allah's sight is the most "
        "righteous of you\" (49:13), a scale where a sincere "
        "unknown person can outrank a famous one. Feeling like a "
        "failure usually means measuring yourself by other "
        "people's highlight reels. Practically: keep one small "
        "promise to yourself daily and watch self-trust rebuild, "
        "limit the feeds that grade you, serve someone quietly, "
        "and talk to yourself the way you would to a friend Allah "
        "loves — because that is the truth of it. If self-hatred "
        "is constant or turning toward harming yourself, please "
        "get professional support; that is strength, not shame.",
        ["Quran 95:4", "Quran 17:70", "Quran 49:13"],
        "best stature honoured children Adam most noble righteous"),
    "anger feelings": _e(
        ["i am angry", "so angry", "anger issues", "cant control anger",
         "angry all the time", "lose my temper", "frustrated angry"],
        "Anger itself is not sin — what it makes you do can be. "
        "The Prophet ﷺ redefined strength: not the one who "
        "wrestles people down, but the one who controls himself "
        "in anger. His prescription is physical and immediate: "
        "seek refuge with Allah, stay silent, if standing sit "
        "down, if sitting lie down, and make wudu — anger is from "
        "Shaytan, created from fire, and water extinguishes fire. "
        "Allah praises those who restrain anger and pardon people "
        "(3:134). Practically: no messages, decisions or "
        "confrontations while your heart is pounding; walk it "
        "off; then address the actual problem calmly, because "
        "suppressed anger and exploded anger both cost you. If "
        "anger is frequent and damaging relationships, learning "
        "regulation skills or therapy is taking means, and Islam "
        "honours that.",
        ["Sahih al-Bukhari 6114", "Quran 3:134"],
        "strong controls himself anger restrain pardon"),
    "jealousy feelings": _e(
        ["jealous of", "jealousy feelings", "envy my friend",
         "compare myself", "everyone is ahead of me", "hasad feelings"],
        "Jealousy usually means you want a life that looks like "
        "theirs — name the actual desire underneath and it "
        "becomes a dua and a plan instead of poison. Hasad, "
        "wishing their blessing removed, is what the Prophet ﷺ "
        "warned eats good deeds like fire eats wood; ghibtah, "
        "wishing for the like of it without their loss, is "
        "permitted and even praised in knowledge and charity. "
        "Allah asks: \"Do they envy people for what Allah has "
        "given them of His bounty?\" (4:54) — the cure includes "
        "remembering the Giver distributes with wisdom, and your "
        "rizq written for you cannot be taken by their success. "
        "Practically: make dua for the person you envy (it "
        "breaks the spell), limit watching their life, list your "
        "own blessings specifically, and turn the envy into one "
        "concrete step toward your own goal.",
        ["Quran 4:54", "Sunan Abi Dawud 4903"],
        "envy people bounty Allah devours good deeds"),
})

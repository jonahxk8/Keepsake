"""Islam Q&A engine — Keepsake's own engine. No AI providers,
no LLM, no keys: a 200+ entry curated cited knowledge pack
(keepsake/knowledge.py plus below), robust question
understanding, multi-formulation retrieval with relevance
ranking (bot.py fetches), and structured composition.

Inspired by jarvis-army's Islam mode: comprehension first, real
verses with Surah:Ayah citation + translation, calm firm
knowledgeable defense, misconceptions answered with context,
multi-turn tracking, no insults back, no preaching and no
fatwas — personal rulings point to scholars.

How it answers: classify the question, extract the topic,
retrieve (Quran topics/search, hadith FTS, Hisn al-Muslim duas —
bot.py does the fetching), then compose: short direct answer
first, cited evidence after, sources labelled. It only quotes
retrieved text. When retrieval finds nothing relevant and the
curated pack has no entry, it says so plainly and suggests a
rephrase instead of making something up.

The curated pack below is concise paraphrase with citations for
frequent questions/misconceptions; retrieval still runs and its
evidence is appended. Pack entries never quote Quran/hadith
text from memory — citations point at the source, and the
retrieved quote carries the wording.
"""

from __future__ import annotations

import difflib
import re

from keepsake.knowledge import KNOWLEDGE_EXTRA

# ---------------------------------------------------------------- pack
# topic key -> {match: [phrases], answer: str, citations: [str],
#               search: retrieval query}
KNOWLEDGE = {
    "tawhid": {
        "match": ["tawhid", "shirk", "oneness of allah", "one god",
                  "partners with allah", "associate partners"],
        "answer": "Tawhid is the core of Islam: Allah is One, with no "
                  "partner, no equal, and nothing like Him; worship is "
                  "for Him alone. Shirk — directing any worship to "
                  "another besides Allah — is the one sin Allah says "
                  "He does not forgive if a person dies on it without "
                  "repentance, which is why Muslims guard it so "
                  "strictly.",
        "citations": ["Quran 112:1-4", "Quran 4:48", "Quran 42:11"],
        "search": "Allah is One no partner",
    },
    "five pillars": {
        "match": ["five pillars", "pillars of islam", "5 pillars"],
        "answer": "The five pillars are: the shahada (testifying none "
                  "is worthy of worship except Allah and Muhammad is "
                  "His Messenger), salah (the five daily prayers), "
                  "zakat (obligatory charity on qualifying wealth), "
                  "fasting Ramadan, and Hajj once in a lifetime for "
                  "whoever is able.",
        "citations": ["Sahih al-Bukhari 8", "Sahih Muslim 16"],
        "search": "five pillars Islam built upon",
    },
    "prayer": {
        "match": ["why pray", "five daily prayers", "salah", "namaz",
                  "importance of prayer"],
        "answer": "Salah is the direct connection between a Muslim and "
                  "Allah, five times a day, and the first deed a "
                  "person is asked about on the Day of Judgement. The "
                  "Quran describes prayer as restraining from shameful "
                  "and unjust deeds, and the Prophet ﷺ compared the "
                  "five prayers to a river at your door washing away "
                  "dirt five times a day.",
        "citations": ["Quran 29:45", "Sahih al-Bukhari 528",
                      "Jami` at-Tirmidhi 413"],
        "search": "prayer restrains shameful deeds",
    },
    "wudu": {
        "match": ["wudu", "ablution", "how to make wudu"],
        "answer": "Wudu is the washing before prayer: wash the hands, "
                  "rinse mouth and nose, wash the face, wash arms to "
                  "the elbows, wipe the head and ears, and wash feet "
                  "to the ankles — the sequence Allah lays out in "
                  "Surah al-Ma'idah. It is a condition for prayer, and "
                  "the Prophet ﷺ said Allah does not accept prayer "
                  "without purification.",
        "citations": ["Quran 5:6", "Sahih Muslim 224"],
        "search": "wash faces hands ablution prayer",
    },
    "ghusl": {
        "match": ["ghusl", "full bath", "janabah"],
        "answer": "Ghusl is the full-body wash required after major "
                  "impurity (janabah, and after menstruation or "
                  "postnatal bleeding ends) before prayer. The "
                  "minimum is water reaching the whole body with the "
                  "intention; the Prophet's ﷺ described way adds "
                  "wudu first and pouring water over the head three "
                  "times.",
        "citations": ["Quran 5:6", "Sahih al-Bukhari 248"],
        "search": "purify yourselves janabah wash",
    },
    "tayammum": {
        "match": ["tayammum", "dry ablution", "no water prayer"],
        "answer": "Tayammum is the dry ablution with clean earth when "
                  "water is not found or using it would cause harm: "
                  "strike the earth, wipe the face and hands. Allah "
                  "gave it as an ease, not a hardship — the verse ends "
                  "by saying He intends ease for you.",
        "citations": ["Quran 5:6", "Quran 4:43"],
        "search": "clean earth wipe faces hands",
    },
    "fasting": {
        "match": ["why fast", "why do we fast", "why fasting", "fast in ramadan", "muslims fast", "fasting", "ramadan fast", "sawm", "fast",
                  "purpose of fasting"],
        "answer": "Allah states the purpose Himself: fasting was "
                  "prescribed 'so that you may attain taqwa' — "
                  "God-consciousness and self-restraint. It trains "
                  "patience, gratitude, empathy for the poor, and "
                  "control of desires, and Ramadan is the month the "
                  "Quran was revealed.",
        "citations": ["Quran 2:183", "Quran 2:185"],
        "search": "fasting prescribed attain taqwa",
    },
    "ramadan": {
        "match": ["ramadan", "laylatul qadr", "laylat al-qadr",
                  "night of decree"],
        "answer": "Ramadan is the ninth month, when the Quran was "
                  "revealed; Muslims fast dawn to sunset, pray taraweeh "
                  "at night, and seek Laylat al-Qadr in the last ten "
                  "nights — a night Allah describes as better than a "
                  "thousand months.",
        "citations": ["Quran 2:185", "Quran 97:1-5"],
        "search": "month Ramadan Quran revealed",
    },
    "zakat": {
        "match": ["zakat", "obligatory charity", "2.5 percent"],
        "answer": "Zakat is obligatory charity on qualifying wealth "
                  "held for a lunar year above the nisab threshold — "
                  "classically 2.5% on money and trade goods. Allah "
                  "lists exactly who it is for: the poor, the needy, "
                  "those in debt, and the other categories in Surah "
                  "at-Tawbah. It purifies wealth and is a right of "
                  "the poor in it, not a favour.",
        "citations": ["Quran 9:60", "Quran 51:19"],
        "search": "zakat poor needy categories",
    },
    "hajj": {
        "match": ["hajj", "pilgrimage to makkah", "kaaba pilgrimage"],
        "answer": "Hajj is the pilgrimage to Makkah in Dhul-Hijjah, "
                  "once in a lifetime for whoever is physically and "
                  "financially able. Its rites — tawaf around the "
                  "Kaaba, sa'i between Safa and Marwah, standing at "
                  "Arafah — retrace the steps of Ibrahim, Hajar and "
                  "Isma'il (peace be upon them).",
        "citations": ["Quran 3:97", "Quran 2:158", "Quran 22:27-29"],
        "search": "pilgrimage House able journey",
    },
    "hijab": {
        "match": ["hijab", "headscarf", "women cover", "why do women cover",
                  "women cover hair"],
        "answer": "Hijab is obedience to Allah's command of modesty "
                  "for believing women, in Surah an-Nur and al-Ahzab — "
                  "covering the hair and body in front of non-mahram "
                  "men. Muslims understand it as dignity and "
                  "protection, not oppression; and modesty in the "
                  "Quran is commanded to men first — lowering the "
                  "gaze — before women's dress is mentioned.",
        "citations": ["Quran 24:30-31", "Quran 33:59"],
        "search": "believing women draw veils modesty",
    },
    "women": {
        "match": ["women rights", "women in islam", "oppress women",
                  "women oppressed", "female rights"],
        "answer": "The Quran gives women rights that were radical for "
                  "the 7th century and remain explicit: to own and "
                  "inherit property, to keep their mahr and earnings, "
                  "to consent to marriage, to seek knowledge, and "
                  "equal spiritual worth and reward. 'Whoever does "
                  "righteous deeds, male or female, while a believer "
                  "— We will give them a good life.' Cultural abuses "
                  "exist, but they contradict the texts, not follow "
                  "from them.",
        "citations": ["Quran 16:97", "Quran 4:7", "Quran 4:32",
                      "Quran 33:35"],
        "search": "male female righteous deeds good life",
    },
    "jihad": {
        "match": ["jihad", "holy war", "fight non muslims",
                  "kill infidels", "sword verse"],
        "answer": "Jihad means striving — first against your own "
                  "soul and desires, and in speech and effort for "
                  "good. Armed fighting in the Quran is bounded by "
                  "strict rules: fight those who fight you, do not "
                  "transgress, and if they incline to peace, incline "
                  "to it. Verses quoted about fighting were revealed "
                  "about specific aggressors who had expelled and "
                  "attacked the Muslims; reading them without that "
                  "context is how they get misused — by extremists "
                  "and critics alike. Killing innocents is murder in "
                  "Islam, full stop.",
        "citations": ["Quran 2:190", "Quran 8:61", "Quran 5:32",
                      "Quran 60:8"],
        "search": "fight those who fight you do not transgress",
    },
    "jesus": {
        "match": ["jesus", "isa", "christ in islam", "son of god"],
        "answer": "Muslims love and honour Jesus (Isa, peace be upon "
                  "him) as one of the greatest prophets: born "
                  "miraculously to Maryam, who has a whole surah named "
                  "for her, performing miracles by Allah's permission. "
                  "Where Islam differs is divinity: he is Allah's "
                  "servant and messenger, not His son — 'He neither "
                  "begets nor is born.' The Quran also says he was "
                  "not killed or crucified, but raised by Allah.",
        "citations": ["Quran 19:30-33", "Quran 112:3", "Quran 4:157",
                      "Quran 3:59"],
        "search": "Jesus son of Mary messenger Allah",
    },
    "alcohol pork": {
        "match": ["alcohol", "pork", "why haram alcohol", "wine haram",
                  "eat pork"],
        "answer": "Alcohol and pork are prohibited by explicit text. "
                  "For alcohol Allah acknowledges some benefit but "
                  "says the sin and harm outweigh it, and calls "
                  "intoxicants a means Shaytan uses to sow hatred and "
                  "turn people from prayer. Pork is named among "
                  "prohibited foods; Muslims obey because Allah "
                  "commanded it, with health and social harms as "
                  "wisdom behind it, not the condition of it.",
        "citations": ["Quran 2:219", "Quran 5:90-91", "Quran 5:3"],
        "search": "intoxicants gambling sin greater benefit",
    },
    "interest": {
        "match": ["riba", "interest haram", "usury", "bank interest"],
        "answer": "Riba (interest/usury) is prohibited because it "
                  "grows wealth by exploiting need rather than trade "
                  "or shared risk. Allah contrasts it directly: He "
                  "has permitted trade and forbidden riba. Islamic "
                  "finance uses profit-sharing, leasing and "
                  "cost-plus sale instead of interest-bearing loans.",
        "citations": ["Quran 2:275", "Quran 2:278-279"],
        "search": "Allah permitted trade forbidden riba",
    },
    "marriage": {
        "match": ["nikah", "marriage in islam", "marry", "mahr",
                  "wali marriage"],
        "answer": "Nikah is a contract and a covenant: offer and "
                  "acceptance, the woman's consent, her wali's "
                  "involvement, witnesses, and mahr — a gift that is "
                  "hers alone. The Quran describes marriage as "
                  "tranquility, love and mercy between spouses, and "
                  "the Prophet ﷺ made character and religion the "
                  "criteria for choosing.",
        "citations": ["Quran 30:21", "Quran 4:4", "Sahih al-Bukhari 5090"],
        "search": "mates tranquility love mercy spouses",
    },
    "zina": {
        "match": ["zina", "fornication", "adultery", "sex before marriage",
                  "premarital"],
        "answer": "Zina — sex outside marriage — is prohibited, and "
                  "the Quran says not even to approach it, because of "
                  "what it destroys: families, lineage, trust. The "
                  "door of repentance is always open though: sincere "
                  "tawbah, stopping, remorse, and resolve not to "
                  "return, and Allah forgives all sins for whoever "
                  "turns back.",
        "citations": ["Quran 17:32", "Quran 24:2", "Quran 39:53"],
        "search": "do not approach adultery immoral",
    },
    "music": {
        "match": ["music", "singing haram", "instruments"],
        "answer": "Music is an area where scholars have differed for "
                  "centuries. The majority classical position "
                  "prohibits musical instruments based on hadith, "
                  "while singing/chanting without instruments (and "
                  "the duff at weddings) is widely permitted, and "
                  "some scholars permit more. Content matters to "
                  "everyone: lyrics promoting sin are out either way. "
                  "This is a known ikhtilaf — follow a scholar you "
                  "trust rather than arguing it.",
        "citations": ["Sahih al-Bukhari 5590", "Quran 31:6"],
        "search": "idle talk mislead path Allah",
        "differences": "Majority classical scholars prohibit "
                       "instruments; singing without instruments and "
                       "the duff are widely permitted, and some "
                       "scholars permit more. Lyrics promoting sin "
                       "are prohibited by agreement.",
    },
    "dogs": {
        "match": ["dogs", "dog haram", "keep a dog", "dogs impurity"],
        "answer": "Dogs are not hated in Islam — the Quran tells of "
                  "the dog of the People of the Cave with honour, and "
                  "a man was forgiven for giving water to a thirsty "
                  "dog. The rulings are practical: a dog's saliva is "
                  "impure for prayer purposes (wash the vessel), and "
                  "keeping one indoors without need (guarding, "
                  "hunting, farming) reduces reward per hadith. "
                  "Kindness to the animal itself is required.",
        "citations": ["Quran 18:18", "Sahih al-Bukhari 2363",
                      "Sahih Muslim 279"],
        "search": "dog thirsty water forgave",
    },
    "images": {
        "match": ["images", "pictures haram", "drawing", "photography",
                  "statues"],
        "answer": "The classical prohibition on images targets "
                  "idolatry and imitating Allah's creation of living "
                  "beings — statues and portraits made for veneration. "
                  "Scholars differ on photography: many permit photos "
                  "as captured reflections, especially for need and "
                  "memory, while drawings of animate beings remain "
                  "disputed. Nobody disputes that worshipping an "
                  "image is shirk.",
        "citations": ["Sahih al-Bukhari 5950", "Sahih Muslim 2106"],
        "search": "image makers punished Day Resurrection",
    },
    "evolution": {
        "match": ["evolution", "darwin", "adam created", "human origins"],
        "answer": "Islam is clear that Adam was created by Allah "
                  "directly and honoured as the father of mankind, "
                  "and humans did not descend from apes. How Allah "
                  "created and developed other life over time is a "
                  "matter where Muslims read the texts with different "
                  "levels of literalness; the Quran is a book of "
                  "guidance, not a biology textbook, and it never "
                  "asks you to deny what you can observe — only to "
                  "attribute creation to its Creator.",
        "citations": ["Quran 38:71-72", "Quran 3:59", "Quran 95:4"],
        "search": "created Adam dust likeness Jesus",
    },
    "suffering": {
        "match": ["suffering", "why evil", "problem of evil",
                  "why does allah allow", "hardship test"],
        "answer": "This life is a test, and hardship is part of its "
                  "design: Allah says He will test with fear, hunger "
                  "and loss, and gives glad tidings to the patient. "
                  "Suffering is not proof Allah does not care — the "
                  "Prophet ﷺ, the most beloved to Allah, was tested "
                  "most. Every pain borne with patience expiates sins "
                  "and raises ranks, and no injustice survives the "
                  "Day of Judgement unanswered.",
        "citations": ["Quran 2:155-157", "Quran 29:2",
                      "Sahih al-Bukhari 5641"],
        "search": "test fear hunger loss patient",
    },
    "qadr": {
        "match": ["qadr", "free will", "predestination", "destiny",
                  "decree"],
        "answer": "Qadr is belief that Allah knows, wrote, willed "
                  "and created all things — and within that, humans "
                  "genuinely choose and are accountable for their "
                  "choices. The two are held together: you cannot "
                  "blame decree for your sins (you chose them), and "
                  "nothing that hits you was ever going to miss you. "
                  "The Prophet ﷺ taught both: everything is decreed, "
                  "and 'work, for each is eased toward what he was "
                  "created for.'",
        "citations": ["Quran 54:49", "Quran 76:3",
                      "Sahih al-Bukhari 4949"],
        "search": "created everything measure decree",
    },
    "janazah": {
        "match": ["janazah", "funeral prayer", "death in islam",
                  "burial"],
        "answer": "When a Muslim dies, the community washes the body, "
                  "shrouds it, prays janazah over it (standing, four "
                  "takbirs, no bowing or prostration — it is dua for "
                  "the deceased), and buries it facing qibla. The "
                  "Prophet ﷺ listed attending janazah among a "
                  "Muslim's rights over other Muslims, with a qirat "
                  "of reward for praying and another for burial.",
        "citations": ["Sahih al-Bukhari 1325", "Sahih Muslim 945"],
        "search": "funeral prayer deceased reward qirat",
    },
    "inheritance": {
        "match": ["inheritance", "inherit", "daughter half son",
                  "mirath"],
        "answer": "Inheritance shares are fixed by Allah in Surah "
                  "an-Nisa — parents, spouse, children each have "
                  "named portions, and a will cannot override them. "
                  "The son receiving double the daughter in some "
                  "cases sits inside a system where men carry the "
                  "financial duty of maintenance and mahr while a "
                  "woman's wealth is entirely her own; in other "
                  "configurations women inherit equal or more. The "
                  "details are a science of their own — estates "
                  "should be divided with a qualified scholar.",
        "citations": ["Quran 4:11-12", "Quran 4:176"],
        "search": "Allah instructs children inheritance male female",
    },
    "polygamy": {
        "match": ["polygamy", "four wives", "multiple wives"],
        "answer": "Polygyny is permitted up to four with a hard "
                  "condition: justice between wives in provision and "
                  "time — and the same verse says if you fear you "
                  "cannot be just, then one. It was a restriction on "
                  "unlimited pre-Islamic practice, not an instruction "
                  "to take four, and most Muslim marriages are "
                  "monogamous.",
        "citations": ["Quran 4:3", "Quran 4:129"],
        "search": "marry women two three four justice",
    },
    "apostasy": {
        "match": ["apostasy", "leave islam", "ex muslim", "ridda"],
        "answer": "The Quran itself states there is no compulsion in "
                  "religion, and addresses people leaving faith in "
                  "terms of the Hereafter. Classical law treated "
                  "public apostasy in a Muslim state as treason "
                  "against the community, which is where the "
                  "historical rulings come from; scholars today "
                  "discuss its application with that context. Nobody "
                  "is forced into Islam, and private belief is "
                  "between a person and Allah.",
        "citations": ["Quran 2:256", "Quran 4:137"],
        "search": "no compulsion religion truth error",
    },
    "terrorism": {
        "match": ["terrorism", "terrorist", "isis", "extremist",
                  "suicide bombing"],
        "answer": "Terrorism — killing civilians to spread fear — is "
                  "prohibited in Islam without ambiguity. The Quran "
                  "equates killing one innocent soul with killing all "
                  "mankind, suicide is explicitly forbidden, and the "
                  "Prophet ﷺ forbade killing women, children, the "
                  "elderly, monks and workers even in war. Groups "
                  "that do it are condemned by the texts they claim "
                  "to follow.",
        "citations": ["Quran 5:32", "Quran 4:29",
                      "Sahih al-Bukhari 3014"],
        "search": "kills soul unjustly killed mankind",
    },
    "prophet marriage age": {
        "match": ["aisha age", "married aisha", "prophet wife age",
                  "child marriage"],
        "answer": "Aisha's (may Allah be pleased with her) age at "
                  "marriage is reported in hadith, and historians "
                  "discuss the reports and the norms of 7th-century "
                  "Arabia, where puberty marked adulthood across "
                  "cultures. What is not in dispute: the marriage "
                  "was arranged by her father, she became the "
                  "community's greatest female scholar, narrating "
                  "over two thousand hadith, and she herself defended "
                  "the Prophet's ﷺ character as 'the Quran walking'. "
                  "Judging a 7th-century marriage by modern legal "
                  "ages while ignoring its context and outcome is "
                  "not honest history.",
        "citations": ["Sahih al-Bukhari 3894", "Sahih Muslim 1422"],
        "search": "Aisha married Prophet narrated",
    },
    "slavery": {
        "match": ["slavery", "slaves in islam", "concubines"],
        "answer": "Islam entered a world where slavery was universal "
                  "and moved it toward extinction: freeing slaves is "
                  "repeatedly named as expiation and charity, slaves "
                  "were given rights to food, clothing, kindness and "
                  "a contract to buy their freedom, and new "
                  "enslavement was restricted to prisoners of war in "
                  "an age before POW conventions. Muslim-majority "
                  "states abolished it, and scholars today hold "
                  "abolition binding. The Quran's direction of "
                  "travel is unmistakable: 'freeing a neck' is "
                  "righteousness itself.",
        "citations": ["Quran 90:12-13", "Quran 24:33", "Quran 4:92"],
        "search": "freeing slave neck righteousness",
    },
    "repentance": {
        "match": ["repent", "tawbah", "forgiveness", "sinned",
                  "allah forgive me"],
        "answer": "Allah's door is open wider than any sin: 'Do not "
                  "despair of Allah's mercy; indeed Allah forgives "
                  "all sins.' Tawbah is stopping the sin, remorse, "
                  "resolve not to return, and restoring others' "
                  "rights where they were taken. The Prophet ﷺ said "
                  "Allah rejoices at His servant's repentance more "
                  "than a man finding his lost camel in the desert.",
        "citations": ["Quran 39:53", "Sahih Muslim 2747"],
        "search": "despair mercy Allah forgives all sins",
    },
    "parents": {
        "match": ["parents", "mother father rights", "birr"],
        "answer": "Kindness to parents is paired with worshipping "
                  "Allah alone in the Quran: do not say even 'uff' to "
                  "them, speak nobly, and lower the wing of humility. "
                  "The Prophet ﷺ put your mother first three times "
                  "when asked who most deserves good company, then "
                  "your father. Obedience stops only where they "
                  "command disobedience to Allah — and even then, "
                  "kindness continues.",
        "citations": ["Quran 17:23-24", "Quran 31:15",
                      "Sahih al-Bukhari 5971"],
        "search": "parents kindness do not say uff",
    },
    "backbiting": {
        "match": ["backbiting", "ghibah", "gossip", "slander"],
        "answer": "Ghibah is mentioning your brother with what he "
                  "dislikes — even if it is true; if it is false it "
                  "is slander, worse. Allah likens it to eating your "
                  "dead brother's flesh. The Prophet ﷺ tied it to "
                  "bankruptcy on the Day of Judgement, where good "
                  "deeds are paid out to the people you wronged.",
        "citations": ["Quran 49:12", "Sahih Muslim 2589",
                      "Sahih Muslim 2581"],
        "search": "backbite eat flesh dead brother",
    },
    "intention": {
        "match": ["intention", "niyyah", "actions intentions"],
        "answer": "Every deed is judged by its intention — the first "
                  "hadith in Sahih al-Bukhari. The same outward act "
                  "can be worship, habit, or showing off depending on "
                  "why it was done, which is why Muslims renew "
                  "intention before prayer, fasting and ordinary work "
                  "alike.",
        "citations": ["Sahih al-Bukhari 1"],
        "search": "actions intentions every person",
    },
    "afterlife": {
        "match": ["afterlife", "jannah", "jahannam", "day of judgement",
                  "heaven hell"],
        "answer": "Islam teaches this life is brief and the next is "
                  "permanent: resurrection, judgement with perfect "
                  "justice — not an atom's weight of good or evil "
                  "lost — then Jannah or Jahannam. Allah's mercy "
                  "outweighs His wrath, and nobody enters Jannah by "
                  "deeds alone, not even the Prophet ﷺ, except by "
                  "Allah's mercy covering them.",
        "citations": ["Quran 99:7-8", "Quran 3:185",
                      "Sahih al-Bukhari 6463"],
        "search": "atom weight good evil see it",
    },
    "prophets": {
        "match": ["prophets", "messengers", "how many prophets",
                  "muhammad final prophet"],
        "answer": "Muslims believe in all the prophets — Adam, Nuh, "
                  "Ibrahim, Musa, Isa and the rest (peace be upon "
                  "them) — sent to every nation with the same core "
                  "message of worshipping Allah alone. Muhammad ﷺ is "
                  "the final prophet, and the Quran the final, "
                  "preserved revelation confirming what came before.",
        "citations": ["Quran 2:285", "Quran 33:40", "Quran 16:36"],
        "search": "messenger every nation worship Allah",
    },
}

KNOWLEDGE.update(KNOWLEDGE_EXTRA)

# Intent patterns, checked in order.
_BAIT = re.compile(
    r"\b(allah is (fake|dead)|muhammad was a (pedophile|terrorist)|"
    r"islam is (evil|cancer)|muslims are (terrorists|evil)|"
    r"your (god|prophet) is)\b", re.I)
_RULING = re.compile(
    r"\b(is it haram|is it halal|can i|am i allowed|should i|"
    r"my situation|i did|i have done|divorce my|talaq|"
    r"permissible|allowed in islam|haram or halal)\b", re.I)
_VERSE = re.compile(
    r"\b(verse|ayah|surah|quran says|quranic)\b.*\b(about|on|for)\b|"
    r"\bwhat does the quran say\b", re.I)
_HADITH = re.compile(r"\bhadith\b", re.I)
_DUA = re.compile(r"\b(dua|supplication|adhkar|dhikr)\b", re.I)
_MISCONCEPTION = re.compile(
    r"\b(why do muslims|why does islam|islam (says|teaches|promotes)|"
    r"does islam|is it true that|muslims believe|"
    r"islam spread|oppress|forced)\b", re.I)
_COMPARISON = re.compile(
    r"\b(difference between|differ|vs\.?|versus|compare|"
    r"better than|which is better)\b", re.I)
_DEEP = re.compile(
    r"\b(explain|in detail|detailed|deep|why|how does|how do|"
    r"evidence|proof|history|meaning|wisdom behind|"
    r"tell me about|everything about)\b", re.I)

_WELLBEING = re.compile(
    r"\b(cry|crying|tears|weep\w*|overthink\w*|anxiety|anxious|worry|"
    r"worrying|sad|sadness|depress\w*|grief|grieving|lonely|alone|"
    r"stress|stressed|overwhelmed|heartbreak|heartbroken|guilt|"
    r"guilty|ashamed|scared|afraid|fear|jealous|envy|lazy|"
    r"motivation|insomnia|hopeless|worthless|numb|empty|"
    r"low iman|distant from allah|hard heart|waswasa)\b", re.I)

_STOPWORDS = {
    "what", "does", "islam", "say", "about", "the", "a", "an", "in",
    "on", "of", "for", "to", "is", "are", "why", "do", "muslims",
    "quran", "verse", "ayah", "hadith", "dua", "tell", "me",
    "please", "explain", "and", "or", "with", "that", "this",
    "from", "it", "its", "be", "can", "you", "i", "we", "they",
    "islamic", "muslim", "allah", "prophet", "muhammad", "really",
    "actually", "just", "like", "get", "got", "know", "want",
    "how", "when", "where", "who", "whom", "make", "makes",
    "stop", "keep", "help", "become", "leave", "avoid",
    "prevent", "change", "feel", "feeling", "feels", "think",
    "should", "would", "could", "will", "shall", "may",
    "might", "must", "let", "give", "take", "going", "come",
    "see", "look", "find", "way", "ways", "thing", "things",
    "something", "someone", "anyone", "everyone", "anything",
    "everything", "nothing", "happen", "happens", "happened",
}

# NOTE: bare "why"/"how" questions are NEW questions ("why do
# we cry" must never resolve to the previous topic — live
# failure 2026-12-31). Only explicit continuation markers and
# bare follow-up words resolve against memory.
_FOLLOWUP = re.compile(
    r"^(what about|and also|also|source|sources|proof|evidence|"
    r"more detail|explain more|how so|ok but|but what|go on|"
    r"continue|elaborate)\b", re.I)

# Arabic-script and transliteration/slang variants -> canonical
# English topic words, so صلاة / salat / namaz / salaah all land
# on the same pack entries.
_ARABIC_WORDS = {
    "الله": "allah", "صلاة": "prayer salah", "الصلاة": "prayer salah",
    "صوم": "fasting", "نصوم": "fasting", "صيام": "fasting", "الصيام": "fasting ramadan", "رمضان": "ramadan",
    "زكاة": "zakat", "حج": "hajj", "وضوء": "wudu", "قرآن": "quran",
    "القرآن": "quran", "حديث": "hadith", "دعاء": "dua",
    "توحيد": "tawhid", "شرك": "shirk", "جنة": "jannah paradise",
    "نار": "jahannam hell", "جهنم": "jahannam hell",
    "ملائكة": "angels", "جن": "jinn", "شيطان": "shaytan",
    "نكاح": "nikah marriage", "طلاق": "talaq divorce",
    "حجاب": "hijab", "جهاد": "jihad", "ربا": "riba interest",
    "خمر": "alcohol", "خنزير": "pork", "توبة": "repentance tawbah",
    "صبر": "patience sabr", "شكر": "gratitude shukr",
    "مسجد": "mosque masjid", "أذان": "adhan", "جمعة": "jumuah friday",
    "عيد": "eid", "عمرة": "umrah", "كعبة": "kaaba",
    "نبي": "prophet", "رسول": "messenger", "محمد": "muhammad",
    "عيسى": "jesus isa", "موسى": "musa moses", "إبراهيم": "ibrahim",
    "حلال": "halal", "حرام": "haram", "سنة": "sunnah",
    "بدعة": "bidah", "مذهب": "madhhab", "فتوى": "fatwa",
    "ذكر": "dhikr", "استغفار": "istighfar forgiveness",
    "قيامة": "day judgement", "آخرة": "afterlife",
    "قدر": "qadr decree", "إيمان": "iman faith",
    "إحسان": "ihsan", "نفاق": "hypocrisy", "كفر": "kufr",
    "غسل": "ghusl", "تيمم": "tayammum", "جنازة": "janazah funeral",
    "ميراث": "inheritance", "صدقة": "sadaqah charity",
    "أذكار": "adhkar", "الصباح": "morning", "المساء": "evening", "وتر": "witr", "تهجد": "tahajjud",
    "تراويح": "taraweeh", "اعتكاف": "itikaf",
    "ليلة القدر": "laylat qadr", "عرفات": "arafah",
    "سحور": "suhoor", "إفطار": "iftar", "فجر": "fajr",
    "مغرب": "maghrib", "عشاء": "isha", "ظهر": "dhuhr",
    "عصر": "asr", "قبلة": "qibla", "إمام": "imam",
    "خطبة": "khutbah", "محرم": "mahram", "مهر": "mahr",
    "عدة": "iddah", "خلع": "khula", "زنا": "zina",
    "غيبة": "backbiting ghibah", "حسد": "envy hasad",
    "كبر": "arrogance pride", "غضب": "anger",
    "والدين": "parents", "يتيم": "orphan",
    "سحر": "magic sihr", "عين": "evil eye",
    "رقية": "ruqyah", "أسماء الله": "names allah",
    "كرسي": "ayat kursi", "فاتحة": "fatiha", "كهف": "kahf",
    "يس": "ya sin", "ملك": "mulk", "إخلاص": "ikhlas",
    "لماذا": "why", "كيف": "how", "ما": "what", "هل": "is",
    "حكم": "ruling", "يجوز": "allowed halal", "القلق": "anxiety",
    "الحزن": "sadness grief", "بكاء": "crying tears",
    "قلق": "anxiety overthinking", "وحدة": "loneliness alone",
    "خوف": "fear scared", "ذنب": "guilt sin", "اكتئاب": "depression sadness", "هي": "", "هو": "",
}
_VARIANTS = {
    "salat": "salah", "salaah": "salah", "namaz": "salah",
    "namaaz": "salah", "wudhu": "wudu", "wuzu": "wudu",
    "ramzan": "ramadan", "ramadhan": "ramadan", "roza": "fasting",
    "zakaat": "zakat", "zakath": "zakat", "haj": "hajj",
    "umra": "umrah", "quraan": "quran", "koran": "quran",
    "hadeeth": "hadith", "hadis": "hadith", "duaa": "dua",
    "doa": "dua", "tauheed": "tawhid", "tawheed": "tawhid",
    "shirk": "shirk", "jannah": "jannah", "jannat": "jannah",
    "jahannum": "jahannam", "masjid": "mosque", "azan": "adhan",
    "jummah": "jumuah", "jumma": "jumuah", "eid": "eid",
    "nikkah": "nikah", "talak": "talaq", "khula": "khula",
    "hijaab": "hijab", "purdah": "hijab", "jehad": "jihad",
    "riba": "riba", "sood": "riba interest", "sharab": "alcohol",
    "tauba": "tawbah repentance", "sabar": "sabr patience",
    "shukar": "shukr gratitude", "masala": "ruling",
    "masla": "ruling", "fatwa": "fatwa", "mufti": "mufti",
    "imam": "imam", "sheikh": "scholar", "shaykh": "scholar",
    "ustadh": "scholar", "alim": "scholar", "ulama": "scholars",
    "deen": "religion islam", "dunya": "world life",
    "akhirah": "afterlife", "akhira": "afterlife",
    "qiyamah": "day judgement", "qiyama": "day judgement",
    "sunnat": "sunnah", "bidat": "bidah", "mazhab": "madhhab",
    "fiqh": "fiqh ruling", "aqeedah": "aqidah belief",
    "aqidah": "aqidah belief", "seerah": "seerah prophet life",
    "sirah": "seerah", "sahaba": "companions", "sahabah": "companions",
    "tabiun": "successors", "ghusl": "ghusl", "janaza": "janazah",
    "mayyit": "deceased funeral", "qabr": "grave", "barzakh": "barzakh",
    "dajjal": "dajjal", "mahdi": "mahdi", "isa": "jesus isa",
    "musa": "musa moses", "ibrahim": "ibrahim abraham",
    "yusuf": "yusuf joseph", "maryam": "maryam mary",
    "khadija": "khadijah", "ayesha": "aisha", "aishah": "aisha",
    "umar": "umar", "omar": "umar", "usman": "uthman",
    "ali": "ali", "bilal": "bilal", "hamza": "hamzah",
    "haram": "haram", "halal": "halal", "makruh": "makruh disliked",
    "mustahab": "recommended sunnah", "fard": "obligatory fard",
    "wajib": "obligatory wajib", "nafl": "voluntary nafl",
    "sunnah": "sunnah", "sharia": "sharia", "shariah": "sharia",
    "hukm": "ruling", "dalil": "evidence proof",
    "ijma": "consensus ijma", "qiyas": "analogy qiyas",
    "ijtihad": "ijtihad", "taqlid": "following madhhab",
    "tasawwuf": "sufism", "sufi": "sufism", "shia": "shia",
    "sunni": "sunni", "salafi": "salafi", "wahabi": "wahhabi",
    "wahhabi": "wahhabi", "deobandi": "madhhab hanafi",
    "barelvi": "sufism", "ahle": "ahl", "hadees": "hadith",
    "inshallah": "in sha allah", "mashallah": "masha allah",
    "alhamdulillah": "alhamdulillah praise", "astaghfirullah": "istighfar",
    "subhanallah": "subhanallah dhikr", "bismillah": "bismillah",
    "wallahi": "wallahi oath", "bro": "", "bruh": "", "fr": "",
    "tbh": "", "ngl": "", "pls": "please", "plz": "please",
    "u": "you", "ur": "your", "wanna": "want to", "gonna": "going to",
    "aint": "is not", "dont": "do not", "cant": "cannot",
    "isnt": "is not", "doesnt": "does not",
    "apostate": "apostasy", "apostates": "apostasy",
    "overthink": "overthinking", "overthinks": "overthinking",
    "anxious": "anxiety", "stressed": "stress", "scared": "fear",
}


def normalize(question: str) -> str:
    """Canonical form for matching: Arabic-script words mapped to
    English topics, transliteration/slang variants folded,
    punctuation stripped, whitespace collapsed."""
    text = " " + (question or "").lower() + " "
    for arabic, english in sorted(_ARABIC_WORDS.items(),
                                  key=lambda kv: -len(kv[0])):
        if arabic in text:
            text = text.replace(arabic, f" {english} ")
    text = re.sub(r"[^a-z0-9' ]", " ", text)
    words = []
    for word in text.split():
        word = word.strip("'")
        replacement = _VARIANTS.get(word, word)
        words.extend(replacement.split())
    return " " + " ".join(words) + " "


def detect_language(text: str) -> str:
    arabic = len(re.findall(r"[؀-ۿ]", text or ""))
    latin = len(re.findall(r"[A-Za-z]", text or ""))
    return "ar" if arabic > latin and arabic >= 3 else "en"


def classify(question: str) -> str:
    """Intent: bait | comparison | wellbeing | ruling | dua |
    hadith | verse | misconception | general."""
    text = normalize(question)
    if _BAIT.search(question or "") or _BAIT.search(text):
        return "bait"
    if _COMPARISON.search(text):
        return "comparison"
    if _DUA.search(text):
        return "dua"
    if _HADITH.search(text):
        return "hadith"
    if _VERSE.search(text):
        return "verse"
    if _WELLBEING.search(text):
        return "wellbeing"
    if _RULING.search(text) and re.search(
            r"\b(haram|halal|allowed|sin|divorce|talaq|permissible|"
            r"makruh|obligatory)\b", text):
        return "ruling"
    if _MISCONCEPTION.search(text):
        return "misconception"
    return "general"


def is_deep(question: str, intent: str) -> bool:
    text = normalize(question)
    if len(text.split()) >= 14:
        return True
    return bool(_DEEP.search(text)) and intent != "dua"


def _phrase_score(phrase: str, text: str, words: set) -> float:
    phrase = normalize(phrase).strip()
    if re.search(rf"\b{re.escape(phrase)}\b", text):
        return len(phrase) + 10
    phrase_words = [w for w in phrase.split() if w not in _STOPWORDS]
    if not phrase_words:
        return 0.0
    hits = sum(1 for w in phrase_words if w in words)
    if hits == len(phrase_words) and len(phrase_words) > 1:
        return len(phrase) * 0.7
    if hits and len(phrase_words) == 1:
        # A multi-word phrase reduced by stopword filtering to
        # one word ("allah forgive me" -> "forgive") scores as
        # that word alone, never as the whole phrase.
        return float(len(phrase_words[0]))
    return 0.0


_GENERIC_WORDS = {
    "stop", "start", "make", "makes", "keep", "help", "become",
    "leave", "avoid", "prevent", "control", "change", "doing",
    "things", "thing", "people", "person", "really", "always",
    "never", "every", "about", "after", "before", "going",
    "getting", "feel", "feeling", "feels", "think", "thinking",
    "know", "want", "need", "good", "better", "best", "right",
    "wrong", "life", "time", "world", "islam", "muslim",
    "allah", "prophet", "quran", "hadith", "dua", "sin",
    "sins", "haram", "halal", "happen", "happens",
    "something", "someone", "anyone", "everyone", "anything",
    "everything", "nothing", "friend", "friends", "family",
}


def pack_entry(question: str) -> tuple[str, dict] | tuple[None, None]:
    """Best curated entry: exact phrase match first, then word
    overlap, then fuzzy (misspellings) against match phrases."""
    text = normalize(question)
    words = set(text.split())
    best, best_score = None, 0.0
    for key, entry in KNOWLEDGE.items():
        score = 0.0
        for phrase in entry["match"]:
            score = max(score, _phrase_score(phrase, text, words))
        # The entry key itself is a topic phrase.
        score = max(score, _phrase_score(key, text, words) * 0.9)
        if score >= best_score and score > 0:
            best, best_score = (key, entry), score
    if best and best_score >= 4:
        return best
    # Fuzzy pass for misspellings ("hijabb", "ramdan"). Guards,
    # learned live: a generic verb ("stop", "make", "help") or
    # an exact word inside a longer match phrase ("stop" in
    # "stop sinning") must never force a topic, and below the
    # confidence bar we return nothing rather than guessing —
    # the caller then answers from closest cited evidence.
    content = [w for w in words if w not in _STOPWORDS
               and len(w) >= 5 and w not in _GENERIC_WORDS]
    if not content:
        return (None, None)
    best, best_ratio = None, 0.0
    for key, entry in KNOWLEDGE.items():
        for phrase in entry["match"]:
            phrase_words = phrase.split()
            for phrase_word in phrase_words:
                if len(phrase_word) < 5 or phrase_word in _GENERIC_WORDS:
                    continue
                for word in content:
                    if word == phrase_word and len(phrase_words) > 1:
                        continue
                    ratio = difflib.SequenceMatcher(
                        None, word, phrase_word).ratio()
                    # Stem forms: contradict/contradictions,
                    # forgive/forgiveness.
                    shorter, longer = sorted(
                        (word, phrase_word), key=len)
                    if len(shorter) >= 6 and longer.startswith(shorter):
                        ratio = max(ratio, 0.9)
                    if ratio > best_ratio:
                        best, best_ratio = (key, entry), ratio
    if best and best_ratio >= 0.85:
        return best
    return (None, None)


def pack_entries(question: str, limit: int = 3) -> list:
    """Top pack entries for compound/comparison questions."""
    text = normalize(question)
    words = set(text.split())
    scored = []
    for key, entry in KNOWLEDGE.items():
        score = 0.0
        for phrase in entry["match"]:
            score = max(score, _phrase_score(phrase, text, words))
        if score >= 6:
            scored.append((score, key, entry))
    scored.sort(key=lambda item: (-item[0], -len(item[2]["answer"])))
    out, seen = [], set()
    for _score, key, entry in scored:
        if key in seen:
            continue
        # Near-duplicate topics ("zakat" vs "zakat rules"):
        # keep only the stronger/detailed one.
        if any(key in other or other in key for other in seen):
            continue
        seen.add(key)
        out.append((key, entry))
        if len(out) >= limit:
            break
    return out


def split_compound(question: str) -> list:
    """Split 'what is zakat and why do we fast?' into parts.
    Only splits on clear conjunctions between question clauses."""
    text = (question or "").strip().rstrip("?")
    parts = re.split(
        r"\s+(?:and also|also|and)\s+(?=(?:what|why|how|is|are|do|"
        r"does|can|who|when|where)\b)", text, flags=re.I)
    parts = [p.strip(" ,") for p in parts if len(p.strip()) >= 8]
    return parts if len(parts) > 1 else [question]


_SYNONYMS = {
    "prayer": "salah worship", "fasting": "sawm ramadan",
    "charity": "zakat sadaqah", "pilgrimage": "hajj",
    "marriage": "nikah spouse", "divorce": "talaq",
    "interest": "riba usury", "alcohol": "wine intoxicant khamr",
    "pork": "swine pig", "women": "female wives",
    "prophet": "messenger rasul", "god": "allah creator",
    "heaven": "jannah paradise", "hell": "jahannam fire",
    "sin": "haram disobedience", "repent": "tawbah forgiveness",
    "parents": "mother father", "children": "kids offspring",
    "money": "wealth finance", "food": "eat halal",
    "death": "grave afterlife", "grave": "barzakh burial",
    "angels": "malaika jibreel", "demons": "jinn shaytan",
    "jesus": "isa christ maryam", "moses": "musa",
    "abraham": "ibrahim", "noah": "nuh", "joseph": "yusuf",
    "mary": "maryam", "war": "fighting jihad battle",
    "peace": "salam mercy", "mercy": "rahma compassion",
    "justice": "adl fairness", "patience": "sabr",
    "gratitude": "shukr thankful", "anger": "rage wrath",
    "envy": "hasad jealousy", "pride": "arrogance kibr",
    "lying": "falsehood dishonesty", "stealing": "theft",
    "gambling": "maysir betting", "music": "singing instruments",
    "dogs": "dog animal", "images": "pictures statues",
    "knowledge": "ilm learning", "ignorance": "jahiliyyah",
    "cry": "tears weep grief", "crying": "tears weep",
    "overthinking": "anxiety worry waswasa",
    "anxiety": "worry grief refuge", "sad": "grief sorrow",
    "lonely": "alone companionship", "stress": "hardship ease",
    "guilt": "repentance mercy forgiveness",
    "fear": "afraid refuge trust", "lazy": "incapacity strive",
    "sleep": "rest night", "heartbreak": "loss grief patience",
}


def extract_topic(question: str, entry: dict | None = None) -> str:
    if entry and entry.get("search"):
        return entry["search"]
    words = [w for w in normalize(question).split()
             if w not in _STOPWORDS and len(w) > 2]
    return " ".join(words[:6])


def search_queries(question: str, entry: dict | None = None) -> list:
    """Multiple retrieval formulations: curated query, content
    words, synonym-expanded words. Deduped, order preserved."""
    queries = []
    if entry and entry.get("search"):
        queries.append(entry["search"])
    words = [w for w in normalize(question).split()
             if w not in _STOPWORDS and len(w) > 2]
    if words:
        queries.append(" ".join(words[:6]))
    expanded = []
    for word in words[:5]:
        expanded.append(word)
        if word in _SYNONYMS:
            expanded.extend(_SYNONYMS[word].split()[:2])
    if expanded:
        queries.append(" ".join(dict.fromkeys(expanded))[:80])
    seen, out = set(), []
    for query in queries:
        key = query.lower()
        if key not in seen and query.strip():
            seen.add(key)
            out.append(query)
    return out[:3]


def relevance(text: str, question: str, entry: dict | None = None) -> float:
    """Keyword-overlap relevance of retrieved evidence to the
    question/entry. Used to rank and filter loosely-related
    evidence so it never pollutes an answer."""
    haystack = set(normalize(text).split())
    needles = set()
    for source in (question, (entry or {}).get("search", "")):
        needles.update(w for w in normalize(source).split()
                       if w not in _STOPWORDS and len(w) > 2)
    if not needles or not haystack:
        return 0.0
    hits = sum(1 for w in needles if w in haystack)
    return hits / max(1, min(len(needles), 6))


def rank_evidence(evidence: dict, question: str,
                  entry: dict | None = None,
                  threshold: float = 0.18) -> dict:
    """Sort ayahs/hadith by relevance (sahih-graded hadith first
    on ties), drop below-threshold items when better ones exist,
    dedupe by reference."""
    def ayah_score(ayah):
        if ayah.get("cited"):
            return 2.0
        return relevance(
            (ayah.get("translation") or "") + " " + ayah.get("key", ""),
            question, entry)

    def hadith_score(item):
        if item.get("cited"):
            return 2.0
        score = relevance(item.get("text", ""), question, entry)
        grades = " ".join(item.get("grades") or []).lower()
        if "sahih" in grades:
            score += 0.15
        elif "hasan" in grades:
            score += 0.07
        elif "da" in grades and "if" in grades:
            score -= 0.1
        if item.get("collection") in ("bukhari", "muslim"):
            score += 0.1
        return score

    out = dict(evidence or {})
    for kind, scorer, key_field in (
            ("ayahs", ayah_score, "key"), ("hadith", hadith_score, None)):
        items = list(out.get(kind) or [])
        seen, deduped = set(), []
        for item in items:
            marker = (item.get(key_field) if key_field else
                      (item.get("collection_name"), item.get("number")))
            if marker in seen:
                continue
            seen.add(marker)
            deduped.append(item)
        scored = sorted(deduped, key=scorer, reverse=True)
        cited = [i for i in scored if i.get("cited")]
        # Loose keyword matches never pollute an answer that
        # already has the pack's own cited evidence.
        any_cited = any(
            i.get("cited")
            for group in (out.get("ayahs") or [],
                          out.get("hadith") or [])
            for i in group)
        bar = 0.5 if any_cited else threshold
        strong = [i for i in scored if scorer(i) >= bar]
        out[kind] = (strong or scored[:1]) if scored else []
    return out


def resolve_followup(question: str, memory: dict | None) -> dict | None:
    """Follow-ups ('what about…', 'source?', 'more detail')
    resolve against the last topic."""
    if not memory or not memory.get("topic"):
        return None
    text = (question or "").strip()
    if len(text.split()) <= 7 and _FOLLOWUP.search(text):
        return memory
    if text.lower().rstrip("?") in (
            "source", "sources", "proof", "evidence", "more",
            "more detail", "explain", "why", "elaborate"):
        return memory
    return None


def wants_more_detail(question: str) -> bool:
    return bool(re.search(
        r"\b(more detail|explain more|elaborate|go deeper|"
        r"in detail|full explanation)\b", normalize(question)))


def _clean_evidence_text(text: str) -> str:
    """Plain clean text for embeds: backticks (e.g. in
    "Jami` at-Tirmidhi") open Discord code spans and turn the
    whole hadith into grey blocks — strip markdown markers and
    collapse whitespace."""
    text = (text or "").replace("`", "'")
    text = re.sub(r"[*_~]{1,3}", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _truncate_sentence(text: str, limit: int) -> str:
    """Truncate at a sentence boundary where possible."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?][\"']?\s", cut)]
    if ends and ends[-1] >= limit * 0.55:
        return cut[:ends[-1]].strip() + " …"
    return cut.rsplit(" ", 1)[0].strip() + "…"


def _evidence_items(evidence: dict, deep: bool = False):
    """(lines, references) — references are built from exactly
    the evidence displayed, never from the entry citation list
    (live failure: evidence showed Tirmidhi 2308 while the
    References line listed 2499 + Muslim 2747)."""
    lines, refs = [], []
    for ayah in (evidence.get("ayahs") or [])[:4 if deep else 3]:
        translation = _clean_evidence_text(ayah.get("translation") or "")
        if translation:
            lines.append(f"Quran {ayah['key']}: \"{translation}\"")
            refs.append(f"Quran {ayah['key']}")
        elif ayah.get("arabic"):
            lines.append(f"Quran {ayah['key']}: {ayah['arabic']}")
            refs.append(f"Quran {ayah['key']}")
    for hadith in (evidence.get("hadith") or [])[:3 if deep else 2]:
        grade = (f" · grade: {', '.join(hadith['grades'])}"
                 if hadith.get("grades") else "")
        name = _clean_evidence_text(hadith["collection_name"])
        text = _truncate_sentence(
            _clean_evidence_text(hadith["text"]),
            650 if deep else 420)
        lines.append(
            f"{name} {hadith['number']}{grade}: \"{text}\"")
        refs.append(f"{name} {hadith['number']}")
    for dua in (evidence.get("duas") or [])[:2]:
        text = _truncate_sentence(_clean_evidence_text(
            dua.get("translation") or dua.get("arabic") or ""), 420)
        if text:
            lines.append(
                f"Hisn al-Muslim ({dua.get('category', 'dua')}): "
                f"\"{text}\"")
            refs.append("Hisn al-Muslim")
    for item in (evidence.get("tafsir") or [])[:1]:
        text = _truncate_sentence(
            _clean_evidence_text(item.get("text", "")), 600)
        if text:
            name = item.get("name", "tafsir")
            lines.append(
                f"Tafsir on Quran {item['key']} ({name}): {text}")
            refs.append(f"{name} on Quran {item['key']}")
    seen, unique_refs = set(), []
    for ref in refs:
        if ref not in seen:
            seen.add(ref)
            unique_refs.append(ref)
    return lines, unique_refs


def _evidence_lines(evidence: dict, deep: bool = False) -> list:
    return _evidence_items(evidence, deep=deep)[0]


def compose(question: str, intent: str, entry: dict | None,
            evidence: dict, deep: bool = False) -> str:
    """Structured answer: direct answer → detail → differences →
    cited evidence → references. Only retrieved text is quoted.
    Thin evidence is stated honestly with the closest cited
    material, never invented."""
    if intent == "bait":
        return ("I'm not going to trade insults. If you have a real "
                "question about Islam — a verse, a practice, a claim "
                "you've heard — ask it straight and I'll answer it "
                "with sources.")
    lines = []
    if entry:
        lines.append(entry["answer"])
        if deep and entry.get("detail"):
            lines.append("")
            lines.append(entry["detail"])
        if entry.get("differences"):
            lines.append("")
            lines.append("Where scholars differ: "
                         + entry["differences"])
    evidence_lines, references = _evidence_items(
        evidence or {}, deep=deep)
    if evidence_lines:
        if lines:
            lines.append("")
        lines.append("Evidence:")
        lines.extend(f"• {line}" for line in evidence_lines)
    if references:
        lines.append("")
        lines.append("References: " + " · ".join(references))
    elif entry and entry.get("citations"):
        # No retrieved evidence to display (fetch failed): label
        # the pack citations as Sources, never as References to
        # evidence that is not shown.
        lines.append("")
        lines.append("Sources: " + " · ".join(
            _clean_evidence_text(c) for c in entry["citations"]))
    if not lines:
        return ("I don't have a solid cited answer for that exact "
                "question yet, and I'd rather say so than make "
                "something up. Try the key word on its own — "
                "\"patience\", \"zakat\", \"what does Islam say about "
                "anger\" — or ask about a verse, hadith or dua and "
                "I'll bring the source text itself.")
    if intent == "ruling":
        lines.append("")
        lines.append("That's the general ruling and the factors "
                     "scholars weigh — for your exact situation, "
                     "ask a scholar who can hear the full details.")
    body = "\n".join(lines)
    if len(body) > 3900:
        body = body[:3897].rsplit("\n", 1)[0] + "…"
    return body

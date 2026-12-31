"""Islam Q&A engine — retrieval-grounded, free, no paid AI.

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

import re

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
        "match": ["why fast", "muslims fast", "fasting", "ramadan fast", "sawm", "fast",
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

# Intent patterns, checked in order.
_BAIT = re.compile(
    r"\b(allah is (fake|dead)|muhammad was a (pedophile|terrorist)|"
    r"islam is (evil|cancer)|muslims are (terrorists|evil)|"
    r"your (god|prophet) is)\b", re.I)
_RULING = re.compile(
    r"\b(is it haram for me|can i|am i allowed|should i|"
    r"my situation|i did|i have done|divorce my|talaq|"
    r"medical|doctor|invest|loan for me)\b", re.I)
_VERSE = re.compile(
    r"\b(verse|ayah|surah|quran says|quranic)\b.*\b(about|on|for)\b|"
    r"\bwhat does the quran say\b", re.I)
_HADITH = re.compile(r"\bhadith\b", re.I)
_DUA = re.compile(r"\b(dua|supplication|adhkar|dhikr)\b", re.I)
_MISCONCEPTION = re.compile(
    r"\b(why do muslims|why does islam|islam (says|teaches|promotes)|"
    r"does islam|is it true that|muslims believe)\b", re.I)

_STOPWORDS = {
    "what", "does", "islam", "say", "about", "the", "a", "an", "in",
    "on", "of", "for", "to", "is", "are", "why", "do", "muslims",
    "quran", "verse", "ayah", "hadith", "dua", "tell", "me",
    "please", "explain", "and", "or", "with", "that", "this",
    "from", "it", "its", "be", "can", "you", "i", "we", "they",
}

_FOLLOWUP = re.compile(
    r"^(what about|and|also|source|sources|proof|evidence|"
    r"more|explain more|why|how so|really|ok but|but)\b", re.I)


def classify(question: str) -> str:
    """Intent: bait | ruling | verse | hadith | dua |
    misconception | general."""
    text = (question or "").strip()
    if _BAIT.search(text):
        return "bait"
    if _RULING.search(text) and re.search(
            r"\b(haram|halal|allowed|sin|divorce|talaq)\b", text, re.I):
        return "ruling"
    if _DUA.search(text):
        return "dua"
    if _HADITH.search(text):
        return "hadith"
    if _VERSE.search(text):
        return "verse"
    if _MISCONCEPTION.search(text):
        return "misconception"
    return "general"


def pack_entry(question: str) -> tuple[str, dict] | tuple[None, None]:
    """Best curated entry for a question, by phrase match."""
    text = " " + re.sub(r"[^a-z0-9' ]", " ", (question or "").lower()) + " "
    best, best_score = None, 0
    for key, entry in KNOWLEDGE.items():
        score = 0
        for phrase in entry["match"]:
            if re.search(rf"\b{re.escape(phrase)}\b", text):
                score = max(score, len(phrase))
        if score > best_score:
            best, best_score = (key, entry), score
    return best if best else (None, None)


def extract_topic(question: str, entry: dict | None = None) -> str:
    """Retrieval query: the pack's curated search when matched,
    else the question's content words."""
    if entry and entry.get("search"):
        return entry["search"]
    words = [w for w in re.findall(r"[a-z']+", (question or "").lower())
             if w not in _STOPWORDS and len(w) > 2]
    return " ".join(words[:6])


def resolve_followup(question: str, memory: dict | None) -> dict | None:
    """If this looks like a follow-up ('what about…', 'source?')
    and there is a last topic, resolve against it. Returns the
    memory to reuse, or None for a fresh question."""
    if not memory or not memory.get("topic"):
        return None
    text = (question or "").strip()
    if len(text.split()) <= 6 and _FOLLOWUP.search(text):
        return memory
    if text.lower().rstrip("?") in ("source", "sources", "proof",
                                     "evidence", "more"):
        return memory
    return None


def _evidence_lines(evidence: dict) -> list:
    lines = []
    for ayah in (evidence.get("ayahs") or [])[:3]:
        translation = (ayah.get("translation") or "").strip()
        if translation:
            lines.append(f"Quran {ayah['key']}: \"{translation}\"")
        elif ayah.get("arabic"):
            lines.append(f"Quran {ayah['key']}: {ayah['arabic']}")
    for hadith in (evidence.get("hadith") or [])[:2]:
        grade = (f" · grade: {', '.join(hadith['grades'])}"
                 if hadith.get("grades") else "")
        text = hadith["text"]
        if len(text) > 420:
            text = text[:417].rsplit(" ", 1)[0] + "…"
        lines.append(
            f"{hadith['collection_name']} {hadith['number']}{grade}: "
            f"\"{text}\"")
    for dua in (evidence.get("duas") or [])[:2]:
        text = dua.get("translation") or dua.get("arabic") or ""
        if len(text) > 420:
            text = text[:417].rsplit(" ", 1)[0] + "…"
        lines.append(f"Hisn al-Muslim ({dua.get('category', 'dua')}): "
                     f"\"{text}\"")
    return lines


def compose(question: str, intent: str, entry: dict | None,
            evidence: dict) -> str:
    """Plain answer: direct answer first, cited evidence after.
    Only retrieved text is quoted; with no pack entry and no
    evidence it says so instead of inventing an answer."""
    if intent == "bait":
        return ("I'm not going to trade insults. If you have a real "
                "question about Islam — a verse, a practice, a claim "
                "you've heard — ask it straight and I'll answer it "
                "with sources.")
    lines = []
    if entry:
        lines.append(entry["answer"])
    evidence_lines = _evidence_lines(evidence or {})
    if evidence_lines:
        if lines:
            lines.append("")
        lines.append("Evidence:")
        lines.extend(f"• {line}" for line in evidence_lines)
    if entry and entry.get("citations"):
        lines.append("")
        lines.append("References: " + " · ".join(entry["citations"]))
    if not lines:
        return ("I couldn't find anything solid on that in the Quran, "
                "hadith or duas I can search, and I'd rather say so "
                "than make something up. Try rephrasing with the key "
                "word — for example \"what does Islam say about "
                "patience\" or \"hadith about intentions\".")
    if intent == "ruling":
        lines.append("")
        lines.append("That's the general information — for your own "
                     "situation, ask a scholar who can hear the full "
                     "details. I don't give fatwas.")
    body = "\n".join(lines)
    if len(body) > 3900:
        body = body[:3897].rsplit("\n", 1)[0] + "…"
    return body

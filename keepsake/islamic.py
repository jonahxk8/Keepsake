"""Islamic content from islamic.app (free, no key) + optional
SunnahSource — pure parsing/formatting, no Discord, no network.

Sources, labelled on everything shown:
- Hadith: islamic.app mirror of sunnah.com (~50k, 17 collections,
  FTS search, grading chains). With a SunnahSource key set
  (SUNNAHSOURCE_API_KEY, or SUNNAH_API_KEY as alias; operator
  env only, never mentioned in Discord), hadith lookup tries
  sunnahsource.org first; everything works with no key.
- Duas/adhkar: Hisn al-Muslim, 268 duas in 132 categories.
- Quran topics: 338 themes with their ayahs.

Nothing here invents text: parsers only clean what the API
returned (HTML stripped), and formatters always carry the
collection/number/grading or category so it can be checked.
"""

from __future__ import annotations

import re

import logic

ISLAMIC_API_BASE = "https://api.islamic.app/v1"
SUNNAHSOURCE_API_BASE = "https://sunnahsource.org/islamicapis/api/v1/"
# Back-compat name; the key Jiah holds is SunnahSource, not sunnah.com.
SUNNAH_API_BASE = SUNNAHSOURCE_API_BASE

# slug -> plain display name (islamic.app /hadith/collections).
HADITH_COLLECTIONS = {
    "bukhari": "Sahih al-Bukhari",
    "muslim": "Sahih Muslim",
    "nasai": "Sunan an-Nasa'i",
    "abudawud": "Sunan Abi Dawud",
    "tirmidhi": "Jami` at-Tirmidhi",
    "ibnmajah": "Sunan Ibn Majah",
    "malik": "Muwatta Malik",
    "ahmad": "Musnad Ahmad",
    "darimi": "Sunan ad-Darimi",
    "adab": "Al-Adab Al-Mufrad",
    "shamail": "Ash-Shama'il Al-Muhammadiyah",
    "riyadussalihin": "Riyad as-Salihin",
    "mishkat": "Mishkat al-Masabih",
    "bulugh": "Bulugh al-Maram",
    "forty": "Collections of Forty",
    "hisn": "Hisn al-Muslim",
    "virtues": "Virtues of the Qur'an's Chapters and Verses",
}

_COLLECTION_ALIASES = {
    "bukhari": "bukhari", "sahih bukhari": "bukhari",
    "muslim": "muslim", "sahih muslim": "muslim",
    "nasai": "nasai", "nasa'i": "nasai", "an-nasai": "nasai",
    "abudawud": "abudawud", "abu dawud": "abudawud",
    "abu dawood": "abudawud", "dawud": "abudawud",
    "tirmidhi": "tirmidhi", "at-tirmidhi": "tirmidhi",
    "ibnmajah": "ibnmajah", "ibn majah": "ibnmajah",
    "malik": "malik", "muwatta": "malik",
    "ahmad": "ahmad", "musnad ahmad": "ahmad",
    "darimi": "darimi", "ad-darimi": "darimi",
    "adab": "adab", "al-adab al-mufrad": "adab",
    "shamail": "shamail", "shama'il": "shamail",
    "riyadussalihin": "riyadussalihin", "riyad": "riyadussalihin",
    "riyad as-salihin": "riyadussalihin",
    "mishkat": "mishkat", "bulugh": "bulugh",
    "bulugh al-maram": "bulugh",
    "forty": "forty", "nawawi40": "forty", "nawawi": "forty",
    "hisn": "hisn", "hisn al-muslim": "hisn",
    "virtues": "virtues",
}

DHIKR_SHORTCUTS = (
    "morning", "evening", "after-prayer", "before-sleep",
    "waking-up", "prayer", "mosque", "travel", "food", "home",
    "anxiety", "protection", "forgiveness", "hajj",
)


def collection_slug(value) -> str | None:
    """'Abu Dawud' / 'bukhari' -> slug, or None."""
    text = re.sub(r"\s+", " ", str(value or "").strip().lower())
    return _COLLECTION_ALIASES.get(text)


def _data(payload):
    if isinstance(payload, dict) and payload.get("code") == 200:
        return payload.get("data")
    return None


def parse_hadith(entry) -> dict | None:
    """One islamic.app hadith -> {collection, collection_name,
    book, number, chapter, text, arabic, grades, source}.
    Grades keep who graded it when the API says."""
    if not isinstance(entry, dict):
        return None
    en = entry.get("en") or {}
    ar = entry.get("ar") or {}
    text = logic.clean_translation(en.get("text") or en.get("body") or "")
    if not text:
        return None
    grades = []
    for grade in en.get("grades") or []:
        if isinstance(grade, dict) and grade.get("grade"):
            by = grade.get("graded_by")
            grades.append(f"{grade['grade']}" + (f" ({by})" if by else ""))
    slug = entry.get("collection") or ""
    return {
        "collection": slug,
        "collection_name": HADITH_COLLECTIONS.get(
            slug, slug).replace("`", "'"),
        "book": str(entry.get("bookNumber") or ""),
        "number": str(entry.get("hadithNumber") or ""),
        "chapter": logic.clean_translation(
            (entry.get("chapterTitle") or {}).get("en") or ""),
        "text": text,
        "arabic": logic.clean_translation(ar.get("text") or ""),
        "grades": grades,
        "source": "islamic.app",
    }


def parse_hadith_payload(payload) -> dict | None:
    return parse_hadith(_data(payload))


def parse_hadith_search(payload) -> list:
    data = _data(payload)
    if not isinstance(data, dict):
        return []
    out = []
    for entry in data.get("results") or []:
        parsed = parse_hadith(entry)
        if parsed:
            out.append(parsed)
    return out


def _sunnahsource_entries(payload) -> list:
    """Unwrap SunnahSource envelopes: {success, data}, {items},
    {results}, {hadith}, {sample_hadith}, bare list/dict."""
    if isinstance(payload, list):
        return [e for e in payload if isinstance(e, dict)]
    if not isinstance(payload, dict):
        return []
    if payload.get("success") is False:
        return []
    for key in ("data", "items", "results", "hadiths", "hadith",
                "sample_hadith"):
        value = payload.get(key)
        if isinstance(value, list):
            entries = [e for e in value if isinstance(e, dict)]
            # sunnah.com-style lang entries are not SunnahSource items
            return [e for e in entries if "lang" not in e] or entries
        if isinstance(value, dict):
            nested = _sunnahsource_entries(value)
            if nested:
                return nested
            if value.get("translations") or value.get("arabic"):
                return [value]
    if payload.get("translations") or payload.get("arabic"):
        return [payload]
    return []


def parse_sunnahsource_hadith(payload, collection: str = "",
                              number=None) -> dict | None:
    """One SunnahSource hadith (documented sample shape:
    collection/book/hadith_number/arabic/narrator/
    translations{en,...}, grading when present) into the same
    shape as parse_hadith. Tolerant of envelope variants."""
    entries = _sunnahsource_entries(payload)
    if not entries:
        return None
    entry = None
    for candidate in entries:
        cand_number = str(candidate.get("hadith_number")
                          or candidate.get("number")
                          or candidate.get("hadithNumber") or "")
        cand_slug = collection_slug(candidate.get("collection")
                                    or candidate.get("book_name")
                                    or candidate.get("book") or "")
        if number is not None and cand_number != str(number):
            continue
        if collection and cand_slug and cand_slug != collection:
            continue
        entry = candidate
        break
    if entry is None:
        return None
    translations = entry.get("translations") or {}
    text = logic.clean_translation(
        (translations.get("en") if isinstance(translations, dict)
         else "") or entry.get("translation_en")
        or entry.get("english") or entry.get("text_en")
        or entry.get("translation") or "")
    if not text:
        return None
    narrator = logic.clean_translation(entry.get("narrator") or "")
    if narrator and narrator.lower() not in text.lower():
        text = f"Narrated by {narrator}: {text}"
    grades = []
    grade = entry.get("grading") or entry.get("grade") \
        or entry.get("authenticity")
    if isinstance(grade, dict):
        grade = grade.get("grade") or grade.get("en") or ""
    if grade:
        grades.append(str(grade).replace("`", "'"))
    slug = collection_slug(entry.get("collection")
                           or entry.get("book_name") or "") \
        or collection or ""
    name = HADITH_COLLECTIONS.get(slug) or logic.clean_translation(
        entry.get("collection") or entry.get("book_name") or slug)
    return {
        "collection": slug,
        "collection_name": name.replace("`", "'"),
        "book": str(entry.get("book") if isinstance(
            entry.get("book"), (int, str)) else ""),
        "number": str(entry.get("hadith_number")
                      or entry.get("number")
                      or entry.get("hadithNumber") or number or ""),
        "chapter": logic.clean_translation(
            entry.get("chapter") or entry.get("chapter_title") or ""),
        "text": text,
        "arabic": logic.clean_translation(entry.get("arabic") or ""),
        "transliteration": logic.clean_translation(
            entry.get("transliteration") or ""),
        "grades": grades,
        "source": "sunnahsource.org",
    }


def parse_sunnahsource_list(payload) -> list:
    out = []
    for entry in _sunnahsource_entries(payload):
        parsed = parse_sunnahsource_hadith(entry)
        if parsed:
            out.append(parsed)
    return out


# Old name kept for callers/tests; now parses SunnahSource shape.
def parse_sunnah_hadith(payload, collection: str, number) -> dict | None:
    return parse_sunnahsource_hadith(payload, collection, number)


def format_hadith(hadith: dict, limit: int = 3500) -> tuple[str, str]:
    """(title, body) — text, then collection/number/grading so it
    can always be checked. Grading is shown when the source
    carries it; Bukhari/Muslim are sahih by collection and the
    API grades them so."""
    title = f"{hadith['collection_name']} {hadith['number']}".strip()
    body = logic.truncate_text(
        hadith["text"].replace("`", "'"), limit)
    meta = [hadith["collection_name"]]
    if hadith.get("book"):
        meta.append(f"book {hadith['book']}")
    if hadith.get("number"):
        meta.append(f"hadith {hadith['number']}")
    if hadith.get("grades"):
        meta.append("grade: " + ", ".join(hadith["grades"]))
    meta.append(f"source: {hadith.get('source', 'islamic.app')}")
    return title, body + "\n\n" + " · ".join(meta)


def parse_dua(entry) -> dict | None:
    """One Hisn al-Muslim dua -> {number, category, arabic,
    transliteration, translation, reference}."""
    if not isinstance(entry, dict):
        return None
    category = entry.get("category") or {}
    en_body = (entry.get("en") or {}).get("body") or ""
    arabic = logic.clean_translation(
        (entry.get("ar") or {}).get("text")
        or (entry.get("ar") or {}).get("body") or "")

    def span(cls):
        match = re.search(
            rf'class="{cls}"[^>]*>(.*?)</span>', en_body, re.S)
        return logic.clean_translation(match.group(1)) if match else ""

    transliteration = span("transliteration")
    translation = span("translation")
    reference = span("hisn_english_reference")
    if not translation and not arabic:
        # Plain-shape fallback: cleaned English body.
        translation = logic.clean_translation(en_body)
    if not translation and not arabic:
        return None
    return {
        "number": str(entry.get("number") or ""),
        "category": category.get("en") or "",
        "category_number": str(category.get("number") or ""),
        "arabic": arabic,
        "transliteration": transliteration,
        "translation": translation,
        "reference": reference,
        "source": "Hisn al-Muslim via islamic.app",
    }


def parse_dua_list(payload) -> list:
    data = _data(payload)
    if isinstance(data, dict):
        entries = data.get("duas") or []
    elif isinstance(data, list):
        entries = data
    else:
        entries = []
    return [d for d in (parse_dua(e) for e in entries) if d]


def parse_dua_payload(payload) -> dict | None:
    data = _data(payload)
    if isinstance(data, dict) and data.get("duas"):
        duas = parse_dua_list(payload)
        return duas[0] if duas else None
    return parse_dua(data)


def parse_dhikr_categories(payload) -> list:
    data = _data(payload)
    if not isinstance(data, dict):
        return []
    return [
        {"number": str(c.get("number") or ""), "en": c.get("en") or "",
         "count": c.get("count")}
        for c in data.get("categories") or [] if isinstance(c, dict)
    ]


def match_dhikr_category(categories: list, occasion: str) -> dict | None:
    """Best category for an occasion in plain words ('before
    eating', 'anxiety', 'leaving home'). Word-overlap scoring;
    None when nothing matches well enough."""
    words = {w for w in re.findall(r"[a-z]+", (occasion or "").lower())
             if len(w) > 2}
    if not words:
        return None
    best, best_score = None, 0
    for category in categories or []:
        title_words = set(re.findall(r"[a-z]+", category["en"].lower()))
        score = len(words & title_words)
        if score > best_score:
            best, best_score = category, score
    return best if best_score else None


def format_dua(dua: dict, limit: int = 3500) -> tuple[str, str]:
    title = dua.get("category") or "dua"
    parts = []
    if dua.get("arabic"):
        parts.append(dua["arabic"])
    if dua.get("transliteration"):
        parts.append(dua["transliteration"])
    if dua.get("translation"):
        parts.append(dua["translation"])
    body = logic.truncate_text("\n\n".join(parts), limit)
    meta = "Hisn al-Muslim"
    if dua.get("number"):
        meta += f" · no. {dua['number']}"
    meta += " · source: islamic.app"
    return title, body + "\n\n" + meta


def parse_topic_search(payload) -> list:
    data = _data(payload)
    if not isinstance(data, dict):
        return []
    return [
        {"slug": t.get("slug") or "", "name": t.get("name") or "",
         "description": t.get("description") or "",
         "ayah_count": t.get("ayah_count")}
        for t in data.get("topics") or [] if isinstance(t, dict)
    ]


def parse_topic(payload) -> dict | None:
    """Topic + its ayahs (Arabic only from this endpoint;
    translation is fetched per ayah by the caller when shown)."""
    data = _data(payload)
    if not isinstance(data, dict) or not data.get("slug"):
        return None
    ayahs = []
    for ayah in data.get("ayahs") or []:
        if isinstance(ayah, dict) and ayah.get("verse_key"):
            ayahs.append({
                "key": ayah["verse_key"],
                "arabic": (ayah.get("text") or "").strip(),
            })
    return {
        "slug": data["slug"],
        "name": data.get("name") or data["slug"],
        "description": data.get("description") or "",
        "ayahs": ayahs,
        "total": (data.get("pagination") or {}).get("total_ayahs"),
    }

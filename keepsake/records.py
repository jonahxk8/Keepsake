"""Unified memory records + local search (no AI, no network).

Every feature store is projected into one record shape so search,
timeline, stats, tags and relationships work across all of
Keepsake. The projection is derived data: the JSON stores (and
their DB mirror) remain the source of truth, and records can be
rebuilt from them at any time.

Privacy rule baked into the shape: sealed letter/dua bodies live
in ``private_text``, never in ``search_text`` (so they are never in
the FTS index), and are only matchable by their author/recipients.
Search results never quote a sealed body.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from collections import Counter

from .vectors import TfidfIndex

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
    "june": 6, "july": 7, "august": 8, "september": 9, "october": 10,
    "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7,
    "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

CATEGORY_KEYWORDS = [
    (("future home", "future-home"), ("future_home",)),
    (("date night", "datenight"), ("datenight",)),
    (("movie night", "movienight", "movie", "movies", "film"), ("movienight",)),
    (("love note", "lovenote", "love notes"), ("lovenote",)),
    (("sunset", "sunsets"), ("sunset",)),
    (("pet", "pets", "cat", "dog"), ("pet",)),
    (("cooked", "cooking", "cook", "dish", "recipe"), ("cook",)),
    (("letter", "letters"), ("letter",)),
    (("journal",), ("journal",)),
    (("outfit", "outfits", "matching"), ("outfit",)),
    (("reading", "book", "books"), ("reading",)),
    (("verse", "quran", "bookmark", "ayah", "surah"), ("verse", "quran_bookmark", "surah")),
    (("dua", "duas"), ("dua_list", "dua_sealed")),
    (("names of allah", "allah's names", "names"), ("names",)),
    (("nikah", "deen goal"), ("nikahprep",)),
    (("photo pot", "game pot", "pot", "challenge", "game"), ("pot",)),
    (("anniversary", "important date"), ("anniversary",)),
    (("photo", "photos", "picture", "pictures", "vault"),
     ("memory", "pet", "future_home", "sunset", "outfit")),
]

STOPWORDS = {
    "find", "show", "me", "us", "the", "a", "an", "our", "we", "day",
    "everything", "related", "to", "involving", "of", "in", "on",
    "from", "please", "memory", "memories", "that", "with", "for",
    "and", "or", "when", "what", "did", "do", "have", "has", "all",
    "any", "together", "first", "oldest", "earliest", "latest",
    "newest", "recent", "recently",
}

KIND_LABELS = {
    "memory": "Photo", "future_home": "Future home", "pet": "Pet photo",
    "journal": "Journal note", "letter": "Letter", "dua_sealed": "Sealed dua",
    "dua_list": "Shared dua", "lovenote": "Love note",
    "datenight": "Date night", "movienight": "Movie night", "cook": "Cook together",
    "reading": "Reading hour", "sunset": "Sunset", "outfit": "Outfit",
    "verse": "Favourite verse", "names": "Name of Allah",
    "nikahprep": "Deen goal", "surah": "Surah challenge",
    "quran_bookmark": "Quran bookmark", "pray": "Pray together",
    "pot": "Pot challenge", "anniversary": "Important date",
    "adhan": "Prayer city",
}


def _s(value) -> str:
    return str(value).strip() if value is not None else ""


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _hash(*parts) -> str:
    return hashlib.sha256(
        json.dumps(parts, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:24]


def make_record(store, kind, dedupe_key, *, title="", body="",
                search_text=None, private_text="", allowed_ids=(),
                author_id=None, author_name="", created_at="",
                message_id=None, channel_id=None, guild_id=None,
                url="", jump_url="", payload=None) -> dict:
    created = _s(created_at)
    date = created[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", created) else ""
    if search_text is None:
        search_text = " ".join(x for x in [title, body, author_name, date, KIND_LABELS.get(kind, kind)] if x)
    return {
        "dedupe_key": dedupe_key,
        "store": store,
        "kind": kind,
        "title": _s(title)[:300],
        "body": _s(body)[:4000],
        "search_text": _s(search_text)[:8000],
        "private_text": _s(private_text)[:8000],
        "allowed_ids": [int(i) for i in allowed_ids if _int_or_none(i) is not None],
        "author_id": _int_or_none(author_id),
        "author_name": _s(author_name),
        "created_at": created,
        "date": date,
        "month": date[:7],
        "message_id": _int_or_none(message_id),
        "channel_id": _int_or_none(channel_id),
        "guild_id": _int_or_none(guild_id),
        "url": _s(url),
        "jump_url": _s(jump_url),
        "payload": payload if isinstance(payload, dict) else {},
    }


def _photo_record(store, kind, e):
    key = f"{kind}:{e.get('message_id')}:{e.get('attachment_id') or e.get('url') or ''}"
    title = _s(e.get("caption")) or KIND_LABELS.get(kind, "Photo")
    if e.get("pet_name"):
        title = f"{e['pet_name']} — {title}" if e.get("caption") else _s(e["pet_name"])
    return make_record(
        store, kind, key, title=title, body=_s(e.get("caption")),
        author_id=e.get("author_id"), author_name=e.get("author_name"),
        created_at=e.get("created_at") or e.get("date") or "",
        message_id=e.get("message_id"), channel_id=e.get("channel_id"),
        guild_id=e.get("guild_id"), url=e.get("url"), jump_url=e.get("jump_url"),
        payload={"pet_name": e.get("pet_name")},
    )


def extract_records(store: str, data) -> tuple[list[dict], int]:
    """Project one feature store into unified records.

    Returns (records, invalid_count). Unknown/malformed entries are
    counted, never raised on, and never silently invented.
    """
    records: list[dict] = []
    invalid = 0
    if not isinstance(data, dict):
        return [], 1 if data is not None else 0

    def entries(key):
        nonlocal invalid
        value = data.get(key) or []
        if not isinstance(value, list):
            invalid += 1
            return []
        out = []
        for item in value:
            if isinstance(item, dict):
                out.append(item)
            else:
                invalid += 1
        return out

    if store in ("memories", "future_home", "pets"):
        kind = {"memories": "memory", "future_home": "future_home", "pets": "pet"}[store]
        key = {"memories": "memories", "future_home": "photos", "pets": "pets"}[store]
        records += [_photo_record(store, kind, e) for e in entries(key)]
    elif store == "journal":
        for e in entries("notes"):
            records.append(make_record(
                store, "journal",
                f"journal:{e.get('message_id')}:{_hash(e.get('author_id'), e.get('created_at'), e.get('note'))}",
                title="Journal note", body=e.get("note"),
                author_id=e.get("author_id"), author_name=e.get("author_name"),
                created_at=e.get("created_at"), message_id=e.get("message_id")))
    elif store == "letters":
        for e in entries("letters"):
            status = "sealed" if e.get("sealed") else "opened"
            records.append(make_record(
                store, "letter", f"letter:{e.get('id')}",
                title=f"Letter from {_s(e.get('author_name')) or 'unknown'} ({status})",
                body="", private_text=e.get("text"),
                search_text=(f"letter {status} {_s(e.get('author_name'))} "
                             f"{_s(e.get('created_at'))[:10]} "
                             f"{_s(e.get('open_on'))}"),
                allowed_ids=e.get("allowed_ids") or [],
                author_id=e.get("author_id"), author_name=e.get("author_name"),
                created_at=e.get("created_at"),
                message_id=e.get("photo_message_id")))
    elif store == "duas":
        for e in entries("duas"):
            status = "sealed" if e.get("sealed") else "opened"
            records.append(make_record(
                store, "dua_sealed", f"dua_sealed:{e.get('id')}",
                title=f"Sealed dua from {_s(e.get('author_name')) or 'unknown'} ({status})",
                body="", private_text=e.get("text"),
                search_text=f"dua sealed {status} {_s(e.get('author_name'))} {_s(e.get('created_at'))[:10]}",
                allowed_ids=e.get("allowed_ids") or [],
                author_id=e.get("author_id"), author_name=e.get("author_name"),
                created_at=e.get("created_at")))
    elif store == "dua_list":
        for e in entries("duas"):
            records.append(make_record(
                store, "dua_list", f"dua_list:{e.get('message_id')}",
                title="Shared dua" + (" (answered)" if e.get("answered") else ""),
                body=e.get("text"), author_id=e.get("author_id"),
                author_name=e.get("author_name"), created_at=e.get("created_at"),
                message_id=e.get("message_id"), channel_id=e.get("channel_id"),
                guild_id=e.get("guild_id"), jump_url=e.get("jump_url")))
    elif store == "lovenotes":
        for e in entries("notes"):
            voice = e.get("kind") == "voice"
            records.append(make_record(
                store, "lovenote",
                f"lovenote:{e.get('message_id') or _hash(e.get('author_id'), e.get('created_at'), e.get('text'))}",
                title="Voice love note" if voice else "Love note",
                body=e.get("text"), author_id=e.get("author_id"),
                author_name=e.get("author_name"), created_at=e.get("created_at"),
                message_id=e.get("message_id"), url=e.get("audio_url"),
                jump_url=e.get("jump_url")))
    elif store in ("dates", "movies", "cook"):
        kind = {"dates": "datenight", "movies": "movienight", "cook": "cook"}[store]
        for i, e in enumerate(entries("history")):
            extra = []
            for r in e.get("ratings") or []:
                if isinstance(r, dict):
                    extra.append(f"rated {r.get('rating')} {_s(r.get('note'))}")
            photos = [p for p in (e.get("photos") or []) if isinstance(p, dict)]
            first_photo = photos[0] if photos else {}
            records.append(make_record(
                store, kind, f"{kind}:history:{i}:{_hash(e.get('choice'), e.get('picked_at'))}",
                title=_s(e.get("choice")) or KIND_LABELS[kind],
                body=" ".join([_s(e.get("choice")), " ".join(extra),
                               " ".join(_s(p.get("author_name")) for p in photos)]),
                author_id=e.get("picked_by_id"), author_name=e.get("picked_from"),
                created_at=e.get("picked_at"),
                message_id=first_photo.get("message_id"),
                url=first_photo.get("url"), jump_url=first_photo.get("jump_url"),
                payload={"photos": photos, "ratings": e.get("ratings") or []}))
        for uid, entrant in (data.get("entries") or {}).items():
            if not isinstance(entrant, dict):
                invalid += 1
                continue
            for choice in entrant.get("choices") or []:
                records.append(make_record(
                    store, kind, f"{kind}:entry:{uid}:{_hash(choice)}",
                    title=_s(choice), body=f"{_s(choice)} entered, not picked yet",
                    author_id=entrant.get("user_id"),
                    author_name=entrant.get("user_name")))
    elif store == "reading":
        for i, e in enumerate(entries("history")):
            lines = [x for x in (e.get("lines") or []) if isinstance(x, dict)]
            records.append(make_record(
                store, "reading", f"reading:{i}:{_hash(e.get('started_at'), e.get('date'))}",
                title=_s(e.get("book")) or "Reading hour",
                body=" ".join(_s(x.get("line")) for x in lines),
                created_at=e.get("started_at") or e.get("date") or ""))
    elif store in ("sunsets", "outfits"):
        kind = "sunset" if store == "sunsets" else "outfit"
        days = data.get("days") or {}
        if isinstance(days, dict):
            for day_key, day in days.items():
                if not isinstance(day, dict):
                    invalid += 1
                    continue
                for e in day.get("entries") or []:
                    if not isinstance(e, dict):
                        invalid += 1
                        continue
                    records.append(make_record(
                        store, kind, f"{kind}:{day_key}:{e.get('user_id')}",
                        title=f"{KIND_LABELS[kind]} — {_s(e.get('place')) or day_key}",
                        body=_s(e.get("place")),
                        author_id=e.get("user_id"), author_name=e.get("user_name"),
                        created_at=e.get("created_at") or day_key,
                        message_id=e.get("message_id"), url=e.get("url"),
                        jump_url=e.get("jump_url")))
    elif store == "verses":
        for i, e in enumerate(entries("history")):
            items = [x for x in (e.get("entries") or []) if isinstance(x, dict)]
            records.append(make_record(
                store, "verse", f"verse:{i}:{_hash(e.get('date'), [x.get('reference') for x in items])}",
                title="Favourite verses: " + ", ".join(_s(x.get("reference")) for x in items),
                body=" ".join(f"{_s(x.get('reference'))} {_s(x.get('line'))}" for x in items),
                created_at=e.get("date") or ""))
    elif store == "names":
        for e in entries("learned"):
            refl = [x for x in (e.get("reflections") or []) if isinstance(x, dict)]
            records.append(make_record(
                store, "names", f"names:{e.get('number')}",
                title=f"{e.get('number')}. {_s(e.get('name'))} — {_s(e.get('meaning'))}",
                body=" ".join(_s(x.get("reflection")) for x in refl),
                created_at=e.get("date") or ""))
    elif store == "nikahprep":
        items = entries("history")
        if isinstance(data.get("active"), dict):
            items = items + [data["active"]]
        for i, e in enumerate(items):
            records.append(make_record(
                store, "nikahprep", f"nikahprep:{i}:{_hash(e.get('goal'), e.get('start_date'))}",
                title=_s(e.get("goal")) or "Deen goal", body=_s(e.get("goal")),
                author_id=e.get("set_by_id"), author_name=e.get("set_by_name"),
                created_at=e.get("created_at") or e.get("start_date") or ""))
    elif store == "surah":
        items = entries("history")
        if isinstance(data.get("active"), dict):
            items = items + [data["active"]]
        for i, e in enumerate(items):
            records.append(make_record(
                store, "surah", f"surah:{i}:{_hash(e.get('surah'), e.get('started_at'))}",
                title=f"Surah {_s(e.get('surah'))}", body=_s(e.get("surah")),
                author_id=e.get("started_by_id"), author_name=e.get("started_by_name"),
                created_at=e.get("started_at") or e.get("completed_at") or ""))
    elif store == "quran":
        for e in entries("bookmarks"):
            records.append(make_record(
                store, "quran_bookmark", f"quran_bookmark:{e.get('key')}:{e.get('author_id')}",
                title=f"Quran {e.get('key')}", body=_s(e.get("note")),
                search_text=f"quran bookmark verse {e.get('key')} {_s(e.get('note'))} {_s(e.get('author_name'))}",
                author_id=e.get("author_id"), author_name=e.get("author_name"),
                created_at=e.get("created_at"),
                jump_url=f"https://quran.com/{str(e.get('key') or '').replace(':', '/')}" if e.get("key") else ""))
    elif store == "pray":
        for e in entries("times"):
            records.append(make_record(
                store, "pray", f"pray:{e.get('time')}:{e.get('tz')}",
                title=f"Pray together at {e.get('time')}",
                body=f"{e.get('time')} {_s(e.get('tz'))}",
                author_id=e.get("set_by_id"), author_name=e.get("set_by_name"),
                created_at=e.get("created_at")))
    elif store == "pot":
        for pot_kind in ("photo", "game"):
            state = data.get(pot_kind) or {}
            if not isinstance(state, dict):
                continue
            items = [x for x in (state.get("history") or []) if isinstance(x, dict)]
            if isinstance(state.get("active"), dict):
                items = items + [state["active"]]
            for i, e in enumerate(items):
                records.append(make_record(
                    store, "pot", f"pot:{pot_kind}:{e.get('index')}:{_hash(e.get('drawn_at'), e.get('title'))}",
                    title=_s(e.get("title")) or f"{pot_kind} pot",
                    body=_s(e.get("text")), created_at=e.get("drawn_at") or "",
                    message_id=e.get("message_id"), channel_id=e.get("channel_id")))
    elif store == "anniversaries":
        for e in entries("dates"):
            records.append(make_record(
                store, "anniversary",
                f"anniversary:{_hash(e.get('date'), e.get('label'))}",
                title=_s(e.get("label")) or "Important date",
                body=f"{_s(e.get('label'))} {_s(e.get('date'))}",
                author_id=e.get("added_by_id"), author_name=e.get("added_by_name"),
                created_at=e.get("date") or ""))
    elif store == "adhan":
        users = data.get("users") or {}
        if isinstance(users, dict):
            for uid, e in users.items():
                if isinstance(e, dict):
                    records.append(make_record(
                        store, "adhan", f"adhan:{uid}",
                        title=f"Prayer times — {_s(e.get('city'))}",
                        body=f"{_s(e.get('city'))} {_s(e.get('country'))}",
                        author_id=e.get("user_id"), author_name=e.get("user_name"),
                        created_at=e.get("created_at")))
    # quran_cache and unknown stores: kv-mirrored only, no records.
    seen: set[str] = set()
    unique = []
    for record in records:
        if record["dedupe_key"] in seen:
            invalid += 0  # duplicates are counted by the caller via len diff
            continue
        seen.add(record["dedupe_key"])
        unique.append(record)
    return unique, invalid


# ---------------------------------------------------------------- search

def parse_query(query: str) -> dict:
    q = _s(query).lower()
    parsed = {"raw": q, "terms": [], "kinds": None, "month": None,
              "month_of_year": None, "date": None, "year": None,
              "order": "relevance", "tag": None}
    tag_match = re.search(r"(?:tag:|#)([a-z0-9_-]+)", q)
    if tag_match:
        parsed["tag"] = tag_match.group(1)
        q = q.replace(tag_match.group(0), " ")
    date_match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", q)
    month_match = re.search(r"\b(\d{4})-(\d{2})\b", q)
    if date_match:
        parsed["date"] = date_match.group(0)
        q = q.replace(date_match.group(0), " ")
    elif month_match:
        parsed["month"] = month_match.group(0)
        q = q.replace(month_match.group(0), " ")
    for name, number in MONTHS.items():
        if re.search(rf"\b{name}\b", q):
            parsed["month_of_year"] = number
            q = re.sub(rf"\b{name}\b", " ", q)
            year_match = re.search(r"\b(20\d{2})\b", q)
            if year_match:
                parsed["year"] = int(year_match.group(1))
                parsed["month"] = f"{parsed['year']:04d}-{number:02d}"
                q = q.replace(year_match.group(0), " ")
            break
    if re.search(r"\b(first|oldest|earliest)\b", q):
        parsed["order"] = "oldest"
    elif re.search(r"\b(latest|newest|recent|recently|last)\b", q):
        parsed["order"] = "newest"
    for phrases, kinds in CATEGORY_KEYWORDS:
        for phrase in phrases:
            if re.search(rf"\b{re.escape(phrase)}\b", q):
                parsed["kinds"] = kinds
                q = re.sub(rf"\b{re.escape(phrase)}\b", " ", q)
                break
        if parsed["kinds"]:
            break
    terms = [t for t in re.findall(r"[a-z0-9']+", q) if t not in STOPWORDS and len(t) > 1]
    parsed["terms"] = terms
    return parsed


def _visible(record: dict, requester_id) -> bool:
    if record.get("kind") == "dua_sealed":
        allowed = set(record.get("allowed_ids") or [])
        if record.get("author_id") is not None:
            allowed.add(record["author_id"])
        return requester_id is not None and int(requester_id) in allowed
    return True


def _private_matchable(record: dict, requester_id) -> bool:
    if not record.get("private_text"):
        return False
    allowed = set(record.get("allowed_ids") or [])
    if record.get("author_id") is not None:
        allowed.add(record["author_id"])
    return requester_id is not None and int(requester_id) in allowed


_vocab_cache: dict = {}


def _vocab_for(records: list[dict]) -> set:
    key = (id(records), len(records))
    cached = _vocab_cache.get("entry")
    if cached and cached[0] == key:
        return cached[1]
    vocab: set[str] = set()
    for record in records:
        words = record.get("_words")
        if words is None:
            words = frozenset(re.findall(
                r"[a-z0-9']+",
                record.get("_haystack") or (record.get("search_text") or "").lower()))
            record["_words"] = words
        vocab.update(words)
    _vocab_cache["entry"] = (key, vocab)
    return vocab


def search_records(records: list[dict], query: str, *, requester_id=None,
                   tags_by_key: dict | None = None,
                   fts_keys: set | None = None, limit: int = 50) -> list[dict]:
    """Rank records for a natural-language-ish query.

    Returns [{record, score, reasons}] — reasons explain the match
    without ever quoting sealed text.
    """
    parsed = parse_query(query)
    tags_by_key = tags_by_key or {}
    # Fuzzy matching is computed once against the whole vocabulary,
    # not per record (that was the 10k-record bottleneck).
    close_map: dict[str, set] = {}
    if parsed["terms"]:
        vocab = _vocab_for(records)
        for term in parsed["terms"]:
            if term not in vocab:
                close_map[term] = set(difflib.get_close_matches(term, vocab, n=5, cutoff=0.78))
    # Local TF-IDF vector similarity (stdlib, no model/network),
    # cached per records list like the vocabulary above.
    vector_hits: dict = {}
    if parsed["terms"]:
        cache_key = (id(records), len(records))
        cached = _vocab_cache.get("vectors")
        if cached and cached[0] == cache_key:
            index = cached[1]
        else:
            index = TfidfIndex(records)
            _vocab_cache["vectors"] = (cache_key, index)
        vector_hits = index.query(parsed["terms"])
    results = []
    for record in records:
        if not _visible(record, requester_id):
            continue
        if parsed["kinds"] and record.get("kind") not in parsed["kinds"]:
            continue
        if parsed["date"] and record.get("date") != parsed["date"]:
            continue
        if parsed["month"] and record.get("month") != parsed["month"]:
            continue
        if parsed["month_of_year"] and not parsed["month"]:
            month = record.get("month") or ""
            if not month.endswith(f"-{parsed['month_of_year']:02d}"):
                continue
        record_tags = [t.lower() for t in tags_by_key.get(record["dedupe_key"], [])]
        if parsed["tag"] and parsed["tag"] not in record_tags:
            continue
        score = 0.0
        reasons: list[str] = []
        if parsed["kinds"]:
            score += 15
            reasons.append(KIND_LABELS.get(record["kind"], record["kind"]).lower())
        if parsed["date"] or parsed["month"] or parsed["month_of_year"]:
            score += 10
            reasons.append(f"date {record.get('date') or record.get('month')}")
        if parsed["tag"]:
            score += 20
            reasons.append(f"tagged {parsed['tag']}")
        haystack = record.get("_haystack") or (record.get("search_text") or "").lower()
        title = (record.get("title") or "").lower()
        private = (record.get("private_text") or "").lower() \
            if _private_matchable(record, requester_id) else ""
        phrase = " ".join(parsed["terms"])
        if phrase and len(parsed["terms"]) > 1 and phrase in haystack:
            score += 50
            reasons.append("exact phrase")
        words = None
        matched_terms = 0
        for term in parsed["terms"]:
            if term in title.split():
                score += 12
                matched_terms += 1
                reasons.append(f"title has “{term}”")
            elif term in haystack:
                if words is None:
                    words = record.get("_words") or set(re.findall(r"[a-z0-9']+", haystack))
                if term in words:
                    score += 10
                    reasons.append(f"mentions “{term}”")
                else:
                    score += 6
                    reasons.append(f"contains “{term}”")
                matched_terms += 1
            elif private and term in private:
                score += 10
                matched_terms += 1
                reasons.append("sealed text matches (only you can see this)")
            elif term in record_tags:
                score += 15
                matched_terms += 1
                reasons.append(f"tagged {term}")
            else:
                close = close_map.get(term) or set()
                if close:
                    if words is None:
                        words = record.get("_words") or set(re.findall(r"[a-z0-9']+", haystack))
                    hit = words & close
                    if hit:
                        score += 4
                        matched_terms += 1
                        reasons.append(f"close to “{sorted(hit)[0]}”")
        cosine, shared = vector_hits.get(record["dedupe_key"], (0.0, []))
        if cosine >= 0.15:
            score += round(cosine * 30, 2)
            reasons.append(
                "similar words: " + ", ".join(sorted(shared)[:3]))
            if matched_terms == 0 and cosine >= 0.35:
                matched_terms = 1  # strong vocabulary overlap alone counts
        if parsed["terms"] and matched_terms == 0:
            continue
        if fts_keys and record["dedupe_key"] in fts_keys:
            score += 5
            if "full-text match" not in reasons:
                reasons.append("full-text match")
        results.append({"record": record, "score": score,
                        "reasons": list(dict.fromkeys(reasons))})
    if parsed["order"] == "oldest":
        results.sort(key=lambda r: (r["record"].get("created_at") or "9999", -r["score"]))
    elif parsed["order"] == "newest":
        results.sort(key=lambda r: (r["record"].get("created_at") or "", r["score"]),
                     reverse=True)
    else:
        results.sort(key=lambda r: (r["score"], r["record"].get("created_at") or ""),
                     reverse=True)
    return results[:limit]


def format_result_line(result: dict, tags: list | None = None) -> str:
    record = result["record"]
    date = record.get("date") or (record.get("created_at") or "")[:10]
    label = KIND_LABELS.get(record.get("kind"), record.get("kind") or "Memory")
    title = record.get("title") or label
    if len(title) > 90:
        title = title[:87] + "..."
    line = f"{date} — {label}: {title}" if date else f"{label}: {title}"
    if record.get("author_name"):
        line += f" ({record['author_name']})"
    if tags:
        line += " #" + " #".join(tags)
    reasons = result.get("reasons") or []
    if reasons:
        line += f"\n  matched: {', '.join(reasons[:3])}"
    if record.get("jump_url"):
        line += f"\n  <{record['jump_url']}>"
    return line


def timeline_text(records: list[dict], *, requester_id=None, limit_months: int = 12) -> str:
    visible = [r for r in records if _visible(r, requester_id) and r.get("month")]
    if not visible:
        return "No dated memories saved yet."
    by_month: dict[str, list] = {}
    for record in visible:
        by_month.setdefault(record["month"], []).append(record)
    lines = []
    for month in sorted(by_month, reverse=True)[:limit_months]:
        items = sorted(by_month[month], key=lambda r: r.get("created_at") or "")
        kinds = Counter(KIND_LABELS.get(r["kind"], r["kind"]) for r in items)
        summary = ", ".join(f"{n} {k.lower()}" for k, n in kinds.most_common(4))
        lines.append(f"{month} — {len(items)} saved ({summary})")
        for record in items[:3]:
            title = (record.get("title") or "")[:60]
            lines.append(f"  {record.get('date')} {title}")
    return "\n".join(lines)


def on_this_day(records: list[dict], today_iso: str, *, requester_id=None) -> list[dict]:
    month_day = (today_iso or "")[5:10]
    return [r for r in records
            if _visible(r, requester_id)
            and (r.get("date") or "")[5:10] == month_day
            and (r.get("date") or "")[:10] != (today_iso or "")[:10]]


def stats_text(records: list[dict], *, requester_id=None) -> str:
    visible = [r for r in records if _visible(r, requester_id)]
    if not visible:
        return "Nothing saved yet."
    kinds = Counter(KIND_LABELS.get(r["kind"], r["kind"]) for r in visible)
    authors = Counter(r["author_name"] for r in visible if r.get("author_name"))
    dated = sorted(r["date"] for r in visible if r.get("date"))
    lines = [f"{len(visible)} memories across {len(kinds)} kinds"]
    lines += [f"{label}: {n}" for label, n in kinds.most_common()]
    if dated:
        lines.append(f"First: {dated[0]} — Latest: {dated[-1]}")
    if authors:
        lines.append("By person: " + ", ".join(f"{n} {a}" for a, n in authors.most_common()))
    return "\n".join(lines)

"""Keepsake — pure logic (no discord import).

Everything here is plain Python so it can be unit-tested offline
without a token or a Discord connection. bot.py is the only file
that talks to Discord; it calls these functions.
"""

from __future__ import annotations

import html
import random
import re
from datetime import date, datetime, timedelta, timezone

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

_LINK_RE = re.compile(
    r"(?:https?://)?(?:ptb\.|canary\.)?(?:discord\.com|discordapp\.com)"
    r"/channels/(?:\d+|@me)/(\d+)/(\d+)"
)
_BARE_ID_RE = re.compile(r"^\d{15,22}$")
_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")
_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def is_image_filename(filename: str, content_type: str | None = None) -> bool:
    """True for image attachments (by extension, or by content-type)."""
    if content_type and content_type.startswith("image/"):
        return True
    name = (filename or "").lower()
    return any(name.endswith(ext) for ext in IMAGE_EXTS)


def month_key_from_iso(iso_text: str | None) -> str:
    """'2026-12-02T01:30:00' -> '2026-12'. '' when unparseable."""
    if not iso_text:
        return ""
    try:
        return datetime.fromisoformat(str(iso_text).replace("Z", "+00:00")).strftime("%Y-%m")
    except ValueError:
        text = str(iso_text)[:7]
        return text if _MONTH_RE.match(text) else ""


def parse_month_input(text: str | None) -> str | None:
    """Accept 'YYYY-MM' or 'YYYY-MM-DD' (also 'YYYY/MM' / 'YYYY/MM/DD').

    Returns the normalised 'YYYY-MM', or None when invalid.
    """
    if not text:
        return None
    cleaned = str(text).strip().replace("/", "-")
    m = _MONTH_RE.match(cleaned)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
    else:
        d = _DATE_RE.match(cleaned)
        if not d:
            return None
        year, month = int(d.group(1)), int(d.group(2))
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        return None
    return f"{year:04d}-{month:02d}"


def parse_message_link_or_id(text: str | None) -> int | None:
    """Extract a message id from a Discord message link or a bare id."""
    if not text:
        return None
    text = str(text).strip().strip("<>")
    m = _LINK_RE.search(text)
    if m:
        return int(m.group(2))
    if _BARE_ID_RE.match(text):
        return int(text)
    return None


def parse_message_link(text: str | None) -> tuple[int, int] | None:
    """Extract (channel_id, message_id) from a message link, else None."""
    if not text:
        return None
    m = _LINK_RE.search(str(text).strip().strip("<>"))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


# ---------------------------------------------------------------- memories

def make_memory_entry(
    author_id: int,
    author_name: str,
    caption: str,
    attachment_url: str,
    message_id: int,
    channel_id: int,
    guild_id: int | None,
    created_iso: str,
) -> dict:
    month = month_key_from_iso(created_iso)
    date = (created_iso or "")[:10]
    return {
        "id": str(message_id),
        "message_id": int(message_id),
        "channel_id": int(channel_id),
        "guild_id": int(guild_id) if guild_id else None,
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "caption": caption or "",
        "url": attachment_url or "",
        "date": date,
        "month": month,
        "created_at": created_iso or "",
        "jump_url": (
            f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"
            if guild_id
            else ""
        ),
    }


def add_memory(memories: list, entry: dict) -> bool:
    """Add a memory unless its message id is already saved. True if added."""
    if not entry or not entry.get("message_id"):
        return False
    if any(m.get("message_id") == entry["message_id"] for m in memories):
        return False
    memories.append(entry)
    return True


def group_by_month(memories: list) -> dict:
    """{'2026-12': [entries newest first], ...} — months newest first."""
    grouped: dict[str, list] = {}
    for entry in memories:
        grouped.setdefault(entry.get("month") or "unknown", []).append(entry)
    for month in grouped:
        grouped[month].sort(key=lambda e: e.get("created_at") or "", reverse=True)
    return dict(sorted(grouped.items(), reverse=True))


def latest_month(memories: list) -> str | None:
    grouped = group_by_month(memories)
    return next(iter(grouped), None)


def search_memories(memories: list, query: str) -> list:
    """Search caption, author, date (YYYY-MM-DD), month (YYYY-MM) and id.

    Matching is case-insensitive. A YYYY-MM query matches that whole
    month; a YYYY-MM-DD query matches that exact day.
    """
    if not query:
        return []
    q = str(query).strip().lower()
    # A full date (2026-12-02) matches only that day; a month
    # (2026-12) matches the whole month. parse_month_input would
    # collapse a date to its month, so check the exact shape first.
    is_date = bool(_DATE_RE.match(q))
    is_month = bool(_MONTH_RE.match(q))
    month = parse_month_input(q) if (is_month or is_date) else None
    results = []
    for entry in memories:
        haystack = " ".join(
            [
                str(entry.get("caption") or ""),
                str(entry.get("author_name") or ""),
                str(entry.get("date") or ""),
                str(entry.get("month") or ""),
                str(entry.get("message_id") or ""),
            ]
        ).lower()
        if is_date and entry.get("date") == q:
            results.append(entry)
        elif is_month and entry.get("month") == month:
            results.append(entry)
        elif q in haystack:
            results.append(entry)
    results.sort(key=lambda e: e.get("created_at") or "", reverse=True)
    return results


# Backwards-friendly alias used by the bot.
find_memories = search_memories


def format_memory_line(entry: dict) -> str:
    caption = (entry.get("caption") or "").strip()
    caption = caption if len(caption) <= 80 else caption[:77] + "..."
    author = entry.get("author_name") or "unknown"
    date = entry.get("date") or entry.get("month") or ""
    line = f"{date} — {author}"
    if caption:
        line += f" — {caption}"
    if entry.get("jump_url"):
        line += f" — <{entry['jump_url']}>"
    return line


def export_month_text(memories: list, month: str) -> str:
    """One plain-text line per photo in the month, for download."""
    entries = [m for m in memories if m.get("month") == month]
    entries.sort(key=lambda e: e.get("created_at") or "")
    lines = [f"Keepsake export — {month} ({len(entries)} photos)", ""]
    for entry in entries:
        lines.append(format_memory_line(entry))
        if entry.get("url"):
            lines.append(f"  photo: {entry['url']}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- journal

def make_journal_entry(
    message_id: int,
    author_id: int,
    author_name: str,
    note: str,
    created_iso: str,
) -> dict:
    return {
        "message_id": int(message_id),
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "note": (note or "").strip(),
        "created_at": created_iso or "",
    }


def add_journal(notes: list, entry: dict) -> bool:
    """Add a journal note. False when the note is empty or has no photo."""
    if not entry or not entry.get("message_id") or not (entry.get("note") or "").strip():
        return False
    notes.append(entry)
    return True


def notes_for_photo(notes: list, message_id: int) -> list:
    """All notes attached to one photo, oldest first."""
    found = [n for n in notes if n.get("message_id") == int(message_id)]
    found.sort(key=lambda n: n.get("created_at") or "")
    return found


# ---------------------------------------------------------------- letters

def make_letter(
    letter_id: str,
    author_id: int,
    author_name: str,
    text: str,
    photo_message_id: int | None,
    allowed_ids: list,
    created_iso: str,
) -> dict:
    return {
        "id": letter_id,
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "text": (text or "").strip(),
        "photo_message_id": int(photo_message_id) if photo_message_id else None,
        "allowed_ids": [int(i) for i in allowed_ids],
        "sealed": True,
        "opened_by": [],
        "created_at": created_iso or "",
    }


def can_open_letter(letter: dict, user_id: int) -> bool:
    """Only the author and the other member(s) listed at write time."""
    if not letter:
        return False
    return int(user_id) in [int(i) for i in letter.get("allowed_ids", [])]


def mark_opened(letter: dict, user_id: int) -> bool:
    """Record an opening. Returns True if this is the first open by them."""
    if not letter or not can_open_letter(letter, user_id):
        return False
    opened = letter.setdefault("opened_by", [])
    if int(user_id) in [int(i) for i in opened]:
        return False
    opened.append(int(user_id))
    if opened:
        letter["sealed"] = False
    return True


# ---------------------------------------------------------------- picks (date night / movie night)

def new_pick_session() -> dict:
    """Empty session: {"entries": {user_id: {user, choices}}, "history": [...]}."""
    return {"entries": {}, "history": []}


def add_pick_entry(
    session: dict,
    user_id: int,
    user_name: str,
    choice: str,
    created_iso: str,
) -> bool:
    """Add one choice for one person. False when empty or a duplicate."""
    choice = (choice or "").strip()
    if not choice:
        return False
    entries = session.setdefault("entries", {})
    mine = entries.setdefault(
        str(int(user_id)),
        {
            "user_id": int(user_id),
            "user_name": user_name or "unknown",
            "choices": [],
        },
    )
    if choice.lower() in [c.lower() for c in mine.get("choices", [])]:
        return False
    mine.setdefault("choices", []).append(choice)
    return True


def pick_entrants(session: dict) -> list:
    """People who have entered at least one choice, in first-added order."""
    out = []
    for entrant in (session.get("entries") or {}).values():
        if entrant.get("choices"):
            out.append(entrant)
    return out


def pick_ready(session: dict) -> bool:
    """True only once at least two different people have entered."""
    return len(pick_entrants(session)) >= 2


def pick_pool(session: dict) -> list:
    """Every choice from every entrant, as flat entries."""
    pool = []
    for entrant in pick_entrants(session):
        for choice in entrant.get("choices", []):
            pool.append(
                {
                    "user_id": entrant.get("user_id"),
                    "user_name": entrant.get("user_name"),
                    "choice": choice,
                }
            )
    return pool


def random_pick(session: dict, rng=None) -> dict | None:
    """One random entry from the combined pool.

    None unless both people have entered — never pick from one
    person's entries alone. Pass a seeded random.Random for tests.
    """
    if not pick_ready(session):
        return None
    pool = pick_pool(session)
    if not pool:
        return None
    chooser = rng if rng is not None else random
    return chooser.choice(pool)


def record_pick(session: dict, picked: dict, created_iso: str) -> dict:
    """Save the pick to history, then clear the entries for a new round."""
    history_entry = {
        "choice": picked.get("choice"),
        "picked_from": picked.get("user_name"),
        "picked_by_id": picked.get("user_id"),
        "entrants": [e.get("user_name") for e in pick_entrants(session)],
        "picked_at": created_iso or "",
        "ratings": [],
    }
    session.setdefault("history", []).append(history_entry)
    session["entries"] = {}
    return history_entry


def format_pick_entries(session: dict) -> str:
    lines = []
    for entrant in pick_entrants(session):
        lines.append(f"{entrant.get('user_name')}: " + ", ".join(entrant.get("choices", [])))
    return "\n".join(lines)


def add_movie_rating(
    session: dict,
    user_id: int,
    user_name: str,
    rating: int,
    note: str | None,
    created_iso: str,
) -> bool:
    """Rate the most recently picked movie, 1-5. One rating per person
    per pick — rating again replaces the earlier one. False when the
    rating is out of range or no movie has been picked yet."""
    if isinstance(rating, bool) or not isinstance(rating, int):
        return False
    if not 1 <= rating <= 5:
        return False
    history = session.get("history") or []
    if not history:
        return False
    ratings = history[-1].setdefault("ratings", [])
    for existing in ratings:
        if existing.get("user_id") == int(user_id):
            existing["rating"] = rating
            existing["note"] = (note or "").strip()
            existing["created_at"] = created_iso or ""
            return True
    ratings.append(
        {
            "user_id": int(user_id),
            "user_name": user_name or "unknown",
            "rating": rating,
            "note": (note or "").strip(),
            "created_at": created_iso or "",
        }
    )
    return True


# ---------------------------------------------------------------- love notes

AUDIO_EXTS = {".mp3", ".ogg", ".opus", ".m4a", ".wav", ".aac", ".flac"}


def is_audio_filename(filename: str, content_type: str | None = None) -> bool:
    """True for voice / audio attachments (by extension, or by content-type).

    Discord voice messages come through as audio/ogg attachments,
    so they are caught here too.
    """
    if content_type and content_type.startswith("audio/"):
        return True
    name = (filename or "").lower()
    return any(name.endswith(ext) for ext in AUDIO_EXTS)


def make_love_note_text(
    author_id: int,
    author_name: str,
    text: str,
    created_iso: str,
) -> dict:
    return {
        "kind": "text",
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "text": (text or "").strip(),
        "audio_url": None,
        "message_id": None,
        "jump_url": "",
        "created_at": created_iso or "",
    }


def make_love_note_voice(
    author_id: int,
    author_name: str,
    audio_url: str,
    caption: str,
    message_id: int,
    channel_id: int,
    guild_id: int | None,
    created_iso: str,
) -> dict:
    return {
        "kind": "voice",
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "text": (caption or "").strip(),
        "audio_url": audio_url or "",
        "message_id": int(message_id),
        "jump_url": (
            f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"
            if guild_id
            else ""
        ),
        "created_at": created_iso or "",
    }


def add_love_note(notes: list, entry: dict) -> bool:
    """Add a love note. False when a text note is empty, a voice note
    has no audio, or the same voice message was already saved."""
    if not entry:
        return False
    if entry.get("kind") == "voice":
        if not entry.get("audio_url"):
            return False
    elif not (entry.get("text") or "").strip():
        return False
    if entry.get("message_id") and any(
        n.get("message_id") == entry["message_id"] for n in notes
    ):
        return False
    notes.append(entry)
    return True


def format_love_note_line(entry: dict) -> str:
    date = (entry.get("created_at") or "")[:10]
    author = entry.get("author_name") or "unknown"
    if entry.get("kind") == "voice":
        line = f"{date} — {author}: voice note"
        caption = (entry.get("text") or "").strip()
        if caption:
            caption = caption if len(caption) <= 60 else caption[:57] + "..."
            line += f" — {caption}"
        if entry.get("audio_url"):
            line += f" — <{entry['audio_url']}>"
        return line
    text = (entry.get("text") or "").strip()
    text = text if len(text) <= 80 else text[:77] + "..."
    return f"{date} — {author}: {text}"


# ---------------------------------------------------------------- cook together

def attach_cook_photo(
    session: dict,
    author_id: int,
    author_name: str,
    photo_url: str,
    message_id: int,
    jump_url: str,
    created_iso: str,
) -> bool:
    """Attach a cooked-it photo to the most recently picked dish.

    False when no dish has been picked yet, or that photo is already
    attached to it. One photo per person per dish — a second photo
    from the same person replaces their first.
    """
    history = session.get("history") or []
    if not history:
        return False
    photos = history[-1].setdefault("photos", [])
    for existing in photos:
        if existing.get("message_id") == int(message_id):
            return False
        if existing.get("author_id") == int(author_id):
            existing.update(
                {
                    "url": photo_url or "",
                    "jump_url": jump_url or "",
                    "created_at": created_iso or "",
                }
            )
            return True
    photos.append(
        {
            "author_id": int(author_id),
            "author_name": author_name or "unknown",
            "url": photo_url or "",
            "message_id": int(message_id),
            "jump_url": jump_url or "",
            "created_at": created_iso or "",
        }
    )
    return True


# ---------------------------------------------------------------- reading hour

READING_MIN_MINUTES = 1
READING_MAX_MINUTES = 180


def new_reading_state() -> dict:
    """{"active": None | session, "history": [...]}."""
    return {"active": None, "history": []}


def start_reading(
    state: dict,
    user_id: int,
    user_name: str,
    minutes: int,
    book: str | None,
    channel_id: int,
    guild_id: int | None,
    started_iso: str,
    ends_iso: str,
) -> tuple[bool, str]:
    """Start a reading timer. (False, reason) when one is already running
    or the minutes are out of range."""
    if state.get("active"):
        return False, "A reading hour is already running."
    if not isinstance(minutes, int) or isinstance(minutes, bool):
        return False, "Minutes must be a whole number."
    if not READING_MIN_MINUTES <= minutes <= READING_MAX_MINUTES:
        return False, f"Pick between {READING_MIN_MINUTES} and {READING_MAX_MINUTES} minutes."
    state["active"] = {
        "started_by_id": int(user_id),
        "started_by_name": user_name or "unknown",
        "minutes": minutes,
        "book": (book or "").strip() or None,
        "channel_id": int(channel_id),
        "guild_id": int(guild_id) if guild_id else None,
        "started_at": started_iso or "",
        "ends_at": ends_iso or "",
        "collecting": False,
        "lines": {},
    }
    return True, ""


def reading_expired(state: dict, now_iso: str) -> bool:
    """True when a timer is running and its end time has passed."""
    active = state.get("active")
    if not active:
        return False
    ends = active.get("ends_at") or ""
    return bool(now_iso and ends and now_iso >= ends)


def finish_reading_timer(state: dict) -> dict | None:
    """The timer rang: start collecting lines. None when no timer
    was running. The session stays active until both lines are in."""
    active = state.get("active")
    if not active:
        return None
    active["collecting"] = True
    return active


def add_reading_line(
    state: dict,
    user_id: int,
    user_name: str,
    line: str,
    created_iso: str,
) -> tuple[str, dict | None]:
    """Add one person's favourite line.

    Returns ("ok", completed_entry | None), or ("not_collecting", None)
    when no timer has rung yet, ("empty", None) for a blank line, and
    ("already", None) when that person already shared a line.
    When the second person's line lands, the session is saved to
    history, cleared, and the completed entry is returned.
    """
    active = state.get("active")
    if not active or not active.get("collecting"):
        return "not_collecting", None
    line = (line or "").strip()
    if not line:
        return "empty", None
    lines = active.setdefault("lines", {})
    key = str(int(user_id))
    if key in lines:
        return "already", None
    lines[key] = {
        "user_id": int(user_id),
        "user_name": user_name or "unknown",
        "line": line,
        "created_at": created_iso or "",
    }
    if len(lines) < 2:
        return "ok", None
    entry = {
        "date": (created_iso or "")[:10],
        "minutes": active.get("minutes"),
        "book": active.get("book"),
        "started_at": active.get("started_at"),
        "lines": [lines[k] for k in sorted(lines)],
    }
    state.setdefault("history", []).append(entry)
    state["active"] = None
    return "ok", entry


def cancel_reading(state: dict) -> bool:
    """Cancel a running or collecting session. False when none."""
    if not state.get("active"):
        return False
    state["active"] = None
    return True


def format_reading_entry(entry: dict) -> str:
    date = entry.get("date") or (entry.get("started_at") or "")[:10]
    minutes = entry.get("minutes")
    book = entry.get("book")
    head = f"{date} — {minutes} min"
    if book:
        head += f" — {book}"
    lines = []
    for item in entry.get("lines", []):
        text = item.get("line", "")
        text = text if len(text) <= 80 else text[:77] + "..."
        lines.append(f"  {item.get('user_name', 'unknown')}: “{text}”")
    return head + ("\n" + "\n".join(lines) if lines else "")


# ---------------------------------------------------------------- pets

def make_pet_entry(memory_entry: dict, pet_name: str | None = None) -> dict:
    """A Memory Vault entry, kept as a pet memory, with an optional name."""
    entry = dict(memory_entry or {})
    entry["pet_name"] = (pet_name or "").strip() or None
    return entry


def format_pet_line(entry: dict) -> str:
    line = format_memory_line(entry)
    if entry.get("pet_name"):
        line += f" — {entry['pet_name']}"
    return line


# ---------------------------------------------------------------- sunsets

def new_sunsets() -> dict:
    """{"days": {"2026-12-02": {"date": ..., "entries": [...]}}}."""
    return {"days": {}}


def add_sunset(
    store: dict,
    user_id: int,
    user_name: str,
    photo_url: str,
    message_id: int,
    jump_url: str,
    place: str | None,
    date: str,
    created_iso: str,
) -> str:
    """Add one person's sunset photo for a day. `store` is the whole
    sunsets file ({"days": {...}}). One photo per person per day —
    adding again replaces their earlier one. Returns "added" or
    "replaced"."""
    days = store.setdefault("days", {})
    day = days.setdefault(date, {"date": date, "entries": []})
    for existing in day["entries"]:
        if existing.get("user_id") == int(user_id):
            existing.update(
                {
                    "url": photo_url or "",
                    "message_id": int(message_id),
                    "jump_url": jump_url or "",
                    "place": (place or "").strip() or None,
                    "created_at": created_iso or "",
                }
            )
            return "replaced"
    day["entries"].append(
        {
            "user_id": int(user_id),
            "user_name": user_name or "unknown",
            "url": photo_url or "",
            "message_id": int(message_id),
            "jump_url": jump_url or "",
            "place": (place or "").strip() or None,
            "created_at": created_iso or "",
        }
    )
    return "added"


def sunset_day_complete(day: dict | None) -> bool:
    """True only when two different people posted for that day."""
    if not day:
        return False
    authors = {e.get("user_id") for e in day.get("entries", [])}
    return len(authors) >= 2


def format_sunset_day(day: dict) -> str:
    date = day.get("date") or ""
    lines = [f"{date}"]
    for entry in day.get("entries", []):
        place = entry.get("place")
        line = f"  {entry.get('user_name', 'unknown')}"
        if place:
            line += f" — {place}"
        if entry.get("jump_url"):
            line += f" — <{entry['jump_url']}>"
        lines.append(line)
    if not sunset_day_complete(day):
        lines.append("  Waiting for the other person's sunset.")
    return "\n".join(lines)


# ---------------------------------------------------------------- verses

_VERSE_RE = re.compile(r"^\s*(\d{1,3})\s*:\s*(\d{1,3})\s*$")


def parse_verse_reference(text: str | None) -> str | None:
    """'2:152' -> '2:152'. None for anything that is not surah:ayah."""
    if not text:
        return None
    m = _VERSE_RE.match(str(text))
    if not m:
        return None
    surah, ayah = int(m.group(1)), int(m.group(2))
    if not (1 <= surah <= 114 and 1 <= ayah <= 286):
        return None
    return f"{surah}:{ayah}"


def new_verses() -> dict:
    """{"pending": None | {"entries": {user_id: {...}}}, "history": [...]}."""
    return {"pending": None, "history": []}


def add_verse_entry(
    state: dict,
    user_id: int,
    user_name: str,
    reference: str,
    line: str,
    created_iso: str,
) -> tuple[str, dict | None]:
    """Add one person's favourite verse + one line about it.

    Returns ("ok", completed_entry | None), ("empty", None) for a bad
    reference or blank line, and ("already", None) when that person
    already shared theirs. When the second person's verse lands, the
    pair is saved to history, cleared, and returned.
    """
    reference = parse_verse_reference(reference)
    line = (line or "").strip()
    if reference is None or not line:
        return "empty", None
    pending = state.get("pending") or {}
    state["pending"] = pending
    entries = pending.setdefault("entries", {})
    key = str(int(user_id))
    if key in entries:
        return "already", None
    entries[key] = {
        "user_id": int(user_id),
        "user_name": user_name or "unknown",
        "reference": reference,
        "line": line,
        "created_at": created_iso or "",
    }
    if len(entries) < 2:
        return "ok", None
    entry = {
        "date": (created_iso or "")[:10],
        "entries": [entries[k] for k in sorted(entries)],
    }
    state.setdefault("history", []).append(entry)
    state["pending"] = None
    return "ok", entry


def format_verse_entry(entry: dict) -> str:
    date = entry.get("date") or ""
    lines = [f"{date}"] if date else []
    for item in entry.get("entries", []):
        text = item.get("line", "")
        text = text if len(text) <= 80 else text[:77] + "..."
        lines.append(
            f"  {item.get('user_name', 'unknown')} — {item.get('reference', '')}: “{text}”"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------- duas (sealed, for the other person)

def make_dua(
    dua_id: str,
    author_id: int,
    author_name: str,
    text: str,
    allowed_ids: list,
    created_iso: str,
) -> dict:
    return {
        "id": dua_id,
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "text": (text or "").strip(),
        "allowed_ids": [int(i) for i in allowed_ids],
        "sealed": True,
        "opened_by": [],
        "created_at": created_iso or "",
    }


def can_open_dua(dua: dict, user_id: int) -> bool:
    """Only the recipient can open a dua — never the person who wrote it."""
    if not dua:
        return False
    if int(user_id) == int(dua.get("author_id", -1)):
        return False
    return int(user_id) in [int(i) for i in dua.get("allowed_ids", [])]


def mark_dua_opened(dua: dict, user_id: int) -> bool:
    """Record an opening. True only the first time the recipient opens it."""
    if not dua or not can_open_dua(dua, user_id):
        return False
    opened = dua.setdefault("opened_by", [])
    if int(user_id) in [int(i) for i in opened]:
        return False
    opened.append(int(user_id))
    if opened:
        dua["sealed"] = False
    return True


def dua_counts(duas: list, user_id: int) -> dict:
    """{"sent": n, "received": n, "received_sealed": n} for one person."""
    sent = [d for d in duas if int(d.get("author_id", -1)) == int(user_id)]
    received = [
        d for d in duas
        if int(d.get("author_id", -1)) != int(user_id)
        and int(user_id) in [int(i) for i in d.get("allowed_ids", [])]
    ]
    return {
        "sent": len(sent),
        "received": len(received),
        "received_sealed": sum(1 for d in received if d.get("sealed")),
    }


# ---------------------------------------------------------------- outfits (pair per day, like sunsets)

def new_outfits() -> dict:
    """{"days": {"2026-12-02": {"date": ..., "entries": [...]}}}."""
    return {"days": {}}


def add_outfit(
    store: dict,
    user_id: int,
    user_name: str,
    photo_url: str,
    message_id: int,
    jump_url: str,
    date: str,
    created_iso: str,
) -> str:
    """Add one person's outfit photo for a day. One photo per person
    per day — adding again replaces their earlier one. Returns
    "added" or "replaced"."""
    days = store.setdefault("days", {})
    day = days.setdefault(date, {"date": date, "entries": []})
    for existing in day["entries"]:
        if existing.get("user_id") == int(user_id):
            existing.update(
                {
                    "url": photo_url or "",
                    "message_id": int(message_id),
                    "jump_url": jump_url or "",
                    "created_at": created_iso or "",
                }
            )
            return "replaced"
    day["entries"].append(
        {
            "user_id": int(user_id),
            "user_name": user_name or "unknown",
            "url": photo_url or "",
            "message_id": int(message_id),
            "jump_url": jump_url or "",
            "created_at": created_iso or "",
        }
    )
    return "added"


def outfit_day_complete(day: dict | None) -> bool:
    """True only when two different people posted for that day."""
    if not day:
        return False
    authors = {e.get("user_id") for e in day.get("entries", [])}
    return len(authors) >= 2


def format_outfit_day(day: dict) -> str:
    date = day.get("date") or ""
    lines = [f"{date}"]
    for entry in day.get("entries", []):
        line = f"  {entry.get('user_name', 'unknown')}"
        if entry.get("jump_url"):
            line += f" — <{entry['jump_url']}>"
        lines.append(line)
    if not outfit_day_complete(day):
        lines.append("  Waiting for the other person's outfit.")
    return "\n".join(lines)


# ---------------------------------------------------------------- pray together (manual agreed times)

_PRAY_12H_RE = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?$", re.IGNORECASE)
_PRAY_24H_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_pray_time(text: str | None) -> str | None:
    """'19:30', '7:30pm', '7pm' -> 'HH:MM' (24-hour). None when invalid."""
    if not text:
        return None
    cleaned = str(text).strip().lower()
    m = _PRAY_24H_RE.match(cleaned)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return f"{hour:02d}:{minute:02d}"
        return None
    m = _PRAY_12H_RE.match(cleaned)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        if not (1 <= hour <= 12 and 0 <= minute <= 59):
            return None
        if m.group(3).lower() == "p" and hour != 12:
            hour += 12
        if m.group(3).lower() == "a" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}"
    return None


def new_pray() -> dict:
    """{"times": [{"time": "19:30", "tz": "America/Los_Angeles",
    "set_by_id": ..., "set_by_name": ..., "guild_id": ..., "channel_id": ...,
    "last_pinged": "2026-12-02" | None, "created_at": ...}]}."""
    return {"times": []}


def add_pray_time(
    store: dict,
    user_id: int,
    user_name: str,
    time_hhmm: str,
    tz_name: str,
    guild_id: int | None,
    channel_id: int,
    created_iso: str,
) -> bool:
    """Add an agreed prayer time. False when that exact time is already set."""
    times = store.setdefault("times", [])
    if any(t.get("time") == time_hhmm for t in times):
        return False
    times.append(
        {
            "time": time_hhmm,
            "tz": tz_name or "UTC",
            "set_by_id": int(user_id),
            "set_by_name": user_name or "unknown",
            "guild_id": int(guild_id) if guild_id else None,
            "channel_id": int(channel_id),
            "last_pinged": None,
            "created_at": created_iso or "",
        }
    )
    return True


def cancel_pray_time(store: dict, time_hhmm: str | None = None) -> int:
    """Cancel one agreed time, or all of them when no time is given.
    Returns how many were removed."""
    times = store.get("times", [])
    if time_hhmm is None:
        removed = len(times)
        store["times"] = []
        return removed
    kept = [t for t in times if t.get("time") != time_hhmm]
    removed = len(times) - len(kept)
    store["times"] = kept
    return removed


def pray_due(store: dict, now_utc) -> list:
    """Agreed times that fall in this minute, in their own timezone,
    and have not been pinged today yet. Marks each one pinged."""
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo as _ZI

    due = []
    for entry in store.get("times", []):
        try:
            tz = _ZI(entry.get("tz") or "UTC")
        except Exception:
            tz = _ZI("UTC")
        local = now_utc.astimezone(tz)
        if local.strftime("%H:%M") != entry.get("time"):
            continue
        if entry.get("last_pinged") == local.date().isoformat():
            continue
        entry["last_pinged"] = local.date().isoformat()
        due.append(entry)
    return due


# ---------------------------------------------------------------- adhan (prayer-time pings, per city)

ADHAN_METHODS = {
    1: "University of Islamic Sciences, Karachi",
    2: "Islamic Society of North America (ISNA)",
    3: "Muslim World League",
    4: "Umm al-Qura University, Makkah",
    5: "Egyptian General Authority of Survey",
    7: "Institute of Geophysics, University of Tehran",
    8: "Gulf Region",
    9: "Kuwait",
    10: "Qatar",
    11: "Singapore",
    12: "Union of Islamic Organisations of France",
    13: "Russia",
    14: "Turkey (Diyanet)",
    15: "Moonsighting Committee",
}
ADHAN_DEFAULT_METHOD = 2
ADHAN_PRAYERS = ["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"]
_ADHAN_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})")


def new_adhan() -> dict:
    """{"users": {user_id: {user_id, user_name, city, country, method,
    tz, enabled, guild_id, channel_id, created_at}},
    "cache": {user_id: {date, timezone, timings, notified: []}}}."""
    return {"users": {}, "cache": {}}


def set_adhan_user(
    settings: dict,
    user_id: int,
    user_name: str,
    city: str,
    country: str,
    method: int,
    guild_id: int | None,
    channel_id: int,
    created_iso: str,
) -> dict | None:
    """Save one person's city. None when the method is unknown.
    Changing city clears that person's cached timings so they refetch."""
    if method not in ADHAN_METHODS:
        return None
    city = (city or "").strip()
    country = (country or "").strip()
    if not city or not country:
        return None
    users = settings.setdefault("users", {})
    key = str(int(user_id))
    old = users.get(key) or {}
    users[key] = {
        "user_id": int(user_id),
        "user_name": user_name or "unknown",
        "city": city,
        "country": country,
        "method": int(method),
        "tz": old.get("tz"),
        "enabled": True,
        "guild_id": int(guild_id) if guild_id else old.get("guild_id"),
        "channel_id": int(channel_id),
        "created_at": created_iso or "",
    }
    if (old.get("city") != city or old.get("country") != country
            or old.get("method") != int(method)):
        settings.setdefault("cache", {}).pop(key, None)
    return users[key]


def adhan_user(settings: dict, user_id: int) -> dict | None:
    return (settings.get("users") or {}).get(str(int(user_id)))


def parse_adhan_response(payload: dict) -> dict | None:
    """Parse an Aladhan timingsByCity response into
    {"date": "YYYY-MM-DD", "timezone": "...", "timings": {prayer: "HH:MM"}}.

    Aladhan returns times like "05:12 (PST)" — the part in brackets is
    stripped. None when the shape is wrong or the API reports an error.
    Nothing is invented: a bad payload is a failed fetch, not a guess.
    """
    if not isinstance(payload, dict) or payload.get("code") != 200:
        return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    raw = data.get("timings")
    meta = data.get("meta") or {}
    if not isinstance(raw, dict) or not meta.get("timezone"):
        return None
    timings = {}
    for prayer in ADHAN_PRAYERS:
        value = raw.get(prayer)
        if not isinstance(value, str):
            return None
        m = _ADHAN_TIME_RE.match(value.strip())
        if not m:
            return None
        hour, minute = int(m.group(1)), int(m.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        timings[prayer] = f"{hour:02d}:{minute:02d}"
    gregorian = (data.get("date") or {}).get("gregorian") or {}
    date_text = gregorian.get("date") or ""  # DD-MM-YYYY
    parts = str(date_text).split("-")
    if len(parts) != 3 or len(parts[2]) != 4:
        return None
    try:
        day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None
    return {
        "date": f"{year:04d}-{month:02d}-{day:02d}",
        "timezone": meta["timezone"],
        "timings": timings,
        "notified": [],
    }


def adhan_prayer_datetimes(timings: dict, tz_name: str, date_iso: str) -> dict:
    """{"Fajr": aware datetime, ...} for one day in the location timezone."""
    from datetime import datetime as _dt, date as _date
    from zoneinfo import ZoneInfo as _ZI

    try:
        tz = _ZI(tz_name)
    except Exception:
        tz = _ZI("UTC")
    year, month, day = (int(p) for p in date_iso.split("-"))
    base = _date(year, month, day)
    out = {}
    for prayer in ADHAN_PRAYERS:
        value = (timings or {}).get(prayer)
        if not value:
            continue
        hour, minute = (int(p) for p in value.split(":"))
        out[prayer] = _dt(base.year, base.month, base.day, hour, minute, tzinfo=tz)
    return out


def next_prayer(timings: dict, tz_name: str, date_iso: str, now_utc) -> tuple | None:
    """(prayer name, aware datetime) of the next prayer today, or None
    when they have all passed for that day."""
    if not timings:
        return None
    upcoming = [
        (name, when)
        for name, when in adhan_prayer_datetimes(timings, tz_name, date_iso).items()
        if when > now_utc
    ]
    if not upcoming:
        return None
    upcoming.sort(key=lambda item: item[1])
    return upcoming[0]


def adhan_due(cache_entry: dict, now_utc) -> list:
    """Prayer names whose time falls in this minute and that have not
    been announced yet today. Marks each one announced."""
    if not cache_entry or not cache_entry.get("timings"):
        return []
    due = []
    for name, when in adhan_prayer_datetimes(
        cache_entry["timings"], cache_entry.get("timezone") or "UTC",
        cache_entry.get("date") or "",
    ).items():
        if when <= now_utc < when + timedelta(minutes=1):
            notified = cache_entry.setdefault("notified", [])
            if name in notified:
                continue
            notified.append(name)
            due.append(name)
    return due


def format_adhan_day(user: dict, timings: dict) -> str:
    city = user.get("city", "")
    country = user.get("country", "")
    lines = [f"{user.get('user_name', 'unknown')} — {city}, {country}"]
    for prayer in ADHAN_PRAYERS:
        lines.append(f"  {prayer}: {timings.get(prayer, '—')}")
    return "\n".join(lines)


# ---------------------------------------------------------------- dua list (shared, not sealed)

def make_dua_list_entry(
    author_id: int,
    author_name: str,
    text: str,
    message_id: int,
    channel_id: int,
    guild_id: int | None,
    created_iso: str,
) -> dict:
    return {
        "id": str(message_id),
        "message_id": int(message_id),
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "text": (text or "").strip(),
        "answered": False,
        "answered_at": None,
        "channel_id": int(channel_id),
        "guild_id": int(guild_id) if guild_id else None,
        "created_at": created_iso or "",
        "date": (created_iso or "")[:10],
        "jump_url": (
            f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"
            if guild_id
            else ""
        ),
    }


def add_dua_list_entry(duas: list, entry: dict) -> bool:
    """Add a dua to the shared list. False when empty or already saved."""
    if not entry or not (entry.get("text") or "").strip():
        return False
    if any(d.get("message_id") == entry.get("message_id") for d in duas):
        return False
    duas.append(entry)
    return True


def search_dua_list(duas: list, query: str) -> list:
    """Search the shared dua list by text, author, or date."""
    if not query:
        return []
    q = str(query).strip().lower()
    results = [
        d for d in duas
        if q in " ".join(
            [str(d.get("text") or ""), str(d.get("author_name") or ""), str(d.get("date") or "")]
        ).lower()
    ]
    results.sort(key=lambda d: d.get("created_at") or "", reverse=True)
    return results


def mark_dua_answered(duas: list, message_id: int, answered_iso: str) -> bool:
    """Mark a shared dua as answered. False when not found or already marked."""
    for dua in duas:
        if int(dua.get("message_id", -1)) == int(message_id):
            if dua.get("answered"):
                return False
            dua["answered"] = True
            dua["answered_at"] = answered_iso or ""
            return True
    return False


def format_dua_list_line(entry: dict) -> str:
    date = entry.get("date") or (entry.get("created_at") or "")[:10]
    author = entry.get("author_name") or "unknown"
    text = (entry.get("text") or "").strip()
    text = text if len(text) <= 100 else text[:97] + "..."
    line = f"{date} — {author}: {text}"
    if entry.get("answered"):
        line += " — answered"
    if entry.get("jump_url"):
        line += f" — <{entry['jump_url']}>"
    return line


# ---------------------------------------------------------------- Allah's Names (99, in order, no API)

ALLAH_NAMES = [
    ("Ar-Rahman", "The Most Gracious"),
    ("Ar-Rahim", "The Most Merciful"),
    ("Al-Malik", "The King"),
    ("Al-Quddus", "The Most Holy"),
    ("As-Salam", "The Source of Peace"),
    ("Al-Mu'min", "The Giver of Faith and Security"),
    ("Al-Muhaymin", "The Guardian"),
    ("Al-Aziz", "The Almighty"),
    ("Al-Jabbar", "The Compeller"),
    ("Al-Mutakabbir", "The Supreme"),
    ("Al-Khaliq", "The Creator"),
    ("Al-Bari", "The Originator"),
    ("Al-Musawwir", "The Fashioner"),
    ("Al-Ghaffar", "The Great Forgiver"),
    ("Al-Qahhar", "The Irresistible"),
    ("Al-Wahhab", "The Bestower"),
    ("Ar-Razzaq", "The Provider"),
    ("Al-Fattah", "The Opener"),
    ("Al-Alim", "The All-Knowing"),
    ("Al-Qabid", "The Withholder"),
    ("Al-Basit", "The Extender"),
    ("Al-Khafid", "The Abaser"),
    ("Ar-Rafi", "The Exalter"),
    ("Al-Mu'izz", "The Honourer"),
    ("Al-Mudhill", "The Humiliator"),
    ("As-Sami", "The All-Hearing"),
    ("Al-Basir", "The All-Seeing"),
    ("Al-Hakam", "The Judge"),
    ("Al-Adl", "The Just"),
    ("Al-Latif", "The Subtle One"),
    ("Al-Khabir", "The All-Aware"),
    ("Al-Halim", "The Forbearing"),
    ("Al-Azim", "The Magnificent"),
    ("Al-Ghafur", "The All-Forgiving"),
    ("Ash-Shakur", "The Appreciative"),
    ("Al-Ali", "The Most High"),
    ("Al-Kabir", "The Greatest"),
    ("Al-Hafiz", "The Preserver"),
    ("Al-Muqit", "The Sustainer"),
    ("Al-Hasib", "The Reckoner"),
    ("Al-Jalil", "The Majestic"),
    ("Al-Karim", "The Generous"),
    ("Ar-Raqib", "The Watchful"),
    ("Al-Mujib", "The Responsive"),
    ("Al-Wasi", "The All-Encompassing"),
    ("Al-Hakim", "The All-Wise"),
    ("Al-Wadud", "The Most Loving"),
    ("Al-Majeed", "The Most Glorious"),
    ("Al-Ba'ith", "The Resurrector"),
    ("Ash-Shahid", "The Witness"),
    ("Al-Haqq", "The Truth"),
    ("Al-Wakil", "The Trustee"),
    ("Al-Qawiyy", "The Strong"),
    ("Al-Matin", "The Firm"),
    ("Al-Waliyy", "The Protecting Friend"),
    ("Al-Hamid", "The Praiseworthy"),
    ("Al-Muhsi", "The Counter"),
    ("Al-Mubdi", "The Originator"),
    ("Al-Mu'id", "The Restorer"),
    ("Al-Muhyi", "The Giver of Life"),
    ("Al-Mumit", "The Bringer of Death"),
    ("Al-Hayy", "The Ever-Living"),
    ("Al-Qayyum", "The Self-Subsisting"),
    ("Al-Wajid", "The Perceiver"),
    ("Al-Maajid", "The Illustrious"),
    ("Al-Wahid", "The One"),
    ("As-Samad", "The Eternal"),
    ("Al-Qadir", "The Capable"),
    ("Al-Muqtadir", "The Powerful"),
    ("Al-Muqaddim", "The Expediter"),
    ("Al-Mu'akhkhir", "The Delayer"),
    ("Al-Awwal", "The First"),
    ("Al-Akhir", "The Last"),
    ("Az-Zahir", "The Manifest"),
    ("Al-Batin", "The Hidden"),
    ("Al-Wali", "The Governor"),
    ("Al-Muta'ali", "The Most Exalted"),
    ("Al-Barr", "The Source of Goodness"),
    ("At-Tawwab", "The Acceptor of Repentance"),
    ("Al-Muntaqim", "The Avenger"),
    ("Al-Afuww", "The Pardoner"),
    ("Ar-Ra'uf", "The Most Kind"),
    ("Malik-ul-Mulk", "Master of the Kingdom"),
    ("Dhul-Jalali wal-Ikram", "Lord of Majesty and Honour"),
    ("Al-Muqsit", "The Equitable"),
    ("Al-Jami", "The Gatherer"),
    ("Al-Ghaniyy", "The Self-Sufficient"),
    ("Al-Mughni", "The Enricher"),
    ("Al-Mani", "The Preventer"),
    ("Ad-Darr", "The Distresser"),
    ("An-Nafi", "The Benefactor"),
    ("An-Nur", "The Light"),
    ("Al-Hadi", "The Guide"),
    ("Al-Badi", "The Originator"),
    ("Al-Baqi", "The Everlasting"),
    ("Al-Warith", "The Inheritor"),
    ("Ar-Rashid", "The Guide to the Right Path"),
    ("As-Sabur", "The Patient"),
    ("Allah", "God"),
]


def _normalise_name(text: str) -> str:
    """'al-Majeed', 'Al Majeed', 'majeed' -> 'majeed' for loose matching."""
    cleaned = re.sub(r"[^a-z]", "", str(text or "").lower())
    if cleaned.startswith("al"):
        cleaned = cleaned[2:]
    if cleaned.startswith("ar"):
        cleaned = cleaned[2:]
    if cleaned.startswith("as"):
        cleaned = cleaned[2:]
    if cleaned.startswith("an"):
        cleaned = cleaned[2:]
    if cleaned.startswith("ad"):
        cleaned = cleaned[2:]
    if cleaned.startswith("az"):
        cleaned = cleaned[2:]
    if cleaned.startswith("ash"):
        cleaned = cleaned[3:]
    if cleaned.startswith("dhul"):
        cleaned = cleaned[4:]
    return cleaned


def new_names() -> dict:
    """{"pending": None | {"number", "name", "meaning", "reflections": {...}},
    "learned": [...]}. One Name at a time, in order, no bulk dump."""
    return {"pending": None, "learned": []}


def next_name(state: dict) -> dict | None:
    """Today's Name: the next one in order, or None when all 99 are learned."""
    learned = state.get("learned", [])
    if len(learned) >= len(ALLAH_NAMES):
        return None
    number = len(learned) + 1
    name, meaning = ALLAH_NAMES[number - 1]
    return {"number": number, "name": name, "meaning": meaning, "reflections": {}}


def start_name(state: dict) -> dict | None:
    """Begin today's Name. Returns the pending Name, or None when all
    99 are learned. Calling it again returns the same pending Name."""
    pending = state.get("pending")
    if pending:
        return pending
    nxt = next_name(state)
    if nxt is None:
        return None
    state["pending"] = nxt
    return nxt


def add_name_reflection(
    state: dict,
    user_id: int,
    user_name: str,
    name: str,
    reflection: str,
    created_iso: str,
) -> tuple[str, dict | None]:
    """Save one person's reflection on today's Name.

    Returns ("ok", completed_entry | None), ("no_name", None) when no
    Name is open, ("wrong_name", None) when the Name given is not
    today's, ("empty", None) for a blank reflection, and ("already",
    None) when that person already reflected. When the second
    person's reflection lands, the Name is marked learned and the
    completed entry is returned.
    """
    pending = state.get("pending")
    if not pending:
        return "no_name", None
    if _normalise_name(name) != _normalise_name(pending.get("name", "")):
        return "wrong_name", None
    reflection = (reflection or "").strip()
    if not reflection:
        return "empty", None
    reflections = pending.setdefault("reflections", {})
    key = str(int(user_id))
    if key in reflections:
        return "already", None
    reflections[key] = {
        "user_id": int(user_id),
        "user_name": user_name or "unknown",
        "reflection": reflection,
        "created_at": created_iso or "",
    }
    if len(reflections) < 2:
        return "ok", None
    entry = {
        "number": pending.get("number"),
        "name": pending.get("name"),
        "meaning": pending.get("meaning"),
        "date": (created_iso or "")[:10],
        "reflections": [reflections[k] for k in sorted(reflections)],
    }
    state.setdefault("learned", []).append(entry)
    state["pending"] = None
    return "ok", entry


def format_name_entry(entry: dict) -> str:
    head = f"{entry.get('number')}. {entry.get('name')} — {entry.get('meaning')}"
    lines = [head]
    for item in entry.get("reflections", []):
        text = item.get("reflection", "")
        text = text if len(text) <= 100 else text[:97] + "..."
        lines.append(f"  {item.get('user_name', 'unknown')}: “{text}”")
    return "\n".join(lines)


# ---------------------------------------------------------------- nikah deen prep (every 2 weeks)

NIKAH_PREP_DAYS = 14


def new_nikahprep() -> dict:
    """{"active": None | {"goal", "set_by_id", "set_by_name",
    "start_date", "end_date", "done_by": [user_ids], "created_at"},
    "history": [...]}."""
    return {"active": None, "history": []}


def _date_from_iso(text: str) -> date | None:
    try:
        return date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def refresh_nikahprep(state: dict, today_iso: str) -> None:
    """Move an expired active goal to history as not completed, so a
    new goal can be set. A goal is live through its end date."""
    active = state.get("active")
    if not active:
        return
    today = _date_from_iso(today_iso)
    end = _date_from_iso(active.get("end_date") or "")
    if today is None or end is None:
        return
    if today > end:
        entry = dict(active)
        entry["completed"] = False
        entry["done_by_names"] = entry.pop("done_by_names", [])
        state.setdefault("history", []).append(entry)
        state["active"] = None


def set_nikahprep_goal(
    state: dict,
    user_id: int,
    user_name: str,
    goal: str,
    today_iso: str,
) -> tuple[str, dict | None]:
    """Set one deen goal for the next 14 days.

    Returns ("ok", goal_entry), ("empty", None) for a blank goal, and
    ("active", existing_entry) while a goal is still running — a new
    one cannot be set until the 14 days are up or it is cancelled.
    """
    refresh_nikahprep(state, today_iso)
    if state.get("active"):
        return "active", state["active"]
    goal = (goal or "").strip()
    if not goal:
        return "empty", None
    start = _date_from_iso(today_iso) or date.today()
    end = start + timedelta(days=NIKAH_PREP_DAYS)
    entry = {
        "goal": goal,
        "set_by_id": int(user_id),
        "set_by_name": user_name or "unknown",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "done_by": [],
        "done_by_names": [],
        "created_at": today_iso or "",
    }
    state["active"] = entry
    return "ok", entry


def nikahprep_days_left(active: dict, today_iso: str) -> int | None:
    """Days left including today. None when the dates are unusable."""
    today = _date_from_iso(today_iso)
    end = _date_from_iso(active.get("end_date") or "")
    if today is None or end is None:
        return None
    return max(0, (end - today).days)


def mark_nikahprep_done(
    state: dict,
    user_id: int,
    user_name: str,
    today_iso: str,
) -> tuple[str, dict | None]:
    """Mark your part of the goal done. Returns ("ok", completed_entry
    | None), ("none", None) when no goal is running, ("expired", None)
    when the 14 days are already up, and ("already", None) when you
    already marked it. When both people marked it done, the goal is
    saved to history as completed and the completed entry returns."""
    refresh_nikahprep(state, today_iso)
    active = state.get("active")
    if not active:
        return "none", None
    today = _date_from_iso(today_iso)
    end = _date_from_iso(active.get("end_date") or "")
    if today is not None and end is not None and today > end:
        return "expired", None
    done_by = active.setdefault("done_by", [])
    if int(user_id) in [int(i) for i in done_by]:
        return "already", None
    done_by.append(int(user_id))
    active.setdefault("done_by_names", []).append(user_name or "unknown")
    if len(done_by) < 2:
        return "ok", None
    entry = dict(active)
    entry["completed"] = True
    entry["completed_at"] = today_iso or ""
    state.setdefault("history", []).append(entry)
    state["active"] = None
    return "ok", entry


def cancel_nikahprep(state: dict) -> bool:
    """Cancel the running goal. False when none is running."""
    if not state.get("active"):
        return False
    state["active"] = None
    return True


# ---------------------------------------------------------------- surah challenge

def new_surah() -> dict:
    """{"active": None | {"surah", "started_by_id", "started_by_name",
    "progress": {user_id: {"user_id", "user_name", "verses"}},
    "done_by": [user_ids], "done_by_names": [...], "started_at"},
    "history": [...]}."""
    return {"active": None, "history": []}


def start_surah_challenge(
    state: dict,
    user_id: int,
    user_name: str,
    surah: str,
    created_iso: str,
) -> tuple[str, dict | None]:
    """Start a challenge to memorise a surah together. Surah names
    are free text — nothing is hard-coded. Returns ("ok", entry),
    ("empty", None) for a blank name, and ("active", existing) while
    a challenge is already running."""
    if state.get("active"):
        return "active", state["active"]
    surah = (surah or "").strip()
    if not surah:
        return "empty", None
    entry = {
        "surah": surah,
        "started_by_id": int(user_id),
        "started_by_name": user_name or "unknown",
        "progress": {},
        "done_by": [],
        "done_by_names": [],
        "started_at": created_iso or "",
    }
    state["active"] = entry
    return "ok", entry


def update_surah_progress(
    state: dict,
    user_id: int,
    user_name: str,
    verses: int,
) -> tuple[str, int | None]:
    """Set how many verses you learned. Returns ("ok", verses),
    ("none", None) when no challenge is running, and ("bad", None)
    when the number is not a whole number of 0 or more."""
    active = state.get("active")
    if not active:
        return "none", None
    if isinstance(verses, bool) or not isinstance(verses, int) or verses < 0:
        return "bad", None
    progress = active.setdefault("progress", {})
    progress[str(int(user_id))] = {
        "user_id": int(user_id),
        "user_name": user_name or "unknown",
        "verses": verses,
    }
    return "ok", verses


def mark_surah_done(
    state: dict,
    user_id: int,
    user_name: str,
    completed_iso: str,
) -> tuple[str, dict | None]:
    """Mark the surah memorised for you. Returns ("ok", completed_entry
    | None), ("none", None) when no challenge is running, and
    ("already", None) when you already marked it. When both people
    marked it done, the challenge is saved to history and returned."""
    active = state.get("active")
    if not active:
        return "none", None
    done_by = active.setdefault("done_by", [])
    if int(user_id) in [int(i) for i in done_by]:
        return "already", None
    done_by.append(int(user_id))
    active.setdefault("done_by_names", []).append(user_name or "unknown")
    if len(done_by) < 2:
        return "ok", None
    entry = dict(active)
    entry["completed"] = True
    entry["completed_at"] = completed_iso or ""
    state.setdefault("history", []).append(entry)
    state["active"] = None
    return "ok", entry


def format_surah_challenge(entry: dict) -> str:
    head = f"{entry.get('surah', '')}"
    if entry.get("started_at"):
        head += f" — started {(entry.get('started_at') or '')[:10]}"
    lines = [head]
    for item in (entry.get("progress") or {}).values():
        lines.append(f"  {item.get('user_name', 'unknown')}: {item.get('verses', 0)} verses")
    done = entry.get("done_by_names") or []
    if done:
        lines.append(f"  Memorised by: {', '.join(done)}")
    return "\n".join(lines)


# ---------------------------------------------------------------- stats

def backup_stats(
    memories: list,
    notes: list,
    letters: list,
    love_notes: list | None = None,
    date_history: list | None = None,
    movie_history: list | None = None,
    cook_history: list | None = None,
    reading_history: list | None = None,
    future_home: list | None = None,
    pets: list | None = None,
    sunset_days: dict | None = None,
    verse_pairs: int = 0,
    duas: list | None = None,
    outfit_days: dict | None = None,
    pray_times: list | None = None,
    adhan_users: int = 0,
    dua_list: list | None = None,
    names_learned: int = 0,
    nikahprep_done: int = 0,
    surah_done: int = 0,
    quran_bookmarks: int = 0,
) -> dict:
    sealed = sum(1 for letter in letters if letter.get("sealed"))
    return {
        "photos": len(memories),
        "months": len(group_by_month(memories)),
        "journal_notes": len(notes),
        "letters": len(letters),
        "letters_sealed": sealed,
        "letters_opened": len(letters) - sealed,
        "love_notes": len(love_notes or []),
        "date_nights_picked": len(date_history or []),
        "movies_picked": len(movie_history or []),
        "dishes_picked": len(cook_history or []),
        "reading_sessions": len(reading_history or []),
        "future_home_photos": len(future_home or []),
        "pet_photos": len(pets or []),
        "sunset_days": len(sunset_days or {}),
        "verse_pairs": verse_pairs,
        "duas": len(duas or []),
        "duas_sealed": sum(1 for d in (duas or []) if d.get("sealed")),
        "outfit_days": len(outfit_days or {}),
        "pray_times": len(pray_times or []),
        "adhan_users": adhan_users,
        "dua_list": len(dua_list or []),
        "dua_list_answered": sum(1 for d in (dua_list or []) if d.get("answered")),
        "names_learned": names_learned,
        "nikahprep_done": nikahprep_done,
        "surah_done": surah_done,
        "quran_bookmarks": quran_bookmarks,
    }


# ---------------------------------------------------------------- Quran (Quran.com API v4)
#
# Everything from quran.com comes from the official Quran.com API v4
# (api.quran.com, no key needed for the public endpoints) and is
# fetched ON DEMAND — the bot never embeds the Quran text itself.
# The one exception is surah metadata (names, verse counts, where
# each surah was revealed): that is the chapter list from
# /chapters, copied here so the bot can resolve a surah name and
# check an ayah number without a network call. It is metadata, not
# Quran text. The sums check out: 114 surahs, 6236 verses.
#
# Verified live against the API on 2026-12-02:
#   GET /chapters — 114 chapters with id, name_simple, name_arabic,
#     verses_count, revelation_place, pages, translated_name.
#   GET /verses/by_key/{key}?translations=20,57&audio=1&fields=text_uthmani
#     — text_uthmani, juz/page/hizb/ruku, audio.url (relative, e.g.
#     "AbdulBaset/Mujawwad/mp3/002152.mp3"), translations 20 (Saheeh
#     International) and 57 (transliteration).
#   GET /verses/by_chapter/{n}, /verses/by_juz/{n}, /verses/by_page/{n}
#     — verse lists with a pagination object (per_page, current_page,
#     next_page, total_pages, total_records).
#   GET /verses/random — one random verse, same shape as by_key.
#   GET /verses/by_key/{key}?words=true&word_fields=text_uthmani,
#     transliteration,translation — word-by-word, one entry per word
#     with its own translation, transliteration and audio_url.
#   GET /search?q=&size=&language=en — results with verse_key, Arabic
#     text, and translations (matches wrapped in *...*).
#   GET /chapters/{id}/info — short_text plus a long markdown text
#     (name, period of revelation, subject and theme).
#   GET /resources/translations — resource 20 Saheeh International,
#     22 Yusuf Ali, 19 Pickthall, 85 Abdel Haleem, 84 T. Usmani,
#     203 Al-Hilali & Khan, 57 Transliteration, and 100+ more.
#   GET /resources/tafsirs — English: 169 Ibn Kathir (Abridged),
#     168 Ma'arif al-Qur'an, 817 Tazkirul Quran; Arabic: 14 Ibn
#     Kathir, 15 Tabari, 90 Qurtubi, 91 Sa'di, 16 Muyassar.
#   GET /resources/recitations — 12 reciters (AbdulBaset Mujawwad
#     and Murattal, Sudais, Shatri, Hani ar-Rifai, Husary, Mishari
#     al-'Afasy, Minshawi Mujawwad and Murattal, Shuraym, Tablawi,
#     Husary Muallim).
#
# NOT verified live from here (the page fetcher was denied, 503):
#   the tafsir text itself. The docs say to pass tafsirs=<id> on a
#   verse request and read verse.tafsirs[].text; the parser below
#   accepts that shape, the old {"tafsir": {"text": ...}} shape, and
#   a top-level {"tafsirs": [...]} shape, and falls back to a
#   quran.com link when no text comes back. First live fetch happens
#   on Railway; a failed fetch never invents tafsir text.

QURAN_API_BASE = "https://api.quran.com/api/v4"
QURAN_AUDIO_BASE = "https://verses.quran.com/"
QURAN_SITE_URL = "https://quran.com"
QURAN_TRANSLITERATION_ID = 57
QURAN_CACHE_MAX_ENTRIES = 200
QURAN_BOOKMARK_MAX = 30

# English translations the bot offers. Quran.com has 100+ in many
# languages; these are the English ones. 20 is the default.
QURAN_TRANSLATIONS_EN = {
    20: "Saheeh International",
    22: "A. Yusuf Ali",
    19: "M. Pickthall",
    85: "M.A.S. Abdel Haleem",
    84: "T. Usmani",
    203: "Al-Hilali & Khan",
}

# Tafsirs the bot offers: (display name, quran.com slug).
QURAN_TAFSIRS = {
    169: ("Ibn Kathir (Abridged)", "en-tafisr-ibn-kathir"),
    168: ("Ma'arif al-Qur'an", "en-tafsir-maarif-ul-quran"),
}

# Reciters from /resources/recitations, by API id.
QURAN_RECITERS = {
    1: "AbdulBaset AbdulSamad (Mujawwad)",
    2: "AbdulBaset AbdulSamad (Murattal)",
    3: "Abdur-Rahman as-Sudais",
    4: "Abu Bakr al-Shatri",
    5: "Hani ar-Rifai",
    6: "Mahmoud Khalil Al-Husary",
    7: "Mishari Rashid al-'Afasy",
    8: "Mohamed Siddiq al-Minshawi (Mujawwad)",
    9: "Mohamed Siddiq al-Minshawi (Murattal)",
    10: "Sa'ud ash-Shuraym",
    11: "Mohamed al-Tablawi",
    12: "Mahmoud Khalil Al-Husary (Muallim)",
}

# (id, name_simple, name_arabic, verses_count, revelation_place,
#  translated_name) — the /chapters list from Quran.com.
_SURAH_ROWS = [
    (1, "Al-Fatihah", "الفاتحة", 7, "makkah", "The Opener"),
    (2, "Al-Baqarah", "البقرة", 286, "madinah", "The Cow"),
    (3, "Ali 'Imran", "آل عمران", 200, "madinah", "Family of Imran"),
    (4, "An-Nisa", "النساء", 176, "madinah", "The Women"),
    (5, "Al-Ma'idah", "المائدة", 120, "madinah", "The Table Spread"),
    (6, "Al-An'am", "الأنعام", 165, "makkah", "The Cattle"),
    (7, "Al-A'raf", "الأعراف", 206, "makkah", "The Heights"),
    (8, "Al-Anfal", "الأنفال", 75, "madinah", "The Spoils of War"),
    (9, "At-Tawbah", "التوبة", 129, "madinah", "The Repentance"),
    (10, "Yunus", "يونس", 109, "makkah", "Jonah"),
    (11, "Hud", "هود", 123, "makkah", "Hud"),
    (12, "Yusuf", "يوسف", 111, "makkah", "Joseph"),
    (13, "Ar-Ra'd", "الرعد", 43, "madinah", "The Thunder"),
    (14, "Ibrahim", "ابراهيم", 52, "makkah", "Abraham"),
    (15, "Al-Hijr", "الحجر", 99, "makkah", "The Rocky Tract"),
    (16, "An-Nahl", "النحل", 128, "makkah", "The Bee"),
    (17, "Al-Isra", "الإسراء", 111, "makkah", "The Night Journey"),
    (18, "Al-Kahf", "الكهف", 110, "makkah", "The Cave"),
    (19, "Maryam", "مريم", 98, "makkah", "Mary"),
    (20, "Taha", "طه", 135, "makkah", "Ta-Ha"),
    (21, "Al-Anbya", "الأنبياء", 112, "makkah", "The Prophets"),
    (22, "Al-Hajj", "الحج", 78, "madinah", "The Pilgrimage"),
    (23, "Al-Mu'minun", "المؤمنون", 118, "makkah", "The Believers"),
    (24, "An-Nur", "النور", 64, "madinah", "The Light"),
    (25, "Al-Furqan", "الفرقان", 77, "makkah", "The Criterion"),
    (26, "Ash-Shu'ara", "الشعراء", 227, "makkah", "The Poets"),
    (27, "An-Naml", "النمل", 93, "makkah", "The Ant"),
    (28, "Al-Qasas", "القصص", 88, "makkah", "The Stories"),
    (29, "Al-'Ankabut", "العنكبوت", 69, "makkah", "The Spider"),
    (30, "Ar-Rum", "الروم", 60, "makkah", "The Romans"),
    (31, "Luqman", "لقمان", 34, "makkah", "Luqman"),
    (32, "As-Sajdah", "السجدة", 30, "makkah", "The Prostration"),
    (33, "Al-Ahzab", "الأحزاب", 73, "madinah", "The Combined Forces"),
    (34, "Saba", "سبإ", 54, "makkah", "Sheba"),
    (35, "Fatir", "فاطر", 45, "makkah", "Originator"),
    (36, "Ya-Sin", "يس", 83, "makkah", "Ya Sin"),
    (37, "As-Saffat", "الصافات", 182, "makkah", "Those who set the Ranks"),
    (38, "Sad", "ص", 88, "makkah", "The Letter \"Saad\""),
    (39, "Az-Zumar", "الزمر", 75, "makkah", "The Troops"),
    (40, "Ghafir", "غافر", 85, "makkah", "Forgiver"),
    (41, "Fussilat", "فصلت", 54, "makkah", "Explained in Detail"),
    (42, "Ash-Shuraa", "الشورى", 53, "makkah", "The Consultation"),
    (43, "Az-Zukhruf", "الزخرف", 89, "makkah", "The Ornaments of Gold"),
    (44, "Ad-Dukhan", "الدخان", 59, "makkah", "The Smoke"),
    (45, "Al-Jathiyah", "الجاثية", 37, "makkah", "The Crouching"),
    (46, "Al-Ahqaf", "الأحقاف", 35, "makkah", "The Wind-Curved Sandhills"),
    (47, "Muhammad", "محمد", 38, "madinah", "Muhammad"),
    (48, "Al-Fath", "الفتح", 29, "madinah", "The Victory"),
    (49, "Al-Hujurat", "الحجرات", 18, "madinah", "The Rooms"),
    (50, "Qaf", "ق", 45, "makkah", "The Letter \"Qaf\""),
    (51, "Adh-Dhariyat", "الذاريات", 60, "makkah", "The Winnowing Winds"),
    (52, "At-Tur", "الطور", 49, "makkah", "The Mount"),
    (53, "An-Najm", "النجم", 62, "makkah", "The Star"),
    (54, "Al-Qamar", "القمر", 55, "makkah", "The Moon"),
    (55, "Ar-Rahman", "الرحمن", 78, "madinah", "The Beneficent"),
    (56, "Al-Waqi'ah", "الواقعة", 96, "makkah", "The Inevitable"),
    (57, "Al-Hadid", "الحديد", 29, "madinah", "The Iron"),
    (58, "Al-Mujadila", "المجادلة", 22, "madinah", "The Pleading Woman"),
    (59, "Al-Hashr", "الحشر", 24, "madinah", "The Exile"),
    (60, "Al-Mumtahanah", "الممتحنة", 13, "madinah", "She that is to be examined"),
    (61, "As-Saf", "الصف", 14, "madinah", "The Ranks"),
    (62, "Al-Jumu'ah", "الجمعة", 11, "madinah", "The Congregation, Friday"),
    (63, "Al-Munafiqun", "المنافقون", 11, "madinah", "The Hypocrites"),
    (64, "At-Taghabun", "التغابن", 18, "madinah", "The Mutual Disillusion"),
    (65, "At-Talaq", "الطلاق", 12, "madinah", "The Divorce"),
    (66, "At-Tahrim", "التحريم", 12, "madinah", "The Prohibition"),
    (67, "Al-Mulk", "الملك", 30, "makkah", "The Sovereignty"),
    (68, "Al-Qalam", "القلم", 52, "makkah", "The Pen"),
    (69, "Al-Haqqah", "الحاقة", 52, "makkah", "The Reality"),
    (70, "Al-Ma'arij", "المعارج", 44, "makkah", "The Ascending Stairways"),
    (71, "Nuh", "نوح", 28, "makkah", "Noah"),
    (72, "Al-Jinn", "الجن", 28, "makkah", "The Jinn"),
    (73, "Al-Muzzammil", "المزمل", 20, "makkah", "The Enshrouded One"),
    (74, "Al-Muddaththir", "المدثر", 56, "makkah", "The Cloaked One"),
    (75, "Al-Qiyamah", "القيامة", 40, "makkah", "The Resurrection"),
    (76, "Al-Insan", "الانسان", 31, "madinah", "The Man"),
    (77, "Al-Mursalat", "المرسلات", 50, "makkah", "The Emissaries"),
    (78, "An-Naba", "النبإ", 40, "makkah", "The Tidings"),
    (79, "An-Nazi'at", "النازعات", 46, "makkah", "Those who drag forth"),
    (80, "'Abasa", "عبس", 42, "makkah", "He Frowned"),
    (81, "At-Takwir", "التكوير", 29, "makkah", "The Overthrowing"),
    (82, "Al-Infitar", "الإنفطار", 19, "makkah", "The Cleaving"),
    (83, "Al-Mutaffifin", "المطففين", 36, "makkah", "The Defrauding"),
    (84, "Al-Inshiqaq", "الإنشقاق", 25, "makkah", "The Sundering"),
    (85, "Al-Buruj", "البروج", 22, "makkah", "The Mansions of the Stars"),
    (86, "At-Tariq", "الطارق", 17, "makkah", "The Nightcommer"),
    (87, "Al-A'la", "الأعلى", 19, "makkah", "The Most High"),
    (88, "Al-Ghashiyah", "الغاشية", 26, "makkah", "The Overwhelming"),
    (89, "Al-Fajr", "الفجر", 30, "makkah", "The Dawn"),
    (90, "Al-Balad", "البلد", 20, "makkah", "The City"),
    (91, "Ash-Shams", "الشمس", 15, "makkah", "The Sun"),
    (92, "Al-Layl", "الليل", 21, "makkah", "The Night"),
    (93, "Ad-Duhaa", "الضحى", 11, "makkah", "The Morning Hours"),
    (94, "Ash-Sharh", "الشرح", 8, "makkah", "The Relief"),
    (95, "At-Tin", "التين", 8, "makkah", "The Fig"),
    (96, "Al-'Alaq", "العلق", 19, "makkah", "The Clot"),
    (97, "Al-Qadr", "القدر", 5, "makkah", "The Power"),
    (98, "Al-Bayyinah", "البينة", 8, "madinah", "The Clear Proof"),
    (99, "Az-Zalzalah", "الزلزلة", 8, "madinah", "The Earthquake"),
    (100, "Al-'Adiyat", "العاديات", 11, "makkah", "The Courser"),
    (101, "Al-Qari'ah", "القارعة", 11, "makkah", "The Calamity"),
    (102, "At-Takathur", "التكاثر", 8, "makkah", "The Rivalry in world increase"),
    (103, "Al-'Asr", "العصر", 3, "makkah", "The Declining Day"),
    (104, "Al-Humazah", "الهمزة", 9, "makkah", "The Traducer"),
    (105, "Al-Fil", "الفيل", 5, "makkah", "The Elephant"),
    (106, "Quraysh", "قريش", 4, "makkah", "Quraysh"),
    (107, "Al-Ma'un", "الماعون", 7, "makkah", "The Small kindnesses"),
    (108, "Al-Kawthar", "الكوثر", 3, "makkah", "The Abundance"),
    (109, "Al-Kafirun", "الكافرون", 6, "makkah", "The Disbelievers"),
    (110, "An-Nasr", "النصر", 3, "madinah", "The Divine Support"),
    (111, "Al-Masad", "المسد", 5, "makkah", "The Palm Fiber"),
    (112, "Al-Ikhlas", "الإخلاص", 4, "makkah", "The Sincerity"),
    (113, "Al-Falaq", "الفلق", 5, "makkah", "The Daybreak"),
    (114, "An-Nas", "الناس", 6, "makkah", "Mankind"),
]

SURAH_INFO = [
    {
        "id": row[0],
        "name_simple": row[1],
        "name_arabic": row[2],
        "verses_count": row[3],
        "revelation_place": row[4],
        "translated_name": row[5],
    }
    for row in _SURAH_ROWS
]

QURAN_TOTAL_VERSES = sum(row["verses_count"] for row in SURAH_INFO)
QURAN_TOTAL_PAGES = 604


def _normalise_surah_name(text: str | None) -> str:
    """'Surah Al-Baqarah' / 'baqarah' / 'The Cow' -> a comparable key.

    Drops the word 'surah', punctuation, and a leading definite
    article (al-, ash-, at-, an-, ar-, ad-, az-, adh-), so 'Ya-Sin',
    'yasin' and 'Yaseen' all meet — and so do 'Baqarah' and
    'Al-Baqarah'.
    """
    s = (text or "").strip().lower()
    s = s.replace("surah", " ")
    s = re.sub(r"[^a-z ]", " ", s)
    parts = [p for p in s.split() if p]
    if len(parts) > 1 and parts[0] in ("al", "ash", "at", "an", "ar", "ad", "az", "adh"):
        parts = parts[1:]
    return "".join(parts)


def quran_chapter_by_number(number: int | None) -> dict | None:
    if number is None:
        return None
    try:
        number = int(number)
    except (TypeError, ValueError):
        return None
    for row in SURAH_INFO:
        if row["id"] == number:
            return row
    return None


def quran_chapter_by_name(text: str | None) -> dict | None:
    """'36', 'surah 36', 'Ya-Sin', 'yasin', 'baqarah', 'The Cow' -> the row."""
    if not text:
        return None
    raw = str(text).strip()
    m = re.search(r"(\d{1,3})\s*$", raw)
    if m:
        row = quran_chapter_by_number(int(m.group(1)))
        if row is not None:
            return row
    norm = _normalise_surah_name(raw)
    if not norm:
        return None
    for row in SURAH_INFO:
        if _normalise_surah_name(row["name_simple"]) == norm:
            return row
    for row in SURAH_INFO:
        if _normalise_surah_name(row["translated_name"]) == norm:
            return row
    return None


def quran_validate_ref(text: str | None) -> tuple[str | None, str | None]:
    """'2:152' -> ('2:152', None). Bad input -> (None, plain error).

    Checks the surah exists and the ayah is inside that surah,
    using the verse counts from Quran.com's chapter list.
    """
    key = parse_verse_reference(text)
    if key is None:
        return None, "Use a reference like 2:152."
    surah, ayah = (int(x) for x in key.split(":"))
    row = quran_chapter_by_number(surah)
    if row is not None and ayah > row["verses_count"]:
        return None, f"Surah {row['name_simple']} has {row['verses_count']} verses."
    return key, None


def quran_key_to_index(key: str) -> int | None:
    """'2:152' -> its 0-based position in the whole Quran (0..6235)."""
    try:
        surah, ayah = (int(x) for x in key.split(":"))
    except (ValueError, AttributeError):
        return None
    total = 0
    for row in SURAH_INFO:
        if row["id"] < surah:
            total += row["verses_count"]
        elif row["id"] == surah:
            if 1 <= ayah <= row["verses_count"]:
                return total + ayah - 1
            return None
    return None


def quran_index_to_key(index: int | None) -> str | None:
    """0-based position in the whole Quran -> '2:152'."""
    if index is None:
        return None
    try:
        index = int(index)
    except (TypeError, ValueError):
        return None
    if not (0 <= index < QURAN_TOTAL_VERSES):
        return None
    total = 0
    for row in SURAH_INFO:
        if index < total + row["verses_count"]:
            return f"{row['id']}:{index - total + 1}"
        total += row["verses_count"]
    return None


def quran_daily_key(date_iso: str | None) -> str | None:
    """The verse of the day: deterministic from the date, so both of
    you get the same verse all day, and a different one tomorrow."""
    try:
        ordinal = date.fromisoformat((date_iso or "")[:10]).toordinal()
    except ValueError:
        ordinal = date.today().toordinal()
    return quran_index_to_key(ordinal % QURAN_TOTAL_VERSES)


def quran_random_key(rng=None) -> str | None:
    rng = rng or random
    return quran_index_to_key(rng.randrange(QURAN_TOTAL_VERSES))


_SUP_RE = re.compile(r"<sup[^>]*>.*?</sup>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(text: str | None) -> str:
    """Strip tags from API text. Footnote markers (<sup>1</sup> in
    translations, links in tafsir) are removed, not shown."""
    s = (text or "")
    s = _SUP_RE.sub("", s)
    s = _TAG_RE.sub("", s)
    s = html.unescape(s)
    return s


def clean_translation(text: str | None) -> str:
    """HTML-free, single-spaced translation text."""
    return re.sub(r"\s+", " ", strip_html(text)).strip()


def truncate_text(text: str | None, limit: int = 1500) -> str:
    """Cut at a word boundary with an ellipsis, or return as-is."""
    s = (text or "").strip()
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].strip()
    return cut + "…"


def quran_audio_url(relative: str | None) -> str | None:
    """The API returns a relative audio path; make it a full link."""
    if not relative:
        return None
    relative = str(relative).strip()
    if relative.startswith("http://") or relative.startswith("https://"):
        return relative
    return QURAN_AUDIO_BASE + relative.lstrip("/")


def quran_verse_url(key: str) -> str:
    """'2:152' -> the ayah's page on quran.com (verified live)."""
    parts = str(key).split(":")
    if len(parts) == 2:
        return f"{QURAN_SITE_URL}/{parts[0]}/{parts[1]}"
    return f"{QURAN_SITE_URL}/{key}"


def quran_chapter_url(number: int) -> str:
    return f"{QURAN_SITE_URL}/{number}"


def quran_tafsir_url(key: str, tafsir_id: int = 169) -> str:
    slug = QURAN_TAFSIRS.get(tafsir_id, ("", "en-tafisr-ibn-kathir"))[1]
    parts = str(key).split(":")
    if len(parts) == 2:
        return f"{QURAN_SITE_URL}/{parts[0]}/{parts[1]}/tafsirs/{slug}"
    return f"{QURAN_SITE_URL}/{key}/tafsirs/{slug}"


def parse_quran_verse(payload: dict | None, translation_id: int = 20) -> dict | None:
    """One verse from a by_key / random response.

    Accepts {"verse": {...}} or the verse dict itself. Returns
    Arabic, transliteration (resource 57), the chosen translation
    (falling back to the first non-transliteration one), juz, page,
    hizb and a full audio link — or None when the shape is wrong.
    """
    if not isinstance(payload, dict):
        return None
    verse = payload.get("verse")
    if not isinstance(verse, dict):
        verse = payload
    key = verse.get("verse_key")
    if not isinstance(key, str) or ":" not in key:
        return None
    translation = ""
    transliteration = ""
    for tr in verse.get("translations") or []:
        if not isinstance(tr, dict):
            continue
        if tr.get("resource_id") == QURAN_TRANSLITERATION_ID:
            transliteration = clean_translation(tr.get("text") or "")
        elif tr.get("resource_id") == translation_id:
            translation = clean_translation(tr.get("text") or "")
    if not translation:
        for tr in verse.get("translations") or []:
            if isinstance(tr, dict) and tr.get("resource_id") != QURAN_TRANSLITERATION_ID and tr.get("text"):
                translation = clean_translation(tr.get("text"))
                break
    audio = verse.get("audio")
    audio_url = quran_audio_url(audio.get("url")) if isinstance(audio, dict) else None
    try:
        surah, ayah = (int(x) for x in key.split(":"))
    except ValueError:
        return None
    return {
        "key": key,
        "surah": surah,
        "ayah": ayah,
        "arabic": (verse.get("text_uthmani") or "").strip(),
        "transliteration": transliteration,
        "translation": translation,
        "juz": verse.get("juz_number"),
        "page": verse.get("page_number"),
        "hizb": verse.get("hizb_number"),
        "audio_url": audio_url,
    }


def parse_quran_verse_words(payload: dict | None) -> list:
    """Word-by-word for one verse: [{arabic, transliteration,
    translation, audio_url}]. Skips the end marker (the ayah number)."""
    if not isinstance(payload, dict):
        return []
    verse = payload.get("verse")
    if not isinstance(verse, dict):
        return []
    words = []
    for w in verse.get("words") or []:
        if not isinstance(w, dict) or w.get("char_type_name") != "word":
            continue
        tr = w.get("translation") or {}
        tl = w.get("transliteration") or {}
        words.append({
            "arabic": (w.get("text_uthmani") or w.get("text") or "").strip(),
            "transliteration": (tl.get("text") or "").strip(),
            "translation": (tr.get("text") or "").strip(),
            "audio_url": quran_audio_url(w.get("audio_url")),
        })
    return words


def parse_quran_verses(payload: dict | None, translation_id: int = 20) -> tuple[list, dict | None]:
    """A verse list (by_chapter / by_juz / by_page) -> (verses, pagination)."""
    if not isinstance(payload, dict):
        return [], None
    verses = []
    for item in payload.get("verses") or []:
        parsed = parse_quran_verse(item, translation_id)
        if parsed is not None:
            verses.append(parsed)
    pagination = payload.get("pagination")
    return verses, pagination if isinstance(pagination, dict) else None


def parse_quran_search(payload: dict | None) -> tuple[list, int]:
    """A /search response -> ([{key, arabic, translation,
    translation_name}], total_results). Search wraps matches in
    *...*, which is stripped."""
    if not isinstance(payload, dict):
        return [], 0
    search = payload.get("search") or {}
    results = []
    for item in search.get("results") or []:
        if not isinstance(item, dict):
            continue
        text = ""
        name = ""
        for tr in item.get("translations") or []:
            if isinstance(tr, dict) and tr.get("text"):
                text = str(tr.get("text") or "").replace("*", "")
                name = tr.get("name") or ""
                break
        results.append({
            "key": item.get("verse_key") or "",
            "arabic": (item.get("text") or "").strip(),
            "translation": clean_translation(text),
            "translation_name": name,
        })
    total = search.get("total_results")
    return results, int(total) if isinstance(total, int) else len(results)


def parse_quran_chapter_info(payload: dict | None) -> dict | None:
    """A /chapters/{id}/info response -> {id, short_text, text, source}.

    The long text is markdown (## headings); headings become plain
    lines so it reads cleanly in Discord.
    """
    if not isinstance(payload, dict):
        return None
    info = payload.get("chapter_info")
    if not isinstance(info, dict):
        return None
    lines = []
    for line in str(info.get("text") or "").splitlines():
        line = line.strip()
        if line.startswith("##"):
            line = line.lstrip("#").strip()
        if line:
            lines.append(line)
    return {
        "id": info.get("chapter_id") or info.get("id"),
        "short_text": (info.get("short_text") or "").strip(),
        "text": "\n".join(lines),
        "source": info.get("source") or "",
    }


def parse_quran_tafsir(payload: dict | None, tafsir_id: int = 169) -> str | None:
    """Tafsir text for one ayah, from any of the shapes the API
    returns: {"tafsir": {"text": ...}}, {"verse": {"tafsirs":
    [{resource_id, text}]} (the tafsirs= param on a verse request),
    or a top-level {"tafsirs": [...]}. HTML is stripped and the
    text is cut to 1500 characters. None when no text came back."""
    if not isinstance(payload, dict):
        return None
    candidates = []
    tafsir = payload.get("tafsir")
    if isinstance(tafsir, dict) and tafsir.get("text"):
        candidates.append(tafsir)
    verse = payload.get("verse")
    if isinstance(verse, dict):
        for item in verse.get("tafsirs") or []:
            if isinstance(item, dict) and item.get("text"):
                candidates.append(item)
    for item in payload.get("tafsirs") or []:
        if isinstance(item, dict) and item.get("text"):
            candidates.append(item)
    chosen = None
    for item in candidates:
        if item.get("resource_id") == tafsir_id:
            chosen = item
            break
    if chosen is None and candidates:
        chosen = candidates[0]
    if chosen is None:
        return None
    text = clean_translation(chosen.get("text") or "")
    return truncate_text(text, 1500) if text else None


def format_quran_verse(verse: dict, translation_name: str = "") -> str:
    """Arabic, then transliteration, then translation — one verse."""
    lines = []
    if verse.get("arabic"):
        lines.append(verse["arabic"])
    if verse.get("transliteration"):
        lines.append(verse["transliteration"])
    if verse.get("translation"):
        lines.append(verse["translation"])
    return "\n".join(lines)


def format_quran_verse_list(verses: list, limit: int = 1900) -> tuple[str, int]:
    """Several verses, each headed by its key. Stops before the
    Discord embed limit and reports how many fit."""
    parts = []
    total = 0
    for verse in verses:
        block = f"{verse['key']}\n{format_quran_verse(verse)}"
        if parts and total + len(block) + 2 > limit:
            break
        parts.append(block)
        total += len(block) + 2
    return "\n\n".join(parts), len(parts)


def quran_paginate(total_pages, page) -> tuple[int, int]:
    """Clamp a page number into 1..total_pages."""
    try:
        total_pages = int(total_pages or 1)
    except (TypeError, ValueError):
        total_pages = 1
    total_pages = max(1, total_pages)
    try:
        page = int(page or 1)
    except (TypeError, ValueError):
        page = 1
    return max(1, min(page, total_pages)), total_pages


def quran_translation_id(value) -> int | None:
    """'sahih', 'Saheeh International', 20 -> 20. None when unknown."""
    if isinstance(value, int):
        return value if value in QURAN_TRANSLATIONS_EN else None
    text = str(value or "").strip().lower()
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    aliases = {
        "sahih": 20,
        "sahih international": 20,
        "saheeh": 20,
        "saheeh international": 20,
        "yusuf ali": 22,
        "yusufali": 22,
        "pickthall": 19,
        "haleem": 85,
        "abdel haleem": 85,
        "usmani": 84,
        "taqi usmani": 84,
        "hilali": 203,
        "hilali khan": 203,
    }
    if text in aliases:
        return aliases[text]
    for tid, name in QURAN_TRANSLATIONS_EN.items():
        if text == str(tid) or text == name.lower():
            return tid
    return None


def quran_reciter_id(value) -> int | None:
    """'afasy', 'Mishari Rashid al-'Afasy', 7 -> 7. None when unknown."""
    if isinstance(value, int):
        return value if value in QURAN_RECITERS else None
    text = str(value or "").strip().lower()
    for rid, name in QURAN_RECITERS.items():
        if text == str(rid) or text in name.lower():
            return rid
    return None


def quran_tafsir_id(value) -> int | None:
    """'ibn-kathir', 'maarif', 169 -> the tafsir id. None when unknown."""
    if isinstance(value, int):
        return value if value in QURAN_TAFSIRS else None
    text = str(value or "").strip().lower()
    text = text.replace(" ", "").replace("-", "").replace("'", "")
    if text in ("ibnkathir", "kathir", "169"):
        return 169
    if text in ("maarif", "maarifalquran", "168"):
        return 168
    return None


def new_quran() -> dict:
    """{"translation_id", "reciter_id", "tafsir_id", "bookmarks": [],
    "plan_start": None}."""
    return {
        "translation_id": 20,
        "reciter_id": 1,
        "tafsir_id": 169,
        "bookmarks": [],
        "plan_start": None,
    }


def set_quran_translation(state: dict, value) -> bool:
    tid = quran_translation_id(value)
    if tid is None:
        return False
    state["translation_id"] = tid
    return True


def set_quran_reciter(state: dict, value) -> bool:
    rid = quran_reciter_id(value)
    if rid is None:
        return False
    state["reciter_id"] = rid
    return True


def set_quran_tafsir(state: dict, value) -> bool:
    tid = quran_tafsir_id(value)
    if tid is None:
        return False
    state["tafsir_id"] = tid
    return True


def add_quran_bookmark(
    state: dict,
    key: str,
    note: str,
    author_id: int,
    author_name: str,
    created_iso: str,
) -> tuple[str, dict | None]:
    """Save a verse to return to. Returns ("ok", entry),
    ("already", None), ("full", None) past 30 bookmarks, or
    ("bad", None) for a bad reference."""
    valid, _error = quran_validate_ref(key)
    if valid is None:
        return "bad", None
    bookmarks = state.setdefault("bookmarks", [])
    for entry in bookmarks:
        if entry.get("key") == valid:
            return "already", None
    if len(bookmarks) >= QURAN_BOOKMARK_MAX:
        return "full", None
    entry = {
        "key": valid,
        "note": (note or "").strip(),
        "author_id": int(author_id),
        "author_name": author_name or "unknown",
        "created_at": created_iso or "",
    }
    bookmarks.append(entry)
    return "ok", entry


def remove_quran_bookmark(state: dict, key: str) -> bool:
    valid, _error = quran_validate_ref(key)
    if valid is None:
        return False
    bookmarks = state.get("bookmarks") or []
    before = len(bookmarks)
    state["bookmarks"] = [b for b in bookmarks if b.get("key") != valid]
    return len(state["bookmarks"]) < before


def format_quran_bookmark(entry: dict) -> str:
    line = f"{entry.get('key', '')} — {entry.get('author_name', 'unknown')}"
    note = entry.get("note") or ""
    if note:
        note = note if len(note) <= 80 else note[:77] + "..."
        line += f": “{note}”"
    return line


def quran_plan_day(state: dict, today_iso: str) -> tuple[int | None, int | None, bool]:
    """Quran in a Month: one juz a day for 30 days from plan_start.
    Returns (day 1..30, juz, finished). (None, None, False) when no
    plan is running, (day, None, True) once the 30 days are done."""
    start = (state.get("plan_start") or "")[:10]
    if not start:
        return None, None, False
    try:
        start_date = date.fromisoformat(start)
        today = date.fromisoformat((today_iso or "")[:10])
    except ValueError:
        return None, None, False
    day = (today - start_date).days + 1
    if day < 1:
        return 1, 1, False
    if day > 30:
        return day, None, True
    return day, day, False


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def quran_cache_get(cache: dict | None, url: str, max_age_hours: float, now_iso: str):
    """A cached API response, or None when it is missing or stale.
    Verses never change, so they can be cached for weeks; search
    results are cached for a day."""
    entry = (cache or {}).get(url)
    if not isinstance(entry, dict):
        return None
    try:
        fetched = _aware(datetime.fromisoformat(entry.get("fetched_at") or ""))
        now = _aware(datetime.fromisoformat(now_iso))
    except ValueError:
        return None
    if (now - fetched).total_seconds() > max_age_hours * 3600:
        return None
    return entry.get("data")


def quran_cache_put(cache: dict, url: str, data, now_iso: str) -> None:
    """Store a response, dropping the oldest entries past 200."""
    cache[url] = {"fetched_at": now_iso, "data": data}
    while len(cache) > QURAN_CACHE_MAX_ENTRIES:
        cache.pop(next(iter(cache)))

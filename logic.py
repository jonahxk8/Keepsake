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
    attachment_id: int | None = None,
) -> dict:
    month = month_key_from_iso(created_iso)
    date = (created_iso or "")[:10]
    return {
        "id": str(message_id),
        "attachment_id": int(attachment_id) if attachment_id else None,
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


def _memory_key(entry: dict):
    """Identity of one saved photo: the attachment when known, else
    message + URL. (Message id alone lost every photo after the
    first in a multi-photo message.)"""
    if entry.get("attachment_id"):
        return ("attachment", entry["attachment_id"])
    return ("message-url", entry.get("message_id"), entry.get("url") or "")


def add_memory(memories: list, entry: dict) -> bool:
    """Add a memory unless that exact photo is already saved."""
    if not entry or not entry.get("message_id"):
        return False
    key = _memory_key(entry)
    if any(_memory_key(m) == key for m in memories):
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
    if entry.get("url_refreshed") and entry.get("url"):
        line += f"\n  photo: <{entry['url']}>"
    return line


def export_month_text(memories: list, month: str) -> str:
    """One plain-text line per photo in the month, for download."""
    entries = [m for m in memories if m.get("month") == month]
    entries.sort(key=lambda e: e.get("created_at") or "")
    lines = [f"Keepsake export — {month} ({len(entries)} photos)", ""]
    for entry in entries:
        lines.append(format_memory_line(entry))
        if entry.get("jump_url"):
            lines.append(f"  message: {entry['jump_url']}")
        if entry.get("url"):
            lines.append(f"  photo: {entry['url']}")
        elif entry.get("url_expired"):
            lines.append("  photo: (direct link expired — open the message link above)")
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
    open_on: str | None = None,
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
        "open_on": open_on or None,
    }


def _safe_ids(values) -> list:
    out = []
    for value in values or []:
        try:
            out.append(int(value))
        except (TypeError, ValueError):
            continue
    return out


def can_open_letter(letter: dict, user_id: int) -> bool:
    """Only the author and the other member(s) listed at write time."""
    if not letter:
        return False
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return False
    return uid in _safe_ids(letter.get("allowed_ids", []))


def mark_opened(letter: dict, user_id: int) -> bool:
    """Record an opening. Returns True if this is the first open by them."""
    if not letter or not can_open_letter(letter, user_id):
        return False
    opened = letter.setdefault("opened_by", [])
    if int(user_id) in _safe_ids(opened):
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
        elif entry.get("jump_url"):
            line += f" — <{entry['jump_url']}>"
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
                    "message_id": int(message_id),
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
        if entry.get("url_refreshed") and entry.get("url"):
            line += f"\n    photo: <{entry['url']}>"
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
    try:
        uid = int(user_id)
        author = int(dua.get("author_id", -1))
    except (TypeError, ValueError):
        return False
    if uid == author:
        return False
    return uid in _safe_ids(dua.get("allowed_ids", []))


def mark_dua_opened(dua: dict, user_id: int) -> bool:
    """Record an opening. True only the first time the recipient opens it."""
    if not dua or not can_open_dua(dua, user_id):
        return False
    opened = dua.setdefault("opened_by", [])
    if int(user_id) in _safe_ids(opened):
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
        if entry.get("url_refreshed") and entry.get("url"):
            line += f"\n    photo: <{entry['url']}>"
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
    pot_done: int = 0,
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
        "pots_done": pot_done,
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

# Reciters 1-12 are Quran.com /resources/recitations, by API id.
# 13 (Yasser Al-Dosari) is not on Quran.com; his verse audio comes
# from everyayah.com instead (see reciter_audio_url).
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
    13: "Yasser Al-Dosari",
    14: "Nasser Al-Qatami",
    15: "Maher Al-Muaiqly",
    16: "Saad Al-Ghamdi",
    17: "Abdullah Al-Juhani",
    18: "Salah Bukhatir",
    19: "Ali Al-Hudhaify",
    20: "Muhammad Ayyub",
    21: "Abdullah Basfar",
    22: "Muhammad Jibreel",
    23: "Yaser Salamah",
    24: "Ali Hajjaj Al-Suesy",
    25: "Ibrahim Al-Akhdar",
}

# Reciters whose audio is not served by Quran.com:
# {reciter id: (everyayah.com folder, plain source name)}.
EVERYAYAH_RECITERS = {
    13: ("Yasser_Ad-Dussary_128kbps", "everyayah.com"),
    14: ("Nasser_Alqatami_128kbps", "everyayah.com"),
    15: ("MaherAlMuaiqly128kbps", "everyayah.com"),
    16: ("Ghamadi_40kbps", "everyayah.com"),
    17: ("Abdullaah_3awwaad_Al-Juhaynee_128kbps", "everyayah.com"),
    18: ("Salaah_AbdulRahman_Bukhatir_128kbps", "everyayah.com"),
    19: ("Hudhaify_128kbps", "everyayah.com"),
    20: ("Muhammad_Ayyoub_128kbps", "everyayah.com"),
    21: ("Abdullah_Basfar_192kbps", "everyayah.com"),
    22: ("Muhammad_Jibreel_128kbps", "everyayah.com"),
    23: ("Yaser_Salamah_128kbps", "everyayah.com"),
    24: ("Ali_Hajjaj_AlSuesy_128kbps", "everyayah.com"),
    25: ("Ibrahim_Akhdar_32kbps", "everyayah.com"),
}

# Full-surah servers from the MP3Quran API (mp3quran.net/api/v3),
# pattern {server}{SSS}.mp3, HEAD-verified 2026-12-31. The
# recitation queue is ayah-by-ayah (player, word follow-along),
# so playback uses the everyayah ayah files above; these are the
# same reciters' full-surah source, kept for reference/fallback.
MP3QURAN_SERVERS = {
    14: "https://cdn.mp3quran.net/audio/nasser-qatami/r1/",
    15: "https://cdn.mp3quran.net/audio/maher-muaiqly/r3/",
    16: "https://cdn.mp3quran.net/audio/saad-ghamdi/r1/",
    18: "https://cdn.mp3quran.net/audio/salah-bukhatir/r1/",
    20: "https://cdn.mp3quran.net/audio/muhammad-ayyub/r2/",
    22: "https://cdn.mp3quran.net/audio/muhammad-jibreel/r1/",
    23: "https://cdn.mp3quran.net/audio/yasser-salama/r1/",
}


def reciter_audio_url(reciter_id, surah, ayah) -> str | None:
    """Direct verse-audio URL for a non-Quran.com reciter, else
    None (Quran.com reciters get their URL from the API).
    everyayah files are SSSAAA.mp3, zero-padded."""
    entry = EVERYAYAH_RECITERS.get(reciter_id)
    if entry is None:
        return None
    try:
        surah, ayah = int(surah), int(ayah)
    except (TypeError, ValueError):
        return None
    if not (1 <= surah <= 114 and ayah >= 1):
        return None
    return (f"https://everyayah.com/data/{entry[0]}/"
            f"{surah:03d}{ayah:03d}.mp3")


def reciter_source(reciter_id) -> str:
    """Plain name of where a reciter's audio comes from."""
    entry = EVERYAYAH_RECITERS.get(reciter_id)
    return entry[1] if entry else "Quran.com"


def quran_api_audio_id(reciter_id) -> int:
    """The audio= id to send Quran.com. Non-Quran.com reciters
    send a placeholder; their audio URL is replaced afterwards."""
    return reciter_id if reciter_id in QURAN_RECITERS \
        and reciter_id not in EVERYAYAH_RECITERS else 1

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
    words = []
    word_details = []
    for w in verse.get("words") or []:
        if not isinstance(w, dict) or w.get("char_type_name") != "word":
            continue
        text = (w.get("text_uthmani") or w.get("text") or "").strip()
        if text:
            words.append(text)
            tl = w.get("transliteration") or {}
            tr = w.get("translation") or {}
            word_details.append({
                "arabic": text,
                "transliteration": (tl.get("text") or "").strip()
                if isinstance(tl, dict) else "",
                "translation": (tr.get("text") or "").strip()
                if isinstance(tr, dict) else "",
            })
    return {
        "key": key,
        "surah": surah,
        "ayah": ayah,
        "arabic": (verse.get("text_uthmani") or "").strip(),
        "words": words,
        "word_details": word_details,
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
    squashed = text.replace(" ", "").replace("-", "").replace("'", "")
    if squashed in ("dosari", "dossari", "dussary", "aldosari",
                    "aldossari", "addussary", "yasser", "yasseral",
                    "yasseraldosari", "yasseraldossari"):
        return 13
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
        "volume": 100,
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

# ---------------------------------------------------------------- pots (photo pot / game pot)
#
# Two pots drawn from the 500-ideas list (keepsake-500-ideas.md):
#   Category 4 "Photos & memories" is items 151-200 (50 ideas).
#   Category 6 "Fun & games for two" is items 251-300 (50 ideas).
# The titles and descriptions below are copied exactly from that
# file — nothing invented, nothing reworded. The bot draws one at
# random, and both people have to do it before the next draw.
# No repeats until the pot is empty, then it reshuffles and starts
# again. Completion is tracked per person in data/pot.json.

PHOTO_POT = [
    {"title": 'Photo of your shoes', "text": 'photo your shoes today'},
    {"title": 'Photo of your breakfast', "text": 'photo your breakfast plate'},
    {"title": 'Photo of your lunch', "text": 'photo your lunch'},
    {"title": 'Photo of your dinner', "text": 'photo your dinner'},
    {"title": 'Photo of your desk', "text": 'photo your desk today'},
    {"title": 'Photo of your bed', "text": 'photo your made bed'},
    {"title": 'Photo of your door', "text": 'photo your front door'},
    {"title": 'Photo of your garden', "text": 'photo your garden or a plant'},
    {"title": 'Photo of your street', "text": 'photo your street today'},
    {"title": 'Photo of your sky at noon', "text": 'photo the sky at noon'},
    {"title": 'Photo of your window at night', "text": 'photo your window at night'},
    {"title": 'Photo of a bird', "text": 'photo a bird you saw'},
    {"title": 'Photo of a cat', "text": 'photo a cat you saw'},
    {"title": 'Photo of a dog', "text": 'photo a dog you saw'},
    {"title": 'Photo of a tree', "text": 'photo your favourite tree'},
    {"title": 'Photo of a leaf', "text": 'photo a single leaf'},
    {"title": 'Photo of your hands', "text": 'photo your hands today'},
    {"title": 'Photo of your favourite mug', "text": 'photo your favourite mug'},
    {"title": 'Photo of your favourite book cover', "text": 'photo a book cover you love'},
    {"title": 'Photo of your favourite pen', "text": 'photo your favourite pen'},
    {"title": 'Photo of your favourite pillow', "text": 'photo your favourite pillow'},
    {"title": 'Photo of a shadow', "text": 'photo an interesting shadow'},
    {"title": 'Photo of a reflection', "text": 'photo a reflection in a window'},
    {"title": 'Photo of rain on glass', "text": 'photo rain on a window'},
    {"title": 'Photo of sunshine on your wall', "text": 'photo sunlight on your wall'},
    {"title": 'Photo of your favourite snack', "text": 'photo your favourite snack'},
    {"title": 'Photo of a market stall', "text": 'photo a market you visited'},
    {"title": 'Photo of a shop window', "text": 'photo a shop window you liked'},
    {"title": 'Photo of a mosque', "text": 'photo a mosque you saw'},
    {"title": 'Photo of a park bench', "text": 'photo a park bench'},
    {"title": 'Photo of a bridge', "text": 'photo a bridge you crossed'},
    {"title": 'Photo of a road', "text": 'photo a road ahead of you'},
    {"title": 'Photo of a morning cloud', "text": 'photo a cloud in the morning'},
    {"title": 'Photo of a new outfit', "text": 'photo a new outfit you wore'},
    {"title": 'Photo of your watch', "text": 'photo your watch or clock'},
    {"title": 'Photo of a gift', "text": 'photo a gift you received'},
    {"title": 'Photo of a letter', "text": 'photo a letter you got'},
    {"title": 'Photo of a drawing', "text": 'photo a drawing you made today'},
    {"title": 'Photo of your cooking', "text": 'photo something you cooked'},
    {"title": 'Photo of a fruit', "text": 'photo a fruit you ate'},
    {"title": 'Photo of a vegetable', "text": 'photo a vegetable you cooked with'},
    {"title": 'Photo of a spice', "text": 'photo a spice you used'},
    {"title": 'Photo of a tea bag', "text": 'photo a tea you drank'},
    {"title": 'Photo of a candle flame', "text": 'photo a candle flame'},
    {"title": 'Photo of a book page', "text": 'photo a page you are reading'},
    {"title": 'Photo of your prayer mat', "text": 'photo your prayer mat neatly laid out'},
    {"title": 'Photo of your tasbih', "text": 'photo your tasbih beads'},
    {"title": 'Photo of a family meal', "text": 'photo a meal with your family'},
    {"title": 'Photo of your smile in a mirror', "text": 'photo your smile in a mirror'},
    {"title": 'Photo of the day, both', "text": 'both share one photo from today'},
]

GAME_POT = [
    {"title": 'Two truths and a lie', "text": 'play two truths and a lie'},
    {"title": '20 questions', "text": 'play 20 questions about each other'},
    {"title": 'Guess the song', "text": 'hum a song in voice, guess it'},
    {"title": 'Guess the film', "text": 'describe a film in one line, guess it'},
    {"title": 'Guess the food', "text": 'describe a food, guess it'},
    {"title": 'Word chain', "text": 'play a word chain game'},
    {"title": 'Rhyme game', "text": 'rhyme words back and forth'},
    {"title": 'Alphabet game', "text": 'name things A to Z on a theme'},
    {"title": 'Categories game', "text": 'name items in a category, take turns'},
    {"title": 'Memory game', "text": "list items, test each other's memory"},
    {"title": 'Trivia for two', "text": 'ask three trivia questions each'},
    {"title": 'Islamic trivia', "text": 'ask three Islamic trivia questions'},
    {"title": 'Geography quiz', "text": 'quiz each other on countries'},
    {"title": 'Animal quiz', "text": 'quiz each other on animals'},
    {"title": 'Food quiz', "text": 'quiz each other on foods'},
    {"title": 'Would you rather', "text": 'ask would-you-rather questions'},
    {"title": 'Never have I ever, halal version', "text": 'play a clean version'},
    {"title": 'This or that', "text": 'ask this-or-that choices'},
    {"title": 'Top three', "text": 'share your top three of a theme'},
    {"title": 'Favourite things list', "text": 'list five favourite things'},
    {"title": 'Draw and guess', "text": 'draw something, guess what it is'},
    {"title": 'Emoji story', "text": 'tell a story using only emojis'},
    {"title": 'Emoji quiz', "text": 'guess a film from emojis'},
    {"title": 'Riddle of the day', "text": 'share a riddle and solve it'},
    {"title": 'Puzzle riddle', "text": 'share a logic puzzle'},
    {"title": 'Maths challenge', "text": 'give each other a quick maths sum'},
    {"title": 'Spelling bee', "text": 'spell words for each other'},
    {"title": 'Tongue twister', "text": 'try a tongue twister in voice'},
    {"title": 'Story chain', "text": 'add one sentence each to a story'},
    {"title": 'Finish the story', "text": 'one starts a story, the other finishes it'},
    {"title": 'Make a silly poem', "text": 'write a silly poem together, one line each'},
    {"title": 'Make a silly song', "text": 'make up a silly song in voice'},
    {"title": 'Charades in words', "text": 'describe an action, guess it'},
    {"title": 'Mime in voice', "text": 'describe a mime, guess it'},
    {"title": 'Hide and seek photo', "text": 'hide an object, photo the hiding place'},
    {"title": 'Scavenger hunt at home', "text": 'find three things at home, photo them'},
    {"title": 'Colour hunt', "text": 'find something of a colour, photo it'},
    {"title": 'Letter hunt', "text": 'find something starting with a letter'},
    {"title": 'Shape hunt', "text": 'find something of a shape, photo it'},
    {"title": 'Number hunt', "text": 'find the number 7 at home, photo it'},
    {"title": 'Rock paper scissors', "text": 'play rock paper scissors by message'},
    {"title": 'Coin flip choice', "text": 'flip a coin to choose between two things'},
    {"title": 'Dice choice', "text": 'roll a dice to pick a film'},
    {"title": 'Card draw', "text": 'draw a card to pick a topic'},
    {"title": 'Bingo for two', "text": 'make a tiny bingo card for the week'},
    {"title": 'Tic tac toe', "text": 'play tic tac toe in messages'},
    {"title": 'Hangman', "text": 'play hangman with a word'},
    {"title": 'Wordle together', "text": 'do the same word puzzle and compare'},
    {"title": 'Chess puzzle', "text": 'solve one chess puzzle together'},
    {"title": 'Checkers by chat', "text": 'play a simple board game by chat'},
]

POT_KINDS = {"photo": PHOTO_POT, "game": GAME_POT}
POT_TITLES = {"photo": "Photo pot", "game": "Game pot"}


def new_pot_state() -> dict:
    """One pot: no active challenge, all 50 ideas still to draw, no history."""
    return {"active": None, "remaining": list(range(50)), "history": []}


def new_pot_store() -> dict:
    """Both pots: {"photo": state, "game": state}."""
    return {"photo": new_pot_state(), "game": new_pot_state()}


def pot_state(store: dict, kind: str) -> dict:
    """The state for one pot, creating it when missing. Bad kind -> ValueError."""
    if kind not in POT_KINDS:
        raise ValueError(f"unknown pot: {kind!r}")
    state = (store or {}).setdefault(kind, new_pot_state())
    state.setdefault("active", None)
    state.setdefault("remaining", list(range(len(POT_KINDS[kind]))))
    state.setdefault("history", [])
    return state


def pot_entry(kind: str, index: int) -> dict:
    """One idea from a pot, as {"title", "text"}."""
    idea = POT_KINDS[kind][index]
    return {"title": idea["title"], "text": idea["text"]}


def draw_pot(store: dict, kind: str, created_iso: str, rng=None) -> tuple:
    """Draw one random idea from a pot.

    Returns (status, entry). "ok" draws a new challenge; "active"
    means one is already open — finish it first. When the pot is
    empty it reshuffles (all 50 back in) and draws again, so a draw
    never fails for an empty pot. Pass a seeded random.Random for tests.
    """
    state = pot_state(store, kind)
    if state.get("active"):
        return "active", state["active"]
    remaining = state.get("remaining") or []
    if not remaining:
        remaining = list(range(len(POT_KINDS[kind])))
    chooser = rng if rng is not None else random
    index = chooser.choice(remaining)
    remaining = [i for i in remaining if i != index]
    state["remaining"] = remaining
    entry = pot_entry(kind, index)
    active = dict(entry)
    active["kind"] = kind
    active["index"] = index
    active["drawn_at"] = created_iso or ""
    active["channel_id"] = None
    active["message_id"] = None
    active["done_by"] = []
    state["active"] = active
    return "ok", active


def attach_pot_message(store: dict, kind: str, channel_id: int, message_id: int) -> bool:
    """Remember which message is the active challenge, so a ✅ reaction
    or a reply to it can mark someone done. False when nothing is active."""
    state = pot_state(store, kind)
    if not state.get("active"):
        return False
    state["active"]["channel_id"] = int(channel_id)
    state["active"]["message_id"] = int(message_id)
    return True


def find_pot_by_message(store: dict, channel_id: int, message_id: int) -> str | None:
    """Which pot (if any) has its active challenge on this message."""
    for kind in POT_KINDS:
        active = pot_state(store, kind).get("active")
        if (
            active
            and active.get("channel_id") == int(channel_id)
            and active.get("message_id") == int(message_id)
        ):
            return kind
    return None


def mark_pot_done(store: dict, kind: str, user_id: int, user_name: str, completed_iso: str) -> tuple:
    """Mark one person done on the active challenge.

    Returns (status, entry). "ok" marks one person done but the
    challenge is still open; "done" means BOTH people are done — the
    challenge moves to history and the pot is free for the next draw;
    "already" means this person already marked it done; "none" means
    no challenge is open. Done needs two different people, never one
    person twice.
    """
    state = pot_state(store, kind)
    active = state.get("active")
    if not active:
        return "none", None
    done_by = active.setdefault("done_by", [])
    done_ids = [int(d.get("user_id")) for d in done_by]
    if int(user_id) in done_ids:
        return "already", active
    done_by.append({"user_id": int(user_id), "user_name": user_name or "unknown"})
    if len(done_by) < 2:
        return "ok", active
    finished = dict(active)
    finished["completed_at"] = completed_iso or ""
    finished["done_by_names"] = [d.get("user_name") for d in done_by]
    state.setdefault("history", []).append(finished)
    state["active"] = None
    return "done", finished


def pot_done_names(active: dict | None) -> list:
    """Names of the people who marked the active challenge done."""
    if not active:
        return []
    return [d.get("user_name", "unknown") for d in (active.get("done_by") or [])]


def format_pot_entry(entry: dict | None) -> str:
    """One idea as a single line: title — description."""
    if not entry:
        return ""
    return f"{entry.get('title', '')} — {entry.get('text', '')}"


def pot_status_text(store: dict, kind: str) -> tuple:
    """(title, description) for one pot: its active challenge, who is
    done, who is still to do it, and how many it finished together."""
    state = pot_state(store, kind)
    title = POT_TITLES[kind]
    finished = len(state.get("history") or [])
    active = state.get("active")
    if not active:
        return title, (
            "No challenge yet. Draw one and do it together.\n\n"
            f"Finished together: {finished}."
        )
    done = pot_done_names(active)
    if len(done) >= 2:
        who = "Both of you did it."
    elif done:
        who = f"Done: {', '.join(done)} — waiting for the other person."
    else:
        who = "Nobody did it yet — waiting for both of you."
    return title, (
        f"{format_pot_entry(active)}\n\n{who}\n\nFinished together: {finished}."
    )


def pot_completed_count(store: dict) -> int:
    """How many pot challenges both of you finished, across both pots."""
    total = 0
    for kind in POT_KINDS:
        total += len(pot_state(store, kind).get("history") or [])
    return total


# ---------------------------------------------------------------- help pages
#
# The paged help. HELP_CATEGORIES is the single source of truth for
# what help shows: one category per group of commands, each category
# split into pages of HELP_PAGE_SIZE (10) commands. Every slash
# command the bot registers appears on exactly one category page —
# tests/test_help.py checks that against the live command tree, so
# adding a command without adding it here fails a test.
#
# How it looks (Elijah's rules, kept minimalist and sleek):
# - The index is just the category list and the select menu. No
#   Prev / Next on the index — there is nothing to flip through
#   yet. Inside a category, Prev / Next flip through that
#   category's pages only, wrapping at the ends.
# - One short line per command, no intro paragraphs, no filler.
# - The help is prefix-aware: the form shown matches how it was
#   opened — ,help shows only , commands, /help only /
#   commands. No mention of the other form anywhere.
# - Setup is only shown to the server owner when ,help is used.
#   For /help it is shown to everyone, as before.
# - "Safe Keeper" is not a command of its own — it is find +
#   backup + export, and those three are the entries. "pot
#   status" sits on Memories with photo-pot (it covers both
#   pots). The sealed dua lives on "Letters & notes" with the
#   sealed letters, not on "Deen"; love notes live on "Couple",
#   not on "Letters & notes". Deen was too big for one page, so
#   Quran has its own category.

COMMAND_PREFIXES = (",",)


def is_command_message(text: str | None) -> bool:
    """True when a message starts with a command prefix (, only).

    Used by the on_message guards (dua-list, reading lines, pot
    replies) so a command typed with , is never mistaken for a
    dua, a reading line, or a pot reply. A message starting with
    ! is ordinary text now — ! is not a prefix any more.
    """
    stripped = (text or "").strip()
    return any(stripped.startswith(prefix) for prefix in COMMAND_PREFIXES)


# Flavours of help: which prefix the help was opened with, and
# therefore which form every command line shows.
HELP_FLAVOURS = {"slash": "/", "comma": ","}
HELP_PAGE_SIZE = 10

HELP_CATEGORIES = [
    {
        "key": "memories",
        "menu": "Memories",
        "title": "Keepsake — Memories",
        "entries": [
            ("vault add", "add a photo from your camera roll (slash) or a link"),
            ("vault list", "see one month of saved photos"),
            ("vault search", "search captions, names and dates"),
            ("journal add", "add a note to a photo"),
            ("journal view", "see the notes on a photo"),
            ("find", "find a saved photo by word, name or date"),
            ("search", "search everything you saved, in plain words"),
            ("timeline", "your memories month by month, or on this day"),
            ("stats", "how much you have saved, by kind"),
            ("tag add", "tag a photo so search can find it"),
            ("tag list", "every tag you have used"),
            ("relate", "link two saved memories together"),
            ("anniversary add", "save an important date"),
            ("anniversary list", "your important dates"),
            ("daily", "daily memory on, off, or status"),
            ("backup", "counts, or a full backup, list and restore"),
            ("export", "download one month of photos as a list"),
            ("home add", "add a home photo from your camera roll (slash) or a link"),
            ("home list", "see your home board"),
            ("home search", "search the home board"),
            ("pets add", "save a pet photo — camera roll on slash, or a link"),
            ("pets list", "see your pet photos"),
            ("sunset add", "save today's sunset — camera roll on slash, or a link"),
            ("sunset today", "see today's pair, one photo from each of you"),
            ("sunset list", "see past sunset days"),
            ("photo-pot", "draw a random photo challenge, both of you have to do it"),
            ("pot status", "see both pots: what is open, who did it, how many you finished"),
        ],
    },
    {
        "key": "couple",
        "menu": "Couple",
        "title": "Keepsake — Couple",
        "entries": [
            ("datenight add", "enter a date-night idea"),
            ("datenight list", "see both people's ideas"),
            ("datenight pick", "once you both entered, the bot picks one at random"),
            ("movienight add", "enter a movie"),
            ("movienight list", "see both people's movies"),
            ("movienight pick", "once you both entered, the bot picks one at random"),
            ("movienight rate", "rate the movie that was picked, 1 to 5"),
            ("lovenote add", "save a one-line love note"),
            ("lovenote list", "see recent love notes"),
            ("cook add", "enter a dish to cook together"),
            ("cook list", "see both people's dishes"),
            ("cook pick", "once you both entered, the bot picks one at random"),
            ("cook done", "attach your cooked-it photo — camera roll on slash, or a link"),
            ("reading start", "start a reading timer, 30 minutes by default"),
            ("reading line", "share your favourite line when the timer rings"),
            ("reading list", "see past reading hours"),
            ("reading cancel", "stop a running timer"),
            ("outfit add", "save today's outfit — camera roll on slash, or a link"),
            ("outfit today", "see today's pair, one photo from each of you"),
            ("outfit list", "see past outfit days"),
            ("game-pot", "draw a random game for two, both of you have to do it"),
            ("remind add", "set a reminder, once or repeating"),
            ("remind list", "your reminders"),
            ("remind cancel", "cancel a reminder by its id"),
        ],
    },
    {
        "key": "deen",
        "menu": "Deen",
        "title": "Keepsake — Deen",
        "entries": [
            ("verse add", "share a verse and one line about it"),
            ("verse list", "see past verse pairs"),
            ("duas list", "see the shared dua list"),
            ("duas search", "search the shared dua list"),
            ("duas answered", "mark a dua as answered"),
            ("names today", "the next Name of Allah, one at a time"),
            ("names learn", "share your reflection on today's Name"),
            ("names list", "the Names you learned together"),
            ("goal add", "add a deen goal, board and chart in deen"),
            ("goal list", "your deen goals and nikah prep"),
            ("goal done", "log today done for a deen goal"),
            ("goal end", "end a deen goal early"),
            ("goal chart", "see a deen goal chart"),
            ("nikahprep set", "nikah prep goal, 14 days, its own board"),
            ("nikahprep check", "see the nikah prep board"),
            ("nikahprep done", "log today done for nikah prep"),
            ("nikahprep chart", "see the nikah prep chart"),
            ("nikahprep cancel", "end the nikah prep goal"),
            ("surah challenge", "start memorising a surah together"),
            ("surah progress", "update how many verses you learned"),
            ("surah done", "mark it memorised, both of you to complete it"),
            ("surah list", "see past surah challenges"),
            ("adhan set", "set your city and country"),
            ("adhan today", "both people's prayer times for today, side by side"),
            ("adhan next", "the next prayer for each of you"),
            ("adhan methods", "the calculation methods, ISNA is the default"),
            ("adhan off", "stop the prayer-time pings for you"),
            ("pray set", "agree a time to pray together, e.g. 19:30 or 7:30pm"),
            ("pray list", "see your agreed prayer times"),
            ("pray cancel", "cancel one time, or all of them"),
        ],
    },
    {
        "key": "quran",
        "menu": "Quran",
        "title": "Keepsake — Quran",
        "entries": [
            ("quran verse", "one ayah: Arabic, transliteration, translation"),
            ("quran surah", "read a surah, five verses at a time"),
            ("quran search", "search the Quran"),
            ("quran random", "a random ayah"),
            ("quran juz", "read a juz, five verses at a time"),
            ("quran page", "read a Mushaf page, five verses at a time"),
            ("quran audio", "a listen link for one ayah"),
            ("quran tafsir", "a short tafsir excerpt for one ayah"),
            ("quran words", "one ayah, word by word"),
            ("quran info", "a surah's background: name, revelation, theme"),
            ("quran daily", "today's verse, the same one for both of you"),
            ("quran translation", "set the translation, Saheeh International is the default"),
            ("quran reciter", "set the reciter for audio, blank to list them"),
            ("quran bookmark", "save a verse to return to"),
            ("quran bookmarks", "your saved verses"),
            ("quran unbookmark", "remove a saved verse"),
            ("quran plan", "Quran in a Month: one juz a day for 30 days"),
            ("quran join", "join the voice channel you are in"),
            ("quran recite", "recite a surah in voice, with a live player"),
            ("quran pause", "pause the recitation, again to resume"),
            ("quran volume", "recitation volume, 0 to 150"),
            ("quran now", "what is reciting right now"),
            ("quran stop", "stop the recitation, stay in the channel"),
            ("quran leave", "leave the voice channel"),
            ("quran topic", "ayahs on a theme, e.g. patience"),
            ("hadith random", "a random hadith, with its grading"),
            ("hadith search", "search hadith by words"),
            ("hadith get", "a hadith by collection and number"),
            ("dua find", "a dua for an occasion, from Hisn al-Muslim"),
            ("ask", "ask about Islam, answered with sources"),
        ],
    },
    {
        "key": "letters",
        "menu": "Letters & notes",
        "title": "Keepsake — Letters & notes",
        "entries": [
            ("letter write", "send a sealed letter, photo from camera roll on slash"),
            ("letters", "list sealed and opened letters"),
            ("dua add", "write a sealed dua only the other person can open"),
            ("dua list", "how many duas you sent and received, without showing the sealed words"),
        ],
    },
    {
        "key": "setup",
        "menu": "Setup & help",
        "title": "Keepsake — Setup & help",
        "entries": [
            ("setup", "make or rename the channels"),
            ("lock", "lock keepsake to the two of you"),
            ("repair", "check channels and fix what is missing"),
            ("posts", "daily posts on, off, or change the time"),
            ("checkin", "evening check-in DM on, off, or time"),
            ("onboard", "short tour"),
            ("health", "check Keepsake is working"),
            ("forget", "delete one person's saved entries (owner only)"),
            ("help", "this help, category by category"),
        ],
    },
]


def help_visible_categories(show_setup: bool) -> list:
    """The categories help shows. The Setup & help category is only
    there when show_setup is True — for ,help that means the
    invoker is the server owner; for /help it is always
    True, as before."""
    if show_setup:
        return list(HELP_CATEGORIES)
    return [c for c in HELP_CATEGORIES if c["key"] != "setup"]


def help_category(key: str) -> dict | None:
    """One category by key, or None when there is none."""
    for category in HELP_CATEGORIES:
        if category["key"] == key:
            return category
    return None


def help_category_page_total(category: dict) -> int:
    """How many 10-command pages one category splits into."""
    return max(1, (len(category["entries"]) + HELP_PAGE_SIZE - 1) // HELP_PAGE_SIZE)


def help_category_page_entries(category: dict, page: int) -> list:
    """The (at most 10) entries on one page of a category. The page
    wraps within the category."""
    total = help_category_page_total(category)
    page = page % total
    start = page * HELP_PAGE_SIZE
    return category["entries"][start:start + HELP_PAGE_SIZE]


def help_all_slash_commands() -> list:
    """Every slash command, in category order — one entry per
    command. Setup is always counted: it is a real slash command
    even when ,help hides it from someone who is not the owner."""
    names = []
    for category in HELP_CATEGORIES:
        names.extend(slash for slash, _ in category["entries"])
    return names


def help_render_index(prefix: str, show_setup: bool) -> tuple[str, str]:
    """The index: title + one line per visible category. Just the
    list and the select menu — no Prev / Next, no intro, and only
    the prefix this help was opened with."""
    lines = ["Pick a category.", ""]
    for category in help_visible_categories(show_setup):
        total = help_category_page_total(category)
        word = "page" if total == 1 else "pages"
        lines.append(f"{category['menu']} — {total} {word}")
    return "Keepsake — help", "\n".join(lines)


def help_render_category(prefix: str, key: str, page: int, show_setup: bool) -> tuple[str, str] | None:
    """One page of one category: title + at most 10 command lines,
    each in the form this help was opened with, e.g.
    ",vault list — see one month of saved photos". Returns None
    when the category is hidden (setup for a non-owner) or does
    not exist."""
    if key == "setup" and not show_setup:
        return None
    category = help_category(key)
    if category is None:
        return None
    total = help_category_page_total(category)
    page = page % total
    lines = [
        f"{prefix}{slash} — {description}"
        for slash, description in help_category_page_entries(category, page)
    ]
    return category["title"], "\n".join(lines)


def help_footer_index() -> str:
    """Footer for the index page. The pager reads the footer back
    to know where it is, so it still knows after a restart."""
    return "All categories"


def help_footer_category(category: dict, page: int) -> str:
    """Footer for one category page, e.g. "Memories — page 1 of 2"."""
    total = help_category_page_total(category)
    return f"{category['menu']} — page {page % total + 1} of {total}"


def help_parse_footer(footer_text: str | None) -> tuple[str, int] | None:
    """Recover where a help message is from its footer: ("index", 0),
    or (category key, 0-based page in that category). None when the
    footer is missing or is not a help footer."""
    if not footer_text:
        return None
    if footer_text.strip() == "All categories":
        return ("index", 0)
    match = re.search(r"^(.+?) — page (\d+) of (\d+)$", footer_text.strip())
    if match is None:
        return None
    menu, number, total = match.group(1), int(match.group(2)), int(match.group(3))
    for category in HELP_CATEGORIES:
        if category["menu"] == menu and 1 <= number <= total:
            # Accept footers from older versions whose page total
            # has since changed (commands were added): the page
            # number still identifies where the reader was, clamped
            # to the current total.
            current = help_category_page_total(category)
            return (category["key"], min(number, current) - 1)
    return None


def help_next_page(key: str, page: int, show_setup: bool = True) -> int:
    """Next page inside one category, wrapping at the end."""
    category = help_category(key)
    if category is None:
        return 0
    return (page + 1) % help_category_page_total(category)


def help_prev_page(key: str, page: int, show_setup: bool = True) -> int:
    """Previous page inside one category, wrapping at the start."""
    category = help_category(key)
    if category is None:
        return 0
    return (page - 1) % help_category_page_total(category)


# ---------------------------------------------------------------- help buttons
#
# Every custom_id this bot uses, in one place. A button or menu
# whose custom_id is not recognised here is a bug — in Wild, a
# global interaction handler swallowed buttons it did not
# recognise and they answered "That button isn't available
# anymore". This bot has no global on_interaction handler at all
# (see bot.py), so component interactions reach their view
# directly; this list is the check that every custom_id belongs
# to a view that is registered.
#
# The help pager ids carry the flavour (which prefix the help was
# opened with) after a colon, e.g. "keepsake_help_next:comma",
# so the pager keeps rendering in that form after a restart.
# The bare ids without a flavour are the old ones — still
# recognised, so an old help message's buttons are not treated
# as unknown, but nothing new uses them.

HELP_BUTTON_KINDS = ("prev", "next", "jump")


def help_button_id(kind: str, flavour: str) -> str:
    """A help pager custom_id, e.g. "keepsake_help_next:comma"."""
    return f"keepsake_help_{kind}:{flavour}"


HELP_PREV_CUSTOM_ID = "keepsake_help_prev"
HELP_NEXT_CUSTOM_ID = "keepsake_help_next"
HELP_JUMP_CUSTOM_ID = "keepsake_help_jump"
HELP_BUTTON_IDS = (HELP_PREV_CUSTOM_ID, HELP_NEXT_CUSTOM_ID, HELP_JUMP_CUSTOM_ID)
RECOGNISED_BUTTON_PREFIXES = ("keepsake_open:", "keepsake_dua_open:", "keepsake_search_prev", "keepsake_search_next", "keepsake_restore_confirm:", "keepsake_restore_cancel", "keepsake_onboard_back", "keepsake_onboard_next", "keepsake_onboard_restart", "keepsake_photo_prev", "keepsake_photo_next", "keepsake_lock_pick", "keepsake_lock_reset", "keepsake_checkin:")


def is_recognised_button_custom_id(custom_id: str | None) -> bool:
    """True when a component custom_id belongs to a view this bot
    registers: a help pager id (bare, or with a flavour suffix),
    or a sealed letter / dua Open button
    (keepsake_open:<id> / keepsake_dua_open:<id>)."""
    if not custom_id:
        return False
    if custom_id in HELP_BUTTON_IDS:
        return True
    for kind in HELP_BUTTON_KINDS:
        prefix = f"keepsake_help_{kind}:"
        if custom_id.startswith(prefix):
            return custom_id[len(prefix):] in HELP_FLAVOURS
    return any(custom_id.startswith(prefix) for prefix in RECOGNISED_BUTTON_PREFIXES)


# ---------------------------------------------------------------- voice recitation
#
# Pure helpers for the bot joining voice and reciting Quran. The
# audio itself comes from the Quran.com API (one request per
# surah, audio for every ayah in it), and the playing happens in
# bot.py with discord.py's voice client. Nothing here touches
# Discord, so it is all testable offline.

def quran_recite_range(surah_text, from_ayah=None, to_ayah=None) -> tuple[list, str | None]:
    """Validate a recitation range: surah by number or name, first
    and last ayah. Returns (["2:1", "2:2", ...], None), or
    ([], error) when the surah or the range is not right. Defaults
    are the whole surah."""
    chapter = quran_chapter_by_name(surah_text)
    if chapter is None:
        return [], "No surah by that name or number. Try 36 or Ya-Sin."
    total = chapter["verses_count"]
    first = 1 if from_ayah is None else from_ayah
    last = total if to_ayah is None else to_ayah
    try:
        first = int(first)
        last = int(last)
    except (TypeError, ValueError):
        return [], f"Ayahs are numbers, 1 to {total} for {chapter['name_simple']}."
    if not 1 <= first <= total:
        return [], f"The first ayah has to be 1 to {total} for {chapter['name_simple']}."
    if not 1 <= last <= total:
        return [], f"The last ayah has to be 1 to {total} for {chapter['name_simple']}."
    if first > last:
        return [], "The first ayah has to come before the last one."
    return [f"{chapter['id']}:{n}" for n in range(first, last + 1)], None


def quran_recite_plan(verses: list) -> tuple[list, int]:
    """A verse list (from parse_quran_verses) -> the recitation
    queue: [(verse key, audio url)] in order, skipping any ayah
    with no audio. Returns the queue and how many were skipped."""
    queue = []
    skipped = 0
    for verse in verses or []:
        key = verse.get("key") if isinstance(verse, dict) else None
        url = verse.get("audio_url") if isinstance(verse, dict) else None
        if key and url:
            queue.append((key, url))
        else:
            skipped += 1
    return queue, skipped


def voice_permissions_ok(connect: bool, speak: bool) -> bool:
    """True when the bot may join a voice channel and speak in it.
    Both are needed — joining without Speak means silence."""
    return bool(connect) and bool(speak)


# ---------------------------------------------------------------- recitation player
#
# The live player message: current ayah, Arabic with the word
# being recited underlined, English translation under it, and
# pause / next / stop / volume buttons (bot.py owns the message).
#
# Word timing: Quran.com's chapter-recitation endpoint carries
# real per-word segments for most reciters — including Yasser
# Al-Dosari (chapter reciter 97), whose verse audio itself comes
# from everyayah.com; the segment span matches the everyayah
# verse file to ~100ms. Mohamed al-Tablawi (11) has no chapter
# recitation there, and a segments fetch can fail, so those fall
# back to an estimate: the downloaded mp3's duration spread over
# the words weighted by word length. Estimated timing is close
# enough to follow along, not exact — the README says so plainly.

# Our reciter id -> Quran.com chapter-reciter id (for word
# segments). 11 (Tablawi) is absent on purpose: no timings there.
CHAPTER_RECITER_IDS = {
    1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9,
    10: 10, 12: 12, 13: 97,
}

VOLUME_MIN = 0
VOLUME_MAX = 150
VOLUME_STEP = 10
PLAYER_EDIT_MIN_INTERVAL = 1.2  # seconds between live edits


def clamp_volume(value) -> int:
    """Volume percent, clamped to 0–150. Junk becomes 100."""
    try:
        volume = int(round(float(value)))
    except (TypeError, ValueError):
        return 100
    return max(VOLUME_MIN, min(VOLUME_MAX, volume))


def volume_step(current, delta) -> int:
    """One button tap: ±10%, clamped."""
    return clamp_volume(clamp_volume(current) + int(delta))


def parse_word_segments(payload: dict | None) -> dict:
    """Chapter-recitation payload -> {verse_key: [(start, end)]}
    in seconds, rebased so each ayah starts at 0 (the API's
    segments are chapter-file timestamps; timestamp_from is where
    the ayah starts in that file). Verses with no segments are
    left out — the caller estimates those instead."""
    out = {}
    if not isinstance(payload, dict):
        return out
    audio_file = payload.get("audio_file")
    if not isinstance(audio_file, dict):
        return out
    for entry in audio_file.get("timestamps") or []:
        if not isinstance(entry, dict):
            continue
        key = entry.get("verse_key")
        segments = entry.get("segments") or []
        if not key or not segments:
            continue
        try:
            base = float(entry.get("timestamp_from") or 0)
        except (TypeError, ValueError):
            base = 0.0
        parsed = []
        for seg in segments:
            try:
                _pos, start, end = seg[0], float(seg[1]), float(seg[2])
            except (TypeError, ValueError, IndexError):
                parsed = []
                break
            parsed.append((max(0.0, (start - base) / 1000.0),
                           max(0.0, (end - base) / 1000.0)))
        if parsed:
            out[key] = parsed
    return out


def estimate_word_timings(words: list, duration: float | None,
                          lead_in: float = 0.15) -> list:
    """Spread an ayah's audio duration over its words, weighted
    by letter count (longer words take longer to recite), after a
    small lead-in for the breath before the first word. Used only
    when real segments are unavailable. Returns [(start, end)]
    in seconds, one per word."""
    words = [str(w) for w in (words or [])]
    if not words:
        return []
    if not duration or duration <= 0:
        duration = max(2.0, len(words) * 0.8)
    usable = max(0.5, duration * 0.98 - lead_in)
    weights = [max(1, sum(1 for ch in w if ch.isalpha())) for w in words]
    total = float(sum(weights))
    timings = []
    at = lead_in
    for weight in weights:
        span = usable * weight / total
        timings.append((at, at + span))
        at += span
    return timings


def word_timings_for(words: list, duration: float | None,
                     segments: list | None) -> list:
    """Real segments when they line up with the word list,
    otherwise the duration estimate. A segment count that does
    not match the words would underline the wrong word, so it is
    never used."""
    words = list(words or [])
    if segments and len(segments) == len(words):
        return [(float(s), float(e)) for s, e in segments]
    return estimate_word_timings(words, duration)


def word_index_at(timings: list, elapsed: float) -> int | None:
    """Which word is being recited `elapsed` seconds in: the last
    word whose start has passed. None when there are no timings.
    Before the first word starts, the first word is underlined so
    there is always somewhere to look."""
    if not timings:
        return None
    index = 0
    for i, (start, _end) in enumerate(timings):
        if elapsed >= start:
            index = i
        else:
            break
    return index


def render_underlined_arabic(words: list, index: int | None,
                             fallback: str = "") -> str:
    """The ayah's Arabic words with the current one underlined
    (__word__) so they can follow along. RTL text is joined in
    logical order exactly as Quran.com returns it; only the
    underline markers are added. No words -> the plain ayah text."""
    words = [str(w) for w in (words or []) if str(w).strip()]
    if not words:
        return (fallback or "").strip()
    parts = []
    for i, word in enumerate(words):
        parts.append(f"__{word}__" if i == index else word)
    return " ".join(parts)


def render_underlined_words(words: list, index: int | None) -> str:
    """English-letter (transliteration) words with the current
    one underlined, in sync with the Arabic. Empty when no
    transliteration came back — the line is simply omitted."""
    words = [str(w) for w in (words or []) if str(w).strip()]
    if not words:
        return ""
    return " ".join(
        f"__{word}__" if i == index else word
        for i, word in enumerate(words))


def render_underlined_translation(translation: str, glosses: list,
                                  index: int | None,
                                  total_words: int = 0) -> str:
    """Underline the English translation word(s) matching the
    Arabic word being recited. Uses Quran.com's word-by-word
    gloss when it appears in the translation (searched from a
    proportional position so repeated words land in order);
    otherwise maps proportionally across the translation's
    words. Never alters the translation text itself."""
    text = (translation or "").strip()
    if not text or index is None:
        return text
    gloss = ""
    if glosses and 0 <= index < len(glosses):
        gloss = str(glosses[index] or "").strip().strip(".,;:!?()[]")
    total = total_words or len(glosses or []) or 1
    if gloss:
        # Search near the proportional position first, then whole.
        start_at = int(len(text) * index / max(1, total))
        pattern = re.compile(
            r"(?<![A-Za-z])" + re.escape(gloss) + r"(?![A-Za-z])",
            re.I)
        match = pattern.search(text, max(0, start_at - 40)) or \
            pattern.search(text)
        if match:
            return (text[:match.start()] + "__" + match.group(0)
                    + "__" + text[match.end():])
    words = text.split()
    if not words:
        return text
    pos = min(len(words) - 1,
              int((index + 0.5) * len(words) / max(1, total)))
    words[pos] = f"__{words[pos]}__"
    return " ".join(words)


class PlaybackClock:
    """Elapsed recitation time for one ayah, excluding paused
    time, so the underline freezes on pause and picks up where
    it left off on resume. All times are caller-supplied
    monotonic seconds — pure and testable."""

    def __init__(self):
        self._started_at = None
        self._paused_at = None
        self._banked = 0.0

    def start(self, now: float) -> None:
        self._started_at = now
        self._paused_at = None
        self._banked = 0.0

    def pause(self, now: float) -> None:
        if self._started_at is not None and self._paused_at is None:
            self._paused_at = now

    def resume(self, now: float) -> None:
        if self._paused_at is not None:
            self._banked += now - self._paused_at
            self._paused_at = None

    @property
    def paused(self) -> bool:
        return self._paused_at is not None

    def elapsed(self, now: float) -> float:
        if self._started_at is None:
            return 0.0
        end = self._paused_at if self._paused_at is not None else now
        return max(0.0, end - self._started_at - self._banked)


class EditThrottle:
    """Coalesces live player edits inside Discord's rate limits:
    at most one edit per min_interval, unchanged text is never
    re-sent, and a 429 backs off instead of crashing playback.
    offer() returns the text to send now, or None to wait;
    due() returns a coalesced pending text once the interval
    has passed."""

    def __init__(self, min_interval: float = PLAYER_EDIT_MIN_INTERVAL):
        self.min_interval = float(min_interval)
        self._last_sent_at = None
        self._last_text = None
        self._pending = None
        self._backoff_until = 0.0

    def offer(self, text: str, now: float, force: bool = False):
        if text == self._last_text:
            self._pending = None
            return None
        if now < self._backoff_until and not force:
            self._pending = text
            return None
        if (not force and self._last_sent_at is not None
                and now - self._last_sent_at < self.min_interval):
            self._pending = text
            return None
        self._pending = None
        return text

    def due(self, now: float):
        if self._pending is None or self._pending == self._last_text:
            self._pending = None
            return None
        if now < self._backoff_until:
            return None
        if (self._last_sent_at is not None
                and now - self._last_sent_at < self.min_interval):
            return None
        text, self._pending = self._pending, None
        return text

    def mark_sent(self, text: str, now: float) -> None:
        self._last_text = text
        self._last_sent_at = now
        if self._pending == text:
            self._pending = None

    def mark_rate_limited(self, now: float, retry_after: float = 2.0) -> None:
        try:
            wait = float(retry_after)
        except (TypeError, ValueError):
            wait = 2.0
        self._backoff_until = now + max(0.5, wait)


def format_player_body(*, arabic: str, translation: str,
                       transliteration: str = "",
                       translation_name: str, label: str,
                       position: int, total: int, reciter: str,
                       volume: int, paused: bool,
                       limit: int = 4096) -> str:
    """The player embed's description: Arabic (current word
    underlined by the caller), English translation under it,
    then one plain meta line. The translation is truncated at a
    word boundary if the whole thing would pass Discord's embed
    limit — the Arabic is never cut."""
    state = "paused" if paused else "playing"
    meta = (f"{label} · ayah {position} of {total} · {reciter} · "
            f"volume {clamp_volume(volume)}% · {state}")
    source = (f"translation: {translation_name} · source: Quran.com"
              if translation else "source: Quran.com")
    if not translation:
        translation = "translation didn't load — Arabic only for now."
    fixed = (len(arabic) + len(transliteration) + len(meta)
             + len(source) + 12)
    budget = max(80, limit - fixed)
    if len(translation) > budget:
        translation = truncate_text(translation, budget)
    head = [p for p in (arabic, transliteration, translation) if p]
    return "\n\n".join(head) + "\n\n" + meta + "\n" + source


def parse_ffmpeg_duration(text: str) -> float | None:
    """'Duration: 00:00:08.05, start: ...' -> 8.05 seconds."""
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text or "")
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)

"""Custom reminders: parsing, scheduling state, due selection.

Pure logic with an injectable clock so restart recovery and
no-duplicate-firing are unit-testable. Persistence is the normal
Keepsake store (reminders.json + DB mirror); the bot loop marks a
reminder fired (advancing repeats / removing one-offs) and saves
BEFORE sending, so a restart can never fire it twice.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Fixed-offset abbreviations people actually type. DST-aware zones
# should be given as IANA names (America/Los_Angeles) instead.
TZ_ABBREVS = {
    "UTC": 0, "GMT": 0,
    "PST": -8, "PDT": -7, "MST": -7, "MDT": -6,
    "CST": -6, "CDT": -5, "EST": -5, "EDT": -4,
    "AKST": -9, "AKDT": -8, "HST": -10, "BST": 1, "CET": 1, "CEST": 2,
    "IST": 5.5, "PKT": 5, "GST": 4, "AEST": 10, "AEDT": 11,
}

REPEATS = ("none", "daily", "weekly")


def resolve_tz(name: str | None):
    """(tzinfo, label) or (None, error). Accepts IANA names,
    abbreviations, and explicit offsets like +02:00 / -0530."""
    if not name:
        return timezone.utc, "UTC"
    raw = name.strip()
    upper = raw.upper()
    if upper in TZ_ABBREVS:
        hours = TZ_ABBREVS[upper]
        return timezone(timedelta(hours=hours)), upper
    m = re.fullmatch(r"([+-])(\d{1,2})(?::?(\d{2}))?", raw)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        offset = timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0))
        return timezone(sign * offset), raw
    try:
        return ZoneInfo(raw), raw
    except (ZoneInfoNotFoundError, ValueError):
        return None, (f"I do not know the timezone “{raw}”. Use an IANA name "
                      "like America/Los_Angeles, an abbreviation like PST, "
                      "or an offset like +02:00.")


def _parse_clock(text: str):
    """'9am', '9:30pm', '19:30', '7 pm' -> (hour, minute) or None."""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text.strip().lower())
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    meridiem = m.group(3)
    if minute > 59:
        return None
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        if meridiem == "pm" and hour != 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
    elif hour > 23:
        return None
    return hour, minute


def parse_when(text: str, now: datetime, tz_name: str | None = None):
    """Parse a reminder time. Returns (due_utc, tz_label) or (None, error).

    Accepts: 'in 30m' / 'in 2h' / 'in 1d' / 'in 90 minutes',
    'tomorrow 9am', 'today 19:30', bare '9am' (today, or tomorrow
    if past), '2026-01-01 09:00', each optionally ending with a
    timezone ('9am PST', '2026-01-01 09:00 America/Los_Angeles').
    `now` must be timezone-aware.
    """
    raw = (text or "").strip()
    if not raw:
        return None, "Tell me when: `in 2h`, `tomorrow 9am`, or `2026-01-01 09:00`."
    tz, label_or_error = resolve_tz(tz_name)
    if tz is None:
        return None, label_or_error
    label = label_or_error
    # Trailing timezone token wins over the stored/default one.
    parts = raw.rsplit(None, 1)
    if len(parts) == 2:
        maybe_tz, maybe_label = resolve_tz(parts[1])
        if "/" in parts[1] and maybe_tz is None:
            return None, maybe_label
        if maybe_tz is not None and (
                parts[1].upper() in TZ_ABBREVS or "/" in parts[1]
                or re.fullmatch(r"[+-]\d{1,2}(:?\d{2})?", parts[1])):
            tz, label, raw = maybe_tz, maybe_label, parts[0].strip()
    local_now = now.astimezone(tz)
    lowered = raw.lower()

    m = re.fullmatch(
        r"in\s+(\d+)\s*(m|min|mins|minutes?|h|hr|hrs|hours?|d|days?|w|weeks?)",
        lowered)
    if m:
        amount = int(m.group(1))
        unit = m.group(2)
        if amount <= 0 or amount > 366 * 24 * 60:
            return None, "That is too far away — keep it within a year."
        if unit.startswith("m"):
            delta = timedelta(minutes=amount)
        elif unit.startswith("h"):
            delta = timedelta(hours=amount)
        elif unit.startswith("d"):
            delta = timedelta(days=amount)
        else:
            delta = timedelta(weeks=amount)
        return now + delta, label

    m = re.fullmatch(r"(today|tomorrow)\s+(.+)", lowered)
    if m:
        clock = _parse_clock(m.group(2))
        if clock is None:
            return None, "Use a time like `tomorrow 9am` or `today 19:30`."
        day = local_now.date() + (timedelta(days=1) if m.group(1) == "tomorrow"
                                  else timedelta())
        due = datetime(day.year, day.month, day.day, clock[0], clock[1], tzinfo=tz)
        if due <= now:
            return None, "That time is already past. Nothing was saved."
        return due.astimezone(timezone.utc), label

    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ t](.+))?", lowered)
    if m:
        clock = _parse_clock(m.group(4)) if m.group(4) else (9, 0)
        if clock is None:
            return None, "Use a date and time like `2026-01-01 09:00`."
        try:
            due = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                           clock[0], clock[1], tzinfo=tz)
        except ValueError:
            return None, "That date does not exist. Nothing was saved."
        if due <= now:
            return None, "That time is already past. Nothing was saved."
        return due.astimezone(timezone.utc), label

    clock = _parse_clock(lowered)
    if clock is not None:
        due = datetime(local_now.year, local_now.month, local_now.day,
                       clock[0], clock[1], tzinfo=tz)
        if due <= now:
            due += timedelta(days=1)
        return due.astimezone(timezone.utc), label

    return None, ("I could not read that time. Try `in 2h`, `tomorrow 9am`, "
                  "`19:30 PST`, or `2026-01-01 09:00`. Nothing was saved.")


def new_state() -> dict:
    return {"reminders": [], "tz": {}}


def add_reminder(state: dict, *, user_id, user_name, channel_id, guild_id,
                 text, due_utc: datetime, repeat="none", who="self",
                 target_ids=(), tz_label="UTC", now: datetime) -> dict:
    repeat = repeat if repeat in REPEATS else "none"
    reminder = {
        "id": uuid.uuid4().hex[:8],
        "user_id": int(user_id),
        "user_name": user_name or "unknown",
        "channel_id": int(channel_id) if channel_id else None,
        "guild_id": int(guild_id) if guild_id else None,
        "text": (text or "").strip()[:500],
        "due_at": due_utc.astimezone(timezone.utc).isoformat(),
        "repeat": repeat,
        "who": "both" if who == "both" else "self",
        "target_ids": [int(i) for i in target_ids] or [int(user_id)],
        "tz": tz_label,
        "created_at": now.astimezone(timezone.utc).isoformat(),
        "last_fired_for": None,
    }
    state.setdefault("reminders", []).append(reminder)
    return reminder


def list_reminders(state: dict, user_id) -> list[dict]:
    mine = [r for r in state.get("reminders") or []
            if int(r.get("user_id", -1)) == int(user_id)
            or int(user_id) in [int(i) for i in r.get("target_ids") or []]]
    return sorted(mine, key=lambda r: r.get("due_at") or "")


def cancel_reminder(state: dict, reminder_id: str, user_id) -> bool:
    """Only the creator can cancel. Returns True when removed."""
    reminders = state.get("reminders") or []
    for i, reminder in enumerate(reminders):
        if (reminder.get("id") == (reminder_id or "").strip().lower()
                and int(reminder.get("user_id", -1)) == int(user_id)):
            del reminders[i]
            return True
    return False


def due_reminders(state: dict, now: datetime) -> list[dict]:
    """Reminders due at `now`, with state already advanced.

    One-offs are removed, repeats roll to their next occurrence
    (skipping missed ones), and last_fired_for records the exact
    occurrence — so persisting state before sending makes firing
    exactly-once across restarts. Caller must save state, then send.
    """
    due = []
    remaining = []
    for reminder in state.get("reminders") or []:
        try:
            due_at = datetime.fromisoformat(reminder["due_at"])
        except (KeyError, ValueError):
            remaining.append(reminder)
            continue
        if due_at > now or reminder.get("last_fired_for") == reminder["due_at"]:
            remaining.append(reminder)
            continue
        fired = dict(reminder)
        reminder["last_fired_for"] = reminder["due_at"]
        repeat = reminder.get("repeat") or "none"
        if repeat in ("daily", "weekly"):
            step = timedelta(days=1 if repeat == "daily" else 7)
            next_due = due_at
            while next_due <= now:
                next_due += step
            reminder["due_at"] = next_due.isoformat()
            remaining.append(reminder)
        due.append(fired)
    state["reminders"] = remaining
    return due


def format_reminder(reminder: dict) -> str:
    due = (reminder.get("due_at") or "")[:16].replace("T", " ")
    repeat = reminder.get("repeat") or "none"
    suffix = "" if repeat == "none" else f" ({repeat})"
    who = "both of you" if reminder.get("who") == "both" else "you"
    return (f"`{reminder.get('id')}` — {due} UTC{suffix} — "
            f"{reminder.get('text')} (for {who})")

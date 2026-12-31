"""Keepsake v10.3 pure logic.

Everything here is offline and testable with a fake clock: the
two-person lock, exactly-once daily/weekly claims, anniversary
countdowns, duplicate-photo hashing, scheduled-letter date gate,
album-export zip building, multi-photo partial-failure handling,
and random-ayah picking without recent repeats.

bot.py owns Discord, HTTP and persistence; this module owns the
decisions. Plain language only in anything returned for Discord.
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

# Daily-post kinds a person can toggle / retime with /posts.
POST_KINDS = ("countdowns", "adhan", "quran", "daily-memory",
              "hadith", "adhkar-morning", "adhkar-evening")
POST_LABELS = {
    "countdowns": "countdowns (#countdowns)",
    "adhan": "adhan (#adhan)",
    "quran": "quran (#quran)",
    "daily-memory": "daily memory (on this day)",
    "hadith": "hadith of the day (#deen)",
    "adhkar-morning": "morning adhkar (#deen)",
    "adhkar-evening": "evening adhkar (#deen)",
}
DEFAULT_TIMES = {
    "countdowns": "08:00",
    "adhan": "06:00",       # morning prayer-times post
    "quran": "08:00",
    "daily-memory": "08:00",
    "hadith": "08:00",
    "adhkar-morning": "07:00",
    "adhkar-evening": "16:30",
}
RECENT_AYAH_KEEP = 60

# Pre-locked to the two people, by hash only — raw ids are never
# stored in this public repo. The owner can change or reset the
# pair in Discord, which overrides this seed and persists.
SEED_OWNER_HASH = "7898aaae4e1f5073584d52307d1bc659d3c49a40cf5a4a5703b1a967561c15fc"
SEED_OWNER_NAME = "Elijah"
SEED_SECOND_HASH = "8580eaecfc666ea6d974475cc4fc3a354ebd7913d9cfda6c55a54c9c3879bec8"
SEED_SECOND_NAME = "Amina"


def id_hash(user_id) -> str:
    return hashlib.sha256(str(user_id).encode()).hexdigest()


def seed_role(user_id) -> str | None:
    digest = id_hash(user_id)
    if digest == SEED_OWNER_HASH:
        return "owner"
    if digest == SEED_SECOND_HASH:
        return "second"
    return None
ALBUM_MAX_PHOTOS = 50
ALBUM_MAX_TOTAL_BYTES = 24 * 1024 * 1024
AUDIO_MAX_BYTES = 8 * 1024 * 1024
ADHAN_LATE_WINDOW_MINUTES = 10


def new_state() -> dict:
    return {
        # The two people: owner who ran /setup or /lock, and the
        # second person they picked. Empty second = not locked yet.
        "lock": {"owner_id": None, "owner_name": "", "second_id": None,
                 "second_name": "", "guild_id": None,
                 "seed_disabled": False, "seed_people": {}},
        "posts": {kind: {"enabled": True, "time": DEFAULT_TIMES[kind]}
                  for kind in POST_KINDS},
        # Daily memory target channel (set by /daily on in-channel).
        "daily_memory": {"channel_id": None, "guild_id": None},
        "weekly_backup": {"enabled": True, "last_week": None},
        # Exactly-once claims: {bucket: {key: iso timestamp}}.
        "posted": {},
        # Adhan prayer posts already sent: {"user:date:prayer": iso}.
        "adhan_notified": {},
        # Last failed attempt per daily kind (hourly retry, no spam).
        "attempts": {},
        "recent_ayahs": [],
        # Nightly DM check-in, per person.
        "checkin": {"users": {}},
        # {user_id: {date: {item: "done"|"notyet"}}}
        "checkins": {},
        # {user_id: {item: {"last": date, "count": n}}}
        "streaks": {},
    }


def ensure_state(state: dict | None) -> dict:
    base = new_state()
    if not isinstance(state, dict):
        return base
    for key, value in base.items():
        if key not in state or not isinstance(state[key], type(value)):
            state[key] = value
    lock = state["lock"]
    for key, value in base["lock"].items():
        lock.setdefault(key, value)
    for kind in POST_KINDS:
        entry = state["posts"].setdefault(
            kind, {"enabled": True, "time": DEFAULT_TIMES[kind]})
        entry.setdefault("enabled", True)
        if not parse_time(entry.get("time")):
            entry["time"] = DEFAULT_TIMES[kind]
    state["daily_memory"].setdefault("channel_id", None)
    state["daily_memory"].setdefault("guild_id", None)
    state["weekly_backup"].setdefault("enabled", True)
    state["weekly_backup"].setdefault("last_week", None)
    if not isinstance(state["recent_ayahs"], list):
        state["recent_ayahs"] = []
    state["checkin"].setdefault("users", {})
    return state


_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun",
           "jul", "aug", "sep", "oct", "nov", "dec")


def human_date(value) -> str:
    """'2027-01-14' -> 'jan 14'. Plain, how a person writes it."""
    try:
        day = date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return str(value or "")
    return f"{_MONTHS[day.month - 1]} {day.day}"


def checkin_settings(state: dict, user_id) -> dict:
    users = state.setdefault("checkin", {}).setdefault("users", {})
    entry = users.setdefault(str(user_id), {"enabled": True, "time": "21:00"})
    entry.setdefault("enabled", True)
    if not parse_time(entry.get("time")):
        entry["time"] = "21:00"
    return entry


def checkin_due(state: dict, user_id, now_utc: datetime,
                tz_name: str | None) -> str | None:
    entry = checkin_settings(state, user_id)
    if not entry.get("enabled", True):
        return None
    local = local_now(now_utc, tz_name)
    if local.time() < (parse_time(entry.get("time")) or time(21, 0)):
        return None
    key = local.date().isoformat()
    if already_claimed(state, f"checkin:{user_id}", key):
        return None
    return key


def record_checkin(state: dict, user_id, day_iso: str, item: str,
                   status: str) -> dict:
    """Record done/not-yet for one check-in item; update the streak
    on done. Returns the day's item map."""
    days = state.setdefault("checkins", {}).setdefault(str(user_id), {})
    items = days.setdefault(day_iso, {})
    items[item] = status
    if status == "done":
        streaks = state.setdefault("streaks", {}).setdefault(str(user_id), {})
        streak = streaks.setdefault(item, {"last": None, "count": 0})
        if streak.get("last") != day_iso:
            try:
                yesterday = (date.fromisoformat(day_iso) - timedelta(days=1)).isoformat()
            except ValueError:
                yesterday = None
            streak["count"] = streak.get("count", 0) + 1 if streak.get("last") == yesterday else 1
            streak["last"] = day_iso
    return items


# ---------------------------------------------------------------- lock

def lock_pair(state: dict) -> tuple[int | None, int | None]:
    lock = (state or {}).get("lock") or {}
    def _id(value):
        try:
            return int(value) if value else None
        except (TypeError, ValueError):
            return None
    return _id(lock.get("owner_id")), _id(lock.get("second_id"))


def is_locked(state: dict) -> bool:
    owner, second = lock_pair(state)
    if owner and second and owner != second:
        return True
    lock = (state or {}).get("lock") or {}
    return not lock.get("seed_disabled")


def seed_active(state: dict) -> bool:
    owner, second = lock_pair(state)
    if owner and second:
        return False
    return not ((state or {}).get("lock") or {}).get("seed_disabled")


def lock_allows(state: dict, user_id) -> bool | None:
    """True/False when the lock is set; None when not locked yet
    (caller falls back to the previous private-server behaviour)."""
    owner, second = lock_pair(state)
    if owner and second:
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return False
        return uid in (owner, second)
    if seed_active(state):
        return seed_role(user_id) is not None
    return None


def set_lock(state: dict, owner_id, owner_name, second_id, second_name,
             guild_id) -> tuple[bool, str]:
    try:
        owner_id, second_id = int(owner_id), int(second_id)
    except (TypeError, ValueError):
        return False, "Pick the other person from the list. Nothing was changed."
    if owner_id == second_id:
        return False, ("That is you — pick the other person, so Keepsake "
                       "is locked to the two of you. Nothing was changed.")
    state["lock"] = {
        "owner_id": owner_id, "owner_name": owner_name or "",
        "second_id": second_id, "second_name": second_name or "",
        "guild_id": int(guild_id) if guild_id else None,
        "seed_disabled": True, "seed_people": {},
    }
    return True, (f"Locked. Keepsake is now just for you and "
                  f"{second_name or 'the other person'} — nobody else "
                  f"can use it.")


def clear_lock(state: dict) -> None:
    # Reset overrides the seed too, and persists.
    state["lock"] = new_state()["lock"]
    state["lock"]["seed_disabled"] = True


def note_seed_user(state: dict, user_id, name: str = "") -> bool:
    """Learn a seed person's id/name when they show up, so boards
    and check-in DMs can reach them. Returns True when changed."""
    role = seed_role(user_id)
    if role is None or not seed_active(state):
        return False
    people = state["lock"].setdefault("seed_people", {})
    entry = {"id": int(user_id),
             "name": name or (SEED_OWNER_NAME if role == "owner"
                              else SEED_SECOND_NAME)}
    if people.get(role) == entry:
        return False
    people[role] = entry
    return True


def seed_people(state: dict) -> list[dict]:
    people = ((state or {}).get("lock") or {}).get("seed_people") or {}
    return [people[role] for role in ("owner", "second") if people.get(role)]


def lock_status_text(state: dict) -> str:
    if seed_active(state):
        return (f"locked to {SEED_OWNER_NAME} and {SEED_SECOND_NAME}. "
                f"nobody else can use keepsake. the owner can run "
                f"/lock to change the pair, or /lock reset to unlock.")
    if not is_locked(state):
        return ("Not locked yet. The owner can run /lock and pick the "
                "other person — after that, Keepsake is just for the "
                "two of you and nobody else can use it.")
    lock = state["lock"]
    return (f"Locked to the two of you: {lock.get('owner_name') or 'the owner'} "
            f"and {lock.get('second_name') or 'the other person'}. "
            f"Nobody else can use Keepsake. The owner can run /lock "
            f"to change the other person, or /lock reset to unlock.")


# ---------------------------------------------------------------- times

_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_time(text) -> time | None:
    match = _TIME_RE.match(str(text or "").strip())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return time(hour, minute)


def format_time(text) -> str:
    parsed = parse_time(text)
    return parsed.strftime("%H:%M") if parsed else "08:00"


def resolve_tz(name: str | None):
    try:
        return ZoneInfo(name) if name else timezone.utc
    except Exception:
        return timezone.utc


def local_now(now_utc: datetime, tz_name: str | None) -> datetime:
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    return now_utc.astimezone(resolve_tz(tz_name))


def claim_once(state: dict, bucket: str, key: str, now_iso: str) -> bool:
    """Exactly-once claim. True the first time a bucket+key is
    claimed; the caller saves state before sending, so a restart
    can never post the same thing twice."""
    posted = state.setdefault("posted", {})
    entries = posted.setdefault(bucket, {})
    if key in entries:
        return False
    entries[key] = now_iso
    # Keep claims bounded: drop keys older than ~400 days by count.
    if len(entries) > 500:
        for old in sorted(entries)[: len(entries) - 500]:
            entries.pop(old, None)
    return True


def already_claimed(state: dict, bucket: str, key: str) -> bool:
    return key in ((state.get("posted") or {}).get(bucket) or {})


def daily_due(state: dict, kind: str, now_utc: datetime,
              tz_name: str | None) -> str | None:
    """Local date key when today's post for `kind` is due (enabled,
    at/after its time in the saved timezone, not yet claimed)."""
    entry = (state.get("posts") or {}).get(kind) or {}
    if not entry.get("enabled", True):
        return None
    local = local_now(now_utc, tz_name)
    due_at = parse_time(entry.get("time")) or time(8, 0)
    if local.time() < due_at:
        return None
    key = local.date().isoformat()
    if already_claimed(state, kind, key):
        return None
    return key


def attempt_due(state: dict, kind: str, now_utc: datetime,
                min_gap_hours: float = 1.0) -> bool:
    """Hourly retry gate after a failed fetch (no API hammering)."""
    last = (state.get("attempts") or {}).get(kind)
    if not last:
        return True
    try:
        when = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
    except ValueError:
        return True
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return now_utc - when >= timedelta(hours=min_gap_hours)


def mark_attempt(state: dict, kind: str, now_iso: str) -> None:
    state.setdefault("attempts", {})[kind] = now_iso


def week_key(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def weekly_backup_due(state: dict, now_utc: datetime,
                      tz_name: str | None) -> str | None:
    """Week key when the weekly backup DM is due: enabled, Monday
    09:00 (saved timezone) or later that week, not yet sent."""
    weekly = state.get("weekly_backup") or {}
    if not weekly.get("enabled", True):
        return None
    local = local_now(now_utc, tz_name)
    monday = local.date() - timedelta(days=local.weekday())
    due_at = datetime.combine(monday, time(9, 0), tzinfo=local.tzinfo)
    if local < due_at:
        return None
    key = week_key(local.date())
    if weekly.get("last_week") == key:
        return None
    return key


# ---------------------------------------------------------------- countdowns

def next_occurrence(saved: date, today: date) -> date:
    """Next yearly occurrence of a saved date, today included.
    29 Feb falls on 28 Feb in non-leap years."""
    def _in_year(year):
        try:
            return date(year, saved.month, saved.day)
        except ValueError:  # 29 Feb
            return date(year, 2, 28)
    candidate = _in_year(today.year)
    if candidate < today:
        candidate = _in_year(today.year + 1)
    return candidate


def countdown_entries(dates: list, today: date) -> list[dict]:
    """[{label, saved, next, days, years}] soonest first."""
    out = []
    for entry in dates or []:
        try:
            saved = date.fromisoformat(str(entry.get("date"))[:10])
        except (ValueError, TypeError):
            continue
        nxt = next_occurrence(saved, today)
        out.append({
            "label": entry.get("label") or "Important date",
            "saved": saved, "next": nxt,
            "days": (nxt - today).days,
            "years": nxt.year - saved.year,
        })
    out.sort(key=lambda e: (e["days"], e["label"]))
    return out


def countdown_text(dates: list, today: date) -> tuple[str, bool]:
    """(body, ping_both). Advance reminders at 7 days, 1 day and
    on the day are called out and ping both people."""
    entries = countdown_entries(dates, today)
    if not entries:
        return "", False
    lines, ping = [], False
    for entry in entries:
        label, days = entry["label"], entry["days"]
        years = entry["years"]
        year_note = f" ({years} year{'s' if years != 1 else ''})" if years > 0 else ""
        if days == 0:
            lines.append(f"today — {label}{year_note}")
            ping = True
        elif days == 1:
            lines.append(f"tomorrow — {label}{year_note}")
            ping = True
        elif days == 7:
            lines.append(f"in 7 days — {label}{year_note} ({human_date(entry['next'])})")
            ping = True
        else:
            lines.append(
                f"{label} — {days} day{'s' if days != 1 else ''} "
                f"({human_date(entry['next'])}){year_note}")
    return "\n".join(lines), ping


# ---------------------------------------------------------------- duplicates

def content_hash(data: bytes | None) -> str | None:
    if not data:
        return None
    return hashlib.sha256(data).hexdigest()


def find_duplicate(entries: list, digest: str | None) -> dict | None:
    if not digest:
        return None
    for entry in entries or []:
        if entry.get("content_hash") == digest:
            return entry
    return None


def duplicate_text(original: dict, board_name: str = "the vault") -> str:
    link = original.get("jump_url") or ""
    when = original.get("date") or (original.get("created_at") or "")[:10]
    caption = (original.get("caption") or "").strip()
    detail = f" from {when}" if when else ""
    if caption:
        detail += f" — “{caption[:60]}”"
    text = (f"That photo is already saved in {board_name}{detail}, "
            f"so I did not save it twice.")
    if link:
        text += f"\nOriginal: {link}"
    text += "\nRun /vault list to check what is saved."
    return text


# ---------------------------------------------------------------- scheduled letters

def parse_open_on(text) -> tuple[str | None, str | None]:
    """(iso_date|None, error|None) for an optional open_on date."""
    if text is None or str(text).strip() == "":
        return None, None
    cleaned = str(text).strip().replace("/", "-")
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError:
        return None, ("Use a date like 2027-02-14 for when the letter "
                      "can open. Nothing was saved.")
    return parsed.isoformat(), None


def letter_open_block(letter: dict, today: date) -> str | None:
    """Plain refusal when a scheduled letter is still sealed by
    date, else None. Metadata (the date) is fine to show."""
    open_on = (letter or {}).get("open_on")
    if not open_on:
        return None
    try:
        when = date.fromisoformat(str(open_on)[:10])
    except ValueError:
        return None
    if today >= when:
        return None
    return f"sealed until {human_date(when)}"


# ---------------------------------------------------------------- multi-photo

async def process_multi_photo(photos: list, add_one) -> list[dict]:
    """Add photos one by one. add_one(photo) -> (ok, message).
    Every photo gets its own honest result; one failure never
    stops or hides the others."""
    results = []
    for index, photo in enumerate(photos, start=1):
        try:
            ok, message = await add_one(photo)
        except Exception:
            ok, message = False, "I could not save that one. Try it again on its own."
        results.append({"index": index, "ok": bool(ok), "message": message})
    return results


def multi_photo_summary(results: list[dict]) -> str:
    saved = sum(1 for r in results if r["ok"])
    lines = [f"Saved {saved} of {len(results)} photos."]
    for result in results:
        mark = "Saved" if result["ok"] else "Not saved"
        lines.append(f"Photo {result['index']}: {mark} — {result['message']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- album export

def _safe_filename(name: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(name or "")).strip("-.")
    return cleaned[:80] or fallback


async def build_album_zip(entries: list, month: str, download,
                          max_photos: int = ALBUM_MAX_PHOTOS,
                          max_total: int = ALBUM_MAX_TOTAL_BYTES) -> dict:
    """Zip of the actual photo files for a month.

    download(entry) -> bytes|None (async). Bounded count and total
    size; every photo that could not be included is reported.
    Returns {zip_bytes, included, failed:[messages], skipped}."""
    ordered = sorted(entries or [], key=lambda e: e.get("created_at") or "")
    included, failed = [], []
    total = 0
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for index, entry in enumerate(ordered, start=1):
            label = (entry.get("caption") or "").strip()[:40] or f"photo {index}"
            if len(included) >= max_photos:
                failed.append(f"{label}: left out — album limit is {max_photos} photos")
                continue
            try:
                data = await download(entry)
            except Exception:
                data = None
            if not data:
                failed.append(f"{label}: I could not download it")
                continue
            if total + len(data) > max_total:
                failed.append(f"{label}: left out — album would be too large to send")
                continue
            url_name = (entry.get("url") or "").split("?")[0].rstrip("/").split("/")[-1]
            ext = url_name.rsplit(".", 1)[-1].lower() if "." in url_name else "jpg"
            if ext not in ("jpg", "jpeg", "png", "gif", "webp"):
                ext = "jpg"
            when = entry.get("date") or month
            filename = _safe_filename(
                f"{when}-{index:03d}-{label}", f"{when}-{index:03d}") + f".{ext}"
            archive.writestr(filename, data)
            total += len(data)
            included.append(filename)
        index_lines = [f"Keepsake album — {month}",
                       f"{len(included)} photos included.", ""]
        index_lines += included
        if failed:
            index_lines += ["", "Not included:"] + failed
        archive.writestr("index.txt", "\n".join(index_lines) + "\n")
    return {"zip_bytes": buffer.getvalue(), "included": included,
            "failed": failed, "total_bytes": total}


# ---------------------------------------------------------------- daily ayah

def pick_ayah_key(recent: list, rng, total_verses: int, index_to_key) -> str | None:
    """A random ayah key that is not in the recent list."""
    recent_set = set(recent or [])
    for _ in range(200):
        key = index_to_key(rng.randrange(total_verses))
        if key and key not in recent_set:
            return key
    # Recent list covers (nearly) everything — fall back to any key.
    return index_to_key(rng.randrange(total_verses))


def remember_ayah(state: dict, key: str) -> None:
    recent = [k for k in state.get("recent_ayahs") or [] if k != key]
    recent.append(key)
    state["recent_ayahs"] = recent[-RECENT_AYAH_KEEP:]


def audio_filename(key: str) -> str:
    return f"recitation-{str(key).replace(':', '-')}.mp3"


# ---------------------------------------------------------------- adhan

def adhan_due_window(timings: dict, tz_name: str, date_iso: str,
                     now_utc: datetime, already: set,
                     late_minutes: int = ADHAN_LATE_WINDOW_MINUTES) -> tuple[list, list]:
    """(due_now, expired) prayer names for one person today.

    Due = prayer time reached within the late window and not yet
    posted (restart recovery). Expired = long past and never
    posted — mark them done silently, never repost old prayers."""
    from datetime import datetime as _dt
    try:
        tz = ZoneInfo(tz_name or "UTC")
    except Exception:
        tz = timezone.utc
    try:
        day = date.fromisoformat(str(date_iso)[:10])
    except ValueError:
        return [], []
    due, expired = [], []
    for prayer, value in (timings or {}).items():
        parsed = parse_time(value)
        if parsed is None or prayer in already:
            continue
        when = _dt.combine(day, parsed, tzinfo=tz)
        if when <= now_utc < when + timedelta(minutes=late_minutes):
            due.append(prayer)
        elif now_utc >= when + timedelta(minutes=late_minutes):
            expired.append(prayer)
    order = ["Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha"]
    due.sort(key=lambda p: order.index(p) if p in order else 99)
    return due, expired

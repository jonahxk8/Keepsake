"""Keepsake — a private memory keeper for a two-person server.

Features (twenty-four now, plus auto-setup):
  1. Memory Vault — photos in #memories are auto-indexed by month.
  2. Photo Journal — add a note to any photo.
  3. Safe Keeper — find / count / export saved photos.
  4. Private Letters — sealed letters only the two of you can open.
  5. Date Night — both enter ideas, the bot picks one at random.
  6. Movie Night — both enter titles, the bot picks one, then rate it.
  7. Love Notes — one-line notes, text or voice, saved for two.
  8. Cook Together — both enter dishes, the bot picks one, cook it together.
  9. Reading Hour — a timer, then you both share a favourite line.
  10. Future Home — its own board for photos of your future home.
  11. Cozy with Pets — pet photos, saved on their own.
  12. Sunset for Two — one sunset photo each, per day, side by side.
  13. Favourite Verse — both share a verse + one line about it.
  14. Dua for Each Other — a sealed dua only the person it is for can open.
  15. Matching Outfits — one outfit photo each, per day, side by side.
  16. Pray Together — agree a time, the bot pings you both.
  17. Adhan — prayer-time pings, each in your own city and timezone,
      from the free Aladhan API (no key needed).
  18. Dua List — a shared list of duas in #duas, mark them answered.
  19. Allah's Names — learn the 99 Names, one at a time, together.
  20. Nikah Deen Prep — one deen goal every 2 weeks, done together.
  21. Surah Challenge — memorise a short surah together.
  22. Quran — the whole Quran from Quran.com (API v4, fetched on
      demand): read a surah, one ayah, search, random ayah, juz,
      Mushaf page, audio, tafsir, word-by-word, verse of the day,
      bookmarks, a 30-day reading plan, and your translation,
      reciter and tafsir choices. It can also join your voice
      channel and recite a surah, ayah by ayah.
  23. Photo Pot — one command draws a random photo challenge from
      the 500-ideas list; both of you have to do it.
  24. Game Pot — one command draws a random game for two from the
      500-ideas list; both of you have to do it.
  25. Paged help — /help (or ,help) opens on the category
      list, with only the category menu. Pick a category and flip
      through its pages of 10 with Prev / Next. Each help shows
      only the form it was opened with (,help shows only ,
      commands), and Setup is only shown to the server owner in
      ,help. Only , works as a prefix for every command.      is not a prefix any more.
  26. Adhan DMs — prayer-time pings go to the channel and to your
      DMs, so you get the reminder either way.

Setup is one command: /setup (or ,setup). It creates the category
"Our Memories" with #memories, #journal, #letters and #notes, reusing any
that already exist. No channel IDs or config to fill in by hand.

Run: python bot.py   (needs DISCORD_TOKEN in the environment)
"""

from __future__ import annotations

import asyncio
import ctypes.util
import io
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

import logic
from keepsake import __version__ as KEEPSAKE_VERSION
from keepsake import backup as backup_mod
from keepsake import legacy as legacy_mod
from keepsake import onboarding as onboarding_mod
from keepsake import reminders as reminders_mod
from keepsake import goals as goals_mod
from keepsake import v103 as v103_mod
from keepsake import islamic as islamic_mod
from keepsake import ask as ask_mod
from keepsake import health as health_mod
from keepsake import records as records_mod
from keepsake.auth import AuthPolicy, RateLimiter
from keepsake.config import load_settings
from keepsake.httpclient import fetch_bytes, fetch_json
from keepsake.links import LinkRefresher
from keepsake.logsetup import setup_logging
from keepsake.metrics import Metrics
from keepsake.store import Store

# ---------------------------------------------------------------- config

TOKEN = os.environ.get("DISCORD_TOKEN", "").strip()
# Railway: mount a Volume at /data and set DATA_DIR=/data.
# Locally / on Railway without a volume it defaults to ./data.
SETTINGS = load_settings()
DATA_DIR = SETTINGS.data_dir
DATA_DIR.mkdir(parents=True, exist_ok=True)
logger = setup_logging()
for _problem in SETTINGS.problems:
    logger.warning("Config: %s", _problem)
if not DATA_DIR.is_absolute():
    logger.warning(
        "DATA_DIR=%s is relative. On Railway this loses data on redeploy "
        "unless a Volume is mounted and DATA_DIR=/data is set.", DATA_DIR)
AUTH = AuthPolicy(SETTINGS.user_ids, SETTINGS.owner_ids)
if not AUTH.configured:
    logger.info(
        "No operator allowlist set: Keepsake is locked to its two "
        "people (seeded by hash; the owner can change it with /lock).")
METRICS = Metrics()
RATE_LIMITER = RateLimiter(limit=8, window_seconds=60.0)
# Bounds concurrent expensive work (search/export/backup) so a burst
# cannot starve the event loop or the single SQLite writer.
EXPENSIVE_SEMAPHORE = asyncio.Semaphore(3)

MEMORIES_FILE = DATA_DIR / "memories.json"
JOURNAL_FILE = DATA_DIR / "journal.json"
LETTERS_FILE = DATA_DIR / "letters.json"
DATES_FILE = DATA_DIR / "dates.json"
MOVIES_FILE = DATA_DIR / "movies.json"
LOVENOTES_FILE = DATA_DIR / "lovenotes.json"
COOK_FILE = DATA_DIR / "cook.json"
READING_FILE = DATA_DIR / "reading.json"
FUTURE_HOME_FILE = DATA_DIR / "future_home.json"
PETS_FILE = DATA_DIR / "pets.json"
SUNSETS_FILE = DATA_DIR / "sunsets.json"
VERSES_FILE = DATA_DIR / "verses.json"
DUAS_FILE = DATA_DIR / "duas.json"
OUTFITS_FILE = DATA_DIR / "outfits.json"
PRAY_FILE = DATA_DIR / "pray.json"
ADHAN_FILE = DATA_DIR / "adhan.json"
DUA_LIST_FILE = DATA_DIR / "dua_list.json"
NAMES_FILE = DATA_DIR / "names.json"
NIKAH_PREP_FILE = DATA_DIR / "nikahprep.json"
SURAH_FILE = DATA_DIR / "surah.json"
QURAN_FILE = DATA_DIR / "quran.json"
QURAN_CACHE_FILE = DATA_DIR / "quran_cache.json"
POT_FILE = DATA_DIR / "pot.json"
ANNIVERSARIES_FILE = DATA_DIR / "anniversaries.json"
REMINDERS_FILE = DATA_DIR / "reminders.json"
ONBOARDING_FILE = DATA_DIR / "onboarding.json"
CHANNELS_FILE = DATA_DIR / "channels.json"
V103_FILE = DATA_DIR / "v103.json"
GOALS_FILE = DATA_DIR / "goals.json"

STORE_FILES = {
    "memories": MEMORIES_FILE, "journal": JOURNAL_FILE,
    "letters": LETTERS_FILE, "dates": DATES_FILE, "movies": MOVIES_FILE,
    "lovenotes": LOVENOTES_FILE, "cook": COOK_FILE, "reading": READING_FILE,
    "future_home": FUTURE_HOME_FILE, "pets": PETS_FILE,
    "sunsets": SUNSETS_FILE, "verses": VERSES_FILE, "duas": DUAS_FILE,
    "outfits": OUTFITS_FILE, "pray": PRAY_FILE, "adhan": ADHAN_FILE,
    "dua_list": DUA_LIST_FILE, "names": NAMES_FILE,
    "nikahprep": NIKAH_PREP_FILE, "surah": SURAH_FILE,
    "quran": QURAN_FILE, "quran_cache": QURAN_CACHE_FILE,
    "pot": POT_FILE, "anniversaries": ANNIVERSARIES_FILE,
    "reminders": REMINDERS_FILE, "onboarding": ONBOARDING_FILE,
    "channels": CHANNELS_FILE, "v103": V103_FILE, "goals": GOALS_FILE,
}
_FILE_TO_STORE = {str(path): name for name, path in STORE_FILES.items()}

# Legacy recovery only: v10.2 briefly had an optional sealed-
# content key, removed in v10.2.1 at the owner's request. If that
# key is still in the environment it is used once at boot to
# migrate any ciphertext it wrote back to plaintext; it is never
# required, prompted for, or mentioned in normal operation.
_LEGACY_SEALED_KEY = (os.environ.get("KEEPSAKE_ENCRYPTION_KEY") or "").strip() or None
STORE = Store(DATA_DIR, enabled=SETTINGS.db_enabled,
              legacy_key=_LEGACY_SEALED_KEY)
if STORE.db_ok:
    for _report in STORE.migrate_all(STORE_FILES):
        if _report["action"] in ("imported", "corrupt", "failed"):
            logger.info("Migration %s: %s (%s records, %s invalid) %s",
                        _report["store"], _report["action"],
                        _report["imported"], _report["invalid"], _report["note"])
else:
    logger.error("Database unavailable (%s); JSON-only mode. "
                 "Search/backup still work from JSON.", STORE.db_error)

CATEGORY_NAME = "Our Memories"
# Plain one-word channel names. Setup/repair rename the old
# channels in place (same channel, same history) to these.
CHANNEL_NAMES = {
    "memories": "memories",
    "journal": "journal",
    "letters": "letters",
    "lovenotes": "notes",
    "futurehome": "home",
    "pets": "pets",
    "duas": "duas",
    "deen": "deen",
    "adhan": "adhan",
    "quran": "quran",
    "countdowns": "countdowns",
}
CHANNEL_OLD_NAMES = {
    "lovenotes": ["love-notes"],
    "futurehome": ["future-home"],
    "duas": ["dua-list"],
    "quran": ["daily-quran"],
    "countdowns": ["anniversary-countdowns"],
}
PAGE_SIZE = 10

# Camera-roll slash photos: size cap + the option help shown in Discord.
PHOTO_MAX_BYTES = 25 * 1024 * 1024
PHOTO_DESCRIBE = (
    "Pick a photo from your camera roll. "
    "If you also paste a message link, the photo wins."
)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
# Voice states: the bot needs to see who is in a voice channel
# before it can join one and recite. Not a privileged intent.
intents.voice_states = True


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def keepsake_embed(title: str, description: str = "") -> discord.Embed:
    """Wild-style embed: no colour set, plain title, no footer, no thumbnail.

    Wild (guard-fix/scripts/src/wild/embeds.ts) sets no colour at all,
    so the embed has no accent bar and blends into the chat. Do not add
    a colour back (not black, not dark grey).
    """
    return discord.Embed(title=title, description=description)


def message_embed(text: str) -> discord.Embed:
    """Wild-style small reply: the short text as the description of a
    colourless embed with no title. No plain-text replies anywhere."""
    return discord.Embed(description=text)


def load_json(path: Path, default: dict) -> dict:
    """Load a feature store via the Store layer: JSON mirror is
    checked by hash (rollback writes re-import), corrupt JSON falls
    back to the DB mirror and is never silently reset."""
    name = _FILE_TO_STORE.get(str(path), Path(path).stem)
    return STORE.load(name, Path(path), default)


def save_json(path: Path, data: dict) -> None:
    """Dual-write: atomic JSON mirror + SQLite transaction."""
    name = _FILE_TO_STORE.get(str(path), Path(path).stem)
    STORE.save(name, Path(path), data)


def load_memories() -> list:
    return load_json(MEMORIES_FILE, {"memories": []}).get("memories", [])


def load_journal() -> list:
    return load_json(JOURNAL_FILE, {"notes": []}).get("notes", [])


def load_letters() -> list:
    return load_json(LETTERS_FILE, {"letters": []}).get("letters", [])


def load_pick_session(path: Path) -> dict:
    data = load_json(path, {"entries": {}, "history": []})
    data.setdefault("entries", {})
    data.setdefault("history", [])
    return data


def load_dates() -> dict:
    return load_pick_session(DATES_FILE)


def load_movies() -> dict:
    return load_pick_session(MOVIES_FILE)


def load_love_notes() -> list:
    return load_json(LOVENOTES_FILE, {"notes": []}).get("notes", [])


def load_cook() -> dict:
    return load_pick_session(COOK_FILE)


def load_reading() -> dict:
    data = load_json(READING_FILE, {"active": None, "history": []})
    data.setdefault("active", None)
    data.setdefault("history", [])
    return data


def load_future_home() -> list:
    return load_json(FUTURE_HOME_FILE, {"photos": []}).get("photos", [])


def load_pets() -> list:
    return load_json(PETS_FILE, {"pets": []}).get("pets", [])


def load_sunsets() -> dict:
    data = load_json(SUNSETS_FILE, {"days": {}})
    data.setdefault("days", {})
    return data


def load_verses() -> dict:
    data = load_json(VERSES_FILE, {"pending": None, "history": []})
    data.setdefault("pending", None)
    data.setdefault("history", [])
    return data


def load_duas() -> list:
    return load_json(DUAS_FILE, {"duas": []}).get("duas", [])


def load_outfits() -> dict:
    data = load_json(OUTFITS_FILE, {"days": {}})
    data.setdefault("days", {})
    return data


def load_pray() -> dict:
    data = load_json(PRAY_FILE, {"times": []})
    data.setdefault("times", [])
    return data


def load_adhan() -> dict:
    data = load_json(ADHAN_FILE, {"users": {}, "cache": {}})
    data.setdefault("users", {})
    data.setdefault("cache", {})
    return data


def load_dua_list() -> list:
    return load_json(DUA_LIST_FILE, {"duas": []}).get("duas", [])


def load_names() -> dict:
    data = load_json(NAMES_FILE, {"pending": None, "learned": []})
    data.setdefault("pending", None)
    data.setdefault("learned", [])
    return data


def load_nikahprep() -> dict:
    data = load_json(NIKAH_PREP_FILE, {"active": None, "history": []})
    data.setdefault("active", None)
    data.setdefault("history", [])
    return data


def load_surah() -> dict:
    data = load_json(SURAH_FILE, {"active": None, "history": []})
    data.setdefault("active", None)
    data.setdefault("history", [])
    return data


def load_quran() -> dict:
    data = load_json(QURAN_FILE, logic.new_quran())
    base = logic.new_quran()
    for key, value in base.items():
        data.setdefault(key, value)
    return data


def load_quran_cache() -> dict:
    return load_json(QURAN_CACHE_FILE, {})


def save_cook(session: dict) -> None:
    save_pick_session(COOK_FILE, session)


def save_reading(state: dict) -> None:
    save_json(READING_FILE, state)


def save_future_home(photos: list) -> None:
    save_json(FUTURE_HOME_FILE, {"photos": photos})


def save_pets(pets: list) -> None:
    save_json(PETS_FILE, {"pets": pets})


def save_sunsets(store: dict) -> None:
    save_json(SUNSETS_FILE, store)


def save_verses(state: dict) -> None:
    save_json(VERSES_FILE, state)


def save_duas(duas: list) -> None:
    save_json(DUAS_FILE, {"duas": duas})


def save_outfits(store: dict) -> None:
    save_json(OUTFITS_FILE, store)


def save_pray(store: dict) -> None:
    save_json(PRAY_FILE, store)


def save_adhan(settings: dict) -> None:
    save_json(ADHAN_FILE, settings)


def save_dua_list(duas: list) -> None:
    save_json(DUA_LIST_FILE, {"duas": duas})


def save_names(state: dict) -> None:
    save_json(NAMES_FILE, state)


def save_nikahprep(state: dict) -> None:
    save_json(NIKAH_PREP_FILE, state)


def save_surah(state: dict) -> None:
    save_json(SURAH_FILE, state)


def save_quran(state: dict) -> None:
    save_json(QURAN_FILE, state)


def save_quran_cache(cache: dict) -> None:
    save_json(QURAN_CACHE_FILE, cache)


def load_pot() -> dict:
    data = load_json(POT_FILE, logic.new_pot_store())
    for kind in logic.POT_KINDS:
        data.setdefault(kind, logic.new_pot_state())
    return data


def save_pot(store: dict) -> None:
    save_json(POT_FILE, store)


def save_pick_session(path: Path, session: dict) -> None:
    save_json(path, session)


def save_dates(session: dict) -> None:
    save_pick_session(DATES_FILE, session)


def save_movies(session: dict) -> None:
    save_pick_session(MOVIES_FILE, session)


def save_love_notes(notes: list) -> None:
    save_json(LOVENOTES_FILE, {"notes": notes})


def save_memories(memories: list) -> None:
    save_json(MEMORIES_FILE, {"memories": memories})


def save_journal(notes: list) -> None:
    save_json(JOURNAL_FILE, {"notes": notes})


def save_letters(letters: list) -> None:
    save_json(LETTERS_FILE, {"letters": letters})


def load_anniversaries() -> list:
    return load_json(ANNIVERSARIES_FILE, {"dates": []}).get("dates", [])


def save_anniversaries(dates: list) -> None:
    save_json(ANNIVERSARIES_FILE, {"dates": dates})


def load_reminders() -> dict:
    data = load_json(REMINDERS_FILE, reminders_mod.new_state())
    data.setdefault("reminders", [])
    data.setdefault("tz", {})
    return data


def save_reminders(state: dict) -> None:
    save_json(REMINDERS_FILE, state)


def load_onboarding() -> dict:
    data = load_json(ONBOARDING_FILE, onboarding_mod.new_state())
    data.setdefault("users", {})
    return data


def save_onboarding(state: dict) -> None:
    save_json(ONBOARDING_FILE, state)


def load_channels_store() -> dict:
    data = load_json(CHANNELS_FILE, {"guilds": {}})
    data.setdefault("guilds", {})
    return data


def save_channels_store(data: dict) -> None:
    save_json(CHANNELS_FILE, data)


_V103_CACHE: dict | None = None


def load_v103() -> dict:
    global _V103_CACHE
    if _V103_CACHE is None:
        _V103_CACHE = v103_mod.ensure_state(
            load_json(V103_FILE, v103_mod.new_state()))
        if not SETTINGS.seed_lock:
            _V103_CACHE["lock"]["seed_disabled"] = True
    return _V103_CACHE


def save_v103(state: dict) -> None:
    global _V103_CACHE
    _V103_CACHE = v103_mod.ensure_state(state)
    save_json(V103_FILE, _V103_CACHE)


def load_goals() -> dict:
    return goals_mod.ensure_state(load_json(GOALS_FILE, goals_mod.new_state()))


def save_goals(state: dict) -> None:
    save_json(GOALS_FILE, goals_mod.ensure_state(state))


def goal_people(guild=None) -> list[dict]:
    """The two people, with names, for goal boards."""
    state = load_v103()
    lock = state.get("lock") or {}
    people = []
    owner, second = v103_mod.lock_pair(state)
    if owner:
        people.append({"id": owner, "name": lock.get("owner_name") or "one of you"})
    if second:
        people.append({"id": second, "name": lock.get("second_name") or "the other"})
    if v103_mod.seed_active(state):
        for person in v103_mod.seed_people(state):
            if person["id"] not in [p["id"] for p in people]:
                people.append(person)
    if guild is not None:
        members = {m.id: m for m in getattr(guild, "members", []) or []
                   if not getattr(m, "bot", False)}
        if v103_mod.seed_active(state) and len(people) < 2:
            for member in members.values():
                role = v103_mod.seed_role(member.id)
                if role and member.id not in [p["id"] for p in people]:
                    people.append({"id": member.id,
                                   "name": member.display_name})
        for person in people:
            member = members.get(person["id"])
            if member is not None:
                person["name"] = member.display_name
        if len(people) < 2:
            for uid in human_member_ids(guild):
                if uid not in [p["id"] for p in people] and uid in members:
                    people.append({"id": uid,
                                   "name": members[uid].display_name})
                if len(people) >= 2:
                    break
    return people[:2]


# ---------------------------------------------------------------- setup

def find_channel(guild: discord.Guild, name: str) -> discord.TextChannel | None:
    try:
        channels = list(guild.text_channels)
    except Exception:
        return None
    for channel in channels:
        if (getattr(channel, "name", "") or "").lower() == name.lower():
            return channel
    return None


def find_category(guild: discord.Guild, name: str) -> discord.CategoryChannel | None:
    for category in guild.categories:
        if category.name.lower() == name.lower():
            return category
    return None


async def do_setup(guild: discord.Guild) -> dict:
    """Create or reuse every channel. Idempotent.

    Existing channels are found by saved id first, then by their
    new name, then by an old name — and renamed in place to the
    plain name. Same channel, same history, never a duplicate.
    Returns {"category", "channels", "created", "renamed"}.
    """
    category = find_category(guild, CATEGORY_NAME)
    if category is None:
        category = await guild.create_category(CATEGORY_NAME)
    stored = _channel_ids().get(str(guild.id)) or {}
    channels: dict[str, discord.TextChannel] = {}
    created: list[str] = []
    renamed: list[str] = []
    for key, name in CHANNEL_NAMES.items():
        existing = None
        if stored.get(key) and hasattr(guild, "get_channel"):
            try:
                existing = guild.get_channel(int(stored[key]))
            except Exception:
                existing = None
        if existing is None:
            existing = find_channel(guild, name)
        if existing is None:
            for old_name in CHANNEL_OLD_NAMES.get(key, []):
                existing = find_channel(guild, old_name)
                if existing is not None:
                    break
        if existing is None:
            channels[key] = await guild.create_text_channel(name, category=category)
            created.append(f"#{name}")
            continue
        if (getattr(existing, "name", "") or "").lower() != name:
            old = existing.name
            try:
                await existing.edit(name=name)
                renamed.append(f"#{old} → #{name}")
            except Exception:
                logger.exception("Could not rename #%s to #%s", old, name)
        channels[key] = existing
    try:
        _persist_channel_ids(
            guild.id, {key: channel.id for key, channel in channels.items()})
    except Exception:
        logger.exception("Could not persist channel ids from setup")
    return {"category": category, "channels": channels,
            "created": created, "renamed": renamed}


# Channel routing by ID: /setup persists channel ids, and routing
# uses them thereafter so renaming a channel does not break
# auto-indexing. Name lookup remains the fallback (and backfills
# the id once) for installs that never re-ran /setup.
_CHANNEL_ID_CACHE: dict | None = None


def _channel_ids() -> dict:
    global _CHANNEL_ID_CACHE
    if _CHANNEL_ID_CACHE is None:
        _CHANNEL_ID_CACHE = load_channels_store().get("guilds") or {}
    return _CHANNEL_ID_CACHE


def _persist_channel_ids(guild_id, mapping: dict) -> None:
    guilds = _channel_ids()
    guilds[str(guild_id)] = {k: int(v) for k, v in mapping.items() if v}
    save_channels_store({"guilds": guilds})


def routed_channel(guild, key: str):
    if guild is None:
        return None
    stored = (_channel_ids().get(str(guild.id)) or {}).get(key)
    if stored:
        channel = guild.get_channel(int(stored)) if hasattr(guild, "get_channel") else None
        if channel is not None:
            return channel
    channel = find_channel(guild, CHANNEL_NAMES[key])
    if channel is None:
        for old_name in CHANNEL_OLD_NAMES.get(key, []):
            channel = find_channel(guild, old_name)
            if channel is not None:
                break
    if channel is not None:
        mapping = dict(_channel_ids().get(str(guild.id)) or {})
        if mapping.get(key) != channel.id:
            mapping[key] = channel.id
            try:
                _persist_channel_ids(guild.id, mapping)
            except Exception:
                logger.exception("Could not persist channel id for %s", key)
    return channel


def memories_channel(guild: discord.Guild) -> discord.TextChannel | None:
    return routed_channel(guild, "memories")


def letters_channel(guild: discord.Guild) -> discord.TextChannel | None:
    return routed_channel(guild, "letters")


def love_notes_channel(guild: discord.Guild) -> discord.TextChannel | None:
    return routed_channel(guild, "lovenotes")


def future_home_channel(guild: discord.Guild) -> discord.TextChannel | None:
    return routed_channel(guild, "futurehome")


def pets_channel(guild: discord.Guild) -> discord.TextChannel | None:
    return routed_channel(guild, "pets")


def dua_list_channel(guild: discord.Guild) -> discord.TextChannel | None:
    return routed_channel(guild, "duas")


def deen_channel(guild):
    return routed_channel(guild, "deen")


def adhan_channel(guild):
    return routed_channel(guild, "adhan")


def quran_channel(guild):
    return routed_channel(guild, "quran")


def countdowns_channel(guild):
    return routed_channel(guild, "countdowns")


async def post_to_deen(guild, embed) -> None:
    """Copy a deen update into #deen, the hub. Best effort only."""
    if guild is None:
        return
    channel = deen_channel(guild)
    if channel is None:
        return
    try:
        await channel.send(embed=embed)
    except Exception:
        pass


def human_member_ids(guild: discord.Guild) -> list[int]:
    # The lock defines the pair once the second person is picked.
    # An operator allowlist, when set, still wins. Before either,
    # preserve the original private-server behaviour.
    if AUTH.configured:
        return sorted(AUTH.user_ids | AUTH.owner_ids)
    state = load_v103()
    owner, second = v103_mod.lock_pair(state)
    if owner and second:
        return [owner, second]
    if v103_mod.seed_active(state):
        learned = [p["id"] for p in v103_mod.seed_people(state)]
        if learned:
            return learned
        # Nobody learned yet: guild humans, filtered by hash.
        return [m.id for m in guild.members
                if not m.bot and v103_mod.seed_role(m.id)]
    return [m.id for m in guild.members if not m.bot]


def is_authorized(user_id) -> bool:
    # The two seeded people can never be locked out — not by an
    # operator allowlist, not by a stored lock pair.
    if v103_mod.seed_role(user_id) is not None:
        return True
    # The server owner can never be locked out of their own bot;
    # they can always get in and fix the lock with /lock.
    try:
        if any(int(user_id) == int(g.owner_id) for g in bot.guilds
               if g.owner_id):
            return True
    except (TypeError, ValueError):
        pass
    if AUTH.configured:
        return AUTH.is_authorized(user_id)
    allowed = v103_mod.lock_allows(load_v103(), user_id)
    if allowed is not None:
        return allowed
    return True  # not locked yet: private-server behaviour


def is_sensitive_user(user_id, guild=None) -> bool:
    owner_id = guild.owner_id if guild is not None else None
    if v103_mod.seed_role(user_id) == "owner":
        return True
    if AUTH.configured:
        return AUTH.is_owner(user_id, owner_id) or (
            owner_id is not None and int(user_id) == int(owner_id))
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return False
    state = load_v103()
    lock_owner, _second = v103_mod.lock_pair(state)
    if lock_owner and uid == lock_owner:
        return True
    if v103_mod.seed_active(state) and v103_mod.seed_role(uid) == "owner":
        return True
    return owner_id is not None and uid == int(owner_id)


def primary_tz_name(guild=None) -> str | None:
    """Saved timezone for daily posts: the owner's reminder/adhan
    timezone, then the other person's, else None (UTC)."""
    ids: list[int] = []
    owner, second = v103_mod.lock_pair(load_v103())
    for uid in (owner, second):
        if uid:
            ids.append(uid)
    if guild is not None:
        for uid in human_member_ids(guild):
            if uid not in ids:
                ids.append(uid)
    reminder_tz = load_reminders().get("tz") or {}
    adhan_users = load_adhan().get("users") or {}
    for uid in ids:
        if reminder_tz.get(str(uid)):
            return reminder_tz[str(uid)]
        user = adhan_users.get(str(uid)) or {}
        if user.get("tz"):
            return user["tz"]
    return None


def user_tz_name(user_id, guild=None) -> str | None:
    reminder_tz = load_reminders().get("tz") or {}
    if reminder_tz.get(str(user_id)):
        return reminder_tz[str(user_id)]
    user = (load_adhan().get("users") or {}).get(str(user_id)) or {}
    if user.get("tz"):
        return user["tz"]
    return primary_tz_name(guild)


def sealed_available() -> tuple[bool, str]:
    """(ok, error). Sealed features pause only when legacy
    ciphertext from the removed v10.2 feature cannot be read;
    nothing is overwritten in that state."""
    if STORE.sealed_error:
        return False, (
            "Sealed letters/duas cannot be read right now. "
            "Nothing was changed, and the rest of Keepsake works.")
    return True, ""


def check_sealed_at_startup() -> None:
    """Migrate any legacy v10.2 ciphertext back to plaintext.

    Invisible in normal operation: with no ciphertext this does
    nothing and logs nothing. With ciphertext and the old key
    still in the environment, it backs up first, decrypts,
    rewrites plaintext, and verifies. With ciphertext and no
    usable key it logs a clear error and preserves every record
    untouched (sealed features pause; saves refuse)."""
    for name, path in (("letters", LETTERS_FILE), ("duas", DUAS_FILE)):
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except (ValueError, OSError):
            raw = {}
        mirrored = STORE._kv_get(name) or {}
        count = max(legacy_mod.count_legacy(name, raw),
                    legacy_mod.count_legacy(name, mirrored))
        if not count:
            continue
        default = {legacy_mod.SEALED_FIELDS[name][0]: []}
        try:
            # load_json decrypts legacy values in memory (raising
            # into sealed_error via the store when unreadable).
            data = load_json(path, default)
            if STORE.sealed_error:
                raise RuntimeError(STORE.sealed_error)
            create_full_backup("pre-legacy-sealed-restore")
            save_json(path, data)  # plaintext from here on
            check = json.loads(path.read_text(encoding="utf-8"))
            if legacy_mod.count_legacy(name, check):
                raise RuntimeError("legacy sealed restore did not verify")
            logger.info("Restored %s legacy sealed bodies in %s to "
                        "access-controlled storage (backup taken first)",
                        count, name)
        except Exception:
            STORE.sealed_error = STORE.sealed_error or (
                "legacy sealed content cannot be read")
            logger.error(
                "Legacy sealed content in %s cannot be read; sealed "
                "features are paused and the stored records are "
                "preserved untouched.", name)

def rate_limited(user_id, action: str) -> bool:
    if RATE_LIMITER.allow((action, int(user_id))):
        return False
    METRICS.rate_limited()
    return True


async def _deny_interaction(interaction, text: str) -> None:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(embed=message_embed(text), ephemeral=True)
        else:
            await interaction.response.send_message(embed=message_embed(text), ephemeral=True)
    except discord.DiscordException:
        pass


# ---------------------------------------------------------------- letters view

class LetterView(discord.ui.View):
    """Persistent 'Open' button for a sealed letter.

    timeout=None + a fixed custom_id per letter makes the button keep
    working after a restart, as long as the view is re-registered in
    setup_hook (see KeepsakeBot).

    Opening is permanent: the recipient's tap edits the sealed
    message in place to show the full letter, and the Open button
    goes away. The letter then stays in the channel forever — the
    seal is about who can open it, not secrecy after opening.
    """

    def __init__(self, letter_id: str):
        super().__init__(timeout=None)
        self.letter_id = letter_id
        button = discord.ui.Button(
            label="Open",
            style=discord.ButtonStyle.secondary,
            custom_id=f"keepsake_open:{letter_id}",
        )
        button.callback = self.open_letter
        self.add_item(button)

    async def open_letter(self, interaction: discord.Interaction):
        if not is_authorized(interaction.user.id):
            await _deny_interaction(interaction, "This letter is not for you.")
            return
        ok, error = sealed_available()
        if not ok:
            await _deny_interaction(interaction, error)
            return
        letters = load_letters()
        letter = next((x for x in letters if x.get("id") == self.letter_id), None)
        if letter is None:
            await interaction.response.send_message(embed=message_embed("That letter is gone."), ephemeral=True)
            return
        if not logic.can_open_letter(letter, interaction.user.id):
            await interaction.response.send_message(embed=message_embed("This letter is not for you."), ephemeral=True)
            return
        block = v103_mod.letter_open_block(
            letter, datetime.now(timezone.utc).date())
        if block:
            await interaction.response.send_message(
                embed=message_embed(block), ephemeral=True)
            return
        first_open = logic.mark_opened(letter, interaction.user.id)
        if first_open:
            save_letters(letters)
        text = letter.get("text", "")
        description = text if len(text) <= 4000 else text[:3997] + "..."
        if letter.get("photo_message_id"):
            description += f"\n\nPhoto message: {letter['photo_message_id']}"
        embed = keepsake_embed(f"Letter from {letter.get('author_name', 'unknown')}", description)
        # The reveal is the edit itself: the sealed message becomes
        # the full letter in the channel, the Open button goes away
        # (view=None), and it stays there forever. No ephemeral copy.
        # Re-tapping an already-opened letter just re-shows the same
        # embed — the button is gone from the message, so in practice
        # there is nothing left to tap.
        await interaction.response.edit_message(embed=embed, view=None)


def letter_sealed_embed(letter: dict) -> discord.Embed:
    when = v103_mod.human_date((letter.get("created_at") or "")[:10])
    lines = [f"from {letter.get('author_name', 'unknown')} · {when}"]
    if letter.get("open_on"):
        lines.append(f"sealed until {v103_mod.human_date(letter['open_on'])}")
    elif letter.get("sealed"):
        lines.append("sealed")
    else:
        lines.append("opened")
    return keepsake_embed("letter", "\n".join(lines))


# ---------------------------------------------------------------- sealed duas

class DuaView(discord.ui.View):
    """Persistent 'Open' button for a sealed dua.

    Same pattern as LetterView, except only the recipient — never
    the person who wrote it — can open it. Opening is permanent:
    the recipient's tap edits the sealed message in place to show
    the full dua, the Open button goes away, and it stays in the
    channel forever.
    """

    def __init__(self, dua_id: str):
        super().__init__(timeout=None)
        self.dua_id = dua_id
        button = discord.ui.Button(
            label="Open",
            style=discord.ButtonStyle.secondary,
            custom_id=f"keepsake_dua_open:{dua_id}",
        )
        button.callback = self.open_dua
        self.add_item(button)

    async def open_dua(self, interaction: discord.Interaction):
        if not is_authorized(interaction.user.id):
            await _deny_interaction(interaction, "This dua is for the other person.")
            return
        ok, error = sealed_available()
        if not ok:
            await _deny_interaction(interaction, error)
            return
        duas = load_duas()
        dua = next((x for x in duas if x.get("id") == self.dua_id), None)
        if dua is None:
            await interaction.response.send_message(embed=message_embed("That dua is gone."), ephemeral=True)
            return
        if not logic.can_open_dua(dua, interaction.user.id):
            await interaction.response.send_message(embed=message_embed("This dua is for the other person."), ephemeral=True)
            return
        first_open = logic.mark_dua_opened(dua, interaction.user.id)
        if first_open:
            save_duas(duas)
        text = dua.get("text", "")
        description = text if len(text) <= 4000 else text[:3997] + "..."
        embed = keepsake_embed(f"A dua from {dua.get('author_name', 'unknown')}", description)
        # Same as letters: the reveal is the edit itself, the Open
        # button goes away, and the dua stays in the channel.
        await interaction.response.edit_message(embed=embed, view=None)


def dua_sealed_embed(dua: dict) -> discord.Embed:
    when = v103_mod.human_date((dua.get("created_at") or "")[:10])
    status = "sealed" if dua.get("sealed") else "opened"
    return keepsake_embed(
        "dua", f"from {dua.get('author_name', 'unknown')} · {when}\n{status}")


# ---------------------------------------------------------------- paged help
#
# HelpView is persistent (timeout=None, fixed custom_ids) and is
# re-registered in setup_hook, so the category menu and the Prev /
# Next buttons keep working after a restart. It is stateless: the
# current category and page are read back from the message's own
# embed footer ("Memories — page 1 of 2" / "All categories"), so a
# view re-registered after a restart still knows where it is.
#
# The flavour (which prefix the help was opened with: "slash"
# or "comma") is baked into every custom_id, e.g.
# "keepsake_help_next:comma", so after a restart the pager still
# renders in that form. The index view has NO Prev / Next — only
# the category select. Inside a category the view has Prev / Next
# (flipping through that category's pages of 10, wrapping at the
# ends) plus the same select to jump to another category.
#
# Setup is only shown to the server owner when the flavour is
# "comma". That is decided fresh from each interaction (guild
# owner vs the person tapping), never stored on the view.
#
# There is NO global on_interaction handler in this bot. That is
# deliberate: in Wild, a global handler swallowed buttons it did
# not recognise and they answered "That button isn't available
# anymore". Component interactions here reach their view directly,
# and every custom_id this bot uses is listed in
# logic.is_recognised_button_custom_id (tested in test_help.py).
#
# Callback convention — do not break it: discord.py calls
# item.callback(interaction) with ONE argument. A callback method
# must take (self, interaction) only. An extra `button` or `select`
# parameter raises TypeError at dispatch time and the button silently
# fails. That was the LetterView / DuaView bug, fixed when this
# view was first added.
#
# Who can use the pager: any human in the server. This is a
# two-person server, so that is both of you — the pager is not
# locked to the person who opened help.


def _help_show_setup(flavour: str, interaction: discord.Interaction) -> bool:
    """Whether this help shows Setup. Only the server owner sees
    it in ,help; /help shows it to everyone, as before.
    In DMs there is no owner, so it is hidden."""
    if flavour != "comma":
        return True
    guild = interaction.guild
    if guild is None:
        return False
    return guild.owner_id == interaction.user.id


class HelpView(discord.ui.View):
    """Paged help: a category select on the index, Prev / Next +
    the select inside a category."""

    def __init__(self, flavour: str = "comma", with_nav: bool = False, show_setup: bool = True):
        super().__init__(timeout=None)
        self.flavour = flavour if flavour in logic.HELP_FLAVOURS else "comma"
        self.show_setup = show_setup
        if with_nav:
            prev = discord.ui.Button(
                label="‹ Prev",
                style=discord.ButtonStyle.secondary,
                custom_id=logic.help_button_id("prev", self.flavour),
            )
            prev.callback = self.go_prev
            self.add_item(prev)
            nxt = discord.ui.Button(
                label="Next ›",
                style=discord.ButtonStyle.secondary,
                custom_id=logic.help_button_id("next", self.flavour),
            )
            nxt.callback = self.go_next
            self.add_item(nxt)
        options = [discord.SelectOption(label="All categories", value="index")]
        for category in logic.help_visible_categories(show_setup):
            options.append(
                discord.SelectOption(label=category["menu"], value=category["key"])
            )
        jump = discord.ui.Select(
            placeholder="Pick a category…",
            custom_id=logic.help_button_id("jump", self.flavour),
            options=options,
        )
        jump.callback = self.jump_to
        self.add_item(jump)

    @staticmethod
    def _current(interaction: discord.Interaction) -> tuple[str, int]:
        """Where this help message is, read back from its embed
        footer. Falls back to the index when the message has no
        footer, or the footer is not a help footer."""
        if interaction.message is not None and interaction.message.embeds:
            footer = interaction.message.embeds[0].footer
            parsed = logic.help_parse_footer(footer.text if footer else None)
            if parsed is not None:
                return parsed
        return ("index", 0)

    def _show_setup(self, interaction: discord.Interaction) -> bool:
        return _help_show_setup(self.flavour, interaction)

    async def _show(self, interaction: discord.Interaction, category_key: str, page: int) -> None:
        if not is_authorized(interaction.user.id):
            await _deny_interaction(interaction, "Keepsake is private to its two people.")
            return
        show_setup = self._show_setup(interaction)
        await interaction.response.edit_message(
            embed=help_embed(self.flavour, category_key, page, show_setup),
            view=HelpView(self.flavour, with_nav=category_key != "index", show_setup=show_setup),
        )

    async def go_prev(self, interaction: discord.Interaction):
        key, page = self._current(interaction)
        if key == "index":
            return
        await self._show(interaction, key, logic.help_prev_page(key, page))

    async def go_next(self, interaction: discord.Interaction):
        key, page = self._current(interaction)
        if key == "index":
            return
        await self._show(interaction, key, logic.help_next_page(key, page))

    async def jump_to(self, interaction: discord.Interaction):
        values = (interaction.data or {}).get("values") or []
        key = values[0] if values else "index"
        if key == "index":
            await self._show(interaction, "index", 0)
            return
        if key == "setup" and not self._show_setup(interaction):
            await interaction.response.send_message(
                embed=message_embed("Setup is only shown to the server owner."),
                ephemeral=True,
            )
            return
        await self._show(interaction, key, 0)


def help_embed(flavour: str = "comma", category: str = "index", page: int = 0, show_setup: bool = True) -> discord.Embed:
    """One page of help as a colourless embed. The footer carries
    where it is ("All categories" / "Memories — page 1 of 2") so
    the pager can find it again after a restart. The flavour
    decides which form the commands show in: "," for ,help,
    "/" for /help."""
    prefix = logic.HELP_FLAVOURS.get(flavour, ",")
    if category == "index":
        title, description = logic.help_render_index(prefix, show_setup)
        footer = logic.help_footer_index()
    else:
        rendered = logic.help_render_category(prefix, category, page, show_setup)
        if rendered is None:
            title, description = logic.help_render_index(prefix, show_setup)
            footer = logic.help_footer_index()
        else:
            title, description = rendered
            cat = logic.help_category(category)
            footer = logic.help_footer_category(cat, page)
    embed = keepsake_embed(title, description)
    embed.set_footer(text=footer)
    return embed




# ---------------------------------------------------------------- reading timer

reading_task: asyncio.Task | None = None


def parse_iso(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def start_reading_task(delay_seconds: float) -> None:
    """(Re)start the in-memory timer task for a running reading hour."""
    global reading_task
    if reading_task is not None and not reading_task.done():
        reading_task.cancel()
    reading_task = asyncio.create_task(run_reading_timer(max(0.0, delay_seconds)))


async def run_reading_timer(delay_seconds: float) -> None:
    await asyncio.sleep(delay_seconds)
    await reading_timer_done()


async def reading_timer_done() -> None:
    """The timer rang: start collecting lines and ping both of you."""
    global reading_task
    reading_task = None
    state = load_reading()
    active = logic.finish_reading_timer(state)
    if active is None:
        return
    save_reading(state)
    guild = bot.get_guild(active["guild_id"]) if active.get("guild_id") else None
    if guild is None:
        return
    channel = guild.get_channel(active["channel_id"])
    if not isinstance(channel, discord.TextChannel):
        return
    mentions = " ".join(f"<@{mid}>" for mid in human_member_ids(guild))
    book = f" — {active['book']}" if active.get("book") else ""
    try:
        await channel.send(
            embed=keepsake_embed(
                "Reading time is up",
                f"{mentions}\n\n"
                f"{active['minutes']} minutes{book} — done.\n\n"
                "Share your favourite line: just type it here, "
                "or use /reading line.",
            )
        )
    except discord.DiscordException:
        pass


def cancel_reading_task() -> None:
    global reading_task
    if reading_task is not None and not reading_task.done():
        reading_task.cancel()
    reading_task = None


# ---------------------------------------------------------------- adhan (prayer-time pings)

async def fetch_adhan_timings(city: str, country: str, method: int, date_ddmmyyyy: str) -> dict | None:
    """Fetch one day of prayer times from the free Aladhan API
    (timingsByCity, no key needed). Returns the parsed timings, or
    None when the request fails or the response is not as expected.
    Never invents times."""
    query = urllib.parse.urlencode({"city": city, "country": country, "method": method})
    url = f"https://api.aladhan.com/v1/timingsByCity/{date_ddmmyyyy}?{query}"
    payload = await fetch_json(url, timeout=SETTINGS.http_timeout,
                               retries=SETTINGS.http_retries)
    if payload is None:
        METRICS.api_failure("aladhan")
        return None
    return logic.parse_adhan_response(payload)


# AlQuran.cloud fallback editions (Quran.com translation id ->
# alquran.cloud edition). Abdel Haleem / Usmani have no edition
# there; Saheeh stands in and the failover is logged server-side.
ALQURAN_EDITIONS = {
    20: "en.sahih", 22: "en.yusufali", 19: "en.pickthall",
    85: "en.sahih", 84: "en.sahih", 203: "en.hilali",
}
ALQURAN_AUDIO_EDITIONS = {
    1: "ar.abdulbasitmurattal", 2: "ar.abdulbasitmurattal",
    3: "ar.abdurrahmaansudais", 4: "ar.shaatree",
    5: "ar.hanirifai", 6: "ar.husary", 7: "ar.alafasy",
    8: "ar.minshawimujawwad", 9: "ar.minshawi",
    10: "ar.saoodshuraym", 12: "ar.husary", 15: "ar.mahermuaiqly",
    19: "ar.hudhaify", 20: "ar.muhammadayyoub",
    21: "ar.abdullahbasfar", 22: "ar.muhammadjibreel",
    25: "ar.ibrahimakhbar",
}


def _alquran_verse(arabic_entry, translation_entry, tid, reciter_id):
    """One AlQuran.cloud ayah pair -> Quran.com verse shape."""
    surah = (arabic_entry.get("surah") or {}).get("number")
    ayah = arabic_entry.get("numberInSurah")
    if not surah or not ayah:
        return None
    arabic = (arabic_entry.get("text") or "").strip()
    # AlQuran.cloud prefixes the bismillah onto ayah 1 (except
    # Al-Fatihah / At-Tawbah); Quran.com does not. Strip it so
    # the output shape and text match.
    if ayah == 1 and surah not in (1, 9) and arabic.startswith("بِسْمِ"):
        parts = arabic.split(" ", 4)
        if len(parts) == 5:
            arabic = parts[4]
    global_number = arabic_entry.get("number")
    audio_edition = ALQURAN_AUDIO_EDITIONS.get(reciter_id, "ar.alafasy")
    return {
        "verse_key": f"{surah}:{ayah}",
        "text_uthmani": arabic,
        "juz_number": arabic_entry.get("juz"),
        "page_number": arabic_entry.get("page"),
        "hizb_number": arabic_entry.get("hizbQuarter"),
        "translations": [{
            "resource_id": tid,
            "text": (translation_entry or {}).get("text") or "",
        }],
        "audio": {"url": (
            f"https://cdn.islamic.network/quran/audio/128/"
            f"{audio_edition}/{global_number}.mp3"
            if global_number else "")},
        "words": [
            {"char_type_name": "word", "text_uthmani": word}
            for word in arabic.split() if word
        ],
    }


async def _alquran_fallback(path: str, params: dict) -> dict | None:
    """Quran.com legacy API did not answer: serve the same shape
    from AlQuran.cloud for verse/chapter/random/search paths.
    Logged server-side only; Discord copy is unchanged."""
    try:
        tid = 20
        for part in str(params.get("translations") or "").split(","):
            if part.strip().isdigit() and int(part) in ALQURAN_EDITIONS:
                tid = int(part)
                break
        reciter_id = params.get("audio")
        reciter_id = int(reciter_id) if str(reciter_id).isdigit() else 7
        edition = ALQURAN_EDITIONS[tid]
        if path.startswith("/verses/by_key/"):
            ref = path.rsplit("/", 1)[-1]
            url = (f"https://api.alquran.cloud/v1/ayah/{ref}"
                   f"/editions/quran-uthmani,{edition}")
            payload = await fetch_json(
                url, timeout=SETTINGS.http_timeout, retries=1)
            data = (payload or {}).get("data") or []
            if len(data) < 2:
                return None
            verse = _alquran_verse(data[0], data[1], tid, reciter_id)
            return {"verse": verse} if verse else None
        if path.startswith("/verses/by_chapter/"):
            chapter = path.rsplit("/", 1)[-1]
            url = (f"https://api.alquran.cloud/v1/surah/{chapter}"
                   f"/editions/quran-uthmani,{edition}")
            payload = await fetch_json(
                url, timeout=SETTINGS.http_timeout, retries=1)
            data = (payload or {}).get("data") or []
            if len(data) < 2:
                return None
            verses = []
            for arabic_entry, translation_entry in zip(
                    data[0].get("ayahs") or [], data[1].get("ayahs") or []):
                verse = _alquran_verse(
                    {**arabic_entry,
                     "surah": {"number": data[0].get("number")}},
                    translation_entry, tid, reciter_id)
                if verse:
                    verses.append(verse)
            return {"verses": verses} if verses else None
        if path == "/verses/random":
            url = ("https://api.alquran.cloud/v1/ayah/random"
                   f"/editions/quran-uthmani,{edition}")
            payload = await fetch_json(
                url, timeout=SETTINGS.http_timeout, retries=1)
            data = (payload or {}).get("data") or []
            if len(data) < 2:
                return None
            verse = _alquran_verse(data[0], data[1], tid, reciter_id)
            return {"verse": verse} if verse else None
        if path == "/search":
            query = urllib.parse.quote(str(params.get("q") or ""))
            url = (f"https://api.alquran.cloud/v1/search/{query}"
                   f"/all/{edition}")
            payload = await fetch_json(
                url, timeout=SETTINGS.http_timeout, retries=1)
            data = (payload or {}).get("data") or {}
            matches = data.get("matches") or []
            results = [{
                "verse_key": (
                    f"{(m.get('surah') or {}).get('number')}:"
                    f"{m.get('numberInSurah')}"),
                "text": "",
                "translations": [{
                    "text": m.get("text") or "",
                    "name": logic.QURAN_TRANSLATIONS_EN.get(tid, ""),
                }],
            } for m in matches[:5]]
            return {"search": {"results": results,
                               "total_results": data.get("count") or len(results)}}
    except Exception:
        logger.exception("AlQuran.cloud fallback failed")
    return None


async def fetch_quran(path: str, params: dict | None = None, cache_hours: float = 0) -> dict | None:
    """Fetch one thing from the Quran.com API v4 (no key needed).

    Cached responses live in quran_cache.json (verses 30 days,
    search a day, random never). Returns None when the API does
    not answer. Never invents text.
    """
    query = dict(params or {})
    query.setdefault("language", "en")
    url = f"{logic.QURAN_API_BASE}{path}?{urllib.parse.urlencode(query)}"
    if cache_hours > 0:
        cache = load_quran_cache()
        cached = logic.quran_cache_get(cache, url, cache_hours, now_iso())
        if cached is not None:
            return cached
    payload = await fetch_json(url, timeout=SETTINGS.http_timeout,
                               retries=SETTINGS.http_retries)
    if payload is None:
        METRICS.api_failure("quran.com")
        # Quran.com's legacy API was deprecated 2026-12-01; if it
        # stops answering, AlQuran.cloud serves the same shape.
        payload = await _alquran_fallback(path, query)
        if payload is None:
            return None
        logger.warning("Quran.com did not answer for %s; served "
                       "from AlQuran.cloud fallback", path)
    if cache_hours > 0:
        cache = load_quran_cache()
        logic.quran_cache_put(cache, url, payload, now_iso())
        save_quran_cache(cache)
    return payload


async def ensure_adhan_cache(settings: dict, user: dict) -> dict | None:
    """Today's timings for one person, fetching from Aladhan when the
    cache is empty or from another day. Returns None when the API is
    down — the caller then says so plainly instead of guessing."""
    key = str(user["user_id"])
    cache = settings.setdefault("cache", {})
    entry = cache.get(key)
    today_local = None
    if entry and entry.get("timezone") and entry.get("date"):
        try:
            tz = ZoneInfo(entry["timezone"])
            today_local = datetime.now(timezone.utc).astimezone(tz).date().isoformat()
        except Exception:
            today_local = None
    if entry and today_local and entry.get("date") == today_local and entry.get("timings"):
        return entry
    date_str = datetime.now(timezone.utc).strftime("%d-%m-%Y")
    parsed = await fetch_adhan_timings(user["city"], user["country"], user["method"], date_str)
    if parsed is None:
        return None
    cache[key] = parsed
    user["tz"] = parsed["timezone"]
    save_adhan(settings)
    return parsed


async def adhan_day_text(guild: discord.Guild) -> str:
    """Both people's prayer times for today, side by side."""
    settings = load_adhan()
    users = [
        logic.adhan_user(settings, mid)
        for mid in human_member_ids(guild)
    ]
    users = [u for u in users if u and u.get("enabled")]
    if not users:
        return "No one has set a city yet. Use /adhan set <city> <country>."
    parts = []
    for user in users:
        entry = await ensure_adhan_cache(settings, user)
        if entry is not None:
            parts.append(logic.format_adhan_day(user, entry["timings"]))
            continue
        old = (settings.get("cache") or {}).get(str(user["user_id"]))
        if old and old.get("timings"):
            parts.append(
                logic.format_adhan_day(user, old["timings"])
                + "\n  (Yesterday's times — I could not fetch today's, so they may be a minute or two off.)"
            )
        else:
            parts.append(
                f"{user.get('user_name', 'unknown')} — {user.get('city')}, {user.get('country')}\n"
                "  I could not get prayer times right now. Try again in a bit."
            )
    save_adhan(settings)
    return "\n\n".join(parts)


async def adhan_next_text(guild: discord.Guild) -> str:
    """The next prayer for each person who set a city."""
    settings = load_adhan()
    users = [
        logic.adhan_user(settings, mid)
        for mid in human_member_ids(guild)
    ]
    users = [u for u in users if u and u.get("enabled")]
    if not users:
        return "No one has set a city yet. Use /adhan set <city> <country>."
    now = datetime.now(timezone.utc)
    lines = []
    for user in users:
        entry = await ensure_adhan_cache(settings, user)
        if entry is None:
            lines.append(
                f"{user.get('user_name', 'unknown')} — I could not get prayer times right now. Try again in a bit."
            )
            continue
        nxt = logic.next_prayer(entry["timings"], entry["timezone"], entry["date"], now)
        if nxt is not None:
            name, when = nxt
            lines.append(
                f"{user.get('user_name', 'unknown')} — next is {name} at "
                f"{when.strftime('%H:%M')} ({entry['timezone']})."
            )
            continue
        # All of today's prayers have passed — look at tomorrow's Fajr.
        try:
            tz = ZoneInfo(entry["timezone"])
            tomorrow = now.astimezone(tz).date() + timedelta(days=1)
        except Exception:
            tomorrow = now.date() + timedelta(days=1)
        parsed = await fetch_adhan_timings(
            user["city"], user["country"], user["method"],
            tomorrow.strftime("%d-%m-%Y"),
        )
        if parsed is not None and parsed["timings"].get("Fajr"):
            lines.append(
                f"{user.get('user_name', 'unknown')} — today's prayers are done. "
                f"First tomorrow is Fajr at {parsed['timings']['Fajr']} ({entry['timezone']})."
            )
        else:
            lines.append(
                f"{user.get('user_name', 'unknown')} — today's prayers are done."
            )
    save_adhan(settings)
    return "\n".join(lines)


# What /adhan set promises: the ping goes to the channel and to
# your DMs. Kept as one line so both the slash and the prefix
# versions say exactly the same thing.
ADHAN_SET_PING_LINE = "prayer posts go in #adhan, and i will DM you too."


async def dm_user(user_id: int, embed: discord.Embed) -> bool:
    """Send a DM reminder to one person. Returns True when it was
    sent, False (quietly) when they cannot be DM'd — closed DMs
    must never crash a reminder loop or lose the channel ping."""
    user = bot.get_user(user_id)
    if user is None:
        try:
            user = await bot.fetch_user(user_id)
        except discord.DiscordException:
            return False
    try:
        await user.send(embed=embed)
        return True
    except discord.DiscordException:
        return False


async def adhan_check_once() -> None:
    """One pass of the minute-by-minute check: Adhan pings for each
    person in their own city, plus agreed pray-together times.
    Guarded by a lock so the startup check and the loop can never
    run the same minute twice and ping twice."""
    if adhan_check_once._lock.locked():
        return
    async with adhan_check_once._lock:
        await _adhan_check_once_inner()


adhan_check_once._lock = asyncio.Lock()


async def _adhan_check_once_inner() -> None:
    now = datetime.now(timezone.utc)
    settings = load_adhan()
    state = load_v103()
    notified = state.setdefault("adhan_notified", {})
    for key, user in list((settings.get("users") or {}).items()):
        if not user.get("enabled"):
            continue
        entry = await ensure_adhan_cache(settings, user)
        if entry is None:
            continue
        already = {prayer for prayer in entry["timings"]
                   if f"{user['user_id']}:{entry.get('date')}:{prayer}" in notified}
        already |= set(entry.get("notified") or [])
        due, expired = v103_mod.adhan_due_window(
            entry["timings"], entry.get("timezone") or "UTC",
            entry.get("date") or "", now, already)
        for prayer in expired:
            notified[f"{user['user_id']}:{entry.get('date')}:{prayer}"] = "past"
        if expired:
            save_v103(state)
        if not due:
            continue
        for prayer in due:
            notified[f"{user['user_id']}:{entry.get('date')}:{prayer}"] = now_iso()
            if prayer not in (entry.get("notified") or []):
                entry.setdefault("notified", []).append(prayer)
        save_v103(state)
        save_adhan(settings)
        guild = bot.get_guild(user.get("guild_id")) if user.get("guild_id") else None
        channel = adhan_channel(guild) if guild else None
        if channel is None and guild:
            channel = guild.get_channel(user.get("channel_id"))
        if not isinstance(channel, discord.TextChannel):
            channel = None
        for prayer in due:
            time_str = entry["timings"].get(prayer, "")
            reminder = keepsake_embed(
                f"{prayer} · {user.get('city', '')}",
                f"<@{user['user_id']}> {prayer} · {time_str} · {user.get('city', '')}",
            )
            if channel is not None and state["posts"]["adhan"]["enabled"]:
                try:
                    await channel.send(
                        embed=reminder,
                        allowed_mentions=discord.AllowedMentions(
                            users=True, everyone=False, roles=False))
                except discord.DiscordException:
                    pass
            await dm_user(user["user_id"], reminder)
    pray_store = load_pray()
    due_pray = logic.pray_due(pray_store, now)
    if not due_pray:
        return
    save_pray(pray_store)
    for entry in due_pray:
        guild = bot.get_guild(entry.get("guild_id")) if entry.get("guild_id") else None
        channel = deen_channel(guild) if guild else None
        if channel is None and guild:
            channel = guild.get_channel(entry.get("channel_id"))
        if guild is None or not isinstance(channel, discord.TextChannel):
            continue
        mentions = " ".join(f"<@{mid}>" for mid in human_member_ids(guild))
        reminder = keepsake_embed(
            "pray together", f"{mentions}\n{entry.get('time')}")
        try:
            await channel.send(
                embed=reminder,
                allowed_mentions=discord.AllowedMentions(
                    users=True, everyone=False, roles=False))
        except discord.DiscordException:
            pass
        for member_id in human_member_ids(guild):
            await dm_user(member_id, reminder)


@tasks.loop(minutes=1)
async def adhan_loop() -> None:
    await adhan_check_once()


def _davey_status() -> str:
    """'yes (<version>)' when davey imports at a version discord.py
    can actually encrypt with. davey 0.2 changed its DAVE
    key-transition API; discord.py 2.7.1 never calls the new
    transition methods, so the session never becomes ready, opus
    goes out unencrypted, clients reject it — green speaking
    ring, total silence (live, 2026-12-31). 0.2+ therefore
    reports 'no' here so voice refuses plainly instead of
    playing silence. Without davey at all, connect() raises."""
    try:
        import davey
        version = str(getattr(davey, "__version__", "") or "")
        parts = version.split(".")
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit() \
                and (int(parts[0]), int(parts[1])) >= (0, 2):
            return f"no (davey {version} too new for discord.py)"
        return f"yes ({version})" if version else "yes"
    except Exception as exc:
        reason = " ".join(str(exc).split())
        return f"no ({reason[:120]})" if reason else "no"


def _nacl_status() -> str:
    """'yes' when PyNaCl imports, or 'no (<why>)' — the why is
    the real import error, so Railway logs say exactly what is
    wrong instead of just nacl=no."""
    try:
        import nacl  # noqa: F401
        return "yes"
    except Exception as exc:
        reason = " ".join(str(exc).split())
        return f"no ({reason[:120]})" if reason else "no"


def log_voice_readiness() -> None:
    """Print one startup line: ffmpeg / opus / nacl / davey. This is how
    we confirm from Railway logs whether PyNaCl is actually
    installed on the host — the live ,quran join failure only
    showed the exception class in Discord. Never raises: a
    logging failure must not break startup."""
    try:
        ffmpeg_path = ffmpeg_executable()
        ffmpeg = ffmpeg_path or "no"
        voice_ensure_opus()
        opus = "yes" if discord.opus.is_loaded() else "no"
        nacl = _nacl_status()
        davey = _davey_status()
        check = "yes" if voice_self_check() else "no"
        print(f"Voice ready: ffmpeg={ffmpeg} opus={opus} "
              f"nacl={nacl} davey={davey} selfcheck={check}")
    except Exception:
        pass


# ---------------------------------------------------------------- bot

# Scale-ready: single-process by default (current deployment);
# KEEPSAKE_SHARD_COUNT switches to AutoShardedBot without code changes.
_BotBase = commands.AutoShardedBot if SETTINGS.shard_count else commands.Bot


def _note_seed_user(user) -> None:
    try:
        state = load_v103()
        if v103_mod.note_seed_user(
                state, user.id, getattr(user, "display_name", "")):
            save_v103(state)
    except Exception:
        pass


async def _tree_interaction_check(interaction: discord.Interaction) -> bool:
    if is_authorized(interaction.user.id):
        _note_seed_user(interaction.user)
        return True
    await _deny_interaction(interaction, "Keepsake is private to its two people.")
    return False


async def _tree_on_error(interaction: discord.Interaction, error: Exception) -> None:
    import uuid as _uuid
    correlation = _uuid.uuid4().hex[:8]
    name = interaction.command.name if interaction.command else "unknown"
    METRICS.command(name, ok=False)
    if isinstance(error, app_commands.CommandOnCooldown):
        await _deny_interaction(interaction, "Slow down a little — try again in a few seconds. Nothing was saved.")
        return
    logger.exception("Slash command %s failed [ref %s]", name, correlation)
    await _deny_interaction(
        interaction,
        "Something went wrong and that command did not finish. "
        f"Nothing new was saved by it. Try again, or run /health. (ref {correlation})")


class KeepsakeBot(_BotBase):
    async def setup_hook(self) -> None:
        # Re-register Open buttons for sealed letters so they survive restarts.
        for letter in load_letters():
            if letter.get("sealed"):
                self.add_view(LetterView(str(letter.get("id"))))
        # Same for sealed duas (only the recipient can open one).
        for dua in load_duas():
            if dua.get("sealed"):
                self.add_view(DuaView(str(dua.get("id"))))
        # Paged help: re-register the persistent pager so the
        # category menu and Prev / Next keep working after a
        # restart. One nav view per flavour (slash / comma)
        # — the index view shares the jump menu's custom_id with
        # the nav view and the jump callback is identical, so the
        # nav registration covers index messages too. The view is
        # stateless (it reads the category and page back from the
        # embed footer), so one registration covers every help
        # message.
        for flavour in logic.HELP_FLAVOURS:
            self.add_view(HelpView(flavour, with_nav=True))
        # Recitation player buttons: persistent custom_ids, so a
        # tap after a restart answers plainly instead of erroring.
        self.add_view(PlayerView())
        # Check-in buttons keep working after a restart: item ids
        # are stable, and the tapper is the DM owner.
        try:
            for uid in human_member_ids(self.guilds[0]) if self.guilds else []:
                items = checkin_items(uid, self.guilds[0] if self.guilds else None)
                if items:
                    self.add_view(CheckinView(uid, items,
                                              self.guilds[0] if self.guilds else None))
        except Exception:
            logger.exception("Check-in view registration failed")
        # Reading hour: an unfinished timer is never left stuck. If it
        # already ended while the bot was down, it is noted as expired
        # and cleared; if it is still running, the timer resumes.
        state = load_reading()
        active = state.get("active")
        if active:
            ends = parse_iso(active.get("ends_at"))
            now = datetime.now(timezone.utc)
            if active.get("collecting"):
                print("Reading hour: still collecting lines after restart.")
            elif ends is None or ends <= now:
                # It rang while the bot was down: enter collecting
                # state instead of discarding the session.
                logic.finish_reading_timer(state)
                save_reading(state)
                print("Reading hour: timer rang while down; collecting lines now.")
            else:
                start_reading_task((ends - now).total_seconds())
                print("Reading hour: resumed a running timer.")
        # Adhan: check prayer times every minute, plus agreed
        # pray-together times. Run once now so a prayer time that
        # falls in this minute is not missed while waiting.
        if not adhan_loop.is_running():
            adhan_loop.start()
        asyncio.create_task(adhan_check_once())
        self.tree.interaction_check = _tree_interaction_check
        self.tree.on_error = _tree_on_error
        check_sealed_at_startup()
        for _loop_name in ("backup_loop", "daily_memory_loop", "loop_lag_loop",
                           "reminder_loop", "metrics_loop", "v103_loop"):
            _loop = globals().get(_loop_name)
            if _loop is not None and not _loop.is_running():
                _loop.start()
        # Voice: one startup line so Railway logs show whether
        # ffmpeg, opus and PyNaCl are actually on this host.
        log_voice_readiness()
        synced = await self.tree.sync()
        print(f"Synced {len(synced)} slash commands")


_bot_kwargs = {}
if SETTINGS.shard_count:
    _bot_kwargs["shard_count"] = SETTINGS.shard_count
    if SETTINGS.shard_ids:
        _bot_kwargs["shard_ids"] = list(SETTINGS.shard_ids)
bot = KeepsakeBot(command_prefix=list(logic.COMMAND_PREFIXES), intents=intents,
                  help_command=None, case_insensitive=True, **_bot_kwargs)


@bot.check
async def _global_prefix_check(ctx: commands.Context) -> bool:
    if is_authorized(ctx.author.id):
        _note_seed_user(ctx.author)
        return True
    await ctx.send(embed=message_embed("Keepsake is private to its two people."))
    return False


@bot.event
async def on_command_completion(ctx: commands.Context):
    METRICS.command(ctx.command.name if ctx.command else "unknown")


@bot.event
async def on_app_command_completion(interaction: discord.Interaction, command):
    METRICS.command(command.name if command else "unknown")


@bot.event
async def on_ready():
    print(f"Keepsake is online as {bot.user} in {len(bot.guilds)} server(s)")


async def _index_channel_photos(message, entries, board_name, pet=False):
    """Save photos posted in a board channel. Same image bytes as
    an already-saved photo -> plain warning with the original
    link, and it is not saved twice. Returns True when saved."""
    added = False
    for attachment in message.attachments:
        if not logic.is_image_filename(attachment.filename, attachment.content_type):
            continue
        digest = v103_mod.content_hash(await attachment_bytes(attachment))
        duplicate = v103_mod.find_duplicate(entries, digest)
        if duplicate is not None and duplicate.get("message_id") != message.id:
            try:
                await message.channel.send(embed=message_embed(
                    v103_mod.duplicate_text(duplicate, board_name)))
            except Exception:
                pass
            continue
        entry = logic.make_memory_entry(
            author_id=message.author.id,
            author_name=message.author.display_name,
            caption=message.content or "",
            attachment_url=attachment.url,
            message_id=message.id,
            channel_id=message.channel.id,
            guild_id=message.guild.id,
            created_iso=message.created_at.isoformat(),
            attachment_id=getattr(attachment, "id", None),
        )
        if digest:
            entry["content_hash"] = digest
        if pet:
            entry = logic.make_pet_entry(entry)
        added = logic.add_memory(entries, entry) or added
    return added


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or message.guild is None:
        await bot.process_commands(message)
        return
    if not is_authorized(message.author.id):
        await bot.process_commands(message)
        return
    _note_seed_user(message.author)
    # Memory Vault: index every photo posted in #memories.
    # Before /setup has run there is no #memories yet, so index photos
    # anywhere in the server instead of losing them.
    channel = memories_channel(message.guild)
    in_memories = channel is None or message.channel.id == channel.id
    if in_memories and message.attachments:
        memories = load_memories()
        if await _index_channel_photos(message, memories, "memories"):
            save_memories(memories)
    # Notes: a voice message / audio attachment in #notes is
    # saved as a voice love note automatically. No transcription — the
    # audio link is stored. Text is only the caption, if they wrote one.
    love_channel = love_notes_channel(message.guild)
    if love_channel is not None and message.channel.id == love_channel.id:
        for attachment in message.attachments:
            if not logic.is_audio_filename(attachment.filename, attachment.content_type):
                continue
            notes = load_love_notes()
            entry = logic.make_love_note_voice(
                author_id=message.author.id,
                author_name=message.author.display_name,
                audio_url=attachment.url,
                caption=message.content or "",
                message_id=message.id,
                channel_id=message.channel.id,
                guild_id=message.guild.id,
                created_iso=message.created_at.isoformat(),
                attachment_id=attachment.id,
            )
            if logic.add_love_note(notes, entry):
                save_love_notes(notes)
    # Home: photos in #home go to their own board.
    home_channel = future_home_channel(message.guild)
    if home_channel is not None and message.channel.id == home_channel.id:
        photos = load_future_home()
        if await _index_channel_photos(message, photos, "home"):
            save_future_home(photos)
    # Pets: photos in #pets are saved on their own.
    pet_channel = pets_channel(message.guild)
    if pet_channel is not None and message.channel.id == pet_channel.id:
        pets = load_pets()
        if await _index_channel_photos(message, pets, "pets", pet=True):
            save_pets(pets)
    # Duas: any dua posted in #duas is saved to the shared
    # list automatically. Commands (starting with ,) are not duas.
    dua_channel = dua_list_channel(message.guild)
    if (
        dua_channel is not None
        and message.channel.id == dua_channel.id
        and message.content.strip()
        and not logic.is_command_message(message.content)
    ):
        duas = load_dua_list()
        entry = logic.make_dua_list_entry(
            author_id=message.author.id,
            author_name=message.author.display_name,
            text=message.content,
            message_id=message.id,
            channel_id=message.channel.id,
            guild_id=message.guild.id,
            created_iso=message.created_at.isoformat(),
        )
        if logic.add_dua_list_entry(duas, entry):
            save_dua_list(duas)
    # Reading hour: after the timer rings, the next message from each
    # person in that channel is their favourite line. Commands are
    # not lines, and neither is a second message from the same person.
    reading = load_reading()
    active = reading.get("active")
    if (
        active
        and active.get("collecting")
        and message.channel.id == active.get("channel_id")
        and message.content.strip()
        and not logic.is_command_message(message.content)
    ):
        status, completed = logic.add_reading_line(
            reading, message.author.id, message.author.display_name,
            message.content, now_iso(),
        )
        if status == "ok":
            save_reading(reading)
            if completed is not None:
                try:
                    await message.channel.send(
                        embed=keepsake_embed("reading", logic.format_reading_entry(completed))
                    )
                except discord.DiscordException:
                    pass
    # Pots: replying to an open pot challenge marks you done. A reply
    # with a photo counts too — it is still a reply to the challenge.
    # Commands are not replies, and neither is a reply to another message.
    if (
        message.reference is not None
        and message.reference.message_id is not None
        and (message.content.strip() or message.attachments)
        and not logic.is_command_message(message.content)
    ):
        pot_store = load_pot()
        pot_kind = logic.find_pot_by_message(
            pot_store, message.channel.id, message.reference.message_id
        )
        if pot_kind is not None:
            pot_status, pot_entry = logic.mark_pot_done(
                pot_store, pot_kind, message.author.id,
                message.author.display_name, now_iso(),
            )
            if pot_status in ("ok", "done"):
                save_pot(pot_store)
            if pot_status == "ok":
                await refresh_pot_challenge(pot_store, pot_kind)
            elif pot_status == "done" and pot_entry is not None:
                await pot_finish(message.channel, pot_entry)
    # #deen: a question addressed to the bot (mention or reply)
    # gets a sourced answer. Only the two people reach here
    # (authorized check above); commands are left to commands.
    deen = deen_channel(message.guild)
    if (
        deen is not None
        and message.channel.id == deen.id
        and message.content.strip()
        and not logic.is_command_message(message.content)
        and bot.user is not None
    ):
        mentioned = bot.user in message.mentions
        replied = (
            message.reference is not None
            and isinstance(message.reference.resolved, discord.Message)
            and message.reference.resolved.author.id == bot.user.id
        )
        if mentioned or replied:
            question = re.sub(
                rf"<@!?{bot.user.id}>", "", message.content).strip()
            if question:
                async with message.channel.typing():
                    body = await ask_answer(message.author.id, question)
                await message.reply(
                    embed=keepsake_embed("ask", body),
                    mention_author=False)
                return
    await bot.process_commands(message)


@bot.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    """Pots: react ✅ to a pot challenge to mark yourself done.
    Cozy with Pets: react 🐾 to a photo in #memories (or #pets)
    and it is saved as a pet memory."""
    if payload.guild_id is None:
        return
    if bot.user is not None and payload.user_id == bot.user.id:
        return
    if not is_authorized(payload.user_id):
        return
    if str(payload.emoji) == "✅":
        await pot_reaction_done(payload)
        return
    if str(payload.emoji) != "🐾":
        return
    guild = bot.get_guild(payload.guild_id)
    if guild is None:
        return
    channel = guild.get_channel(payload.channel_id)
    if not isinstance(channel, discord.TextChannel):
        return
    allowed = {memories_channel(guild), pets_channel(guild)}
    allowed = {c.id for c in allowed if c is not None}
    if channel.id not in allowed:
        return
    try:
        message = await channel.fetch_message(payload.message_id)
    except discord.DiscordException:
        return
    if message.author.bot:
        return
    pets = load_pets()
    added = False
    for attachment in message.attachments:
        if not logic.is_image_filename(attachment.filename, attachment.content_type):
            continue
        entry = logic.make_pet_entry(
            logic.make_memory_entry(
                author_id=message.author.id,
                author_name=message.author.display_name,
                caption=message.content or "",
                attachment_url=attachment.url,
                message_id=message.id,
                channel_id=message.channel.id,
                guild_id=message.guild.id,
                created_iso=message.created_at.isoformat(),
                attachment_id=attachment.id,
            )
        )
        added = logic.add_memory(pets, entry) or added
    if added:
        save_pets(pets)


@bot.event
async def on_command_error(ctx: commands.Context, error: Exception):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.CheckFailure):
        return  # the check already explained itself
    correlation = uuid.uuid4().hex[:8]
    name = getattr(getattr(ctx, "command", None), "name", "unknown")
    METRICS.command(name, ok=False)
    # Full traceback to logs only (redacted), never to the user.
    logger.error("Prefix command %s failed [ref %s]", name, correlation,
                 exc_info=(type(error), error, error.__traceback__))
    try:
        await ctx.send(embed=message_embed(
            "Something went wrong and that command did not finish. "
            "Nothing new was saved by it. Try again, or run ,health. "
            f"(ref {correlation})"))
    except discord.DiscordException:
        pass


# ---------------------------------------------------------------- shared helpers

def vault_list_text(memories: list, month: str | None) -> tuple[str, str]:
    """Return (title, description) for a month's album."""
    if month is None:
        month = logic.latest_month(memories)
    if month is None:
        return "Memory Vault", "No photos saved yet. Post a photo in #memories."
    entries = [m for m in memories if m.get("month") == month]
    if not entries:
        return "Memory Vault", f"No photos in {month} yet."
    entries.sort(key=lambda e: e.get("created_at") or "", reverse=True)
    lines = [logic.format_memory_line(e) for e in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(entries) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
    return f"Memory Vault — {month}", description


def _record_as_entry(record: dict) -> dict:
    """Photo entry shape from a records row (same lines as before)."""
    return {
        "caption": record.get("body") or "",
        "author_name": record.get("author_name") or "unknown",
        "date": record.get("date") or "",
        "month": record.get("month") or "",
        "jump_url": record.get("jump_url") or "",
        "url": record.get("url") or "",
        "pet_name": (record.get("payload") or {}).get("pet_name"),
        "created_at": record.get("created_at") or "",
    }


def paged_photo_text(kind: str, *, month=None, query=None):
    """(lines, total) for one page via SQL LIMIT/OFFSET, or None
    when the DB is unavailable (caller falls back to JSON)."""
    if not STORE.db_ok:
        return None
    STORE.migrate_all(STORE_FILES)
    if query and len(query.strip()) == 7 and logic.parse_month_input(query):
        month, query = logic.parse_month_input(query), None
    rows, total = STORE.records_page(
        kinds=[kind], month=month, query=query, limit=PAGE_SIZE)
    formatter = logic.format_pet_line if kind == "pet" else logic.format_memory_line
    return [formatter(_record_as_entry(r)) for r in rows], total


def vault_list_paged(month: str | None) -> tuple[str, str] | None:
    if not STORE.db_ok:
        return None
    STORE.migrate_all(STORE_FILES)
    if month is None:
        month = STORE.latest_month("memory")
    if month is None:
        return "Memory Vault", "No photos saved yet. Post a photo in #memories."
    rows, total = STORE.records_page(kinds=["memory"], month=month, limit=PAGE_SIZE)
    if not total:
        return "Memory Vault", f"No photos in {month} yet."
    description = "\n".join(
        logic.format_memory_line(_record_as_entry(r)) for r in rows)
    if total > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {total}."
    return f"Memory Vault — {month}", description


def search_text_paged(query: str) -> tuple[str, str] | None:
    paged = paged_photo_text("memory", query=query)
    if paged is None:
        return None
    lines, total = paged
    if not total:
        return "Search", f"Nothing found for '{query}'."
    description = "\n".join(lines)
    if total > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {total}."
    return f"Search — {query}", description


def search_text(memories: list, query: str) -> tuple[str, str]:
    results = logic.search_memories(memories, query)
    if not results:
        return "Search", f"Nothing found for '{query}'."
    lines = [logic.format_memory_line(e) for e in results[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(results) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(results)}."
    return f"Search — {query}", description


async def resolve_photo_message(
    guild: discord.Guild, link_or_id: str | None, fallback: discord.Message | None
) -> discord.Message | None:
    """Resolve a photo message from a link/id, or a replied-to message."""
    if link_or_id:
        parsed = logic.parse_message_link(link_or_id)
        if parsed:
            channel_id, message_id = parsed
            channel = guild.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await guild.fetch_channel(channel_id)
                except discord.DiscordException:
                    return None
            if isinstance(channel, discord.TextChannel):
                try:
                    return await channel.fetch_message(message_id)
                except discord.DiscordException:
                    return None
        message_id = logic.parse_message_link_or_id(link_or_id)
        if message_id:
            for channel in guild.text_channels:
                try:
                    return await channel.fetch_message(message_id)
                except discord.DiscordException:
                    continue
        return None
    return fallback


def has_photo(message: discord.Message | None) -> bool:
    if message is None:
        return False
    return any(
        logic.is_image_filename(a.filename, a.content_type)
        for a in message.attachments
    )


# Help text lives in logic.HELP_CATEGORIES now — one category
# per group, shown by HelpView (category menu on the index,
# Prev / Next inside a category).


# ---------------------------------------------------------------- photo cards

class PhotoCardView(discord.ui.View):
    """One photo at a time: the actual image in the embed, with
    caption, date and who posted it. Prev / Next flip through."""

    def __init__(self, title: str, entries: list, requester_id=None,
                 total: int | None = None):
        super().__init__(timeout=900)
        self.title = title
        self.entries = entries
        self.requester_id = requester_id
        self.total = total if total is not None else len(entries)
        self.index = 0
        prev = discord.ui.Button(label="‹ prev", style=discord.ButtonStyle.secondary,
                                 custom_id="keepsake_photo_prev")
        prev.callback = self.go_prev
        self.add_item(prev)
        nxt = discord.ui.Button(label="next ›", style=discord.ButtonStyle.secondary,
                                custom_id="keepsake_photo_next")
        nxt.callback = self.go_next
        self.add_item(nxt)

    def embed(self) -> discord.Embed:
        entry = self.entries[self.index % len(self.entries)]
        caption = (entry.get("caption") or "").strip()
        when = v103_mod.human_date(entry.get("date") or (entry.get("created_at") or "")[:10])
        lines = []
        if caption:
            lines.append(caption[:500])
        meta = " · ".join(x for x in (when, entry.get("author_name") or "") if x)
        if meta:
            lines.append(meta)
        if entry.get("jump_url"):
            lines.append(entry["jump_url"])
        embed = keepsake_embed(self.title, "\n".join(lines))
        url = entry.get("url") or ""
        if url and not entry.get("url_expired"):
            embed.set_image(url=url)
        footer = f"{self.index % len(self.entries) + 1} of {len(self.entries)}"
        if self.total > len(self.entries):
            footer += f" · {self.total} saved, showing the newest {len(self.entries)}"
        embed.set_footer(text=footer)
        return embed

    async def _turn(self, interaction, delta):
        if not is_authorized(interaction.user.id):
            await _deny_interaction(interaction, "Keepsake is private to its two people.")
            return
        self.index = (self.index + delta) % len(self.entries)
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def go_prev(self, interaction: discord.Interaction):
        await self._turn(interaction, -1)

    async def go_next(self, interaction: discord.Interaction):
        await self._turn(interaction, 1)


async def photo_cards(title: str, entries: list, requester_id=None):
    """(embed, view|None): refreshed photo cards, newest first,
    capped at PAGE_SIZE cards. Empty -> plain text embed."""
    ordered = sorted(entries or [], key=lambda e: e.get("created_at") or "",
                     reverse=True)
    if not ordered:
        return keepsake_embed(title, "nothing saved yet"), None
    shown = await refresh_entries(ordered[:PAGE_SIZE])
    view = PhotoCardView(title, shown, requester_id, total=len(ordered))
    return view.embed(), view


async def attachment_bytes(attachment) -> bytes | None:
    """Photo bytes for duplicate hashing. None when unreadable or
    too big — hashing is best-effort, saving still works."""
    if attachment is None:
        return None
    size = getattr(attachment, "size", 0) or 0
    if size > PHOTO_MAX_BYTES:
        return None
    try:
        data = await attachment.read()
    except Exception:
        return None
    if not data or len(data) > PHOTO_MAX_BYTES:
        return None
    return data


# ---------------------------------------------------------------- slash: setup / help

CHANNEL_WELCOME = {
    "countdowns": ("countdowns",
                   "your important dates, counted down each morning.\n"
                   "add one with /anniversary add"),
    "adhan": ("adhan",
              "prayer times for your cities, and a post at each prayer.\n"
              "set your city with /adhan set"),
    "quran": ("quran",
              "one ayah each morning, with the recitation to listen to."),
    "deen": ("deen",
             "deen prep, surah, names, duas and pray-together updates land here."),
}


async def _welcome_new_channels(result) -> None:
    created = set(result.get("created") or [])
    for key, (title, body) in CHANNEL_WELCOME.items():
        if f"#{CHANNEL_NAMES[key]}" not in created:
            continue
        channel = result["channels"].get(key)
        if channel is None:
            continue
        try:
            await channel.send(embed=keepsake_embed(title, body))
        except Exception:
            pass


def _setup_text(result) -> str:
    channels = result["channels"]
    lines = []
    if result.get("created"):
        lines.append("made " + " ".join(result["created"]))
    if result.get("renamed"):
        lines.append("renamed " + " · ".join(result["renamed"]))
    if not lines:
        lines.append("all channels already there")
    lines.append("")
    for key in CHANNEL_NAMES:
        lines.append(channels[key].mention)
    lines.append("")
    lines.append("post a photo in #memories to start")
    if not v103_mod.is_locked(load_v103()):
        lines.append("then run /lock and pick the other person, "
                     "so it is just the two of you")
    return "\n".join(lines)


class LockView(discord.ui.View):
    """Owner picks the second person. After that, Keepsake only
    answers to the two of them."""

    def __init__(self, owner_id: int, guild_id):
        super().__init__(timeout=900)
        self.owner_id = owner_id
        self.guild_id = guild_id
        select = discord.ui.UserSelect(
            placeholder="pick the other person",
            custom_id="keepsake_lock_pick", min_values=1, max_values=1)
        select.callback = self.pick
        self.add_item(select)
        reset = discord.ui.Button(
            label="unlock", style=discord.ButtonStyle.secondary,
            custom_id="keepsake_lock_reset")
        reset.callback = self.reset
        self.add_item(reset)

    async def _guard(self, interaction) -> bool:
        if interaction.user.id != self.owner_id or not is_sensitive_user(
                interaction.user.id, interaction.guild):
            await _deny_interaction(interaction, "only the owner can change this")
            return False
        return True

    async def pick(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return
        values = getattr(interaction.data, "get", lambda k: None)("values") \
            if isinstance(interaction.data, dict) else None
        picked = None
        # discord.py resolves UserSelect values onto the component.
        for item in self.children:
            if isinstance(item, discord.ui.UserSelect) and item.values:
                picked = item.values[0]
                break
        if picked is None and values:
            guild = interaction.guild
            picked = guild.get_member(int(values[0])) if guild else None
        if picked is None or getattr(picked, "bot", False):
            await _deny_interaction(interaction, "pick the other person from the list")
            return
        ok, text = apply_lock(interaction.user, picked, interaction.guild)
        await interaction.response.edit_message(
            embed=keepsake_embed("lock", text), view=None)

    async def reset(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return
        state = load_v103()
        v103_mod.clear_lock(state)
        save_v103(state)
        await interaction.response.edit_message(
            embed=keepsake_embed(
                "lock", "unlocked. run /lock to pick the other person again"),
            view=None)


def apply_lock(owner, second, guild) -> tuple[bool, str]:
    state = load_v103()
    ok, text = v103_mod.set_lock(
        state, owner.id, getattr(owner, "display_name", ""),
        second.id, getattr(second, "display_name", ""),
        guild.id if guild else None)
    if ok:
        save_v103(state)
    return ok, text


@bot.tree.command(name="setup", description="Set up the channels")
@app_commands.describe(second_person="The other person — locks Keepsake to the two of you")
async def setup_slash(interaction: discord.Interaction,
                      second_person: discord.User | None = None):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("run /setup in your server"), ephemeral=True)
        return
    if not is_sensitive_user(interaction.user.id, interaction.guild):
        await _deny_interaction(interaction, "setup is owner-only. nothing changed")
        return
    if not interaction.guild.me.guild_permissions.manage_channels:
        await interaction.response.send_message(
            embed=message_embed(
                "i need Manage Channels to set up. give me that, then /setup again"),
            ephemeral=True)
        return
    await interaction.response.defer()
    try:
        result = await do_setup(interaction.guild)
    except discord.Forbidden:
        await interaction.followup.send(
            embed=message_embed("could not make the channels. check Manage Channels"),
            ephemeral=True)
        return
    await _welcome_new_channels(result)
    text = _setup_text(result)
    if second_person is not None and not second_person.bot:
        ok, lock_text = apply_lock(interaction.user, second_person,
                                   interaction.guild)
        text += f"\n\n{lock_text}"
    await interaction.followup.send(embed=keepsake_embed("setup", text))
    if not v103_mod.is_locked(load_v103()):
        await interaction.followup.send(
            embed=keepsake_embed(
                "lock", "pick the other person — after this, "
                        "keepsake is just for the two of you"),
            view=LockView(interaction.user.id, interaction.guild.id),
            ephemeral=True)


@bot.tree.command(name="lock", description="Lock Keepsake to the two of you")
@app_commands.describe(action="pick, reset, or status",
                       person="The other person")
@app_commands.choices(action=[
    app_commands.Choice(name="pick", value="pick"),
    app_commands.Choice(name="reset", value="reset"),
    app_commands.Choice(name="status", value="status"),
])
async def lock_slash(interaction: discord.Interaction, action: str = "pick",
                     person: discord.User | None = None):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("run /lock in your server"), ephemeral=True)
        return
    if action == "status":
        await interaction.response.send_message(
            embed=keepsake_embed("lock", v103_mod.lock_status_text(load_v103())))
        return
    if not is_sensitive_user(interaction.user.id, interaction.guild):
        await _deny_interaction(interaction, "only the owner can change this")
        return
    if action == "reset":
        state = load_v103()
        v103_mod.clear_lock(state)
        save_v103(state)
        await interaction.response.send_message(
            embed=keepsake_embed("lock", "unlocked. run /lock to pick again"))
        return
    if person is not None:
        if person.bot:
            await _deny_interaction(interaction, "pick the other person, not a bot")
            return
        _ok, text = apply_lock(interaction.user, person, interaction.guild)
        await interaction.response.send_message(
            embed=keepsake_embed("lock", text))
        return
    await interaction.response.send_message(
        embed=keepsake_embed("lock", "pick the other person"),
        view=LockView(interaction.user.id, interaction.guild.id),
        ephemeral=True)


@bot.tree.command(name="repair", description="Check the channels and fix what is missing")
async def repair_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("run /repair in your server"), ephemeral=True)
        return
    if not is_sensitive_user(interaction.user.id, interaction.guild):
        await _deny_interaction(interaction, "repair is owner-only. nothing changed")
        return
    await interaction.response.defer(ephemeral=True)
    text = await run_repair(interaction.guild)
    await interaction.followup.send(
        embed=keepsake_embed("repair", text), ephemeral=True)


async def run_repair(guild) -> str:
    fixed, attention = [], []
    try:
        result = await do_setup(guild)
    except Exception:
        return "could not make channels. check i have Manage Channels"
    await _welcome_new_channels(result)
    if result.get("created"):
        fixed.append("made " + " ".join(result["created"]))
    if result.get("renamed"):
        fixed.append("renamed " + " · ".join(result["renamed"]))
    me = getattr(guild, "me", None)
    for key, name in CHANNEL_NAMES.items():
        channel = result["channels"].get(key)
        if channel is None:
            attention.append(f"#{name} is missing")
            continue
        perms = None
        try:
            perms = channel.permissions_for(me) if me else None
        except Exception:
            perms = None
        if perms is not None and not (
                perms.send_messages and perms.embed_links
                and perms.attach_files):
            attention.append(
                f"i cannot post properly in #{name} — check my permissions there")
    if v103_mod.is_locked(load_v103()):
        fixed.append("locked to the two of you")
    else:
        attention.append("not locked yet — run /lock and pick the other person")
    state = load_v103()
    for kind in v103_mod.POST_KINDS:
        entry = state["posts"][kind]
        status = f"on, {v103_mod.format_time(entry['time'])}" if entry["enabled"] else "off"
        fixed.append(f"{v103_mod.POST_LABELS[kind]}: {status}")
    if not (load_adhan().get("users") or {}):
        attention.append("no city set for adhan — /adhan set for each of you")
    lines = []
    if fixed:
        lines.append("ok\n" + "\n".join(f"· {x}" for x in fixed))
    if attention:
        lines.append("needs attention\n" + "\n".join(f"· {x}" for x in attention))
    return "\n\n".join(lines) or "all good"


@bot.tree.command(name="daily", description="Daily memory, on this day")
@app_commands.describe(action="on, off, or status")
@app_commands.choices(action=[
    app_commands.Choice(name="on", value="on"),
    app_commands.Choice(name="off", value="off"),
    app_commands.Choice(name="status", value="status"),
])
async def daily_slash(interaction: discord.Interaction, action: str = "status"):
    text = daily_action(action, interaction.guild, interaction.channel)
    await interaction.response.send_message(embed=keepsake_embed("daily", text))


def daily_action(action: str, guild, channel) -> str:
    state = load_v103()
    entry = state["posts"]["daily-memory"]
    if action == "on":
        if guild is None or channel is None:
            return "run /daily on in the channel you want it in"
        entry["enabled"] = True
        state["daily_memory"] = {"channel_id": channel.id, "guild_id": guild.id}
        save_v103(state)
        return (f"on — on-this-day memories post here each morning "
                f"at {v103_mod.format_time(entry['time'])}")
    if action == "off":
        entry["enabled"] = False
        save_v103(state)
        return "off"
    where = state["daily_memory"].get("channel_id")
    if entry["enabled"] and where:
        return f"on — posts in <#{where}> at {v103_mod.format_time(entry['time'])}"
    return "off — run /daily on in the channel you want it in"


@bot.tree.command(name="posts", description="Daily posts: on, off, or change the time")
@app_commands.describe(which="countdowns, adhan, quran, or daily-memory",
                       action="on, off, time, or status",
                       time="A time like 07:30")
@app_commands.choices(
    which=[app_commands.Choice(name=k, value=k) for k in v103_mod.POST_KINDS],
    action=[app_commands.Choice(name=a, value=a)
            for a in ("on", "off", "time", "status")])
async def posts_slash(interaction: discord.Interaction, which: str = "quran",
                      action: str = "status", time: str | None = None):
    await interaction.response.send_message(
        embed=keepsake_embed("posts", posts_action(which, action, time)))


def posts_action(which: str, action: str, time_text: str | None) -> str:
    state = load_v103()
    if which not in v103_mod.POST_KINDS:
        return "pick countdowns, adhan, quran, or daily-memory"
    entry = state["posts"][which]
    label = v103_mod.POST_LABELS[which]
    if action == "on":
        entry["enabled"] = True
        save_v103(state)
        return f"{label}: on, {v103_mod.format_time(entry['time'])}"
    if action == "off":
        entry["enabled"] = False
        save_v103(state)
        return f"{label}: off"
    if action == "time":
        parsed = v103_mod.parse_time(time_text)
        if parsed is None:
            return "use a time like 07:30"
        entry["time"] = parsed.strftime("%H:%M")
        entry["enabled"] = True
        save_v103(state)
        return f"{label}: {entry['time']}"
    lines = []
    for kind in v103_mod.POST_KINDS:
        e = state["posts"][kind]
        lines.append(f"{v103_mod.POST_LABELS[kind]}: "
                     + (v103_mod.format_time(e["time"]) if e["enabled"] else "off"))
    lines.append("times are in your saved timezone, or UTC if none is saved")
    return "\n".join(lines)


@bot.tree.command(name="checkin", description="Evening check-in DM")
@app_commands.describe(action="on, off, time, or status", time="A time like 21:00")
@app_commands.choices(action=[
    app_commands.Choice(name=a, value=a) for a in ("on", "off", "time", "status")])
async def checkin_slash(interaction: discord.Interaction, action: str = "status",
                        time: str | None = None):
    await interaction.response.send_message(
        embed=keepsake_embed(
            "check-in", checkin_action(interaction.user.id, action, time)))


def checkin_action(user_id, action: str, time_text: str | None) -> str:
    state = load_v103()
    entry = v103_mod.checkin_settings(state, user_id)
    if action == "on":
        entry["enabled"] = True
        save_v103(state)
        return f"on — one DM each evening at {v103_mod.format_time(entry['time'])}, only if something is open"
    if action == "off":
        entry["enabled"] = False
        save_v103(state)
        return "off"
    if action == "time":
        parsed = v103_mod.parse_time(time_text)
        if parsed is None:
            return "use a time like 21:00"
        entry["time"] = parsed.strftime("%H:%M")
        entry["enabled"] = True
        save_v103(state)
        return f"check-in at {entry['time']}"
    if entry["enabled"]:
        return f"on — {v103_mod.format_time(entry['time'])} your time, only if something is open"
    return "off — /checkin on to turn it on"


@bot.tree.command(name="help", description="What Keepsake does, in plain language")
async def help_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=help_embed("slash", "index", 0, True),
        view=HelpView("slash", with_nav=False, show_setup=True),
    )


# ---------------------------------------------------------------- slash: vault

vault_group = app_commands.Group(name="vault", description="Your saved photos")


@vault_group.command(name="list", description="See one month of saved photos")
@app_commands.describe(month="Month like 2026-12. Leave blank for the latest month.")
async def vault_list_slash(interaction: discord.Interaction, month: str | None = None):
    if month is not None and logic.parse_month_input(month) is None:
        await interaction.response.send_message(embed=message_embed("Use a month like 2026-12."), ephemeral=True)
        return
    month = logic.parse_month_input(month) if month else None
    memories = load_memories()
    if month is None:
        month = logic.latest_month(memories)
    entries = [m for m in memories if m.get("month") == month] if month else []
    if not entries:
        await interaction.response.send_message(
            embed=keepsake_embed("memories",
                                 "no photos saved yet — post one in #memories"
                                 if not memories else f"no photos in {month} yet"))
        return
    await interaction.response.defer()
    embed, view = await photo_cards(f"memories · {month}", entries,
                                    interaction.user.id)
    await interaction.followup.send(
        embed=embed, **({} if view is None else {"view": view}))


@vault_group.command(name="search", description="Search saved photos by word, name or date")
@app_commands.describe(query="A word, a name, 2026-12, or 2026-12-02")
async def vault_search_slash(interaction: discord.Interaction, query: str):
    await interaction.response.defer()
    results = logic.search_memories(load_memories(), query)
    if not results:
        await interaction.followup.send(
            embed=keepsake_embed("search", f"nothing found for '{query}'"))
        return
    embed, view = await photo_cards(f"search · {query}", results,
                                    interaction.user.id)
    await interaction.followup.send(
        embed=embed, **({} if view is None else {"view": view}))


def _entry_from_target(interaction, target, from_attachment: bool, caption):
    """Memory entry for a resolved photo message. Camera-roll photos
    are credited to the person who picked them, not the bot re-post."""
    attachment = first_photo_attachment(target)
    if caption is not None:
        entry_caption = caption.strip()
    elif from_attachment:
        entry_caption = ""
    else:
        entry_caption = target.content or ""
    return logic.make_memory_entry(
        author_id=interaction.user.id if from_attachment else target.author.id,
        author_name=(interaction.user.display_name if from_attachment
                     else target.author.display_name),
        caption=entry_caption,
        attachment_url=attachment.url if attachment else "",
        message_id=target.id,
        channel_id=target.channel.id,
        guild_id=interaction.guild.id,
        created_iso=target.created_at.isoformat(),
        attachment_id=attachment.id if attachment else None,
    )


async def _save_board_photo(interaction, photo, caption, message_link,
                            channel, load, save, board_name):
    """Save one board photo. Returns (ok, message). Duplicate
    photos (same image bytes) are warned about and skipped, with
    a link to the original — never saved twice."""
    if photo is not None:
        error = validate_photo_attachment(photo)
        if error:
            return False, error
        data = await attachment_bytes(photo)
        digest = v103_mod.content_hash(data)
        duplicate = v103_mod.find_duplicate(load(), digest)
        if duplicate is not None:
            return False, v103_mod.duplicate_text(duplicate, board_name)
        target, error = await repost_photo_attachment(
            interaction, photo, channel, caption or "", data=data)
        if target is None:
            return False, error or "I could not save that photo. Nothing was saved."
        from_attachment = True
    else:
        target = await resolve_photo_message(interaction.guild, message_link, None)
        if target is None or not has_photo(target):
            return False, ("I could not find a photo at that link. Nothing was saved. "
                           "Copy the message link from the photo itself, or pick the "
                           "photo from your camera roll instead.")
        from_attachment = False
        data = await attachment_bytes(first_photo_attachment(target))
        digest = v103_mod.content_hash(data)
        duplicate = v103_mod.find_duplicate(load(), digest)
        if duplicate is not None and duplicate.get("message_id") != target.id:
            return False, v103_mod.duplicate_text(duplicate, board_name)
    photos = load()
    entry = _entry_from_target(interaction, target, from_attachment, caption)
    if digest:
        entry["content_hash"] = digest
    if not logic.add_memory(photos, entry):
        original = next((e for e in photos
                         if e.get("message_id") == entry.get("message_id")), entry)
        return False, v103_mod.duplicate_text(original, board_name)
    save(photos)
    return True, entry["jump_url"] or "saved"


async def _add_board_photo(interaction, photo, caption, message_link,
                           channel, load, save, title, board_name):
    """Shared /vault add + /home add: camera-roll photo (re-posted
    into the board channel) or a pasted message link."""
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    if photo is None and not message_link:
        await interaction.response.send_message(
            embed=message_embed(
                "Pick a photo from your camera roll, or paste a photo's "
                "message link. Nothing was saved."),
            ephemeral=True)
        return
    ok, message = await _save_board_photo(
        interaction, photo, caption, message_link, channel, load, save,
        board_name)
    if not ok:
        await _reply(interaction, message_embed(message), ephemeral=True)
        return
    await _reply(interaction, keepsake_embed(title, f"saved · {message}"))


@vault_group.command(name="add", description="Add photos from your camera roll")
@app_commands.describe(
    photo=PHOTO_DESCRIBE,
    photo2="Another photo, if you want",
    photo3="Another photo, if you want",
    photo4="Another photo, if you want",
    photo5="Another photo, if you want",
    caption="What you want to remember about these photos",
    message_link="Or paste a photo's message link instead of picking a photo",
)
async def vault_add_slash(
    interaction: discord.Interaction,
    photo: discord.Attachment | None = None,
    photo2: discord.Attachment | None = None,
    photo3: discord.Attachment | None = None,
    photo4: discord.Attachment | None = None,
    photo5: discord.Attachment | None = None,
    caption: str | None = None,
    message_link: str | None = None,
):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    channel = memories_channel(interaction.guild) or interaction.channel
    photos = [p for p in (photo, photo2, photo3, photo4, photo5) if p is not None]
    if not photos:
        await _add_board_photo(
            interaction, None, caption, message_link, channel,
            load_memories, save_memories, "saved", "memories")
        return
    if len(photos) == 1 and not message_link:
        await _add_board_photo(
            interaction, photos[0], caption, None, channel,
            load_memories, save_memories, "saved", "memories")
        return
    async def add_one(picked):
        return await _save_board_photo(
            interaction, picked, caption, None, channel,
            load_memories, save_memories, "memories")
    results = await v103_mod.process_multi_photo(photos, add_one)
    await _reply(interaction, keepsake_embed(
        "memories", v103_mod.multi_photo_summary(results)))


bot.tree.add_command(vault_group)


# ---------------------------------------------------------------- slash: journal

journal_group = app_commands.Group(name="journal", description="Notes on your photos")


@journal_group.command(name="add", description="Add a note to a photo")
@app_commands.describe(
    note="What you want to remember about this photo",
    message_link="Message link or id of the photo. Leave blank to use the photo in #memories most recently.",
)
async def journal_add_slash(
    interaction: discord.Interaction, note: str, message_link: str | None = None
):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    target = None
    if message_link:
        target = await resolve_photo_message(interaction.guild, message_link, None)
        if target is None or not has_photo(target):
            await interaction.response.send_message(
                embed=message_embed("I could not find a photo at that link. Copy the message link from the photo itself."),
                ephemeral=True,
            )
            return
    else:
        memories = load_memories()
        if not memories:
            await interaction.response.send_message(
                embed=message_embed("No photos saved yet. Post a photo in #memories first, or paste the photo's message link."),
                ephemeral=True,
            )
            return
        latest = sorted(memories, key=lambda e: e.get("created_at") or "")[-1]
        target = await resolve_photo_message(
            interaction.guild, str(latest.get("message_id")), None
        )
        if target is None:
            await interaction.response.send_message(
                embed=message_embed("I could not open that photo. Paste its message link instead."),
                ephemeral=True,
            )
            return
    notes = load_journal()
    entry = logic.make_journal_entry(
        target.id, interaction.user.id, interaction.user.display_name, note, now_iso()
    )
    if not logic.add_journal(notes, entry):
        await interaction.response.send_message(
            embed=message_embed("Write a note first. Nothing was saved."), ephemeral=True)
        return
    save_journal(notes)
    await interaction.response.send_message(
        embed=keepsake_embed("saved", f"Saved on the photo from {target.author.display_name}."),
    )


@journal_group.command(name="view", description="See the notes on a photo")
@app_commands.describe(message_link="Message link or id of the photo")
async def journal_view_slash(
    interaction: discord.Interaction, message_link: str | None = None
):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    if not message_link:
        await interaction.response.send_message(
            embed=message_embed("Paste the photo's message link. On a phone: hold the photo message, tap Share, then Copy Message Link."),
            ephemeral=True,
        )
        return
    message_id = logic.parse_message_link_or_id(message_link)
    if message_id is None:
        await interaction.response.send_message(embed=message_embed("That does not look like a message link or id."), ephemeral=True)
        return
    notes = logic.notes_for_photo(load_journal(), message_id)
    if not notes:
        await interaction.response.send_message(
            embed=keepsake_embed("journal", "No notes on that photo yet."),
        )
        return
    lines = [
        f"{(n.get('created_at') or '')[:10]} — {n.get('author_name', 'unknown')}: {n.get('note', '')}"
        for n in notes
    ]
    await interaction.response.send_message(
        embed=keepsake_embed("journal", "\n".join(lines))
    )


bot.tree.add_command(journal_group)


# ---------------------------------------------------------------- slash: find / backup / export

@bot.tree.command(name="find", description="Find a saved photo by word, name or date")
@app_commands.describe(query="A word, a name, 2026-12, or 2026-12-02")
async def find_slash(interaction: discord.Interaction, query: str):
    await interaction.response.defer()
    results = logic.search_memories(load_memories(), query)
    if not results:
        await interaction.followup.send(
            embed=keepsake_embed("search", f"nothing found for '{query}'"))
        return
    embed, view = await photo_cards(f"search · {query}", results,
                                    interaction.user.id)
    await interaction.followup.send(
        embed=embed, **({} if view is None else {"view": view}))


@bot.tree.command(name="backup", description="Counts, or a full backup, list and restore")
@app_commands.describe(action="counts, full, list, restore, or weekly",
                       name="For weekly: on or off. For restore: backup filename",
                       confirm="For restore: confirm replacing current data")
async def backup_slash(interaction: discord.Interaction, action: str = "counts",
                       name: str | None = None, confirm: bool = False):
    if (action or "counts").strip().lower() != "counts":
        async def _send(embed=None, view=None, files=None):
            # Unlike ctx.send, interaction sends reject view=None.
            extra = {} if view is None else {"view": view}
            if interaction.response.is_done():
                await interaction.followup.send(
                    embed=embed, files=files or [], **extra)
            else:
                await interaction.response.send_message(
                    embed=embed, files=files or [], ephemeral=True, **extra)
        await handle_backup_action(_send, interaction.user, interaction.guild,
                                   action, name, confirm)
        return
    dates = load_dates()
    movies = load_movies()
    adhan_settings = load_adhan()
    stats = logic.backup_stats(
        load_memories(), load_journal(), load_letters(),
        love_notes=load_love_notes(),
        date_history=dates.get("history", []),
        movie_history=movies.get("history", []),
        cook_history=load_cook().get("history", []),
        reading_history=load_reading().get("history", []),
        future_home=load_future_home(),
        pets=load_pets(),
        sunset_days=load_sunsets().get("days", {}),
        verse_pairs=len(load_verses().get("history", [])),
        duas=load_duas(),
        outfit_days=load_outfits().get("days", {}),
        pray_times=load_pray().get("times", []),
        adhan_users=len(adhan_settings.get("users", {})),
        dua_list=load_dua_list(),
        names_learned=len(load_names().get("learned", [])),
        nikahprep_done=len([h for h in load_nikahprep().get("history", []) if h.get("completed")]),
        surah_done=len(load_surah().get("history", [])),
        quran_bookmarks=len(load_quran().get("bookmarks", [])),
        pot_done=logic.pot_completed_count(load_pot()),
    )
    await interaction.response.send_message(
        embed=keepsake_embed(
            "backup",
            f"Photos saved: {stats['photos']} across {stats['months']} months\n"
            f"Journal notes: {stats['journal_notes']}\n"
            f"Letters: {stats['letters']} ({stats['letters_sealed']} sealed, "
            f"{stats['letters_opened']} opened)\n"
            f"Love notes: {stats['love_notes']}\n"
            f"Date nights picked: {stats['date_nights_picked']}\n"
            f"Movies picked: {stats['movies_picked']}\n"
            f"Dishes picked: {stats['dishes_picked']}\n"
            f"Reading hours: {stats['reading_sessions']}\n"
            f"Future-home photos: {stats['future_home_photos']}\n"
            f"Pet photos: {stats['pet_photos']}\n"
            f"Sunset days: {stats['sunset_days']}\n"
            f"Verse pairs: {stats['verse_pairs']}\n"
            f"Duas: {stats['duas']} ({stats['duas_sealed']} sealed)\n"
            f"Outfit days: {stats['outfit_days']}\n"
            f"Pray-together times: {stats['pray_times']}\n"
            f"Adhan cities set: {stats['adhan_users']}\n"
            f"Shared duas: {stats['dua_list']} ({stats['dua_list_answered']} answered)\n"
            f"Names learned: {stats['names_learned']} of 99\n"
            f"Deen goals completed: {stats['nikahprep_done']}\n"
            f"Surahs memorised: {stats['surah_done']}\n"
            f"Quran bookmarks: {stats['quran_bookmarks']}\n"
            f"Pots finished together: {stats['pots_done']}\n\n"
            "Photos live in Discord and in the bot's saved list. "
            "Run /export to download a month as a file.",
        ),
    )


async def album_export(month: str):
    """(embed, files) — zip of the actual photo files for a month,
    with an honest list of any that could not be included."""
    entries = [m for m in load_memories() if m.get("month") == month]
    entries = await refresh_entries(entries)

    async def download(entry):
        url = entry.get("url") or ""
        if not url or entry.get("url_expired"):
            return None
        return await fetch_bytes(url, timeout=SETTINGS.http_timeout,
                                 max_bytes=PHOTO_MAX_BYTES)

    result = await v103_mod.build_album_zip(entries, month, download)
    lines = [f"{len(result['included'])} of {len(entries)} photos in the zip"]
    if result["failed"]:
        lines.append("not included:")
        lines += [f"· {x}" for x in result["failed"][:10]]
        if len(result["failed"]) > 10:
            lines.append(f"· and {len(result['failed']) - 10} more (see index.txt in the zip)")
    files = [discord.File(io.BytesIO(result["zip_bytes"]),
                          filename=f"keepsake-album-{month}.zip")]
    return keepsake_embed(f"album · {month}", "\n".join(lines)), files


@bot.tree.command(name="export", description="Download one month of photos")
@app_commands.describe(month="Month like 2026-12. Leave blank for the latest month.",
                       album="True for a zip of the actual photo files")
async def export_slash(interaction: discord.Interaction, month: str | None = None,
                       album: bool = False):
    if month is not None and logic.parse_month_input(month) is None:
        await interaction.response.send_message(embed=message_embed("Use a month like 2026-12."), ephemeral=True)
        return
    memories = load_memories()
    month = logic.parse_month_input(month) if month else logic.latest_month(memories)
    if month is None:
        await interaction.response.send_message(embed=message_embed("No photos saved yet."), ephemeral=True)
        return
    if rate_limited(interaction.user.id, "export"):
        await _deny_interaction(interaction, "Slow down a little — try again in a few seconds. Nothing was saved.")
        return
    if album:
        await interaction.response.defer()
        embed, files = await album_export(month)
        await interaction.followup.send(embed=embed, files=files)
        return
    entries = [m for m in memories if m.get("month") == month]
    entries = await refresh_entries(entries)
    text = logic.export_month_text(entries, month)
    payload = json.dumps(entries, indent=2, ensure_ascii=False)
    await interaction.response.send_message(
        embed=keepsake_embed(f"export · {month}", f"{len(entries)} photos"),
        files=[
            discord.File(io.BytesIO(text.encode("utf-8")), filename=f"keepsake-{month}.txt"),
            discord.File(io.BytesIO(payload.encode("utf-8")), filename=f"keepsake-{month}.json"),
        ],
    )


# ---------------------------------------------------------------- slash: letters

letter_group = app_commands.Group(name="letter", description="Sealed letters")


@letter_group.command(name="write", description="Send a sealed letter only the two of you can open")
@app_commands.describe(
    text="What the letter says",
    photo=PHOTO_DESCRIBE,
    photo_link="Optional message link or id of a photo to attach it to",
    open_on="Date it can open, like 2027-02-14. Leave blank to open any time",
)
async def letter_write_slash(
    interaction: discord.Interaction,
    text: str,
    photo: discord.Attachment | None = None,
    photo_link: str | None = None,
    open_on: str | None = None,
):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    if len(text.strip()) < 1:
        await interaction.response.send_message(embed=message_embed("Write something first."), ephemeral=True)
        return
    ok, error = sealed_available()
    if not ok:
        await interaction.response.send_message(embed=message_embed(error), ephemeral=True)
        return
    open_on_iso, open_error = v103_mod.parse_open_on(open_on)
    if open_error:
        await interaction.response.send_message(
            embed=message_embed(open_error), ephemeral=True)
        return
    photo_id = None
    if photo is not None:
        # Camera-roll photo wins over a pasted link. Re-post it into
        # #letters first; the letter points at that message, so the
        # photo stays findable after the attachment URL expires.
        error = validate_photo_attachment(photo)
        if error:
            await interaction.response.send_message(
                embed=message_embed(error), ephemeral=True)
            return
        channel = letters_channel(interaction.guild) or interaction.channel
        target, error = await repost_photo_attachment(
            interaction, photo, channel,
            f"Photo for a letter from {interaction.user.display_name}")
        if target is None:
            await _reply(interaction, message_embed(
                error or "I could not save that photo. Nothing was saved."),
                ephemeral=True)
            return
        photo_id = target.id
    elif photo_link:
        photo_id = logic.parse_message_link_or_id(photo_link)
        if photo_id is None:
            await interaction.response.send_message(
                embed=message_embed("That photo link does not look right. You can leave it blank."),
                ephemeral=True,
            )
            return
    allowed = human_member_ids(interaction.guild)
    if interaction.user.id not in allowed:
        allowed.append(interaction.user.id)
    letters = load_letters()
    letter = logic.make_letter(
        str(uuid.uuid4()), interaction.user.id, interaction.user.display_name,
        text, photo_id, allowed, now_iso(), open_on=open_on_iso,
    )
    letters.append(letter)
    save_letters(letters)
    channel = letters_channel(interaction.guild) or interaction.channel
    try:
        await channel.send(embed=letter_sealed_embed(letter), view=LetterView(letter["id"]))
    except discord.DiscordException:
        await _reply(interaction, message_embed(
            "I saved the letter but could not post it. Check I can send messages here."),
            ephemeral=True)
        return
    await _reply(interaction, keepsake_embed(
        "letter", "sealed" + (f" until {v103_mod.human_date(open_on_iso)}"
                              if open_on_iso else "")))


bot.tree.add_command(letter_group)


@bot.tree.command(name="letters", description="List sealed and opened letters")
async def letters_slash(interaction: discord.Interaction):
    letters = load_letters()
    if not letters:
        await interaction.response.send_message(
            embed=keepsake_embed("letters", "none yet — /letter write"),
        )
        return
    letters_sorted = sorted(letters, key=lambda x: x.get("created_at") or "", reverse=True)
    lines = []
    for letter in letters_sorted[:PAGE_SIZE]:
        status = "sealed" if letter.get("sealed") else "opened"
        if letter.get("open_on") and letter.get("sealed"):
            status = f"sealed until {v103_mod.human_date(letter['open_on'])}"
        lines.append(
            f"{v103_mod.human_date((letter.get('created_at') or '')[:10])} · "
            f"{letter.get('author_name', 'unknown')} · {status}")
    description = "\n".join(lines)
    if len(letters) > PAGE_SIZE:
        description += f"\n\n{PAGE_SIZE} of {len(letters)}"
    await interaction.response.send_message(
        embed=keepsake_embed("letters", description)
    )


# ---------------------------------------------------------------- slash: date night / movie night

def pick_list_text(session: dict, title: str) -> tuple[str, str]:
    if not logic.pick_entrants(session):
        return title, "Nothing entered yet. Add one with /datenight add or /movienight add."
    description = logic.format_pick_entries(session)
    if logic.pick_ready(session):
        description += "\n\nYou both entered. Run pick and the bot will choose one at random."
    else:
        description += "\n\nWaiting for the other person to enter one."
    return title, description


def waiting_embed(session: dict, kind_label: str) -> discord.Embed:
    entered = [e.get("user_name", "unknown") for e in logic.pick_entrants(session)]
    return keepsake_embed(
        f"{kind_label} — waiting",
        f"So far: {', '.join(entered)} entered.\n"
        "The bot only picks once you both entered at least one.",
    )


def pick_result_embed(picked: dict, entrants: list) -> discord.Embed:
    return keepsake_embed(
        "Picked",
        f"{picked.get('choice')}\n\n"
        f"From {picked.get('user_name', 'unknown')}'s ideas.\n"
        f"Both of you entered: {', '.join(entrants)}.",
    )


async def pick_handler(
    interaction: discord.Interaction,
    session: dict,
    save,
    kind_label: str,
):
    """Shared both-entered-then-random-pick flow for date and movie night."""
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    if not logic.pick_ready(session):
        await interaction.response.send_message(
            embed=waiting_embed(session, kind_label)
        )
        return
    picked = logic.random_pick(session)
    if picked is None:
        await interaction.response.send_message(
            embed=waiting_embed(session, kind_label)
        )
        return
    entrants = [e.get("user_name", "unknown") for e in logic.pick_entrants(session)]
    logic.record_pick(session, picked, now_iso())
    save(session)
    # Public, so both of you see the winner.
    await interaction.response.send_message(embed=pick_result_embed(picked, entrants))


datenight_group = app_commands.Group(name="datenight", description="Pick a date night together")


@datenight_group.command(name="add", description="Enter a date-night idea")
@app_commands.describe(idea="One idea, e.g. picnic, cook together, stargazing")
async def datenight_add_slash(interaction: discord.Interaction, idea: str):
    session = load_dates()
    if not logic.add_pick_entry(session, interaction.user.id, interaction.user.display_name, idea, now_iso()):
        await interaction.response.send_message(
            embed=message_embed("That idea is already in, or it was empty. Try a different one."),
            ephemeral=True,
        )
        return
    save_dates(session)
    await interaction.response.send_message(
        embed=keepsake_embed("date night", f"Added: {idea.strip()}"),
    )


@datenight_group.command(name="list", description="See both people's date-night ideas")
async def datenight_list_slash(interaction: discord.Interaction):
    title, description = pick_list_text(load_dates(), "Date night")
    await interaction.response.send_message(
        embed=keepsake_embed(title, description)
    )


@datenight_group.command(name="pick", description="Pick one at random — only once you both entered")
async def datenight_pick_slash(interaction: discord.Interaction):
    await pick_handler(interaction, load_dates(), save_dates, "Date night")


bot.tree.add_command(datenight_group)


movienight_group = app_commands.Group(name="movienight", description="Pick a movie together")


@movienight_group.command(name="add", description="Enter a movie title")
@app_commands.describe(title="One movie title")
async def movienight_add_slash(interaction: discord.Interaction, title: str):
    session = load_movies()
    if not logic.add_pick_entry(session, interaction.user.id, interaction.user.display_name, title, now_iso()):
        await interaction.response.send_message(
            embed=message_embed("That movie is already in, or it was empty. Try a different one."),
            ephemeral=True,
        )
        return
    save_movies(session)
    await interaction.response.send_message(
        embed=keepsake_embed("movie", f"Added: {title.strip()}"),
    )


@movienight_group.command(name="list", description="See both people's movies")
async def movienight_list_slash(interaction: discord.Interaction):
    title, description = pick_list_text(load_movies(), "Movie night")
    await interaction.response.send_message(
        embed=keepsake_embed(title, description)
    )


@movienight_group.command(name="pick", description="Pick one at random — only once you both entered")
async def movienight_pick_slash(interaction: discord.Interaction):
    await pick_handler(interaction, load_movies(), save_movies, "Movie night")


@movienight_group.command(name="rate", description="Rate the movie that was picked, 1-5")
@app_commands.describe(rating="1 to 5", note="Optional short note about it")
async def movienight_rate_slash(interaction: discord.Interaction, rating: int, note: str | None = None):
    if rating < 1 or rating > 5:
        await interaction.response.send_message(
            embed=message_embed("Rate it 1 to 5."), ephemeral=True
        )
        return
    session = load_movies()
    if not logic.add_movie_rating(
        session, interaction.user.id, interaction.user.display_name, rating, note, now_iso()
    ):
        await interaction.response.send_message(
            embed=message_embed("No movie picked yet. Run /movienight pick first."),
            ephemeral=True,
        )
        return
    save_movies(session)
    picked = session["history"][-1]["choice"]
    await interaction.response.send_message(
        embed=keepsake_embed("movie", f"Rated {picked}: {rating}/5"),
    )


bot.tree.add_command(movienight_group)


# ---------------------------------------------------------------- slash: love notes

LOVENOTE_MAX = 280


def lovenote_list_text(notes: list) -> tuple[str, str]:
    if not notes:
        return "Love notes", "No love notes yet. Try /lovenote add, or post a voice message in #notes."
    recent = sorted(notes, key=lambda n: n.get("created_at") or "", reverse=True)
    lines = [logic.format_love_note_line(n) for n in recent[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(notes) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(notes)}."
    return "Love notes", description


lovenote_group = app_commands.Group(name="lovenote", description="One-line love notes, text or voice")


@lovenote_group.command(name="add", description="Save a one-line love note")
@app_commands.describe(text="One short line")
async def lovenote_add_slash(interaction: discord.Interaction, text: str):
    if len(text.strip()) > LOVENOTE_MAX:
        await interaction.response.send_message(
            embed=message_embed(f"Keep it to one short line — under {LOVENOTE_MAX} characters."),
            ephemeral=True,
        )
        return
    notes = load_love_notes()
    entry = logic.make_love_note_text(
        interaction.user.id, interaction.user.display_name, text, now_iso()
    )
    if not logic.add_love_note(notes, entry):
        await interaction.response.send_message(
            embed=message_embed("Write a line first."), ephemeral=True
        )
        return
    save_love_notes(notes)
    await interaction.response.send_message(
        embed=keepsake_embed("saved", text.strip())
    )


@lovenote_group.command(name="list", description="See recent love notes")
async def lovenote_list_slash(interaction: discord.Interaction):
    title, description = lovenote_list_text(await refresh_entries(load_love_notes(), 'audio_url'))
    await interaction.response.send_message(
        embed=keepsake_embed(title, description)
    )


bot.tree.add_command(lovenote_group)


# ---------------------------------------------------------------- slash: cook / reading / home / pets / sunset

# ---------------------------------------------------------------- camera-roll photos
#
# Slash commands can take a `photo` attachment option — on mobile
# Discord shows the camera-roll / file picker for it. A slash
# attachment URL on its own is not durable, so the file is re-posted
# as a bot message into the feature's channel and the record is saved
# against THAT message (id / channel / attachment), which keeps
# link-refresh, jump_url, journal and search working later. The
# on_message listener ignores bot authors, so the re-post never
# double-saves itself.

def validate_photo_attachment(photo) -> str | None:
    """Friendly error for a bad slash photo attachment, else None."""
    if photo is None:
        return None
    if not logic.is_image_filename(
        getattr(photo, "filename", ""), getattr(photo, "content_type", None)
    ):
        return (
            "That file is not a photo I can save (png, jpg, gif or webp). "
            "Nothing was saved. Pick an image from your camera roll and try again."
        )
    size = getattr(photo, "size", 0) or 0
    if size > PHOTO_MAX_BYTES:
        return (
            f"That photo is too big to save (over {PHOTO_MAX_BYTES // (1024 * 1024)} MB). "
            "Nothing was saved. Pick a smaller copy and try again."
        )
    if size == 0:
        return (
            "That photo came through empty. Nothing was saved. "
            "Pick it again from your camera roll."
        )
    return None


async def _reply(interaction, embed, ephemeral: bool = False) -> None:
    """Reply whether or not the interaction was already deferred."""
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=ephemeral)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=ephemeral)


def first_photo_attachment(message):
    for attachment in getattr(message, "attachments", []) or []:
        if logic.is_image_filename(attachment.filename, attachment.content_type):
            return attachment
    return None


async def repost_photo_attachment(interaction, photo, channel, caption: str = "",
                                  data: bytes | None = None):
    """Download a slash photo attachment and re-post it as a bot
    message in `channel`. Returns (message, error); on error nothing
    has been saved and the caller must not save a record."""
    if channel is None:
        return None, (
            "I could not find a channel to save that photo in. "
            "Nothing was saved. Run /setup, then try again."
        )
    if not interaction.response.is_done():
        await interaction.response.defer()
    try:
        if data is None:
            data = await photo.read()
    except Exception:
        logger.exception("Camera-roll photo download failed")
        return None, (
            "I could not download that photo from Discord. "
            "Nothing was saved. Try picking it again."
        )
    if len(data) > PHOTO_MAX_BYTES:
        return None, (
            f"That photo is too big to save (over {PHOTO_MAX_BYTES // (1024 * 1024)} MB). "
            "Nothing was saved. Pick a smaller copy and try again."
        )
    content = (caption or "").strip() or f"From {interaction.user.display_name}"
    try:
        message = await channel.send(
            content=content[:2000],
            file=discord.File(io.BytesIO(data), filename=photo.filename),
        )
    except discord.DiscordException:
        logger.exception("Camera-roll photo re-post failed")
        return None, (
            "I could not post that photo into the channel, so nothing was saved. "
            "Check I can send messages and attach files there, then try again."
        )
    if first_photo_attachment(message) is None:
        try:
            await message.delete()
        except discord.DiscordException:
            pass
        return None, (
            "Discord did not keep that photo attached. Nothing was saved. "
            "Try picking it again."
        )
    return message, None


async def resolve_photo_target(interaction, photo, message_link, channel, caption: str = ""):
    """Photo for a slash command: camera-roll attachment wins over a
    message link; with neither, falls back to the latest saved photo
    (the existing behaviour). Returns (target, error, from_attachment)."""
    if interaction.guild is None:
        return None, "Run this inside your server.", False
    if photo is not None:
        error = validate_photo_attachment(photo)
        if error:
            return None, error, False
        target, error = await repost_photo_attachment(
            interaction, photo, channel, caption)
        return target, error, target is not None
    target, error = await resolve_photo_for_command(interaction, message_link)
    return target, error, False


async def resolve_photo_for_command(
    interaction: discord.Interaction, link_or_id: str | None
) -> tuple[discord.Message | None, str | None]:
    """Resolve a photo message from a link/id, or the latest saved photo.

    Returns (message, error). The message is None when no photo
    could be found.
    """
    if interaction.guild is None:
        return None, "Run this inside your server."
    target = None
    if link_or_id:
        target = await resolve_photo_message(interaction.guild, link_or_id, None)
        if target is None or not has_photo(target):
            return None, "I could not find a photo at that link. Copy the message link from the photo itself."
    else:
        memories = load_memories()
        if not memories:
            return None, "No photos saved yet. Post a photo in #memories first, or paste the photo's message link."
        latest = sorted(memories, key=lambda e: e.get("created_at") or "")[-1]
        target = await resolve_photo_message(interaction.guild, str(latest.get("message_id")), None)
        if target is None or not has_photo(target):
            return None, "I could not open that photo. Paste its message link instead."
    return target, None


def first_photo_url(message: discord.Message) -> str | None:
    for attachment in message.attachments:
        if logic.is_image_filename(attachment.filename, attachment.content_type):
            return attachment.url
    return None


cook_group = app_commands.Group(name="cook", description="Cook a dish together")


@cook_group.command(name="add", description="Enter a dish to cook together")
@app_commands.describe(dish="One dish or recipe, e.g. pasta, tacos")
async def cook_add_slash(interaction: discord.Interaction, dish: str):
    session = load_cook()
    if not logic.add_pick_entry(session, interaction.user.id, interaction.user.display_name, dish, now_iso()):
        await interaction.response.send_message(
            embed=message_embed("That dish is already in, or it was empty. Try a different one."),
            ephemeral=True,
        )
        return
    save_cook(session)
    await interaction.response.send_message(
        embed=keepsake_embed("cook", f"Added: {dish.strip()}"),
    )


@cook_group.command(name="list", description="See both people's dishes")
async def cook_list_slash(interaction: discord.Interaction):
    title, description = pick_list_text(load_cook(), "Cook together")
    await interaction.response.send_message(
        embed=keepsake_embed(title, description)
    )


@cook_group.command(name="pick", description="Pick a dish at random — only once you both entered")
async def cook_pick_slash(interaction: discord.Interaction):
    await pick_handler(interaction, load_cook(), save_cook, "Cook together")


@cook_group.command(name="done", description="Attach your cooked-it photo to the picked dish")
@app_commands.describe(
    photo=PHOTO_DESCRIBE,
    message_link="Message link or id of your photo. Leave blank for the latest saved photo.",
)
async def cook_done_slash(
    interaction: discord.Interaction,
    photo: discord.Attachment | None = None,
    message_link: str | None = None,
):
    target, error, _from_attachment = await resolve_photo_target(
        interaction, photo, message_link, interaction.channel)
    if target is None:
        await _reply(interaction,
                     message_embed(error or "I could not find that photo."),
                     ephemeral=True)
        return
    session = load_cook()
    url = first_photo_url(target)
    if not logic.attach_cook_photo(
        session, interaction.user.id, interaction.user.display_name,
        url or "", target.id,
        f"https://discord.com/channels/{interaction.guild.id}/{target.channel.id}/{target.id}",
        now_iso(),
    ):
        await _reply(interaction,
                     message_embed("No dish picked yet. Run /cook pick first."),
                     ephemeral=True)
        return
    save_cook(session)
    dish = session["history"][-1]["choice"]
    await _reply(interaction,
                 keepsake_embed("cook", f"Your photo is saved on {dish}."))


bot.tree.add_command(cook_group)


reading_group = app_commands.Group(name="reading", description="Reading hour")


@reading_group.command(name="start", description="Start a reading timer")
@app_commands.describe(
    minutes="How long to read, in minutes. Default 30.",
    book="What you are reading, if you want to save it.",
)
async def reading_start_slash(
    interaction: discord.Interaction, minutes: int = 30, book: str | None = None
):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    state = load_reading()
    now = datetime.now(timezone.utc)
    ends = now + timedelta(minutes=minutes)
    ok, error = logic.start_reading(
        state, interaction.user.id, interaction.user.display_name, minutes, book,
        interaction.channel_id, interaction.guild.id,
        now.isoformat(), ends.isoformat(),
    )
    if not ok:
        await interaction.response.send_message(
            embed=message_embed(error), ephemeral=True
        )
        return
    save_reading(state)
    start_reading_task((ends - now).total_seconds())
    book_text = f" — {book.strip()}" if book and book.strip() else ""
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Reading hour started",
            f"{minutes} minutes{book_text}.\n\n"
            "I will ping you both when the time is up. "
            "Then share your favourite line.",
        )
    )


@reading_group.command(name="line", description="Share your favourite line when the timer rings")
@app_commands.describe(line="One line from what you just read")
async def reading_line_slash(interaction: discord.Interaction, line: str):
    state = load_reading()
    status, completed = logic.add_reading_line(
        state, interaction.user.id, interaction.user.display_name, line, now_iso()
    )
    if status == "not_collecting":
        await interaction.response.send_message(
            embed=message_embed("The timer has not rung yet. Wait for the ping, then share your line."),
            ephemeral=True,
        )
        return
    if status == "empty":
        await interaction.response.send_message(
            embed=message_embed("Write a line first."), ephemeral=True
        )
        return
    if status == "already":
        await interaction.response.send_message(
            embed=message_embed("You already shared your line for this reading hour."),
            ephemeral=True,
        )
        return
    save_reading(state)
    await interaction.response.send_message(
        embed=keepsake_embed("saved", "Saved. Waiting for the other person's line."),
    )
    if completed is not None and isinstance(interaction.channel, discord.TextChannel):
        try:
            await interaction.channel.send(
                embed=keepsake_embed("reading", logic.format_reading_entry(completed))
            )
        except discord.DiscordException:
            pass


@reading_group.command(name="list", description="See past reading hours")
async def reading_list_slash(interaction: discord.Interaction):
    history = load_reading().get("history", [])
    if not history:
        await interaction.response.send_message(
            embed=keepsake_embed("reading", "No reading hours saved yet. Try /reading start."),
        )
        return
    entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
    text = "\n\n".join(logic.format_reading_entry(e) for e in entries[:PAGE_SIZE])
    if len(history) > PAGE_SIZE:
        text += f"\n\nShowing {PAGE_SIZE} of {len(history)}."
    await interaction.response.send_message(
        embed=keepsake_embed("reading", text)
    )


@reading_group.command(name="cancel", description="Stop a running reading timer")
async def reading_cancel_slash(interaction: discord.Interaction):
    state = load_reading()
    if not logic.cancel_reading(state):
        await interaction.response.send_message(
            embed=message_embed("No reading hour is running."),
            ephemeral=True,
        )
        return
    cancel_reading_task()
    save_reading(state)
    await interaction.response.send_message(
        embed=keepsake_embed("reading", "Cancelled."),
    )


bot.tree.add_command(reading_group)


home_group = app_commands.Group(name="home", description="Home board")


@home_group.command(name="list", description="See the home board")
async def home_list_slash(interaction: discord.Interaction):
    paged = paged_photo_text("future_home")
    if paged is not None:
        lines, total = paged
        if not total:
            await interaction.response.send_message(
                embed=keepsake_embed("home", "Nothing on the board yet. Post a photo in #home."))
            return
        description = "\n".join(lines)
        if total > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {total}."
        await interaction.response.send_message(
            embed=keepsake_embed("home", description))
        return
    photos = load_future_home()
    if not photos:
        await interaction.response.send_message(
            embed=keepsake_embed("home", "Nothing on the board yet. Post a photo in #home."),
        )
        return
    entries = sorted(photos, key=lambda e: e.get("created_at") or "", reverse=True)
    lines = [logic.format_memory_line(e) for e in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(entries) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
    await interaction.response.send_message(
        embed=keepsake_embed("home", description)
    )


@home_group.command(name="search", description="Search the home board")
@app_commands.describe(query="A word, a name, or a date")
async def home_search_slash(interaction: discord.Interaction, query: str):
    paged = paged_photo_text("future_home", query=query)
    if paged is not None:
        lines, total = paged
        if not total:
            await interaction.response.send_message(
                embed=keepsake_embed("home", f"Nothing found for '{query}'."))
            return
        description = "\n".join(lines)
        if total > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {total}."
        await interaction.response.send_message(
            embed=keepsake_embed(f"Future home — {query}", description))
        return
    results = logic.search_memories(load_future_home(), query)
    if not results:
        await interaction.response.send_message(
            embed=keepsake_embed("home", f"Nothing found for '{query}'."),
        )
        return
    lines = [logic.format_memory_line(e) for e in results[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(results) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(results)}."
    await interaction.response.send_message(
        embed=keepsake_embed(f"Future home — {query}", description)
    )


@home_group.command(name="add", description="Add a home photo")
@app_commands.describe(
    photo=PHOTO_DESCRIBE,
    caption="What you like about it",
    message_link="Or paste a photo's message link instead of picking a photo",
)
async def home_add_slash(
    interaction: discord.Interaction,
    photo: discord.Attachment | None = None,
    caption: str | None = None,
    message_link: str | None = None,
):
    channel = None
    if interaction.guild is not None:
        channel = future_home_channel(interaction.guild) or interaction.channel
    await _add_board_photo(
        interaction, photo, caption, message_link, channel,
        load_future_home, save_future_home, "saved", "home")


bot.tree.add_command(home_group)


pets_group = app_commands.Group(name="pets", description="Pet photos")


@pets_group.command(name="add", description="Save a photo as a pet memory")
@app_commands.describe(
    photo=PHOTO_DESCRIBE,
    message_link="Message link or id of the photo. Leave blank for the latest saved photo.",
    pet_name="Your pet's name, if you want to save it.",
)
async def pets_add_slash(
    interaction: discord.Interaction,
    photo: discord.Attachment | None = None,
    message_link: str | None = None,
    pet_name: str | None = None,
):
    channel = None
    if interaction.guild is not None:
        channel = pets_channel(interaction.guild) or interaction.channel
    target, error, from_attachment = await resolve_photo_target(
        interaction, photo, message_link, channel)
    if target is None:
        await _reply(interaction,
                     message_embed(error or "I could not find that photo."),
                     ephemeral=True)
        return
    pets = load_pets()
    entry = logic.make_pet_entry(
        _entry_from_target(interaction, target, from_attachment, None),
        pet_name,
    )
    if photo is not None:
        data = await attachment_bytes(photo)
        if data:
            entry["content_hash"] = v103_mod.content_hash(data)
            dupe = v103_mod.find_duplicate(pets, entry["content_hash"])
            if dupe is not None:
                await _reply(interaction, message_embed(
                    v103_mod.duplicate_text(dupe)), ephemeral=True)
                return
    if not logic.add_memory(pets, entry):
        await _reply(interaction,
                     message_embed("That photo is already saved as a pet memory."),
                     ephemeral=True)
        return
    save_pets(pets)
    name = f" — {pet_name.strip()}" if pet_name and pet_name.strip() else ""
    await _reply(interaction, keepsake_embed("saved", f"Saved{name}."))


@pets_group.command(name="list", description="See your pet photos")
async def pets_list_slash(interaction: discord.Interaction):
    paged = paged_photo_text("pet")
    if paged is not None:
        lines, total = paged
        if not total:
            await interaction.response.send_message(
                embed=keepsake_embed("pets", "No pet photos yet. Post one in #pets, or react 🐾 to a photo in #memories."))
            return
        description = "\n".join(lines)
        if total > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {total}."
        await interaction.response.send_message(
            embed=keepsake_embed("pets", description))
        return
    pets = load_pets()
    if not pets:
        await interaction.response.send_message(
            embed=keepsake_embed("pets", "No pet photos yet. Post one in #pets, or react 🐾 to a photo in #memories."),
        )
        return
    entries = sorted(pets, key=lambda e: e.get("created_at") or "", reverse=True)
    lines = [logic.format_pet_line(e) for e in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(entries) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
    await interaction.response.send_message(
        embed=keepsake_embed("pets", description)
    )


bot.tree.add_command(pets_group)


sunset_group = app_commands.Group(name="sunset", description="One sunset photo each, per day")


@sunset_group.command(name="add", description="Save your sunset photo for today")
@app_commands.describe(
    photo=PHOTO_DESCRIBE,
    message_link="Message link or id of your sunset photo. Leave blank for the latest saved photo.",
    place="Where you watched it from, if you want to save it.",
)
async def sunset_add_slash(
    interaction: discord.Interaction,
    photo: discord.Attachment | None = None,
    message_link: str | None = None,
    place: str | None = None,
):
    target, error, _from_attachment = await resolve_photo_target(
        interaction, photo, message_link, interaction.channel)
    if target is None:
        await _reply(interaction,
                     message_embed(error or "I could not find that photo."),
                     ephemeral=True)
        return
    store = load_sunsets()
    day = target.created_at.date().isoformat()
    result = logic.add_sunset(
        store, interaction.user.id, interaction.user.display_name,
        first_photo_url(target) or "", target.id,
        f"https://discord.com/channels/{interaction.guild.id}/{target.channel.id}/{target.id}",
        place, day, now_iso(),
    )
    save_sunsets(store)
    text = "Saved your sunset for today." if result == "added" else "Updated your sunset for today."
    if not logic.sunset_day_complete(store["days"][day]):
        text += " Waiting for the other person's sunset."
    await _reply(interaction, keepsake_embed("sunset", text))


@sunset_group.command(name="today", description="See today's sunset pair")
async def sunset_today_slash(interaction: discord.Interaction):
    store = load_sunsets()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await interaction.response.send_message(
            embed=keepsake_embed("sunset", "No sunsets today yet. Add one with /sunset add."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed("sunset", logic.format_sunset_day(await refresh_day(day)))
    )


@sunset_group.command(name="list", description="See past sunset days")
async def sunset_list_slash(interaction: discord.Interaction):
    store = load_sunsets()
    days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
    if not days:
        await interaction.response.send_message(
            embed=keepsake_embed("sunset", "No sunsets saved yet. Add one with /sunset add."),
        )
        return
    text = "\n\n".join(logic.format_sunset_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
    if len(days) > PAGE_SIZE:
        text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
    await interaction.response.send_message(
        embed=keepsake_embed("sunset", text)
    )


bot.tree.add_command(sunset_group)


# ---------------------------------------------------------------- slash: verse / dua / outfit / pray / adhan

verse_group = app_commands.Group(name="verse", description="Share a favourite verse together")


@verse_group.command(name="add", description="Share a verse and one line about it")
@app_commands.describe(
    reference="Surah and ayah, e.g. 2:152",
    line="One line about what it means to you",
)
async def verse_add_slash(interaction: discord.Interaction, reference: str, line: str):
    state = load_verses()
    status, completed = logic.add_verse_entry(
        state, interaction.user.id, interaction.user.display_name, reference, line, now_iso()
    )
    if status == "empty":
        await interaction.response.send_message(
            embed=message_embed("Use a reference like 2:152, and write one line about it."),
            ephemeral=True,
        )
        return
    if status == "already":
        await interaction.response.send_message(
            embed=message_embed("You already shared yours for this round. Waiting for the other person."),
            ephemeral=True,
        )
        return
    save_verses(state)
    if completed is None:
        ref = logic.parse_verse_reference(reference) or reference
        await interaction.response.send_message(
            embed=keepsake_embed(
                "Verse saved",
                f"Saved. Waiting for the other person's verse.\n\nRead it: /quran verse {ref}",
            ),
        )
        return
    refs = " · ".join(
        f"/quran verse {item.get('reference', '')}" for item in completed.get("entries", [])
    )
    embed = keepsake_embed(
        "verse",
        logic.format_verse_entry(completed) + (f"\n\n{refs}" if refs else ""))
    await interaction.response.send_message(embed=embed)
    await post_to_deen(interaction.guild, embed)


@verse_group.command(name="list", description="See past verse pairs")
async def verse_list_slash(interaction: discord.Interaction):
    state = load_verses()
    history = state.get("history", [])
    pending = (state.get("pending") or {}).get("entries", {})
    if not history and not pending:
        await interaction.response.send_message(
            embed=keepsake_embed("verse", "No verses yet. Try /verse add."),
        )
        return
    parts = []
    entries = sorted(history, key=lambda e: e.get("date") or "", reverse=True)
    parts.extend(logic.format_verse_entry(e) for e in entries[:PAGE_SIZE])
    if pending:
        names = ", ".join(v.get("user_name", "unknown") for v in pending.values())
        parts.append(f"Waiting for the other person — so far: {names}.")
    await interaction.response.send_message(
        embed=keepsake_embed("verse", "\n\n".join(parts))
    )


bot.tree.add_command(verse_group)


dua_group = app_commands.Group(name="dua", description="A sealed dua for the other person")


@dua_group.command(name="add", description="Write a dua only the other person can open")
@app_commands.describe(text="A short dua for the other person")
async def dua_add_slash(interaction: discord.Interaction, text: str):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    if not text.strip():
        await interaction.response.send_message(embed=message_embed("Write the dua first."), ephemeral=True)
        return
    ok, error = sealed_available()
    if not ok:
        await interaction.response.send_message(embed=message_embed(error), ephemeral=True)
        return
    allowed = human_member_ids(interaction.guild)
    if interaction.user.id not in allowed:
        allowed.append(interaction.user.id)
    duas = load_duas()
    dua = logic.make_dua(
        str(uuid.uuid4()), interaction.user.id, interaction.user.display_name,
        text, allowed, now_iso(),
    )
    duas.append(dua)
    save_duas(duas)
    channel = letters_channel(interaction.guild) or interaction.channel
    try:
        await channel.send(embed=dua_sealed_embed(dua), view=DuaView(dua["id"]))
    except discord.DiscordException:
        await interaction.response.send_message(
            embed=message_embed("I saved the dua but could not post it. Check I can send messages here."),
            ephemeral=True,
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed("dua", "Posted as a sealed dua. Only the person it was written for can open it."),
    )


@dua_group.command(name="list", description="How many duas you sent and received")
async def dua_list_slash(interaction: discord.Interaction):
    duas = load_duas()
    counts = logic.dua_counts(duas, interaction.user.id)
    mine = [d for d in duas if int(d.get("author_id", -1)) == interaction.user.id]
    received = [
        d for d in duas
        if int(d.get("author_id", -1)) != interaction.user.id
        and interaction.user.id in [int(i) for i in d.get("allowed_ids", [])]
    ]
    lines = [
        f"Sent: {counts['sent']} — Received: {counts['received']} "
        f"({counts['received_sealed']} still sealed)"
    ]
    for dua in sorted(received, key=lambda x: x.get("created_at") or "", reverse=True)[:PAGE_SIZE]:
        status = "Sealed" if dua.get("sealed") else "Opened"
        lines.append(
            f"{(dua.get('created_at') or '')[:10]} — from {dua.get('author_name', 'unknown')} — {status}"
        )
    for dua in sorted(mine, key=lambda x: x.get("created_at") or "", reverse=True)[:PAGE_SIZE]:
        status = "Sealed" if dua.get("sealed") else "Opened"
        lines.append(
            f"{(dua.get('created_at') or '')[:10]} — you wrote one — {status}"
        )
    if not duas:
        lines.append("No duas yet. Try /dua add.")
    await interaction.response.send_message(
        embed=keepsake_embed("duas", "\n".join(lines))
    )


bot.tree.add_command(dua_group)


outfit_group = app_commands.Group(name="outfit", description="Matching outfits, one photo each per day")


@outfit_group.command(name="add", description="Save your outfit photo for today")
@app_commands.describe(
    photo=PHOTO_DESCRIBE,
    message_link="Message link or id of your outfit photo. Leave blank for the latest saved photo.",
)
async def outfit_add_slash(
    interaction: discord.Interaction,
    photo: discord.Attachment | None = None,
    message_link: str | None = None,
):
    target, error, _from_attachment = await resolve_photo_target(
        interaction, photo, message_link, interaction.channel)
    if target is None:
        await _reply(interaction,
                     message_embed(error or "I could not find that photo."),
                     ephemeral=True)
        return
    store = load_outfits()
    day = target.created_at.date().isoformat()
    result = logic.add_outfit(
        store, interaction.user.id, interaction.user.display_name,
        first_photo_url(target) or "", target.id,
        f"https://discord.com/channels/{interaction.guild.id}/{target.channel.id}/{target.id}",
        day, now_iso(),
    )
    save_outfits(store)
    text = "Saved your outfit for today." if result == "added" else "Updated your outfit for today."
    if not logic.outfit_day_complete(store["days"][day]):
        text += " Waiting for the other person's outfit."
    await _reply(interaction, keepsake_embed("outfits", text))


@outfit_group.command(name="today", description="See today's outfit pair")
async def outfit_today_slash(interaction: discord.Interaction):
    store = load_outfits()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await interaction.response.send_message(
            embed=keepsake_embed("outfits", "No outfits today yet. Add one with /outfit add."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed("outfits", logic.format_outfit_day(await refresh_day(day)))
    )


@outfit_group.command(name="list", description="See past outfit days")
async def outfit_list_slash(interaction: discord.Interaction):
    store = load_outfits()
    days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
    if not days:
        await interaction.response.send_message(
            embed=keepsake_embed("outfits", "No outfits saved yet. Add one with /outfit add."),
        )
        return
    text = "\n\n".join(logic.format_outfit_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
    if len(days) > PAGE_SIZE:
        text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
    await interaction.response.send_message(
        embed=keepsake_embed("outfits", text)
    )


bot.tree.add_command(outfit_group)


pray_group = app_commands.Group(name="pray", description="Agree a time to pray together")


@pray_group.command(name="set", description="Agree a time to pray together")
@app_commands.describe(time="A time like 19:30, 7:30pm, or 7pm")
async def pray_set_slash(interaction: discord.Interaction, time: str):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    parsed = logic.parse_pray_time(time)
    if parsed is None:
        await interaction.response.send_message(
            embed=message_embed("Use a time like 19:30, 7:30pm, or 7pm."),
            ephemeral=True,
        )
        return
    adhan = logic.adhan_user(load_adhan(), interaction.user.id)
    tz_name = (adhan or {}).get("tz") or "UTC"
    tz_note = f" ({tz_name})" if tz_name != "UTC" else " (UTC — set your city with /adhan set so it uses your time)"
    store = load_pray()
    if not logic.add_pray_time(
        store, interaction.user.id, interaction.user.display_name, parsed, tz_name,
        interaction.guild.id, interaction.channel_id, now_iso(),
    ):
        await interaction.response.send_message(
            embed=message_embed(f"{parsed} is already set. See them with /pray list."),
            ephemeral=True,
        )
        return
    save_pray(store)
    await interaction.response.send_message(
        embed=keepsake_embed(
            "pray together",
            f"I will ping you both at {parsed}{tz_note}.",
        ),
    )


@pray_group.command(name="list", description="See your agreed prayer times")
async def pray_list_slash(interaction: discord.Interaction):
    times = load_pray().get("times", [])
    if not times:
        await interaction.response.send_message(
            embed=keepsake_embed("pray together", "No agreed times yet. Try /pray set 19:30."),
        )
        return
    lines = [
        f"{t.get('time')} ({t.get('tz', 'UTC')}) — set by {t.get('set_by_name', 'unknown')}"
        for t in sorted(times, key=lambda x: x.get("time") or "")
    ]
    await interaction.response.send_message(
        embed=keepsake_embed("pray together", "\n".join(lines))
    )


@pray_group.command(name="cancel", description="Cancel one agreed time, or all of them")
@app_commands.describe(time="A time like 19:30. Leave blank to cancel all of them.")
async def pray_cancel_slash(interaction: discord.Interaction, time: str | None = None):
    store = load_pray()
    if time is None:
        removed = logic.cancel_pray_time(store)
        if not removed:
            await interaction.response.send_message(
                embed=message_embed("No agreed times to cancel."), ephemeral=True
            )
            return
        save_pray(store)
        await interaction.response.send_message(
            embed=keepsake_embed("pray together", f"Cancelled {removed} agreed time(s)."),
        )
        return
    parsed = logic.parse_pray_time(time)
    if parsed is None:
        await interaction.response.send_message(
            embed=message_embed("Use a time like 19:30, 7:30pm, or 7pm."),
            ephemeral=True,
        )
        return
    removed = logic.cancel_pray_time(store, parsed)
    if not removed:
        await interaction.response.send_message(
            embed=message_embed(f"{parsed} was not set."), ephemeral=True
        )
        return
    save_pray(store)
    await interaction.response.send_message(
        embed=keepsake_embed("pray together", f"Cancelled {parsed}."),
    )


bot.tree.add_command(pray_group)


adhan_group = app_commands.Group(name="adhan", description="Prayer-time pings in your own city")


@adhan_group.command(name="set", description="Set your city so prayer times are right for you")
@app_commands.describe(
    city="Your city",
    country="Your country, e.g. United States",
    method="Calculation method number. Leave blank for ISNA (2). See /adhan methods.",
)
async def adhan_set_slash(
    interaction: discord.Interaction, city: str, country: str, method: int = logic.ADHAN_DEFAULT_METHOD
):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    if method not in logic.ADHAN_METHODS:
        await interaction.response.send_message(
            embed=message_embed("That method is not on the list. See /adhan methods — ISNA is 2."),
            ephemeral=True,
        )
        return
    settings = load_adhan()
    user = logic.set_adhan_user(
        settings, interaction.user.id, interaction.user.display_name,
        city, country, method, interaction.guild.id, interaction.channel_id, now_iso(),
    )
    if user is None:
        await interaction.response.send_message(
            embed=message_embed("Give me a city and a country, e.g. /adhan set <city> <country>."),
            ephemeral=True,
        )
        return
    save_adhan(settings)
    await interaction.response.defer()
    entry = await ensure_adhan_cache(settings, user)
    method_name = logic.ADHAN_METHODS[method]
    if entry is None:
        await interaction.followup.send(
            embed=keepsake_embed(
                "Adhan set",
                f"Saved: {city.strip()}, {country.strip()} — {method_name}.\n\n"
                "I could not fetch today's prayer times yet. I will try again in a minute.",
            ),
        )
        return
    await interaction.followup.send(
        embed=keepsake_embed(
            "adhan",
            f"Saved: {city.strip()}, {country.strip()} — {method_name}.\n\n"
            f"{ADHAN_SET_PING_LINE}\n\n"
            + logic.format_adhan_day(user, entry["timings"]),
        ),
    )


@adhan_group.command(name="today", description="Both people's prayer times for today")
async def adhan_today_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    await interaction.response.defer()
    text = await adhan_day_text(interaction.guild)
    await interaction.followup.send(embed=keepsake_embed("prayer times", text))


@adhan_group.command(name="next", description="The next prayer for each of you")
async def adhan_next_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    await interaction.response.defer()
    text = await adhan_next_text(interaction.guild)
    await interaction.followup.send(embed=keepsake_embed("next prayer", text))


@adhan_group.command(name="methods", description="The prayer-time calculation methods")
async def adhan_methods_slash(interaction: discord.Interaction):
    lines = [
        f"{num} — {name}"
        for num, name in sorted(logic.ADHAN_METHODS.items())
    ]
    await interaction.response.send_message(
        embed=keepsake_embed(
            "adhan",
            "ISNA (2) is the default — it fits the US.\n\n" + "\n".join(lines),
        ),
    )


@adhan_group.command(name="off", description="Stop the prayer-time pings for you")
async def adhan_off_slash(interaction: discord.Interaction):
    settings = load_adhan()
    user = logic.adhan_user(settings, interaction.user.id)
    if user is None or not user.get("enabled"):
        await interaction.response.send_message(
            embed=message_embed("You do not have Adhan pings on. Set a city with /adhan set first."),
            ephemeral=True,
        )
        return
    user["enabled"] = False
    save_adhan(settings)
    await interaction.response.send_message(
        embed=keepsake_embed("adhan", "No more prayer-time pings for you. Run /adhan set again to turn them back on."),
    )


bot.tree.add_command(adhan_group)


# ---------------------------------------------------------------- slash: duas / names / nikahprep / surah

duas_group = app_commands.Group(name="duas", description="Your shared dua list")


@duas_group.command(name="list", description="See the shared dua list")
async def duas_list_slash(interaction: discord.Interaction):
    duas = load_dua_list()
    if not duas:
        await interaction.response.send_message(
            embed=keepsake_embed("duas", "No duas yet. Post one in #duas."),
        )
        return
    entries = sorted(duas, key=lambda d: d.get("created_at") or "", reverse=True)
    lines = [logic.format_dua_list_line(d) for d in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(duas) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(duas)}."
    await interaction.response.send_message(
        embed=keepsake_embed("duas", description)
    )


@duas_group.command(name="search", description="Search the shared dua list")
@app_commands.describe(query="A word, a name, or a date")
async def duas_search_slash(interaction: discord.Interaction, query: str):
    results = logic.search_dua_list(load_dua_list(), query)
    if not results:
        await interaction.response.send_message(
            embed=keepsake_embed("duas", f"Nothing found for '{query}'."),
        )
        return
    lines = [logic.format_dua_list_line(d) for d in results[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(results) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(results)}."
    await interaction.response.send_message(
        embed=keepsake_embed(f"Dua list — {query}", description)
    )


@duas_group.command(name="answered", description="Mark a dua as answered")
@app_commands.describe(message_link="Message link or id of the dua in #duas")
async def duas_answered_slash(interaction: discord.Interaction, message_link: str):
    message_id = logic.parse_message_link_or_id(message_link)
    if message_id is None:
        await interaction.response.send_message(
            embed=message_embed("That does not look like a message link or id."),
            ephemeral=True,
        )
        return
    duas = load_dua_list()
    if not logic.mark_dua_answered(duas, message_id, now_iso()):
        await interaction.response.send_message(
            embed=message_embed("I could not find that dua, or it is already marked answered."),
            ephemeral=True,
        )
        return
    save_dua_list(duas)
    await interaction.response.send_message(
        embed=keepsake_embed("duas", "Marked as answered."),
    )


bot.tree.add_command(duas_group)


names_group = app_commands.Group(name="names", description="Learn the 99 Names of Allah together")


@names_group.command(name="today", description="The next Name of Allah, one at a time")
async def names_today_slash(interaction: discord.Interaction):
    state = load_names()
    pending = logic.start_name(state)
    if pending is None:
        await interaction.response.send_message(
            embed=keepsake_embed("names", "You learned all 99 Names."),
        )
        return
    save_names(state)
    await interaction.response.send_message(
        embed=keepsake_embed(
            f"{pending['number']}. {pending['name']}",
            f"{pending['meaning']}\n\n"
            "Share what it means to you with /names learn, and the other "
            "person does the same.",
        ),
    )


@names_group.command(name="learn", description="Share what today's Name means to you")
@app_commands.describe(
    name="Today's Name, e.g. Ar-Rahman",
    reflection="What it means to you, in one or two lines",
)
async def names_learn_slash(interaction: discord.Interaction, name: str, reflection: str):
    state = load_names()
    status, completed = logic.add_name_reflection(
        state, interaction.user.id, interaction.user.display_name, name, reflection, now_iso()
    )
    if status == "no_name":
        await interaction.response.send_message(
            embed=message_embed("Run /names today first, to see today's Name."),
            ephemeral=True,
        )
        return
    if status == "wrong_name":
        pending = state.get("pending") or {}
        await interaction.response.send_message(
            embed=message_embed(f"Today's Name is {pending.get('name', 'not set yet')} — reflect on that one."),
            ephemeral=True,
        )
        return
    if status == "empty":
        await interaction.response.send_message(
            embed=message_embed("Write what it means to you first."),
            ephemeral=True,
        )
        return
    if status == "already":
        await interaction.response.send_message(
            embed=message_embed("You already shared yours for this Name. Waiting for the other person."),
            ephemeral=True,
        )
        return
    save_names(state)
    if completed is None:
        await interaction.response.send_message(
            embed=keepsake_embed("saved", "waiting for the other reflection"),
        )
        return
    embed = keepsake_embed("names", logic.format_name_entry(completed))
    await interaction.response.send_message(embed=embed)
    await post_to_deen(interaction.guild, embed)


@names_group.command(name="list", description="The Names you learned together")
async def names_list_slash(interaction: discord.Interaction):
    learned = load_names().get("learned", [])
    if not learned:
        await interaction.response.send_message(
            embed=keepsake_embed("names", "No Names learned yet. Try /names today."),
        )
        return
    entries = sorted(learned, key=lambda e: e.get("number") or 0, reverse=True)
    text = "\n\n".join(logic.format_name_entry(e) for e in entries[:PAGE_SIZE])
    if len(learned) > PAGE_SIZE:
        text += f"\n\nShowing {PAGE_SIZE} of {len(learned)}."
    await interaction.response.send_message(
        embed=keepsake_embed(f"Allah's Names — {len(learned)} of 99 learned", text),
    )


bot.tree.add_command(names_group)


nikahprep_group = app_commands.Group(name="nikahprep", description="Nikah prep, its own board")


async def nikahprep_set(user, guild, goal_text: str) -> tuple[bool, str]:
    state = load_nikahprep()
    status, entry = logic.set_nikahprep_goal(
        state, user.id, user.display_name, goal_text, now_iso())
    if status == "empty":
        return False, "write the goal first"
    if status == "active":
        return False, (f"already running: {entry.get('goal')} · "
                       f"until {v103_mod.human_date(entry.get('end_date'))}")
    save_nikahprep(state)
    board = ensure_nikahprep_board(guild)
    if board is not None:
        await update_goal_board(guild, board)
    return True, (f"{entry['goal']}\n"
                  f"until {v103_mod.human_date(entry['end_date'])} · "
                  f"board in #deen · /nikahprep done each day")


async def nikahprep_done_today(user, guild) -> tuple[bool, str]:
    active = load_nikahprep().get("active")
    if not active:
        return False, "nothing running — /nikahprep set"
    board = ensure_nikahprep_board(guild)
    if board is None:
        return False, "nothing running — /nikahprep set"
    today = _today_local(guild)
    if today.isoformat() > board["end"]:
        return False, "the timeline is finished — set a new one"
    await log_goal_day(guild, board, user, goals_mod.DONE)
    return True, "logged for today · board updated in #deen"


@nikahprep_group.command(name="set", description="Set the nikah prep goal, 14 days")
@app_commands.describe(goal="The goal, e.g. read Quran daily together")
async def nikahprep_set_slash(interaction: discord.Interaction, goal: str):
    ok, text = await nikahprep_set(interaction.user, interaction.guild, goal)
    await interaction.response.send_message(
        embed=keepsake_embed("nikah prep", text), ephemeral=not ok)


@nikahprep_group.command(name="check", description="See the nikah prep board")
async def nikahprep_check_slash(interaction: discord.Interaction):
    board = ensure_nikahprep_board(interaction.guild)
    if board is None:
        await interaction.response.send_message(
            embed=keepsake_embed("nikah prep", "nothing running — /nikahprep set"))
        return
    await interaction.response.send_message(embed=board_embed(board))


@nikahprep_group.command(name="done", description="Log today done")
async def nikahprep_done_slash(interaction: discord.Interaction):
    ok, text = await nikahprep_done_today(interaction.user, interaction.guild)
    await interaction.response.send_message(
        embed=keepsake_embed("nikah prep", text), ephemeral=not ok)


@nikahprep_group.command(name="chart", description="The nikah prep chart")
async def nikahprep_chart_slash(interaction: discord.Interaction):
    board = ensure_nikahprep_board(interaction.guild)
    if board is None:
        await interaction.response.send_message(
            embed=message_embed("nothing running — /nikahprep set"),
            ephemeral=True)
        return
    await interaction.response.send_message(
        embed=board_embed(board), file=chart_file(board))


@nikahprep_group.command(name="cancel", description="End the nikah prep goal")
async def nikahprep_cancel_slash(interaction: discord.Interaction):
    board = ensure_nikahprep_board(interaction.guild)
    state = load_nikahprep()
    if not logic.cancel_nikahprep(state):
        await interaction.response.send_message(
            embed=message_embed("nothing running"), ephemeral=True)
        return
    save_nikahprep(state)
    if board is not None:
        board["status"] = "ended"
        goals_state = load_goals()
        stored = goals_mod.find_goal(goals_state, board["id"])
        if stored is not None:
            stored["status"] = "ended"
            save_goals(goals_state)
        await update_goal_board(interaction.guild, board)
    await interaction.response.send_message(
        embed=keepsake_embed("nikah prep", "ended"))


bot.tree.add_command(nikahprep_group)


# Deen goals: separate from nikah prep, several at once, each
# with its own board + chart in #deen.
goal_group = app_commands.Group(name="goal", description="Deen goals")


def _pick_goal(which: str | None, kind: str = "deen"):
    goals = goals_mod.active_goals(load_goals(), kind)
    if not goals:
        return None, "no deen goals running — /goal add"
    if not which:
        if len(goals) == 1:
            return goals[0], None
        names = "\n".join(f"{i + 1}. {g['title']}" for i, g in enumerate(goals))
        return None, f"which one?\n{names}"
    text = which.strip().lower()
    if text.isdigit() and 1 <= int(text) <= len(goals):
        return goals[int(text) - 1], None
    for goal in goals:
        if text in goal["title"].lower() or goal["id"].startswith(text):
            return goal, None
    return None, "no goal by that name — /goal list"


async def goal_add(user, guild, title: str, days: int) -> tuple[bool, str]:
    if not (title or "").strip():
        return False, "write the goal first"
    days = max(1, min(int(days or 14), 365))
    goal = goals_mod.make_goal(
        "deen", title, _today_local(guild), days, goal_people(guild),
        created_by=user.id)
    state = load_goals()
    state["goals"].append(goal)
    save_goals(state)
    await update_goal_board(guild, goal)
    return True, (f"{goal['title']}\n{days} days · until "
                  f"{v103_mod.human_date(goal['end'])} · board in #deen")


@goal_group.command(name="add", description="Add a deen goal")
@app_commands.describe(title="The goal, e.g. pray fajr on time",
                       days="How many days (default 14)")
async def goal_add_slash(interaction: discord.Interaction, title: str,
                         days: int = 14):
    ok, text = await goal_add(interaction.user, interaction.guild, title, days)
    await interaction.response.send_message(
        embed=keepsake_embed("deen goal", text), ephemeral=not ok)


@goal_group.command(name="list", description="Your deen goals")
async def goal_list_slash(interaction: discord.Interaction):
    ensure_nikahprep_board(interaction.guild)
    goals = goals_mod.active_goals(load_goals())
    if not goals:
        await interaction.response.send_message(
            embed=keepsake_embed("goals", "none running — /goal add"))
        return
    lines = []
    for goal in goals:
        label = "nikah prep" if goal["kind"] == "nikahprep" else "deen goal"
        lines.append(f"{label} · {goal['title']} · until "
                     f"{v103_mod.human_date(goal['end'])}")
    await interaction.response.send_message(
        embed=keepsake_embed("goals", "\n".join(lines)))


@goal_group.command(name="done", description="Log today done for a deen goal")
@app_commands.describe(which="Goal name or number, if you have more than one")
async def goal_done_slash(interaction: discord.Interaction,
                          which: str | None = None):
    goal, error = _pick_goal(which)
    if goal is None:
        await interaction.response.send_message(
            embed=message_embed(error), ephemeral=True)
        return
    await log_goal_day(interaction.guild, goal, interaction.user,
                       goals_mod.DONE)
    await interaction.response.send_message(
        embed=keepsake_embed("deen goal", f"{goal['title']} · logged for today"))


@goal_group.command(name="end", description="End a deen goal early")
@app_commands.describe(which="Goal name or number")
async def goal_end_slash(interaction: discord.Interaction,
                         which: str | None = None):
    goal, error = _pick_goal(which)
    if goal is None:
        await interaction.response.send_message(
            embed=message_embed(error), ephemeral=True)
        return
    goal["status"] = "ended"
    state = load_goals()
    stored = goals_mod.find_goal(state, goal["id"])
    if stored is not None:
        stored["status"] = "ended"
        save_goals(state)
    await update_goal_board(interaction.guild, goal)
    await interaction.response.send_message(
        embed=keepsake_embed("deen goal", f"{goal['title']} · ended"))


@goal_group.command(name="chart", description="See a goal chart")
@app_commands.describe(which="Goal name or number")
async def goal_chart_slash(interaction: discord.Interaction,
                           which: str | None = None):
    goal, error = _pick_goal(which)
    if goal is None:
        await interaction.response.send_message(
            embed=message_embed(error), ephemeral=True)
        return
    await interaction.response.send_message(
        embed=board_embed(goal), file=chart_file(goal))


bot.tree.add_command(goal_group)



surah_group = app_commands.Group(name="surah", description="Memorise a surah together")


@surah_group.command(name="challenge", description="Start a challenge to memorise a surah together")
@app_commands.describe(surah="The surah, e.g. Al-Ikhlas")
async def surah_challenge_slash(interaction: discord.Interaction, surah: str):
    state = load_surah()
    status, entry = logic.start_surah_challenge(
        state, interaction.user.id, interaction.user.display_name, surah, now_iso()
    )
    if status == "empty":
        await interaction.response.send_message(
            embed=message_embed("Tell me which surah, e.g. Al-Ikhlas."),
            ephemeral=True,
        )
        return
    if status == "active":
        await interaction.response.send_message(
            embed=message_embed(
                f"A challenge is already running: {entry.get('surah')}. "
                "Finish it with /surah done first."
            ),
            ephemeral=True,
        )
        return
    save_surah(state)
    chapter = logic.quran_chapter_by_name(entry.get("surah") or "")
    read_hint = f"\n/quran surah {chapter['name_simple']}" if chapter else ""
    embed = keepsake_embed(
        "surah", f"{entry['surah']} · memorise together{read_hint}")
    await interaction.response.send_message(embed=embed)
    await post_to_deen(interaction.guild, embed)


@surah_group.command(name="progress", description="Update how many verses you learned")
@app_commands.describe(verses="How many verses you learned so far")
async def surah_progress_slash(interaction: discord.Interaction, verses: int):
    state = load_surah()
    status, count = logic.update_surah_progress(
        state, interaction.user.id, interaction.user.display_name, verses
    )
    if status == "none":
        await interaction.response.send_message(
            embed=message_embed("No challenge is running. Start one with /surah challenge."),
            ephemeral=True,
        )
        return
    if status == "bad":
        await interaction.response.send_message(
            embed=message_embed("Give me a whole number of verses, 0 or more."),
            ephemeral=True,
        )
        return
    save_surah(state)
    await interaction.response.send_message(
        embed=keepsake_embed(
            "surah",
            f"Saved: {count} verse(s) learned for {state['active'].get('surah')}.",
        ),
    )


@surah_group.command(name="done", description="Mark the surah memorised for you")
async def surah_done_slash(interaction: discord.Interaction):
    state = load_surah()
    status, completed = logic.mark_surah_done(
        state, interaction.user.id, interaction.user.display_name, now_iso()
    )
    if status == "none":
        await interaction.response.send_message(
            embed=message_embed("No challenge is running. Start one with /surah challenge."),
            ephemeral=True,
        )
        return
    if status == "already":
        await interaction.response.send_message(
            embed=message_embed("You already marked this one done. Waiting for the other person."),
            ephemeral=True,
        )
        return
    save_surah(state)
    if completed is None:
        await interaction.response.send_message(
            embed=keepsake_embed("surah", "Marked done. Waiting for the other person to mark it too."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed(
            "surah",
            f"Memorised: {completed.get('surah')}\n\nBoth of you did it.",
        )
    )


@surah_group.command(name="list", description="See past surah challenges")
async def surah_list_slash(interaction: discord.Interaction):
    state = load_surah()
    history = state.get("history", [])
    active = state.get("active")
    if not history and not active:
        await interaction.response.send_message(
            embed=keepsake_embed("surah", "No challenges yet. Try /surah challenge Al-Ikhlas."),
        )
        return
    parts = []
    if active:
        parts.append("Running now:\n" + logic.format_surah_challenge(active))
    entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
    parts.extend(logic.format_surah_challenge(e) for e in entries[:PAGE_SIZE])
    await interaction.response.send_message(
        embed=keepsake_embed("surah", "\n\n".join(parts))
    )


bot.tree.add_command(surah_group)


# ---------------------------------------------------------------- prefix versions

@bot.command(name="setup")
async def setup_prefix(ctx: commands.Context):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("run ,setup in your server"))
        return
    if not is_sensitive_user(ctx.author.id, ctx.guild):
        await ctx.send(embed=message_embed("setup is owner-only. nothing changed"))
        return
    if not ctx.guild.me.guild_permissions.manage_channels:
        await ctx.send(embed=message_embed("i need Manage Channels to set up"))
        return
    result = await do_setup(ctx.guild)
    await _welcome_new_channels(result)
    await ctx.send(embed=keepsake_embed("setup", _setup_text(result)))


@bot.command(name="lock")
async def lock_prefix(ctx: commands.Context, *args: str):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("run ,lock in your server"))
        return
    if args and args[0].lower() == "status":
        await ctx.send(embed=keepsake_embed(
            "lock", v103_mod.lock_status_text(load_v103())))
        return
    if not is_sensitive_user(ctx.author.id, ctx.guild):
        await ctx.send(embed=message_embed("only the owner can change this"))
        return
    if args and args[0].lower() == "reset":
        state = load_v103()
        v103_mod.clear_lock(state)
        save_v103(state)
        await ctx.send(embed=keepsake_embed("lock", "unlocked"))
        return
    mentioned = ctx.message.mentions if ctx.message else []
    if mentioned and not mentioned[0].bot:
        _ok, text = apply_lock(ctx.author, mentioned[0], ctx.guild)
        await ctx.send(embed=keepsake_embed("lock", text))
        return
    await ctx.send(embed=message_embed(
        "mention the other person: ,lock @them — or use /lock to pick from a list"))


@bot.command(name="repair")
async def repair_prefix(ctx: commands.Context):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("run ,repair in your server"))
        return
    if not is_sensitive_user(ctx.author.id, ctx.guild):
        await ctx.send(embed=message_embed("repair is owner-only. nothing changed"))
        return
    await ctx.send(embed=keepsake_embed("repair", await run_repair(ctx.guild)))


@bot.command(name="daily")
async def daily_prefix(ctx: commands.Context, *args: str):
    action = args[0].lower() if args else "status"
    if action not in ("on", "off", "status"):
        action = "status"
    await ctx.send(embed=keepsake_embed(
        "daily", daily_action(action, ctx.guild, ctx.channel)))


@bot.command(name="posts")
async def posts_prefix(ctx: commands.Context, *args: str):
    which = args[0].lower() if args else "quran"
    action = args[1].lower() if len(args) > 1 else "status"
    time_text = args[2] if len(args) > 2 else None
    if action not in ("on", "off", "time", "status"):
        # ,posts quran 07:30
        if v103_mod.parse_time(action):
            time_text, action = action, "time"
        else:
            action = "status"
    await ctx.send(embed=keepsake_embed(
        "posts", posts_action(which, action, time_text)))


@bot.command(name="checkin")
async def checkin_prefix(ctx: commands.Context, *args: str):
    action = args[0].lower() if args else "status"
    time_text = args[1] if len(args) > 1 else None
    if v103_mod.parse_time(action):
        time_text, action = action, "time"
    elif action not in ("on", "off", "time", "status"):
        action = "status"
    await ctx.send(embed=keepsake_embed(
        "check-in", checkin_action(ctx.author.id, action, time_text)))


@bot.command(name="help")
async def help_prefix(ctx: commands.Context):
    # The help shows only the form it was opened with, and in
    # ,help Setup is only shown to the server owner. The only
    # prefix is , now, so the flavour is always "comma".
    show_setup = ctx.guild is not None and ctx.guild.owner_id == ctx.author.id
    await ctx.send(
        embed=help_embed("comma", "index", 0, show_setup),
        view=HelpView("comma", with_nav=False, show_setup=show_setup),
    )


@bot.command(name="vault")
async def vault_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "add":
        await _prefix_board_add(ctx, args[1:], load_memories, save_memories,
                                "saved", "memories")
        return
    memories = load_memories()
    if args and args[0].lower() == "search" and len(args) > 1:
        query = " ".join(args[1:])
        results = logic.search_memories(memories, query)
        if not results:
            await ctx.send(embed=keepsake_embed(
                "search", f"nothing found for '{query}'"))
            return
        embed, view = await photo_cards(f"search · {query}", results, ctx.author.id)
        await ctx.send(embed=embed, view=view)
        return
    month = None
    if args:
        month = logic.parse_month_input(args[0])
        if month is None:
            await ctx.send(embed=message_embed(
                "use a month like 2026-12, or ,vault search <word>"))
            return
    if month is None:
        month = logic.latest_month(memories)
    entries = [m for m in memories if m.get("month") == month] if month else []
    if not entries:
        await ctx.send(embed=keepsake_embed(
            "memories", "no photos saved yet — post one in #memories"))
        return
    embed, view = await photo_cards(f"memories · {month}", entries, ctx.author.id)
    await ctx.send(embed=embed, view=view)


@bot.command(name="journal")
async def journal_prefix(ctx: commands.Context, *args: str):
    if not args:
        await ctx.send(
            embed=message_embed("Reply to a photo with `,journal your note`, or use `,journal view <message link>`.")
        )
        return
    if args[0].lower() == "view":
        if len(args) < 2:
            await ctx.send(embed=message_embed("Paste the photo's message link after `,journal view`."))
            return
        message_id = logic.parse_message_link_or_id(args[1])
        if message_id is None:
            await ctx.send(embed=message_embed("That does not look like a message link or id."))
            return
        notes = logic.notes_for_photo(load_journal(), message_id)
        if not notes:
            await ctx.send(embed=keepsake_embed("journal", "No notes on that photo yet."))
            return
        lines = [
            f"{(n.get('created_at') or '')[:10]} — {n.get('author_name', 'unknown')}: {n.get('note', '')}"
            for n in notes
        ]
        await ctx.send(embed=keepsake_embed("journal", "\n".join(lines)))
        return
    # Add a note: reply target first, then a link in the text, then latest photo.
    note = " ".join(args)
    if note.lower().startswith("add "):
        note = note[4:].strip()
    target = None
    if ctx.message.reference and ctx.message.reference.resolved:
        target = ctx.message.reference.resolved
    elif ctx.message.reference and ctx.message.reference.message_id:
        try:
            target = await ctx.channel.fetch_message(ctx.message.reference.message_id)
        except discord.DiscordException:
            target = None
    if target is None:
        # A message link may be the last word of the note.
        words = note.split()
        if words:
            maybe = await resolve_photo_message(ctx.guild, words[-1], None)
            if maybe is not None and has_photo(maybe):
                target = maybe
                note = " ".join(words[:-1]).strip()
    if target is None or not has_photo(target):
        await ctx.send(
            embed=message_embed("Reply to the photo with `,journal your note`, or put the photo's message link at the end.")
        )
        return
    notes = load_journal()
    entry = logic.make_journal_entry(
        target.id, ctx.author.id, ctx.author.display_name, note, now_iso()
    )
    if not logic.add_journal(notes, entry):
        await ctx.send(embed=message_embed("Write a note first."))
        return
    save_journal(notes)
    await ctx.send(embed=keepsake_embed("saved", f"Saved on the photo from {target.author.display_name}."))


@bot.command(name="find")
async def find_prefix(ctx: commands.Context, *, query: str = ""):
    if not query.strip():
        await ctx.send(embed=message_embed("Tell me what to find: `,find <word or date>`."))
        return
    results = logic.search_memories(load_memories(), query)
    if not results:
        await ctx.send(embed=keepsake_embed(
            "search", f"nothing found for '{query}'"))
        return
    embed, view = await photo_cards(f"search · {query}", results, ctx.author.id)
    await ctx.send(embed=embed, view=view)


@bot.command(name="backup")
async def backup_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() != "counts":
        action = args[0].lower()
        name = args[1] if len(args) > 1 and args[1].lower() != "confirm" else None
        confirm = any(a.lower() == "confirm" for a in args[1:])
        async def _send(embed=None, view=None, files=None):
            await ctx.send(embed=embed, view=view, files=files or [])
        await handle_backup_action(_send, ctx.author, ctx.guild, action, name, confirm)
        return
    dates = load_dates()
    movies = load_movies()
    adhan_settings = load_adhan()
    stats = logic.backup_stats(
        load_memories(), load_journal(), load_letters(),
        love_notes=load_love_notes(),
        date_history=dates.get("history", []),
        movie_history=movies.get("history", []),
        cook_history=load_cook().get("history", []),
        reading_history=load_reading().get("history", []),
        future_home=load_future_home(),
        pets=load_pets(),
        sunset_days=load_sunsets().get("days", {}),
        verse_pairs=len(load_verses().get("history", [])),
        duas=load_duas(),
        outfit_days=load_outfits().get("days", {}),
        pray_times=load_pray().get("times", []),
        adhan_users=len(adhan_settings.get("users", {})),
        dua_list=load_dua_list(),
        names_learned=len(load_names().get("learned", [])),
        nikahprep_done=len([h for h in load_nikahprep().get("history", []) if h.get("completed")]),
        surah_done=len(load_surah().get("history", [])),
        quran_bookmarks=len(load_quran().get("bookmarks", [])),
        pot_done=logic.pot_completed_count(load_pot()),
    )
    await ctx.send(
        embed=keepsake_embed(
            "backup",
            f"Photos saved: {stats['photos']} across {stats['months']} months\n"
            f"Journal notes: {stats['journal_notes']}\n"
            f"Letters: {stats['letters']} ({stats['letters_sealed']} sealed, "
            f"{stats['letters_opened']} opened)\n"
            f"Love notes: {stats['love_notes']}\n"
            f"Date nights picked: {stats['date_nights_picked']}\n"
            f"Movies picked: {stats['movies_picked']}\n"
            f"Dishes picked: {stats['dishes_picked']}\n"
            f"Reading hours: {stats['reading_sessions']}\n"
            f"Future-home photos: {stats['future_home_photos']}\n"
            f"Pet photos: {stats['pet_photos']}\n"
            f"Sunset days: {stats['sunset_days']}\n"
            f"Verse pairs: {stats['verse_pairs']}\n"
            f"Duas: {stats['duas']} ({stats['duas_sealed']} sealed)\n"
            f"Outfit days: {stats['outfit_days']}\n"
            f"Pray-together times: {stats['pray_times']}\n"
            f"Adhan cities set: {stats['adhan_users']}\n"
            f"Shared duas: {stats['dua_list']} ({stats['dua_list_answered']} answered)\n"
            f"Names learned: {stats['names_learned']} of 99\n"
            f"Deen goals completed: {stats['nikahprep_done']}\n"
            f"Surahs memorised: {stats['surah_done']}\n"
            f"Quran bookmarks: {stats['quran_bookmarks']}\n"
            f"Pots finished together: {stats['pots_done']}",
        )
    )


@bot.command(name="export")
async def export_prefix(ctx: commands.Context, *args: str):
    album = bool(args and args[0].lower() == "album")
    month = args[1] if album and len(args) > 1 else (args[0] if args and not album else None)
    memories = load_memories()
    if month is not None and logic.parse_month_input(month) is None:
        await ctx.send(embed=message_embed("Use a month like 2026-12."))
        return
    month = logic.parse_month_input(month) if month else logic.latest_month(memories)
    if month is None:
        await ctx.send(embed=message_embed("No photos saved yet."))
        return
    if rate_limited(ctx.author.id, "export"):
        await ctx.send(embed=message_embed("Slow down a little — try again in a few seconds. Nothing was saved."))
        return
    if album:
        embed, files = await album_export(month)
        await ctx.send(embed=embed, files=files)
        return
    entries = [m for m in memories if m.get("month") == month]
    entries = await refresh_entries(entries)
    text = logic.export_month_text(entries, month)
    payload = json.dumps(entries, indent=2, ensure_ascii=False)
    await ctx.send(
        embed=keepsake_embed(f"export · {month}", f"{len(entries)} photos"),
        files=[
            discord.File(io.BytesIO(text.encode("utf-8")), filename=f"keepsake-{month}.txt"),
            discord.File(io.BytesIO(payload.encode("utf-8")), filename=f"keepsake-{month}.json"),
        ],
    )


@bot.command(name="letter")
async def letter_prefix(ctx: commands.Context, *, text: str = ""):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("Run this inside your server."))
        return
    if not text.strip():
        await ctx.send(embed=message_embed("Write the letter after `,letter`."))
        return
    photo_id = None
    open_on_iso = None
    words = text.split()
    if words:
        maybe_date, date_error = v103_mod.parse_open_on(words[-1])
        if maybe_date and not date_error and len(words) > 1:
            open_on_iso = maybe_date
            text = " ".join(words[:-1]).strip()
            words = text.split()
    if words:
        maybe_id = logic.parse_message_link_or_id(words[-1])
        if maybe_id is not None:
            photo_id = maybe_id
            text = " ".join(words[:-1]).strip()
    if not text.strip():
        await ctx.send(embed=message_embed("Write the letter itself, not just a photo link. Nothing was saved."))
        return
    allowed = human_member_ids(ctx.guild)
    if ctx.author.id not in allowed:
        allowed.append(ctx.author.id)
    letters = load_letters()
    letter = logic.make_letter(
        str(uuid.uuid4()), ctx.author.id, ctx.author.display_name,
        text, photo_id, allowed, now_iso(), open_on=open_on_iso,
    )
    letters.append(letter)
    save_letters(letters)
    channel = letters_channel(ctx.guild) or ctx.channel
    await channel.send(embed=letter_sealed_embed(letter), view=LetterView(letter["id"]))
    await ctx.send(embed=keepsake_embed("letter", "sealed"))


@bot.command(name="letters")
async def letters_prefix(ctx: commands.Context):
    letters = load_letters()
    if not letters:
        await ctx.send(embed=keepsake_embed("letters", "none yet — /letter write"))
        return
    letters_sorted = sorted(letters, key=lambda x: x.get("created_at") or "", reverse=True)
    lines = [
        f"{(x.get('created_at') or '')[:10]} — {x.get('author_name', 'unknown')} — "
        f"{'Sealed' if x.get('sealed') else 'Opened'}"
        for x in letters_sorted[:PAGE_SIZE]
    ]
    await ctx.send(embed=keepsake_embed("letters", "\n".join(lines)))


# ---------------------------------------------------------------- prefix: date night / movie night

async def pick_prefix(ctx: commands.Context, session: dict, save, kind_label: str):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("Run this inside your server."))
        return
    if not logic.pick_ready(session):
        await ctx.send(embed=waiting_embed(session, kind_label))
        return
    picked = logic.random_pick(session)
    if picked is None:
        await ctx.send(embed=waiting_embed(session, kind_label))
        return
    entrants = [e.get("user_name", "unknown") for e in logic.pick_entrants(session)]
    logic.record_pick(session, picked, now_iso())
    save(session)
    await ctx.send(embed=pick_result_embed(picked, entrants))


@bot.command(name="datenight")
async def datenight_prefix(ctx: commands.Context, *args: str):
    if not args:
        await ctx.send(embed=message_embed("Use `,datenight add <idea>`, `,datenight list`, or `,datenight pick`."))
        return
    sub = args[0].lower()
    if sub == "list":
        title, description = pick_list_text(load_dates(), "Date night")
        await ctx.send(embed=keepsake_embed(title, description))
        return
    if sub == "pick":
        await pick_prefix(ctx, load_dates(), save_dates, "Date night")
        return
    if sub == "add":
        idea = " ".join(args[1:]).strip()
        if not idea:
            await ctx.send(embed=message_embed("Add an idea after `,datenight add`."))
            return
        session = load_dates()
        if not logic.add_pick_entry(session, ctx.author.id, ctx.author.display_name, idea, now_iso()):
            await ctx.send(embed=message_embed("That idea is already in. Try a different one."))
            return
        save_dates(session)
        await ctx.send(embed=keepsake_embed("date night", f"Added: {idea}"))
        return
    await ctx.send(embed=message_embed("Use `,datenight add <idea>`, `,datenight list`, or `,datenight pick`."))


@bot.command(name="movienight")
async def movienight_prefix(ctx: commands.Context, *args: str):
    if not args:
        await ctx.send(embed=message_embed("Use `,movienight add <title>`, `,movienight list`, `,movienight pick`, or `,movienight rate <1-5> [note]`."))
        return
    sub = args[0].lower()
    if sub == "list":
        title, description = pick_list_text(load_movies(), "Movie night")
        await ctx.send(embed=keepsake_embed(title, description))
        return
    if sub == "pick":
        await pick_prefix(ctx, load_movies(), save_movies, "Movie night")
        return
    if sub == "add":
        title = " ".join(args[1:]).strip()
        if not title:
            await ctx.send(embed=message_embed("Add a title after `,movienight add`."))
            return
        session = load_movies()
        if not logic.add_pick_entry(session, ctx.author.id, ctx.author.display_name, title, now_iso()):
            await ctx.send(embed=message_embed("That movie is already in. Try a different one."))
            return
        save_movies(session)
        await ctx.send(embed=keepsake_embed("movie", f"Added: {title}"))
        return
    if sub == "rate":
        if len(args) < 2:
            await ctx.send(embed=message_embed("Rate it 1 to 5: `,movienight rate 5`."))
            return
        try:
            rating = int(args[1])
        except ValueError:
            await ctx.send(embed=message_embed("Rate it 1 to 5: `,movienight rate 5`."))
            return
        if rating < 1 or rating > 5:
            await ctx.send(embed=message_embed("Rate it 1 to 5."))
            return
        session = load_movies()
        note = " ".join(args[2:]) if len(args) > 2 else None
        if not logic.add_movie_rating(session, ctx.author.id, ctx.author.display_name, rating, note, now_iso()):
            await ctx.send(embed=message_embed("No movie picked yet. Run `,movienight pick` first."))
            return
        save_movies(session)
        picked = session["history"][-1]["choice"]
        await ctx.send(embed=keepsake_embed("movie", f"Rated {picked}: {rating}/5"))
        return
    await ctx.send(embed=message_embed("Use `,movienight add <title>`, `,movienight list`, `,movienight pick`, or `,movienight rate <1-5> [note]`."))


# ---------------------------------------------------------------- prefix: love notes

@bot.command(name="lovenote")
async def lovenote_prefix(ctx: commands.Context, *args: str):
    # Replying to a voice message with ,lovenote saves that voice note.
    # Any text after ,lovenote is the caption for it.
    target = None
    if ctx.message.reference and ctx.message.reference.resolved:
        target = ctx.message.reference.resolved
    elif ctx.message.reference and ctx.message.reference.message_id:
        try:
            target = await ctx.channel.fetch_message(ctx.message.reference.message_id)
        except discord.DiscordException:
            target = None
    if target is not None:
        audio = [
            a for a in target.attachments
            if logic.is_audio_filename(a.filename, a.content_type)
        ]
        if audio:
            caption = " ".join(args).strip()
            if len(caption) > LOVENOTE_MAX:
                await ctx.send(embed=message_embed(f"Keep the caption to one short line — under {LOVENOTE_MAX} characters."))
                return
            notes = load_love_notes()
            entry = logic.make_love_note_voice(
                target.author.id, target.author.display_name, audio[0].url,
                caption, target.id, target.channel.id,
                ctx.guild.id if ctx.guild else None, target.created_at.isoformat(),
            )
            if logic.add_love_note(notes, entry):
                save_love_notes(notes)
                await ctx.send(embed=keepsake_embed("saved", "Voice note saved."))
            else:
                await ctx.send(embed=message_embed("That voice note is already saved."))
            return
    if args and args[0].lower() == "list":
        title, description = lovenote_list_text(await refresh_entries(load_love_notes(), 'audio_url'))
        await ctx.send(embed=keepsake_embed(title, description))
        return
    text = " ".join(args).strip()
    if text.lower().startswith("add "):
        text = text[4:].strip()
    if not text:
        await ctx.send(embed=message_embed("Write a line after `,lovenote`, or reply to a voice message with `,lovenote`."))
        return
    if len(text) > LOVENOTE_MAX:
        await ctx.send(embed=message_embed(f"Keep it to one short line — under {LOVENOTE_MAX} characters."))
        return
    notes = load_love_notes()
    entry = logic.make_love_note_text(ctx.author.id, ctx.author.display_name, text, now_iso())
    if not logic.add_love_note(notes, entry):
        await ctx.send(embed=message_embed("Write a line first."))
        return
    save_love_notes(notes)
    await ctx.send(embed=keepsake_embed("saved", text))


# ---------------------------------------------------------------- prefix: cook / reading / home / pets / sunset

async def resolve_photo_for_prefix(
    ctx: commands.Context, link_or_id: str | None
) -> tuple[discord.Message | None, str | None]:
    """Prefix version of resolve_photo_for_command. Also accepts a
    replied-to message."""
    if ctx.guild is None:
        return None, "Run this inside your server."
    target = None
    if ctx.message.reference and ctx.message.reference.resolved:
        target = ctx.message.reference.resolved
    elif ctx.message.reference and ctx.message.reference.message_id:
        try:
            target = await ctx.channel.fetch_message(ctx.message.reference.message_id)
        except discord.DiscordException:
            target = None
    if target is not None and has_photo(target):
        return target, None
    if link_or_id:
        target = await resolve_photo_message(ctx.guild, link_or_id, None)
        if target is None or not has_photo(target):
            return None, "I could not find a photo at that link. Copy the message link from the photo itself."
        return target, None
    memories = load_memories()
    if not memories:
        return None, "No photos saved yet. Post a photo in #memories first, or paste the photo's message link."
    latest = sorted(memories, key=lambda e: e.get("created_at") or "")[-1]
    target = await resolve_photo_message(ctx.guild, str(latest.get("message_id")), None)
    if target is None or not has_photo(target):
        return None, "I could not open that photo. Paste its message link instead."
    return target, None


@bot.command(name="cook")
async def cook_prefix(ctx: commands.Context, *args: str):
    if not args:
        await ctx.send(embed=message_embed("Use `,cook add <dish>`, `,cook list`, `,cook pick`, or `,cook done [message link]`."))
        return
    sub = args[0].lower()
    if sub == "list":
        title, description = pick_list_text(load_cook(), "Cook together")
        await ctx.send(embed=keepsake_embed(title, description))
        return
    if sub == "pick":
        await pick_prefix(ctx, load_cook(), save_cook, "Cook together")
        return
    if sub == "add":
        dish = " ".join(args[1:]).strip()
        if not dish:
            await ctx.send(embed=message_embed("Add a dish after `,cook add`."))
            return
        session = load_cook()
        if not logic.add_pick_entry(session, ctx.author.id, ctx.author.display_name, dish, now_iso()):
            await ctx.send(embed=message_embed("That dish is already in. Try a different one."))
            return
        save_cook(session)
        await ctx.send(embed=keepsake_embed("cook", f"Added: {dish}"))
        return
    if sub == "done":
        link = args[1] if len(args) > 1 else None
        target, error = await resolve_photo_for_prefix(ctx, link)
        if target is None:
            await ctx.send(embed=message_embed(error or "I could not find that photo."))
            return
        session = load_cook()
        if not logic.attach_cook_photo(
            session, ctx.author.id, ctx.author.display_name,
            first_photo_url(target) or "", target.id,
            f"https://discord.com/channels/{ctx.guild.id}/{target.channel.id}/{target.id}",
            now_iso(),
        ):
            await ctx.send(embed=message_embed("No dish picked yet. Run `,cook pick` first."))
            return
        save_cook(session)
        dish = session["history"][-1]["choice"]
        await ctx.send(embed=keepsake_embed("cook", f"Your photo is saved on {dish}."))
        return
    await ctx.send(embed=message_embed("Use `,cook add <dish>`, `,cook list`, `,cook pick`, or `,cook done [message link]`."))


@bot.command(name="reading")
async def reading_prefix(ctx: commands.Context, *args: str):
    if not args:
        await ctx.send(embed=message_embed("Use `,reading start [minutes] [book]`, `,reading line <text>`, `,reading list`, or `,reading cancel`."))
        return
    sub = args[0].lower()
    if sub == "list":
        history = load_reading().get("history", [])
        if not history:
            await ctx.send(embed=keepsake_embed("reading", "No reading hours saved yet. Try ,reading start."))
            return
        entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
        text = "\n\n".join(logic.format_reading_entry(e) for e in entries[:PAGE_SIZE])
        if len(history) > PAGE_SIZE:
            text += f"\n\nShowing {PAGE_SIZE} of {len(history)}."
        await ctx.send(embed=keepsake_embed("reading", text))
        return
    if sub == "cancel":
        state = load_reading()
        if not logic.cancel_reading(state):
            await ctx.send(embed=message_embed("No reading hour is running."))
            return
        cancel_reading_task()
        save_reading(state)
        await ctx.send(embed=keepsake_embed("reading", "Cancelled."))
        return
    if sub == "line":
        text = " ".join(args[1:]).strip()
        state = load_reading()
        status, completed = logic.add_reading_line(
            state, ctx.author.id, ctx.author.display_name, text, now_iso()
        )
        if status == "not_collecting":
            await ctx.send(embed=message_embed("The timer has not rung yet. Wait for the ping, then share your line."))
            return
        if status == "empty":
            await ctx.send(embed=message_embed("Write a line first."))
            return
        if status == "already":
            await ctx.send(embed=message_embed("You already shared your line for this reading hour."))
            return
        save_reading(state)
        await ctx.send(embed=keepsake_embed("saved", "Saved. Waiting for the other person's line."))
        if completed is not None:
            try:
                await ctx.channel.send(embed=keepsake_embed("reading", logic.format_reading_entry(completed)))
            except Exception:
                pass
        _schedule_voice_idle_leave(guild_id, VOICE_IDLE_LEAVE_SECONDS)
        return
    if sub == "start":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        minutes = 30
        book = None
        rest = list(args[1:])
        if rest and rest[0].isdigit():
            minutes = int(rest[0])
            rest = rest[1:]
        if rest:
            book = " ".join(rest)
        state = load_reading()
        now = datetime.now(timezone.utc)
        ends = now + timedelta(minutes=minutes)
        ok, error = logic.start_reading(
            state, ctx.author.id, ctx.author.display_name, minutes, book,
            ctx.channel.id, ctx.guild.id, now.isoformat(), ends.isoformat(),
        )
        if not ok:
            await ctx.send(embed=message_embed(error))
            return
        save_reading(state)
        start_reading_task((ends - now).total_seconds())
        book_text = f" — {book.strip()}" if book and book.strip() else ""
        await ctx.send(embed=keepsake_embed(
            "Reading hour started",
            f"{minutes} minutes{book_text}.\n\nI will ping you both when the time is up. Then share your favourite line.",
        ))
        return
    await ctx.send(embed=message_embed("Use `,reading start [minutes] [book]`, `,reading line <text>`, `,reading list`, or `,reading cancel`."))


async def _prefix_board_add(ctx, args, load, save, title, board_name):
    """`,vault add <link> [caption]` / `,home add <link> [caption]`.
    Camera-roll picking is slash-only; prefix takes a message link."""
    if ctx.guild is None:
        await ctx.send(embed=message_embed("Run this inside your server."))
        return
    if not args:
        await ctx.send(embed=message_embed(
            "Paste a photo's message link after add, or use the slash "
            "command to pick a photo from your camera roll. Nothing was saved."))
        return
    target = await resolve_photo_message(ctx.guild, args[0], None)
    if target is None or not has_photo(target):
        await ctx.send(embed=message_embed(
            "I could not find a photo at that link. Nothing was saved."))
        return
    caption = " ".join(args[1:]).strip() or None
    attachment = first_photo_attachment(target)
    entry = logic.make_memory_entry(
        author_id=target.author.id,
        author_name=target.author.display_name,
        caption=caption if caption is not None else (target.content or ""),
        attachment_url=attachment.url if attachment else "",
        message_id=target.id,
        channel_id=target.channel.id,
        guild_id=ctx.guild.id,
        created_iso=target.created_at.isoformat(),
        attachment_id=attachment.id if attachment else None,
    )
    photos = load()
    digest = v103_mod.content_hash(
        await attachment_bytes(first_photo_attachment(target)))
    duplicate = v103_mod.find_duplicate(photos, digest)
    if duplicate is not None and duplicate.get("message_id") != target.id:
        await ctx.send(embed=message_embed(
            v103_mod.duplicate_text(duplicate, board_name)))
        return
    if digest:
        entry["content_hash"] = digest
    if not logic.add_memory(photos, entry):
        await ctx.send(embed=message_embed(
            v103_mod.duplicate_text(entry, board_name)))
        return
    save(photos)
    await ctx.send(embed=keepsake_embed(title, f"saved · {entry['jump_url']}"))


@bot.command(name="home")
async def home_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "add":
        await _prefix_board_add(ctx, args[1:], load_future_home, save_future_home,
                                "saved", "home")
        return
    if args and args[0].lower() == "search" and len(args) > 1:
        query = " ".join(args[1:])
        results = logic.search_memories(load_future_home(), query)
        if not results:
            await ctx.send(embed=keepsake_embed("home", f"Nothing found for '{query}'."))
            return
        lines = [logic.format_memory_line(e) for e in results[:PAGE_SIZE]]
        description = "\n".join(lines)
        if len(results) > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {len(results)}."
        await ctx.send(embed=keepsake_embed(f"Future home — {query}", description))
        return
    photos = load_future_home()
    if not photos:
        await ctx.send(embed=keepsake_embed("home", "Nothing on the board yet. Post a photo in #home."))
        return
    entries = sorted(photos, key=lambda e: e.get("created_at") or "", reverse=True)
    lines = [logic.format_memory_line(e) for e in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(entries) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
    await ctx.send(embed=keepsake_embed("home", description))


@bot.command(name="pets")
async def pets_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        pets = load_pets()
        if not pets:
            await ctx.send(embed=keepsake_embed("pets", "No pet photos yet. Post one in #pets, or react 🐾 to a photo in #memories."))
            return
        entries = sorted(pets, key=lambda e: e.get("created_at") or "", reverse=True)
        lines = [logic.format_pet_line(e) for e in entries[:PAGE_SIZE]]
        description = "\n".join(lines)
        if len(entries) > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
        await ctx.send(embed=keepsake_embed("pets", description))
        return
    if args[0].lower() == "add":
        link = None
        name_words = list(args[1:])
        if name_words and logic.parse_message_link_or_id(name_words[0]) is not None:
            link = name_words[0]
            name_words = name_words[1:]
        pet_name = " ".join(name_words).strip() or None
        target, error = await resolve_photo_for_prefix(ctx, link)
        if target is None:
            await ctx.send(embed=message_embed(error or "I could not find that photo."))
            return
        pets = load_pets()
        entry = logic.make_pet_entry(
            logic.make_memory_entry(
                author_id=target.author.id,
                author_name=target.author.display_name,
                caption=target.content or "",
                attachment_url=first_photo_url(target) or "",
                message_id=target.id,
                channel_id=target.channel.id,
                guild_id=ctx.guild.id if ctx.guild else None,
                created_iso=target.created_at.isoformat(),
            ),
            pet_name,
        )
        if not logic.add_memory(pets, entry):
            await ctx.send(embed=message_embed("That photo is already saved as a pet memory."))
            return
        save_pets(pets)
        name = f" — {pet_name}" if pet_name else ""
        await ctx.send(embed=keepsake_embed("saved", f"Saved{name}."))
        return
    await ctx.send(embed=message_embed("Use `,pets add [message link] [pet name]`, or `,pets list`."))


@bot.command(name="sunset")
async def sunset_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "list":
        store = load_sunsets()
        days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
        if not days:
            await ctx.send(embed=keepsake_embed("sunset", "No sunsets saved yet. Add one with ,sunset add."))
            return
        text = "\n\n".join(logic.format_sunset_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
        if len(days) > PAGE_SIZE:
            text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
        await ctx.send(embed=keepsake_embed("sunset", text))
        return
    if args and args[0].lower() == "today":
        store = load_sunsets()
        day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
        if not day:
            await ctx.send(embed=keepsake_embed("sunset", "No sunsets today yet. Add one with ,sunset add."))
            return
        await ctx.send(embed=keepsake_embed("sunset", logic.format_sunset_day(await refresh_day(day))))
        return
    if args and args[0].lower() == "add":
        link = None
        place_words = list(args[1:])
        if place_words and logic.parse_message_link_or_id(place_words[0]) is not None:
            link = place_words[0]
            place_words = place_words[1:]
        place = " ".join(place_words).strip() or None
        target, error = await resolve_photo_for_prefix(ctx, link)
        if target is None:
            await ctx.send(embed=message_embed(error or "I could not find that photo."))
            return
        store = load_sunsets()
        day = target.created_at.date().isoformat()
        result = logic.add_sunset(
            store, ctx.author.id, ctx.author.display_name,
            first_photo_url(target) or "", target.id,
            f"https://discord.com/channels/{ctx.guild.id}/{target.channel.id}/{target.id}",
            place, day, now_iso(),
        )
        save_sunsets(store)
        text = "Saved your sunset for today." if result == "added" else "Updated your sunset for today."
        if not logic.sunset_day_complete(store["days"][day]):
            text += " Waiting for the other person's sunset."
        await ctx.send(embed=keepsake_embed("sunset", text))
        return
    # ,sunset on its own = today.
    store = load_sunsets()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await ctx.send(embed=keepsake_embed("sunset", "No sunsets today yet. Add one with ,sunset add."))
        return
    await ctx.send(embed=keepsake_embed("sunset", logic.format_sunset_day(await refresh_day(day))))


# ---------------------------------------------------------------- prefix: verse / dua / outfit / pray / adhan

@bot.command(name="verse")
async def verse_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        state = load_verses()
        history = state.get("history", [])
        pending = (state.get("pending") or {}).get("entries", {})
        if not history and not pending:
            await ctx.send(embed=keepsake_embed("verse", "No verses yet. Try ,verse add 2:152 your line."))
            return
        parts = []
        entries = sorted(history, key=lambda e: e.get("date") or "", reverse=True)
        parts.extend(logic.format_verse_entry(e) for e in entries[:PAGE_SIZE])
        if pending:
            names = ", ".join(v.get("user_name", "unknown") for v in pending.values())
            parts.append(f"Waiting for the other person — so far: {names}.")
        await ctx.send(embed=keepsake_embed("verse", "\n\n".join(parts)))
        return
    if args[0].lower() == "add":
        rest = list(args[1:])
        if len(rest) < 2:
            await ctx.send(embed=message_embed("Use ,verse add 2:152 your line about it."))
            return
        reference, line = rest[0], " ".join(rest[1:])
        state = load_verses()
        status, completed = logic.add_verse_entry(
            state, ctx.author.id, ctx.author.display_name, reference, line, now_iso()
        )
        if status == "empty":
            await ctx.send(embed=message_embed("Use a reference like 2:152, and write one line about it."))
            return
        if status == "already":
            await ctx.send(embed=message_embed("You already shared yours for this round. Waiting for the other person."))
            return
        save_verses(state)
        if completed is None:
            ref = logic.parse_verse_reference(reference) or reference
            await ctx.send(embed=keepsake_embed(
                "Verse saved",
                f"Saved. Waiting for the other person's verse.\n\nRead it: ,quran verse {ref}",
            ))
            return
        refs = " · ".join(
            f",quran verse {item.get('reference', '')}" for item in completed.get("entries", [])
        )
        await ctx.send(embed=keepsake_embed(
            "verse",
            logic.format_verse_entry(completed) + (f"\n\nRead them: {refs}" if refs else ""),
        ))
        return
    await ctx.send(embed=message_embed("Use ,verse add 2:152 your line, or ,verse list."))


@bot.command(name="dua")
async def dua_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "find":
        title, body = await dua_data(" ".join(args[1:]) or None)
        await ctx.send(embed=keepsake_embed(title, body) if title
                       else message_embed(body))
        return
    if args and args[0].lower() == "list":
        duas = load_duas()
        counts = logic.dua_counts(duas, ctx.author.id)
        lines = [
            f"Sent: {counts['sent']} — Received: {counts['received']} "
            f"({counts['received_sealed']} still sealed)"
        ]
        received = [
            d for d in duas
            if int(d.get("author_id", -1)) != ctx.author.id
            and ctx.author.id in [int(i) for i in d.get("allowed_ids", [])]
        ]
        for dua in sorted(received, key=lambda x: x.get("created_at") or "", reverse=True)[:PAGE_SIZE]:
            status = "Sealed" if dua.get("sealed") else "Opened"
            lines.append(
                f"{(dua.get('created_at') or '')[:10]} — from {dua.get('author_name', 'unknown')} — {status}"
            )
        if not duas:
            lines.append("No duas yet. Try ,dua your dua.")
        await ctx.send(embed=keepsake_embed("duas", "\n".join(lines)))
        return
    if ctx.guild is None:
        await ctx.send(embed=message_embed("Run this inside your server."))
        return
    text = " ".join(args).strip()
    if text.lower().startswith("add "):
        text = text[4:].strip()
    if not text:
        await ctx.send(embed=message_embed("Write the dua after ,dua, or use ,dua list."))
        return
    allowed = human_member_ids(ctx.guild)
    if ctx.author.id not in allowed:
        allowed.append(ctx.author.id)
    duas = load_duas()
    dua = logic.make_dua(
        str(uuid.uuid4()), ctx.author.id, ctx.author.display_name,
        text, allowed, now_iso(),
    )
    duas.append(dua)
    save_duas(duas)
    channel = letters_channel(ctx.guild) or ctx.channel
    await channel.send(embed=dua_sealed_embed(dua), view=DuaView(dua["id"]))
    await ctx.send(embed=keepsake_embed("dua", "Posted as a sealed dua. Only the person it was written for can open it."))


@bot.command(name="outfit")
async def outfit_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "list":
        store = load_outfits()
        days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
        if not days:
            await ctx.send(embed=keepsake_embed("outfits", "No outfits saved yet. Add one with ,outfit add."))
            return
        text = "\n\n".join(logic.format_outfit_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
        if len(days) > PAGE_SIZE:
            text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
        await ctx.send(embed=keepsake_embed("outfits", text))
        return
    if args and args[0].lower() == "today":
        store = load_outfits()
        day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
        if not day:
            await ctx.send(embed=keepsake_embed("outfits", "No outfits today yet. Add one with ,outfit add."))
            return
        await ctx.send(embed=keepsake_embed("outfits", logic.format_outfit_day(await refresh_day(day))))
        return
    if args and args[0].lower() == "add":
        link = args[1] if len(args) > 1 else None
        target, error = await resolve_photo_for_prefix(ctx, link)
        if target is None:
            await ctx.send(embed=message_embed(error or "I could not find that photo."))
            return
        store = load_outfits()
        day = target.created_at.date().isoformat()
        result = logic.add_outfit(
            store, ctx.author.id, ctx.author.display_name,
            first_photo_url(target) or "", target.id,
            f"https://discord.com/channels/{ctx.guild.id}/{target.channel.id}/{target.id}",
            day, now_iso(),
        )
        save_outfits(store)
        text = "Saved your outfit for today." if result == "added" else "Updated your outfit for today."
        if not logic.outfit_day_complete(store["days"][day]):
            text += " Waiting for the other person's outfit."
        await ctx.send(embed=keepsake_embed("outfits", text))
        return
    # ,outfit on its own = today.
    store = load_outfits()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await ctx.send(embed=keepsake_embed("outfits", "No outfits today yet. Add one with ,outfit add."))
        return
    await ctx.send(embed=keepsake_embed("outfits", logic.format_outfit_day(await refresh_day(day))))


@bot.command(name="pray")
async def pray_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        times = load_pray().get("times", [])
        if not times:
            await ctx.send(embed=keepsake_embed("pray together", "No agreed times yet. Try ,pray set 19:30."))
            return
        lines = [
            f"{t.get('time')} ({t.get('tz', 'UTC')}) — set by {t.get('set_by_name', 'unknown')}"
            for t in sorted(times, key=lambda x: x.get("time") or "")
        ]
        await ctx.send(embed=keepsake_embed("pray together", "\n".join(lines)))
        return
    if args[0].lower() == "cancel":
        store = load_pray()
        if len(args) < 2:
            removed = logic.cancel_pray_time(store)
            if not removed:
                await ctx.send(embed=message_embed("No agreed times to cancel."))
                return
            save_pray(store)
            await ctx.send(embed=keepsake_embed("pray together", f"Cancelled {removed} agreed time(s)."))
            return
        parsed = logic.parse_pray_time(args[1])
        if parsed is None:
            await ctx.send(embed=message_embed("Use a time like 19:30, 7:30pm, or 7pm."))
            return
        removed = logic.cancel_pray_time(store, parsed)
        if not removed:
            await ctx.send(embed=message_embed(f"{parsed} was not set."))
            return
        save_pray(store)
        await ctx.send(embed=keepsake_embed("pray together", f"Cancelled {parsed}."))
        return
    if args[0].lower() == "set":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        if len(args) < 2:
            await ctx.send(embed=message_embed("Use ,pray set 19:30."))
            return
        parsed = logic.parse_pray_time(args[1])
        if parsed is None:
            await ctx.send(embed=message_embed("Use a time like 19:30, 7:30pm, or 7pm."))
            return
        adhan = logic.adhan_user(load_adhan(), ctx.author.id)
        tz_name = (adhan or {}).get("tz") or "UTC"
        tz_note = f" ({tz_name})" if tz_name != "UTC" else " (UTC — set your city with ,adhan set so it uses your time)"
        store = load_pray()
        if not logic.add_pray_time(
            store, ctx.author.id, ctx.author.display_name, parsed, tz_name,
            ctx.guild.id, ctx.channel.id, now_iso(),
        ):
            await ctx.send(embed=message_embed(f"{parsed} is already set. See them with ,pray list."))
            return
        save_pray(store)
        await ctx.send(embed=keepsake_embed("pray together", f"I will ping you both at {parsed}{tz_note}."))
        return
    await ctx.send(embed=message_embed("Use ,pray set <time>, ,pray list, or ,pray cancel [time]."))


@bot.command(name="adhan")
async def adhan_prefix(ctx: commands.Context, *args: str):
    if not args:
        await ctx.send(embed=message_embed("Use ,adhan set <city>, <country> [method], ,adhan today, ,adhan next, ,adhan methods, or ,adhan off."))
        return
    sub = args[0].lower()
    if sub == "methods":
        lines = [f"{num} — {name}" for num, name in sorted(logic.ADHAN_METHODS.items())]
        await ctx.send(embed=keepsake_embed("adhan", "ISNA (2) is the default — it fits the US.\n\n" + "\n".join(lines)))
        return
    if sub == "today":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        text = await adhan_day_text(ctx.guild)
        await ctx.send(embed=keepsake_embed("prayer times", text))
        return
    if sub == "next":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        text = await adhan_next_text(ctx.guild)
        await ctx.send(embed=keepsake_embed("next prayer", text))
        return
    if sub == "off":
        settings = load_adhan()
        user = logic.adhan_user(settings, ctx.author.id)
        if user is None or not user.get("enabled"):
            await ctx.send(embed=message_embed("You do not have Adhan pings on. Set a city with ,adhan set first."))
            return
        user["enabled"] = False
        save_adhan(settings)
        await ctx.send(embed=keepsake_embed("adhan", "No more prayer-time pings for you. Run ,adhan set again to turn them back on."))
        return
    if sub == "set":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        rest = " ".join(args[1:]).strip()
        if not rest:
            await ctx.send(embed=message_embed("Use ,adhan set <city>, <country>."))
            return
        parts = [p.strip() for p in rest.split(",")]
        method = logic.ADHAN_DEFAULT_METHOD
        if parts and parts[-1].isdigit():
            method = int(parts[-1])
            parts = parts[:-1]
        if len(parts) < 2 or method not in logic.ADHAN_METHODS:
            await ctx.send(embed=message_embed("Use ,adhan set <city>, <country>. For a method, add the number at the end."))
            return
        city, country = parts[0], ", ".join(parts[1:])
        settings = load_adhan()
        user = logic.set_adhan_user(
            settings, ctx.author.id, ctx.author.display_name,
            city, country, method, ctx.guild.id, ctx.channel.id, now_iso(),
        )
        if user is None:
            await ctx.send(embed=message_embed("Give me a city and a country, e.g. ,adhan set <city>, <country>."))
            return
        save_adhan(settings)
        entry = await ensure_adhan_cache(settings, user)
        method_name = logic.ADHAN_METHODS[method]
        if entry is None:
            await ctx.send(embed=keepsake_embed(
                "Adhan set",
                f"Saved: {city}, {country} — {method_name}.\n\n"
                "I could not fetch today's prayer times yet. I will try again in a minute.",
            ))
            return
        await ctx.send(embed=keepsake_embed(
            "adhan",
            f"Saved: {city}, {country} — {method_name}.\n\n"
            f"{ADHAN_SET_PING_LINE}\n\n"
            + logic.format_adhan_day(user, entry["timings"]),
        ))
        return
    await ctx.send(embed=message_embed("Use ,adhan set <city>, <country> [method], ,adhan today, ,adhan next, ,adhan methods, or ,adhan off."))


# ---------------------------------------------------------------- prefix: duas / names / nikahprep / surah

@bot.command(name="duas")
async def duas_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        duas = load_dua_list()
        if not duas:
            await ctx.send(embed=keepsake_embed("duas", "No duas yet. Post one in #duas."))
            return
        entries = sorted(duas, key=lambda d: d.get("created_at") or "", reverse=True)
        lines = [logic.format_dua_list_line(d) for d in entries[:PAGE_SIZE]]
        description = "\n".join(lines)
        if len(duas) > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {len(duas)}."
        await ctx.send(embed=keepsake_embed("duas", description))
        return
    if args[0].lower() == "search" and len(args) > 1:
        query = " ".join(args[1:])
        results = logic.search_dua_list(load_dua_list(), query)
        if not results:
            await ctx.send(embed=keepsake_embed("duas", f"Nothing found for '{query}'."))
            return
        lines = [logic.format_dua_list_line(d) for d in results[:PAGE_SIZE]]
        description = "\n".join(lines)
        if len(results) > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {len(results)}."
        await ctx.send(embed=keepsake_embed(f"Dua list — {query}", description))
        return
    if args[0].lower() == "answered" and len(args) > 1:
        message_id = logic.parse_message_link_or_id(args[1])
        if message_id is None:
            await ctx.send(embed=message_embed("That does not look like a message link or id."))
            return
        duas = load_dua_list()
        if not logic.mark_dua_answered(duas, message_id, now_iso()):
            await ctx.send(embed=message_embed("I could not find that dua, or it is already marked answered."))
            return
        save_dua_list(duas)
        await ctx.send(embed=keepsake_embed("duas", "Marked as answered."))
        return
    await ctx.send(embed=message_embed("Use ,duas list, ,duas search <word>, or ,duas answered <message link>."))


@bot.command(name="names")
async def names_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "today":
        state = load_names()
        pending = logic.start_name(state)
        if pending is None:
            await ctx.send(embed=keepsake_embed("names", "You learned all 99 Names."))
            return
        save_names(state)
        await ctx.send(embed=keepsake_embed(
            f"{pending['number']}. {pending['name']}",
            f"{pending['meaning']}\n\nShare what it means to you with ,names learn, and the other person does the same.",
        ))
        return
    if args[0].lower() == "list":
        learned = load_names().get("learned", [])
        if not learned:
            await ctx.send(embed=keepsake_embed("names", "No Names learned yet. Try ,names today."))
            return
        entries = sorted(learned, key=lambda e: e.get("number") or 0, reverse=True)
        text = "\n\n".join(logic.format_name_entry(e) for e in entries[:PAGE_SIZE])
        if len(learned) > PAGE_SIZE:
            text += f"\n\nShowing {PAGE_SIZE} of {len(learned)}."
        await ctx.send(embed=keepsake_embed(f"Allah's Names — {len(learned)} of 99 learned", text))
        return
    if args[0].lower() == "learn":
        rest = " ".join(args[1:]).strip()
        state = load_names()
        pending = state.get("pending")
        if pending is None:
            await ctx.send(embed=message_embed("Run ,names today first, to see today's Name."))
            return
        # Split "Name | reflection" on |, or match the pending Name
        # at the start of the text (Names can be several words long).
        name, reflection = None, None
        if "|" in rest:
            left, right = rest.split("|", 1)
            name, reflection = left.strip(), right.strip()
        else:
            words = rest.split()
            for i in range(len(words), 0, -1):
                candidate = " ".join(words[:i])
                if logic._normalise_name(candidate) == logic._normalise_name(pending.get("name", "")):
                    name, reflection = candidate, " ".join(words[i:]).strip()
                    break
        if name is None or not reflection:
            await ctx.send(embed=message_embed(
                f"Use ,names learn {pending.get('name')} | what it means to you."
            ))
            return
        status, completed = logic.add_name_reflection(
            state, ctx.author.id, ctx.author.display_name, name, reflection, now_iso()
        )
        if status == "wrong_name":
            await ctx.send(embed=message_embed(f"Today's Name is {pending.get('name')} — reflect on that one."))
            return
        if status == "empty":
            await ctx.send(embed=message_embed("Write what it means to you first."))
            return
        if status == "already":
            await ctx.send(embed=message_embed("You already shared yours for this Name. Waiting for the other person."))
            return
        save_names(state)
        if completed is None:
            await ctx.send(embed=keepsake_embed("saved", "Saved. Waiting for the other person's reflection."))
            return
        await ctx.send(embed=keepsake_embed("names", logic.format_name_entry(completed)))
        return
    await ctx.send(embed=message_embed("Use ,names today, ,names learn <name> | <what it means to you>, or ,names list."))


@bot.command(name="nikahprep")
async def nikahprep_prefix(ctx: commands.Context, *args: str):
    sub = args[0].lower() if args else "check"
    if sub == "set":
        ok, text = await nikahprep_set(
            ctx.author, ctx.guild, " ".join(args[1:]).strip())
        await ctx.send(embed=keepsake_embed("nikah prep", text))
        return
    if sub == "done":
        _ok, text = await nikahprep_done_today(ctx.author, ctx.guild)
        await ctx.send(embed=keepsake_embed("nikah prep", text))
        return
    if sub == "chart":
        board = ensure_nikahprep_board(ctx.guild)
        if board is None:
            await ctx.send(embed=message_embed("nothing running — ,nikahprep set"))
            return
        await ctx.send(embed=board_embed(board), file=chart_file(board))
        return
    if sub == "cancel":
        board = ensure_nikahprep_board(ctx.guild)
        state = load_nikahprep()
        if not logic.cancel_nikahprep(state):
            await ctx.send(embed=message_embed("nothing running"))
            return
        save_nikahprep(state)
        if board is not None:
            board["status"] = "ended"
            goals_state = load_goals()
            stored = goals_mod.find_goal(goals_state, board["id"])
            if stored is not None:
                stored["status"] = "ended"
                save_goals(goals_state)
            await update_goal_board(ctx.guild, board)
        await ctx.send(embed=keepsake_embed("nikah prep", "ended"))
        return
    board = ensure_nikahprep_board(ctx.guild)
    if board is None:
        await ctx.send(embed=keepsake_embed(
            "nikah prep", "nothing running — ,nikahprep set"))
        return
    await ctx.send(embed=board_embed(board))


@bot.command(name="goal")
async def goal_prefix(ctx: commands.Context, *args: str):
    sub = args[0].lower() if args else "list"
    if sub == "add":
        rest = list(args[1:])
        days = 14
        if rest and rest[0].isdigit():
            days = int(rest.pop(0))
        ok, text = await goal_add(ctx.author, ctx.guild, " ".join(rest), days)
        await ctx.send(embed=keepsake_embed("deen goal", text))
        return
    if sub in ("done", "end", "chart"):
        goal, error = _pick_goal(" ".join(args[1:]) or None)
        if goal is None:
            await ctx.send(embed=message_embed(error))
            return
        if sub == "done":
            await log_goal_day(ctx.guild, goal, ctx.author, goals_mod.DONE)
            await ctx.send(embed=keepsake_embed(
                "deen goal", f"{goal['title']} · logged for today"))
        elif sub == "end":
            goal["status"] = "ended"
            state = load_goals()
            stored = goals_mod.find_goal(state, goal["id"])
            if stored is not None:
                stored["status"] = "ended"
                save_goals(state)
            await update_goal_board(ctx.guild, goal)
            await ctx.send(embed=keepsake_embed(
                "deen goal", f"{goal['title']} · ended"))
        else:
            await ctx.send(embed=board_embed(goal), file=chart_file(goal))
        return
    ensure_nikahprep_board(ctx.guild)
    goals = goals_mod.active_goals(load_goals())
    if not goals:
        await ctx.send(embed=keepsake_embed("goals", "none running — ,goal add"))
        return
    lines = []
    for goal in goals:
        label = "nikah prep" if goal["kind"] == "nikahprep" else "deen goal"
        lines.append(f"{label} · {goal['title']} · until "
                     f"{v103_mod.human_date(goal['end'])}")
    await ctx.send(embed=keepsake_embed("goals", "\n".join(lines)))


@bot.command(name="surah")
async def surah_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        state = load_surah()
        history = state.get("history", [])
        active = state.get("active")
        if not history and not active:
            await ctx.send(embed=keepsake_embed("surah", "No challenges yet. Try ,surah challenge Al-Ikhlas."))
            return
        parts = []
        if active:
            parts.append("Running now:\n" + logic.format_surah_challenge(active))
        entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
        parts.extend(logic.format_surah_challenge(e) for e in entries[:PAGE_SIZE])
        await ctx.send(embed=keepsake_embed("surah", "\n\n".join(parts)))
        return
    if args[0].lower() == "challenge":
        name = " ".join(args[1:]).strip()
        state = load_surah()
        status, entry = logic.start_surah_challenge(
            state, ctx.author.id, ctx.author.display_name, name, now_iso()
        )
        if status == "empty":
            await ctx.send(embed=message_embed("Tell me which surah, e.g. ,surah challenge Al-Ikhlas."))
            return
        if status == "active":
            await ctx.send(embed=message_embed(
                f"A challenge is already running: {entry.get('surah')}. Finish it with ,surah done first."
            ))
            return
        save_surah(state)
        chapter = logic.quran_chapter_by_name(entry.get("surah") or "")
        read_hint = f"\nRead it: ,quran surah {chapter['name_simple']}" if chapter else ""
        await ctx.send(embed=keepsake_embed(
            "surah",
            f"Memorise {entry['surah']} together.\n\n"
            "Update your progress with ,surah progress, and mark it done with ,surah done."
            + read_hint,
        ))
        return
    if args[0].lower() == "progress":
        if len(args) < 2 or not args[1].isdigit():
            await ctx.send(embed=message_embed("Give me a whole number of verses: ,surah progress 5."))
            return
        state = load_surah()
        status, count = logic.update_surah_progress(
            state, ctx.author.id, ctx.author.display_name, int(args[1])
        )
        if status == "none":
            await ctx.send(embed=message_embed("No challenge is running. Start one with ,surah challenge."))
            return
        if status == "bad":
            await ctx.send(embed=message_embed("Give me a whole number of verses, 0 or more."))
            return
        save_surah(state)
        await ctx.send(embed=keepsake_embed(
            "surah",
            f"Saved: {count} verse(s) learned for {state['active'].get('surah')}.",
        ))
        return
    if args[0].lower() == "done":
        state = load_surah()
        status, completed = logic.mark_surah_done(
            state, ctx.author.id, ctx.author.display_name, now_iso()
        )
        if status == "none":
            await ctx.send(embed=message_embed("No challenge is running. Start one with ,surah challenge."))
            return
        if status == "already":
            await ctx.send(embed=message_embed("You already marked this one done. Waiting for the other person."))
            return
        save_surah(state)
        if completed is None:
            await ctx.send(embed=keepsake_embed("surah", "Marked done. Waiting for the other person to mark it too."))
            return
        await ctx.send(embed=keepsake_embed(
            "surah",
            f"Memorised: {completed.get('surah')}\n\nBoth of you did it.",
        ))
        return
    await ctx.send(embed=message_embed("Use ,surah challenge <surah>, ,surah progress <verses>, ,surah done, or ,surah list."))


# ---------------------------------------------------------------- Quran (Quran.com API v4)
#
# Everything here is fetched on demand from the Quran.com API v4
# (api.quran.com, no key). The bot never embeds Quran text — only
# surah names and verse counts live in logic.py, as metadata.
# Responses are cached in data/quran_cache.json (verses for 30 days,
# search for a day, random never). When Quran.com does not answer,
# the bot says so plainly and never invents text.

QURAN_NOT_ANSWERING = "Quran.com did not answer. Try again in a bit."
QURAN_PAGE_SIZE = 5


def _apply_reciter_audio(verse, reciter_id):
    """Point a verse's audio at the chosen reciter. Quran.com
    reciters already have their URL from the API; Yasser
    Al-Dosari (13) is built directly from everyayah.com."""
    if not verse:
        return verse
    url = logic.reciter_audio_url(
        reciter_id, verse.get("surah"),
        str(verse.get("key") or "").split(":")[-1])
    if url:
        verse["audio_url"] = url
    return verse


def _quran_verse_body(verse: dict, state: dict) -> str:
    """Arabic, transliteration, translation, then where it sits and
    links to listen and read more. One verse, one embed."""
    tid = state.get("translation_id", 20)
    name = logic.QURAN_TRANSLATIONS_EN.get(tid, "Saheeh International")
    body = logic.format_quran_verse(verse)
    meta = []
    if verse.get("juz") is not None:
        meta.append(f"Juz {verse['juz']}")
    if verse.get("page") is not None:
        meta.append(f"Page {verse['page']}")
    meta.append(name)
    body += "\n\ntranslation: " + " · ".join(meta) + " · source: Quran.com"
    links = []
    if verse.get("audio_url"):
        rid = state.get("reciter_id", 1)
        name = logic.QURAN_RECITERS.get(rid, "")
        label = f"Listen — {name}" if name else "Listen"
        links.append(f"[{label}]({verse['audio_url']})")
        if rid in logic.EVERYAYAH_RECITERS:
            links.append(f"audio: {logic.reciter_source(rid)}")
    links.append(f"[Quran.com]({logic.quran_verse_url(verse['key'])})")
    links.append(f"Tafsir: /quran tafsir {verse['key']}")
    body += "\n" + " · ".join(links)
    return body


async def quran_verse_data(reference: str, state: dict) -> tuple[str | None, str]:
    """(title, body) for one ayah, or (None, plain error)."""
    key, error = logic.quran_validate_ref(reference)
    if key is None:
        return None, error or "Use a reference like 2:152."
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        f"/verses/by_key/{key}",
        {
            "translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
            "audio": logic.quran_api_audio_id(state.get("reciter_id", 1)),
            "fields": "text_uthmani",
        },
        cache_hours=24 * 30,
    )
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None:
        return None, QURAN_NOT_ANSWERING
    _apply_reciter_audio(verse, state.get("reciter_id", 1))
    chapter = logic.quran_chapter_by_number(verse["surah"])
    title = f"{chapter['name_simple']} {verse['key']}" if chapter else verse["key"]
    return title, _quran_verse_body(verse, state)


async def quran_list_data(kind: str, number: str, page: int, state: dict) -> tuple[str | None, str]:
    """(title, body) for a page of verses: a surah, a juz, or a
    Mushaf page. Five verses at a time, never a wall of text."""
    tid = state.get("translation_id", 20)
    if kind == "chapter":
        chapter = logic.quran_chapter_by_name(number)
        if chapter is None:
            return None, "No surah by that name or number. Try 36 or Ya-Sin."
        total_verses = chapter["verses_count"]
        path = f"/verses/by_chapter/{chapter['id']}"
        title = (
            f"{chapter['name_simple']} ({chapter['name_arabic']}) — "
            f"{chapter['translated_name']} · {total_verses} verses · "
            f"{chapter['revelation_place']}"
        )
        next_cmd = f"/quran surah {chapter['name_simple']}"
    elif kind == "juz":
        try:
            juz = int(number)
        except (TypeError, ValueError):
            return None, "Juz is 1 to 30."
        if not 1 <= juz <= 30:
            return None, "Juz is 1 to 30."
        total_verses = None
        path = f"/verses/by_juz/{juz}"
        title = f"Juz {juz}"
        next_cmd = f"/quran juz {juz}"
    else:  # Mushaf page
        try:
            mushaf = int(number)
        except (TypeError, ValueError):
            return None, "Mushaf pages are 1 to 604."
        if not 1 <= mushaf <= logic.QURAN_TOTAL_PAGES:
            return None, "Mushaf pages are 1 to 604."
        total_verses = None
        path = f"/verses/by_page/{mushaf}"
        title = f"Mushaf page {mushaf}"
        next_cmd = f"/quran page {mushaf}"
    def _fetch(page_no: int):
        return fetch_quran(
            path,
            {
                "translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
                "fields": "text_uthmani",
                "per_page": QURAN_PAGE_SIZE,
                "page": page_no,
            },
            cache_hours=24 * 30,
        )

    # Learn how many pages there are first (cached after the first
    # call), so a page past the end lands on the last page instead
    # of coming back empty.
    total_pages = 1
    if page > 1:
        first = await _fetch(1)
        _v, first_pagination = logic.parse_quran_verses(first, tid) if first else ([], None)
        if first_pagination and first_pagination.get("total_pages"):
            total_pages = first_pagination["total_pages"]
        elif total_verses is not None:
            total_pages = (total_verses + QURAN_PAGE_SIZE - 1) // QURAN_PAGE_SIZE
        page, total_pages = logic.quran_paginate(total_pages, page)
    payload = await _fetch(page)
    verses, pagination = logic.parse_quran_verses(payload, tid) if payload else ([], None)
    if not verses:
        return None, QURAN_NOT_ANSWERING
    if pagination and pagination.get("total_pages"):
        total_pages = pagination["total_pages"]
    elif total_verses is not None:
        total_pages = (total_verses + QURAN_PAGE_SIZE - 1) // QURAN_PAGE_SIZE
    elif pagination and pagination.get("total_records"):
        total_pages = (pagination["total_records"] + QURAN_PAGE_SIZE - 1) // QURAN_PAGE_SIZE
    page, total_pages = logic.quran_paginate(total_pages, page)
    text, shown = logic.format_quran_verse_list(verses)
    body = text
    footer = f"Page {page} of {total_pages}"
    if shown < len(verses):
        footer += f" · showing {shown} of {len(verses)} here"
    if page < total_pages:
        footer += f" · Next: {next_cmd} {page + 1}"
    body += f"\n\n{footer}"
    return title, body


async def quran_search_data(query: str, state: dict) -> tuple[str | None, str]:
    """(title, body) for a word search across the Quran."""
    query = (query or "").strip()
    if not query:
        return None, "Tell me what to search for, e.g. mercy."
    payload = await fetch_quran(
        "/search", {"q": query, "size": 5}, cache_hours=24
    )
    results, total = logic.parse_quran_search(payload) if payload else ([], 0)
    if payload is None:
        return None, QURAN_NOT_ANSWERING
    if not results:
        return f"Search: {query}", "No verses found for that. Try another word."
    parts = []
    for item in results:
        lines = [f"[{item['key']}]({logic.quran_verse_url(item['key'])})"]
        if item.get("arabic"):
            lines.append(item["arabic"])
        if item.get("translation"):
            text = item["translation"]
            if item.get("translation_name"):
                text += f" — {item['translation_name']}"
            lines.append(text)
        parts.append("\n".join(lines))
    body = "\n\n".join(parts)
    body += f"\n\n{total} results in the Quran"
    return f"Search: {query}", body


async def quran_random_data(state: dict) -> tuple[str | None, str]:
    """(title, body) for a random ayah. Never cached."""
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        "/verses/random",
        {
            "translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
            "audio": logic.quran_api_audio_id(state.get("reciter_id", 1)),
            "fields": "text_uthmani",
        },
    )
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None:
        return None, QURAN_NOT_ANSWERING
    _apply_reciter_audio(verse, state.get("reciter_id", 1))
    return f"Random ayah — {verse['key']}", _quran_verse_body(verse, state)


async def quran_random_verse(state: dict):
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        "/verses/random",
        {"translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
         "audio": logic.quran_api_audio_id(state.get("reciter_id", 1)), "fields": "text_uthmani"})
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None:
        return None, QURAN_NOT_ANSWERING, None
    _apply_reciter_audio(verse, state.get("reciter_id", 1))
    chapter = logic.quran_chapter_by_number(verse["surah"])
    title = f"{chapter['name_simple']} {verse['key']}" if chapter else verse["key"]
    return title, _quran_verse_body(verse, state), verse


async def quran_daily_verse(state: dict):
    today = datetime.now(timezone.utc).date().isoformat()
    key = logic.quran_daily_key(today)
    if key is None:
        return None, QURAN_NOT_ANSWERING, None
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        f"/verses/by_key/{key}",
        {"translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
         "audio": logic.quran_api_audio_id(state.get("reciter_id", 1)), "fields": "text_uthmani"},
        cache_hours=24 * 30)
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None:
        return None, QURAN_NOT_ANSWERING, None
    _apply_reciter_audio(verse, state.get("reciter_id", 1))
    chapter = logic.quran_chapter_by_number(verse["surah"])
    title = f"{chapter['name_simple']} {verse['key']}" if chapter else verse["key"]
    return title, _quran_verse_body(verse, state), verse


async def quran_audio_data(reference: str, reciter_value, state: dict) -> tuple[str | None, str]:
    """(title, body) with a listen link for one ayah."""
    key, error = logic.quran_validate_ref(reference)
    if key is None:
        return None, error or "Use a reference like 2:152."
    if reciter_value is None or str(reciter_value).strip() == "":
        rid = state.get("reciter_id", 1)
    else:
        rid = logic.quran_reciter_id(reciter_value)
        if rid is None:
            return None, "No reciter by that name. Run /quran reciter to list them."
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        f"/verses/by_key/{key}",
        {
            "translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
            "audio": logic.quran_api_audio_id(rid),
            "fields": "text_uthmani",
        },
        cache_hours=24 * 30,
    )
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is not None:
        _apply_reciter_audio(verse, rid)
    if verse is None or not verse.get("audio_url"):
        return None, QURAN_NOT_ANSWERING
    name = logic.QURAN_RECITERS.get(rid, "Reciter")
    body = logic.format_quran_verse(verse)
    body += f"\n\n[Listen — {name}]({verse['audio_url']})"
    body += f"\naudio: {logic.reciter_source(rid)}"
    body += f"\n[Quran.com]({logic.quran_verse_url(key)})"
    return f"Listen — {key}", body


async def quran_tafsir_data(reference: str, source: str | None, state: dict) -> tuple[str | None, str]:
    """(title, body) with a short tafsir excerpt for one ayah."""
    key, error = logic.quran_validate_ref(reference)
    if key is None:
        return None, error or "Use a reference like 2:152."
    if source is None or str(source).strip() == "":
        tafsir_id = state.get("tafsir_id", 169)
    else:
        tafsir_id = logic.quran_tafsir_id(source)
        if tafsir_id is None:
            return None, "Tafsir is ibn-kathir or maarif."
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        f"/verses/by_key/{key}",
        {
            "translations": str(tid),
            "tafsirs": tafsir_id,
            "fields": "text_uthmani",
        },
        cache_hours=24 * 30,
    )
    name = logic.QURAN_TAFSIRS.get(tafsir_id, ("Tafsir", ""))[0]
    text = logic.parse_quran_tafsir(payload, tafsir_id) if payload else None
    link = logic.quran_tafsir_url(key, tafsir_id)
    if text is None:
        return (
            f"Tafsir — {key} ({name})",
            "No tafsir text came back from Quran.com for this ayah.\n\n"
            f"Read it here: [Quran.com]({link})",
        )
    return (
        f"Tafsir — {key} ({name})",
        f"{text}\n\nRead more: [Quran.com]({link})",
    )


async def quran_words_data(reference: str, state: dict) -> tuple[str | None, str]:
    """(title, body) with a word-by-word breakdown of one ayah."""
    key, error = logic.quran_validate_ref(reference)
    if key is None:
        return None, error or "Use a reference like 2:152."
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        f"/verses/by_key/{key}",
        {
            "words": "true",
            "word_fields": "text_uthmani,transliteration,translation",
            "translations": str(tid),
        },
        cache_hours=24 * 30,
    )
    words = logic.parse_quran_verse_words(payload) if payload else []
    if not words:
        return None, QURAN_NOT_ANSWERING
    shown = words[:12]
    lines = []
    for word in shown:
        parts = [p for p in (word.get("arabic"), word.get("transliteration"), word.get("translation")) if p]
        lines.append(" — ".join(parts))
    body = "\n".join(lines)
    body += f"\n\n{len(words)} words in this ayah"
    if len(words) > len(shown):
        body += f" · showing {len(shown)}"
    body += f"\n[Quran.com]({logic.quran_verse_url(key)})"
    return f"Word by word — {key}", body


async def quran_info_data(surah_text: str, state: dict) -> tuple[str | None, str]:
    """(title, body) with a surah's background: name, period of
    revelation, subject and theme, from Quran.com's chapter info."""
    chapter = logic.quran_chapter_by_name(surah_text)
    if chapter is None:
        return None, "No surah by that name or number. Try 36 or Ya-Sin."
    title = f"{chapter['name_simple']} — {chapter['translated_name']}"
    fallback = (
        f"{chapter['name_simple']} ({chapter['name_arabic']}) — {chapter['translated_name']}. "
        f"{chapter['verses_count']} verses, revealed in {chapter['revelation_place']}.\n"
        f"[Quran.com]({logic.quran_chapter_url(chapter['id'])})"
    )
    payload = await fetch_quran(
        f"/chapters/{chapter['id']}/info", {}, cache_hours=24 * 30
    )
    info = logic.parse_quran_chapter_info(payload) if payload else None
    if info is None:
        return title, fallback
    body = ""
    if info.get("short_text"):
        body += info["short_text"]
    if info.get("text"):
        body += ("\n\n" if body else "") + logic.truncate_text(info["text"], 1200)
    if info.get("source"):
        body += f"\n\nSource: {info['source']}"
    body += f"\n[Quran.com]({logic.quran_chapter_url(chapter['id'])})"
    return title, body or fallback


async def quran_daily_data(state: dict) -> tuple[str | None, str]:
    """(title, body) for today's verse — deterministic from the
    date, so both of you get the same verse all day."""
    today = datetime.now(timezone.utc).date().isoformat()
    key = logic.quran_daily_key(today)
    if key is None:
        return None, QURAN_NOT_ANSWERING
    title, body = await quran_verse_data(key, state)
    if title is None:
        return None, body
    return f"Verse of the day — {key}", body + "\n\nSame verse for both of you today."


# ---------------------------------------------------------------- voice recitation
#
# The bot can join a voice channel and recite Quran, ayah by ayah,
# with the reciter set by /quran reciter. Audio comes from the
# Quran.com API (one request for the whole surah, audio for every
# ayah in it) — never embedded, never invented.
#
# What it needs on the host: ffmpeg (audio), libopus (encoding),
# PyNaCl and davey (Discord voice encryption, incl. DAVE). On Railway both come from the
# image: nixpacks.toml adds ffmpeg, and libopus is found the same
# way discord.py finds it locally. If either is missing the bot
# says so plainly instead of crashing — voice_ffmpeg_ready and
# voice_ensure_opus are the checks, and every voice command
# answers with a plain error when they fail.
#
# One recitation at a time: starting a new one stops the old
# one; ayahs queue in order. When the last ayah finishes the
# bot says so and leaves after a few idle minutes; it also
# leaves shortly after being left alone in voice. Each
# recitation gets a generation id, so an after-callback from an
# old recitation can never start playing over a new one.

voice_sessions: dict[int, dict] = {}
_voice_locks: dict[int, asyncio.Lock] = {}
_voice_idle_tasks: dict[int, asyncio.Task] = {}
VOICE_EMPTY_LEAVE_SECONDS = 60
VOICE_IDLE_LEAVE_SECONDS = 300


def ffmpeg_executable() -> str | None:
    """FFMPEG_PATH override first, then PATH."""
    override = (os.environ.get("FFMPEG_PATH") or "").strip()
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    return shutil.which("ffmpeg")


def voice_ready() -> bool:
    """All voice pieces present: ffmpeg, opus, PyNaCl, davey."""
    return bool(ffmpeg_executable()) and voice_ensure_opus() is None \
        and _nacl_status() == "yes" and _davey_status().startswith("yes")


def make_ffmpeg_source(path: str) -> discord.FFmpegPCMAudio:
    """One ayah's downloaded audio file as a source discord.py can
    play. Local file on purpose: streaming a short remote mp3
    through ffmpeg's reconnect options is one more way to get
    silence, and a downloaded file can be validated before it
    plays. A tiny function so tests can swap it for a fake."""
    return discord.FFmpegPCMAudio(
        path,
        executable=ffmpeg_executable() or "ffmpeg",
        options="-vn",
    )


def _looks_like_mp3(data: bytes) -> bool:
    return data[:3] == b"ID3" or (
        len(data) > 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0)


def _download_audio_sync(url: str) -> tuple[str | None, int]:
    """Download one ayah mp3 to a temp file. Returns (path, bytes)
    or (None, 0). Validates HTTP 200, non-trivial size and mp3
    magic — an error page must never reach the player."""
    host = urllib.parse.urlparse(url).netloc
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Keepsake/10.4 (+discord bot)"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status != 200:
                logger.error("Voice: audio %s HTTP %s", host, resp.status)
                return None, 0
            data = resp.read(16 * 1024 * 1024)
    except Exception:
        logger.exception("Voice: audio download failed from %s", host)
        return None, 0
    if len(data) < 1024 or not _looks_like_mp3(data):
        logger.error("Voice: audio from %s rejected (%d bytes, mp3=%s)",
                     host, len(data), _looks_like_mp3(data))
        return None, 0
    fd, path = tempfile.mkstemp(prefix="keepsake-ayah-", suffix=".mp3")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    except Exception:
        logger.exception("Voice: could not write ayah temp file")
        try:
            os.unlink(path)
        except OSError:
            pass
        return None, 0
    logger.info("Voice: ayah audio %s %d bytes", host, len(data))
    return path, len(data)


async def download_ayah_audio(url: str) -> str | None:
    path, _size = await asyncio.to_thread(_download_audio_sync, url)
    return path


def _cleanup_temp(path) -> None:
    if path:
        try:
            os.unlink(path)
        except OSError:
            pass


_voice_self_check: bool | None = None


def voice_self_check() -> bool:
    """Prove the local pipeline makes real sound: generate a 1s
    tone, decode it through the same FFmpegPCMAudio source used
    for recitation, and opus-encode the frames. Cached; logged.
    This catches a broken ffmpeg/opus on the host at startup
    instead of as silence in a channel."""
    global _voice_self_check
    if _voice_self_check is not None:
        return _voice_self_check
    ok = False
    path = None
    try:
        if not ffmpeg_executable() or voice_ensure_opus() is not None:
            raise RuntimeError("ffmpeg/opus not ready")
        fd, path = tempfile.mkstemp(prefix="keepsake-tone-", suffix=".wav")
        os.close(fd)
        with wave.open(path, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(48000)
            frames = b"".join(
                struct.pack("<hh", int(8000 * math.sin(2 * math.pi * 440 * i / 48000)),
                            int(8000 * math.sin(2 * math.pi * 440 * i / 48000)))
                for i in range(48000))
            wf.writeframes(frames)
        source = make_ffmpeg_source(path)
        encoder = discord.opus.Encoder()
        total = 0.0
        count = 0
        packets = 0
        while True:
            chunk = source.read()
            if not chunk:
                break
            samples = struct.unpack(f"<{len(chunk) // 2}h", chunk)
            total += sum(x * x for x in samples)
            count += len(samples)
            if len(encoder.encode(chunk, 960)) > 10:
                packets += 1
        source.cleanup()
        rms = math.sqrt(total / count) if count else 0
        ok = count > 40000 and rms > 500 and packets > 20
        logger.info("Voice self-check: frames=%d rms=%.0f opus_packets=%d ok=%s",
                    count // 1920, rms, packets, ok)
    except Exception:
        logger.exception("Voice self-check failed")
        ok = False
    finally:
        _cleanup_temp(path)
    # Cache success only: a failure may be a transient host state
    # (or a mocked dependency in tests) and must not poison every
    # later check.
    if ok:
        _voice_self_check = True
    return ok


async def _wait_dave_ready(vc, timeout: float = 5.0) -> bool:
    """Wait until the DAVE session can encrypt. Frames sent before
    the MLS handshake completes go out unencrypted and clients
    drop them. Unknown shape (tests/fakes) counts as ready."""
    conn = getattr(vc, "_connection", None)
    session = getattr(conn, "dave_session", None) if conn else None
    if session is None or not hasattr(session, "ready"):
        return True
    waited = 0.0
    while not session.ready and waited < timeout:
        await asyncio.sleep(0.1)
        waited += 0.1
    if not session.ready:
        logger.error("Voice: DAVE session not ready after %.1fs — "
                     "audio would be unencrypted and dropped", timeout)
    return bool(session.ready)


def voice_ffmpeg_ready() -> bool:
    """True when an ffmpeg binary is on this host."""
    return ffmpeg_executable() is not None


def voice_ensure_opus() -> str | None:
    """Make sure the opus library is loaded — voice cannot work
    without it. Returns an error string, or None when it is
    ready. discord.py only loads opus lazily, and on Linux the
    plain name "opus" does not resolve, so find the real library
    file first."""
    if discord.opus.is_loaded():
        return None
    lib = ctypes.util.find_library("opus")
    try:
        discord.opus.load_opus(lib if lib else "opus")
    except Exception:
        logger.exception("Voice: opus library failed to load")
        return "voice isn't ready right now — try again in a bit."
    if not discord.opus.is_loaded():
        logger.error("Voice: opus library did not load")
        return "voice isn't ready right now — try again in a bit."
    return None


async def fetch_quran_recitation(surah_text, from_ayah, to_ayah, reciter_id,
                                 translation_id: int = 20) -> tuple[list, str | None]:
    """Recitation queue for a range, in order: [{key, url, arabic,
    translation, words, segments}] — everything the live player
    needs per ayah. Arabic, translation and word list come from
    Quran.com (never invented); word segments come from its
    chapter-recitation timestamps where that reciter has them
    (Dosari included, chapter reciter 97). Yasser Al-Dosari's
    audio URLs are built from everyayah.com directly, and if
    Quran.com is down his recitation still plays — the player
    just shows the reference without text. Returns ([], error)
    when the range is bad or nothing can play."""
    refs, error = logic.quran_recite_range(surah_text, from_ayah, to_ayah)
    if error is not None:
        return [], error
    chapter = logic.quran_chapter_by_name(surah_text)
    payload = await fetch_quran(
        f"/verses/by_chapter/{chapter['id']}",
        {
            "translations": translation_id,
            "audio": logic.quran_api_audio_id(reciter_id),
            "fields": "text_uthmani",
            "words": "true",
            "word_fields": "text_uthmani,transliteration,translation",
            "per_page": chapter["verses_count"],
        },
        cache_hours=24 * 30,
    )
    verses, _pagination = logic.parse_quran_verses(
        payload, translation_id) if payload else ([], None)
    by_key = {verse["key"]: verse for verse in verses}
    segments = {}
    chapter_reciter = logic.CHAPTER_RECITER_IDS.get(reciter_id)
    if chapter_reciter is not None:
        seg_payload = await fetch_quran(
            f"/chapter_recitations/{chapter_reciter}/{chapter['id']}",
            {"segments": "true"},
            cache_hours=24 * 30,
        )
        segments = logic.parse_word_segments(seg_payload)
    queue = []
    for ref in refs:
        verse = by_key.get(ref) or {}
        if reciter_id in logic.EVERYAYAH_RECITERS:
            surah, ayah = ref.split(":")
            url = logic.reciter_audio_url(reciter_id, surah, ayah)
        else:
            url = verse.get("audio_url")
        if not url:
            continue
        queue.append({
            "key": ref,
            "url": url,
            "arabic": verse.get("arabic", ""),
            "translation": verse.get("translation", ""),
            "words": verse.get("words") or [],
            "transliterations": [
                d.get("transliteration", "")
                for d in verse.get("word_details") or []],
            "glosses": [
                d.get("translation", "")
                for d in verse.get("word_details") or []],
            "segments": segments.get(ref),
        })
    if not queue:
        return [], QURAN_NOT_ANSWERING
    return queue, None


def _probe_duration_sync(path: str) -> float | None:
    """Seconds of audio in a downloaded ayah file, via ffprobe
    (ships with ffmpeg) or ffmpeg's own header line. Only needed
    to estimate word timing when real segments are missing."""
    if not path or not os.path.isfile(path):
        return None
    ffprobe = shutil.which("ffprobe")
    try:
        if ffprobe:
            out = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries",
                 "format=duration", "-of", "csv=p=0", path],
                capture_output=True, text=True, timeout=10)
            return float(out.stdout.strip())
        ffmpeg = ffmpeg_executable()
        if ffmpeg:
            out = subprocess.run([ffmpeg, "-i", path],
                                 capture_output=True, text=True, timeout=10)
            return logic.parse_ffmpeg_duration(out.stderr)
    except Exception:
        logger.exception("Voice: duration probe failed")
    return None


async def probe_ayah_duration(path: str) -> float | None:
    return await asyncio.to_thread(_probe_duration_sync, path)


async def voice_join(member, guild) -> tuple[object | None, str | None]:
    """Join the voice channel a member is in. Returns
    (voice_client, None), or (None, plain error). Checks the
    member is in a channel, ffmpeg + opus are ready, and the bot
    has Connect + Speak there. Moves if already connected
    somewhere else."""
    voice_state = getattr(member, "voice", None)
    channel = voice_state.channel if voice_state else None
    if channel is None:
        return None, "Join a voice channel first, then run this."
    if not voice_ready():
        logger.error("Voice join refused: deps not ready "
                     "(ffmpeg=%s opus=%s nacl=%s davey=%s)",
                     ffmpeg_executable(), discord.opus.is_loaded(),
                     _nacl_status(), _davey_status())
        return None, "voice isn't ready right now — try again in a bit."
    me = guild.me
    perms = channel.permissions_for(me) if me is not None else None
    if perms is not None and not logic.voice_permissions_ok(perms.connect, perms.speak):
        missing = [name for name, ok in
                   (("Connect", perms.connect), ("Speak", perms.speak)) if not ok]
        return None, (f"i need {' and '.join(missing)} in that voice "
                      "channel — check my permissions there.")
    existing = guild.voice_client
    if existing is not None and existing.is_connected():
        if existing.channel == channel:
            return existing, None
        try:
            await existing.move_to(channel)
        except Exception:
            logger.exception("Voice: move_to failed")
            return None, "i couldn't move to that voice channel — try again."
        return existing, None
    try:
        return await channel.connect(), None
    except Exception:
        # Detail goes to the server log only — Discord gets a
        # plain message, never a raw exception.
        logger.exception("Voice: channel.connect failed")
        return None, ("i couldn't join that voice channel — check i have "
                      "Connect and Speak there, then try again.")


# ---------------------------------------------------------------- live player
#
# One message per recitation, edited live: current ayah, Arabic
# with the word being recited underlined, English translation
# under it, and pause/play, next, stop and volume buttons. Edits
# go through logic.EditThrottle (max ~1 per 1.2s, unchanged text
# never re-sent, 429 backs off) so following along never turns
# into rate-limit spam or crashes playback.

class PlayerView(discord.ui.View):
    """Buttons for the live recitation player. Persistent
    custom_ids, so a tap after a restart reaches the callback —
    which then says plainly that the recitation has ended.
    Auth-checked to the two people, same as every command."""

    def __init__(self, paused: bool = False, disabled: bool = False,
                 finished: bool = False):
        super().__init__(timeout=None)
        buttons = [
            ("play" if paused else "pause", "keepsake_player:pause", 0),
            ("next", "keepsake_player:next", 0),
            ("replay", "keepsake_player:replay", 0),
            ("stop", "keepsake_player:stop", 0),
            ("volume −", "keepsake_player:vol_down", 1),
            ("volume +", "keepsake_player:vol_up", 1),
        ]
        for label, custom_id, row in buttons:
            # On the finished message everything disables except
            # replay, so the surah can be played again from there.
            button_disabled = disabled and not (
                finished and label == "replay")
            button = discord.ui.Button(
                label=label, style=discord.ButtonStyle.secondary,
                custom_id=custom_id, row=row, disabled=button_disabled)
            action = custom_id.split(":", 1)[1]
            button.callback = (
                lambda interaction, a=action: _player_button(interaction, a))
            self.add_item(button)


async def _player_button(interaction: discord.Interaction, action: str):
    if not is_authorized(interaction.user.id):
        await _deny_interaction(
            interaction, "Keepsake is private to its two people.")
        return
    guild_id = interaction.guild_id
    session = voice_sessions.get(guild_id) if guild_id else None
    if action == "replay" and session is not None:
        await interaction.response.defer()
        if not await voice_replay(guild_id):
            try:
                await interaction.followup.send(
                    embed=message_embed(
                        "join the voice channel, then tap replay — "
                        "or run /quran recite again."),
                    ephemeral=True)
            except Exception:
                pass
        return
    if session is None or session.get("ended"):
        await interaction.response.send_message(
            embed=message_embed("that recitation has ended."),
            ephemeral=True)
        try:
            await interaction.message.edit(view=PlayerView(disabled=True))
        except Exception:
            pass
        return
    # Acknowledge without a new message; the player edit itself
    # is the feedback (label flips, volume % changes).
    await interaction.response.defer()
    if action == "pause":
        if not voice_pause(guild_id):
            voice_resume(guild_id)
    elif action == "next":
        voice_skip(guild_id)
    elif action == "stop":
        voice_stop(guild_id)
    elif action in ("vol_down", "vol_up"):
        delta = -logic.VOLUME_STEP if action == "vol_down" else logic.VOLUME_STEP
        voice_set_volume(guild_id, logic.volume_step(
            session.get("volume", 100), delta))


def _player_embed(session: dict, word_index: int | None = None,
                  final: str | None = None) -> discord.Embed:
    """The player message's embed for the session's current ayah,
    or its final form ("finished — Al-Mulk · 30 ayahs")."""
    if final is not None:
        return keepsake_embed(final, "")
    item = session.get("current_item") or {}
    key = item.get("key") or session.get("current") or ""
    arabic = logic.render_underlined_arabic(
        item.get("words") or [], word_index, item.get("arabic", ""))
    # English letters in sync: transliteration line underlined
    # word-for-word, and the matching word underlined in the
    # translation itself.
    transliteration = logic.render_underlined_words(
        item.get("transliterations") or [], word_index)
    translation = logic.render_underlined_translation(
        item.get("translation", ""), item.get("glosses") or [],
        word_index, total_words=len(item.get("words") or []))
    body = logic.format_player_body(
        arabic=arabic,
        transliteration=transliteration,
        translation=translation,
        translation_name=session.get("translation_name", ""),
        label=session.get("label", ""),
        position=session.get("position", 0),
        total=session.get("total", 0),
        reciter=session.get("reciter", ""),
        volume=session.get("volume", 100),
        paused=bool(session.get("paused")),
    )
    return keepsake_embed(f"now reciting — {key}", body)


def _player_signature(session: dict, embed: discord.Embed,
                      disabled: bool) -> str:
    return "\n".join([
        embed.title or "", embed.description or "",
        f"paused={bool(session.get('paused'))}",
        f"volume={session.get('volume', 100)}",
        f"disabled={disabled}",
    ])


async def _player_edit(session: dict, force: bool = False,
                       final: str | None = None) -> None:
    """Edit the player message if the throttle allows it now.
    Never raises into playback: 429 backs off, a deleted message
    just ends the live updates."""
    message = session.get("player_message")
    if message is None:
        return
    disabled = final is not None
    word_index = session.get("word_index")
    embed = _player_embed(session, word_index, final=final)
    signature = _player_signature(session, embed, disabled)
    throttle = session.setdefault("throttle", logic.EditThrottle())
    if throttle.offer(signature, time.monotonic(), force=force) is None:
        session["pending_final"] = final
        return
    session["pending_final"] = None
    try:
        await message.edit(
            embed=embed,
            view=PlayerView(paused=bool(session.get("paused")),
                            disabled=disabled,
                            finished=final is not None))
        throttle.mark_sent(signature, time.monotonic())
    except discord.HTTPException as exc:
        if exc.status == 429:
            throttle.mark_rate_limited(
                time.monotonic(), getattr(exc, "retry_after", 2.0) or 2.0)
            session["pending_final"] = final
        elif exc.status == 404:
            session["player_message"] = None
        else:
            logger.exception("Voice: player edit failed")
    except Exception:
        logger.exception("Voice: player edit failed")


def _schedule_player_edit(session: dict, force: bool = False,
                          final: str | None = None) -> None:
    loop = session.get("loop")
    if loop is None or loop.is_closed():
        return
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is loop:
        loop.create_task(_player_edit(session, force=force, final=final))
    else:
        asyncio.run_coroutine_threadsafe(
            _player_edit(session, force=force, final=final), loop)


def _cancel_highlight(session: dict) -> None:
    task = session.pop("highlight_task", None)
    if task is not None and not task.done():
        task.cancel()


async def _highlight_loop(guild_id: int, generation: str, key: str) -> None:
    """Move the underline word by word while one ayah plays.
    Pausing freezes the clock, so the rendered text stops
    changing and the throttle sends nothing."""
    try:
        while True:
            session = voice_sessions.get(guild_id)
            if (session is None or session.get("stopped")
                    or session.get("gen") != generation
                    or session.get("current") != key):
                return
            clock = session.get("clock")
            timings = session.get("timings") or []
            if clock is not None and timings:
                index = logic.word_index_at(
                    timings, clock.elapsed(time.monotonic()))
                if index != session.get("word_index"):
                    session["word_index"] = index
                    await _player_edit(session)
                else:
                    # Flush a coalesced edit once its interval passes.
                    throttle = session.get("throttle")
                    if throttle is not None and throttle.due(
                            time.monotonic()) is not None:
                        await _player_edit(session, force=True)
            await asyncio.sleep(0.35)
    except asyncio.CancelledError:
        return
    except Exception:
        logger.exception("Voice: highlight loop failed")


async def _end_player_now(session: dict, final: str) -> None:
    """_end_player for async callers: the final edit lands before
    returning, not a tick later."""
    if session.get("ended"):
        return
    session["ended"] = True
    _cancel_highlight(session)
    await _player_edit(session, force=True, final=final)


def _end_player(session: dict, final: str) -> None:
    """Final player edit (finished / stopped / left), buttons
    disabled, no edit spam after. Once only."""
    if session.get("ended"):
        return
    session["ended"] = True
    _cancel_highlight(session)
    _schedule_player_edit(session, force=True, final=final)


def _voice_after(guild_id: int, generation: str, error=None) -> None:
    """Called by discord.py (from the voice thread) when one ayah
    finishes — schedule the next one on the bot loop. Ignored
    when the recitation was stopped or replaced since this ayah
    started playing (the generation no longer matches)."""
    session = voice_sessions.get(guild_id)
    if session is None or session.get("stopped") or session.get("gen") != generation:
        return
    if error is not None:
        logger.error("Voice: playback error in guild %s: %r", guild_id, error)
    loop = session.get("loop")
    if loop is None or loop.is_closed():
        return
    asyncio.run_coroutine_threadsafe(_voice_play_next(guild_id), loop)


async def _voice_play_next(guild_id: int) -> None:
    """Play the next ayah in this guild's recitation queue and
    point the live player at it. When the queue runs out, the
    player becomes its final "finished" form. When nothing at
    all would play (every ayah's audio failed to load), say that
    plainly instead of claiming it finished."""
    session = voice_sessions.get(guild_id)
    if session is None or session.get("stopped"):
        return
    vc = session.get("voice_client")
    if vc is None or not vc.is_connected():
        _cancel_highlight(session)
        if session.get("player_message") is not None:
            await _end_player_now(session, "voice dropped — run /quran recite again")
        else:
            channel = session.get("text_channel")
            if channel is not None:
                try:
                    await channel.send(embed=message_embed(
                        "voice dropped — run /quran recite again when you're ready."))
                except Exception:
                    pass
        voice_sessions.pop(guild_id, None)
        return
    if vc.is_playing() or (hasattr(vc, "is_paused") and vc.is_paused()):
        return
    queue = session.get("queue") or []
    if not queue:
        session["current"] = None
        session["current_item"] = None
        _cancel_highlight(session)
        total = session.get("total", 0)
        if not session.get("played") and session.get("skipped", 0) > 0:
            final = "could not play that recitation — the audio would not load"
        else:
            final = (f"finished — {session.get('surah_name', '')} · "
                     f"{total} ayah{'s' if total != 1 else ''}")
        if session.get("player_message") is not None:
            await _end_player_now(session, final)
        else:
            channel = session.get("text_channel")
            if channel is not None:
                try:
                    if final.startswith("could not"):
                        await channel.send(embed=message_embed(
                            "I could not play that recitation — the audio "
                            "would not load. Try again."))
                    else:
                        await channel.send(embed=keepsake_embed(
                            "finished",
                            f"that was {session.get('label', 'the recitation')}."))
                except Exception:
                    pass
            session["ended"] = True
        _schedule_voice_idle_leave(guild_id, VOICE_IDLE_LEAVE_SECONDS)
        return
    if not session.get("dave_checked"):
        session["dave_checked"] = True
        if not await _wait_dave_ready(vc):
            if session.get("player_message") is not None:
                await _end_player_now(session, "voice isn't ready right now — "
                                     "leave and rejoin, then recite again")
            else:
                channel = session.get("text_channel")
                if channel is not None:
                    try:
                        await channel.send(embed=message_embed(
                            "voice isn't ready right now — leave and rejoin, "
                            "then run /quran recite again."))
                    except Exception:
                        pass
            voice_sessions.pop(guild_id, None)
            return
    item = queue.pop(0)
    key, url = item["key"], item["url"]
    session["current"] = key
    session["current_item"] = item
    session["position"] = session.get("position", 0) + 1
    session["paused"] = False
    session["word_index"] = 0 if item.get("words") else None
    # Download and validate first: a silent stream must become a
    # skipped ayah with a log line, never a speaking ring with
    # no sound.
    path = await download_ayah_audio(url)
    if path is None:
        session["skipped"] = session.get("skipped", 0) + 1
        session["current"] = None
        await _voice_play_next(guild_id)
        return
    _cleanup_temp(session.get("temp_path"))
    session["temp_path"] = path
    try:
        raw_source = make_ffmpeg_source(path)
        source = discord.PCMVolumeTransformer(
            raw_source, volume=session.get("volume", 100) / 100.0)
    except Exception:
        logger.exception("Voice: source failed for %s", key)
        session["skipped"] = session.get("skipped", 0) + 1
        session["current"] = None
        await _voice_play_next(guild_id)
        return
    session["source"] = source
    # Word timing: real Quran.com segments when they line up with
    # the words, otherwise estimated from the file's duration.
    duration = None
    if not item.get("segments") or len(item["segments"]) != len(item.get("words") or []):
        duration = await probe_ayah_duration(path)
    session["timings"] = logic.word_timings_for(
        item.get("words") or [], duration, item.get("segments"))
    generation = session.get("gen", "")
    clock = session.setdefault("clock", logic.PlaybackClock())
    try:
        vc.play(source, after=lambda error: _voice_after(guild_id, generation, error))
    except Exception:
        # Playing itself failed (bad source, client gone) — skip
        # that ayah and try the next one, same as a bad source.
        logger.exception("Voice: vc.play failed for %s", key)
        session["skipped"] = session.get("skipped", 0) + 1
        await _voice_play_next(guild_id)
        return
    session["played"] = True
    clock.start(time.monotonic())
    await _player_edit(session, force=True)
    _cancel_highlight(session)
    loop = session.get("loop")
    if loop is not None and not loop.is_closed():
        session["highlight_task"] = loop.create_task(
            _highlight_loop(guild_id, generation, key))

def voice_stop(guild_id: int) -> bool:
    """Stop the recitation, stay in the voice channel. Returns
    False when nothing was reciting."""
    session = voice_sessions.get(guild_id)
    if session is None:
        return False
    session["stopped"] = True
    session["queue"] = []
    session["current"] = None
    _cancel_highlight(session)
    if session.get("player_message") is not None:
        _end_player(session, f"stopped — {session.get('label', 'recitation')}")
    _cleanup_temp(session.pop("temp_path", None))
    vc = session.get("voice_client")
    if vc is not None and (vc.is_playing()
                           or (hasattr(vc, "is_paused") and vc.is_paused())):
        try:
            vc.stop()
        except Exception:
            # A disconnected client must not turn a stop into a
            # crash — the recitation is already marked stopped.
            pass
    return True


def voice_pause(guild_id: int) -> bool:
    session = voice_sessions.get(guild_id)
    vc = session.get("voice_client") if session else None
    if vc is None or not vc.is_playing():
        return False
    vc.pause()
    session["paused"] = True
    clock = session.get("clock")
    if clock is not None:
        clock.pause(time.monotonic())
    _schedule_player_edit(session, force=True)
    return True


def voice_resume(guild_id: int) -> bool:
    session = voice_sessions.get(guild_id)
    vc = session.get("voice_client") if session else None
    if vc is None or not (hasattr(vc, "is_paused") and vc.is_paused()):
        return False
    vc.resume()
    session["paused"] = False
    clock = session.get("clock")
    if clock is not None:
        clock.resume(time.monotonic())
    _schedule_player_edit(session, force=True)
    return True


def voice_skip(guild_id: int) -> bool:
    """Next ayah: stop the current one; its after-callback
    advances the queue. Works while paused too."""
    session = voice_sessions.get(guild_id)
    vc = session.get("voice_client") if session else None
    if vc is None or session.get("stopped") or session.get("ended"):
        return False
    if not (vc.is_playing()
            or (hasattr(vc, "is_paused") and vc.is_paused())):
        return False
    _cancel_highlight(session)
    try:
        vc.stop()
    except Exception:
        return False
    return True


async def voice_replay(guild_id: int) -> bool:
    """Restart the current surah from ayah 1. Works mid-play,
    while paused, and from the finished message. Clean state
    reset, new generation so the old ayah's after-callback is
    ignored, same player message and volume. False when there
    is nothing to replay or voice has dropped."""
    session = voice_sessions.get(guild_id)
    if session is None or not session.get("full_queue"):
        return False
    vc = session.get("voice_client")
    if vc is None or not vc.is_connected():
        return False
    _cancel_highlight(session)
    _cancel_voice_idle_leave(guild_id)
    session["gen"] = uuid.uuid4().hex
    session["queue"] = list(session["full_queue"])
    session["current"] = None
    session["current_item"] = None
    session["position"] = 0
    session["total"] = len(session["full_queue"])
    session["stopped"] = False
    session["ended"] = False
    session["played"] = False
    session["skipped"] = 0
    session["paused"] = False
    session["word_index"] = None
    session["timings"] = []
    session["pending_final"] = None
    if vc.is_playing() or (hasattr(vc, "is_paused") and vc.is_paused()):
        try:
            vc.stop()
        except Exception:
            pass
        # discord.py fires the after-callback on stop; it carries
        # the old generation and is ignored. Give the player a
        # beat to actually stop before playing again.
        await asyncio.sleep(0.05)
    await _voice_play_next(guild_id)
    return True


def voice_set_volume(guild_id: int, volume) -> int:
    """Set recitation volume (0–150%): live on the playing ayah,
    on following ayahs, shown on the player, and saved as the
    default for next time. Returns the clamped volume."""
    volume = logic.clamp_volume(volume)
    state = load_quran()
    state["volume"] = volume
    save_quran(state)
    session = voice_sessions.get(guild_id)
    if session is not None:
        session["volume"] = volume
        source = session.get("source")
        if source is not None:
            try:
                source.volume = volume / 100.0
            except Exception:
                pass
        if not session.get("ended"):
            _schedule_player_edit(session, force=True)
    return volume


def voice_now(guild_id: int) -> tuple[str, str] | None:
    session = voice_sessions.get(guild_id)
    if not session or not session.get("current"):
        return None
    left = len(session.get("queue") or [])
    state = "paused" if session.get("paused") else "playing"
    return (f"now reciting — {session['current']}",
            f"{session.get('label', '')} · {session.get('reciter', '')} · "
            f"ayah {session.get('position', 0)} of {session.get('total', 0)} · "
            f"volume {session.get('volume', 100)}% · {state}"
            + (f" · {left} ayahs left" if left else ""))


def _schedule_voice_idle_leave(guild_id: int, delay: float) -> None:
    """Leave after `delay` unless something plays / someone is
    listening again by then. One timer per guild."""
    old = _voice_idle_tasks.pop(guild_id, None)
    if old is not None and not old.done():
        old.cancel()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    async def _wait():
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return
        session = voice_sessions.get(guild_id)
        vc = session.get("voice_client") if session else None
        channel = getattr(vc, "channel", None) if vc else None
        humans = [m for m in getattr(channel, "members", [])
                  if not getattr(m, "bot", False)]
        if delay >= VOICE_IDLE_LEAVE_SECONDS and vc is not None and (
                vc.is_playing()
                or (hasattr(vc, "is_paused") and vc.is_paused())):
            return
        if humans and delay >= VOICE_IDLE_LEAVE_SECONDS:
            _schedule_voice_idle_leave(guild_id, VOICE_IDLE_LEAVE_SECONDS)
            return
        if humans and delay < VOICE_IDLE_LEAVE_SECONDS:
            return  # someone came back
        await voice_leave(guild_id)

    _voice_idle_tasks[guild_id] = loop.create_task(_wait())


def _cancel_voice_idle_leave(guild_id: int) -> None:
    task = _voice_idle_tasks.pop(guild_id, None)
    if task is not None and not task.done():
        task.cancel()


async def voice_leave(guild_id: int, guild=None) -> bool:
    """Leave the voice channel. Returns False when the bot was
    not in one."""
    _cancel_voice_idle_leave(guild_id)
    session = voice_sessions.pop(guild_id, None)
    if session is not None:
        _cancel_highlight(session)
        if session.get("player_message") is not None:
            _end_player(session, f"left voice — {session.get('label', 'recitation')}")
        _cleanup_temp(session.pop("temp_path", None))
    vc = session.get("voice_client") if session else None
    if vc is None and guild is not None:
        vc = getattr(guild, "voice_client", None)
    if vc is None:
        return False
    try:
        await vc.disconnect()
    except Exception:
        # Already gone, or the disconnect itself failed — either
        # way the session is cleared and the bot is out.
        pass
    return True


async def voice_recite(guild, member, text_channel, surah_text, from_ayah,
                       to_ayah, state, player_sender=None):
    """Join (if needed) and start reciting a range with the live
    player. Returns (title, body, player_sent), or (None, plain
    error, False) when it cannot start. player_sender(embed,
    view) sends the player message and returns it — slash passes
    its followup, prefix the channel; default is the text
    channel. When the player could not be sent, player_sent is
    False and the caller sends the plain title/body instead.
    Starting a new recitation stops any old one. One start at a
    time per guild — a second tap while the first is loading
    gets a plain wait message instead of double-play."""
    lock = _voice_locks.setdefault(guild.id, asyncio.Lock())
    if lock.locked():
        return None, "one moment — already starting a recitation.", False
    async with lock:
        return await _voice_recite_locked(
            guild, member, text_channel, surah_text, from_ayah,
            to_ayah, state, player_sender)


async def _voice_recite_locked(guild, member, text_channel, surah_text,
                               from_ayah, to_ayah, state, player_sender=None):
    tid = state.get("translation_id", 20)
    queue, error = await fetch_quran_recitation(
        surah_text, from_ayah, to_ayah, state.get("reciter_id", 1), tid
    )
    if error is not None:
        return None, error, False
    vc, join_error = await voice_join(member, guild)
    if join_error is not None:
        return None, join_error, False
    chapter = logic.quran_chapter_by_name(surah_text)
    label = f"{chapter['name_simple']} {queue[0]['key']}–{queue[-1]['key']}"
    old = voice_sessions.get(guild.id)
    if old is not None:
        old["stopped"] = True
        _cancel_highlight(old)
        if old.get("player_message") is not None:
            _end_player(old, f"stopped — {old.get('label', 'recitation')}")
        old_vc = old.get("voice_client")
        if old_vc is not None and (old_vc.is_playing()
                                   or (hasattr(old_vc, "is_paused")
                                       and old_vc.is_paused())):
            # Stop the old ayah first — even when it is the same
            # voice client — or _voice_play_next sees something
            # still playing and the new recitation never starts.
            # Its after-callback is ignored: the old session is
            # marked stopped and the new one has a new generation.
            old_vc.stop()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    reciter = logic.QURAN_RECITERS.get(state.get("reciter_id", 1), "Reciter")
    session = {
        "voice_client": vc,
        "queue": list(queue),
        "full_queue": list(queue),
        "current": None,
        "current_item": None,
        "position": 0,
        "total": len(queue),
        "text_channel": text_channel,
        "label": label,
        "surah_name": chapter["name_simple"],
        "loop": loop,
        "gen": uuid.uuid4().hex,
        "stopped": False,
        "ended": False,
        "played": False,
        "skipped": 0,
        "paused": False,
        "volume": logic.clamp_volume(state.get("volume", 100)),
        "reciter": reciter,
        "translation_name": logic.QURAN_TRANSLATIONS_EN.get(
            tid, "Saheeh International"),
        "player_message": None,
        "clock": logic.PlaybackClock(),
        "throttle": logic.EditThrottle(),
        "word_index": None,
        "timings": [],
        "source": None,
    }
    voice_sessions[guild.id] = session
    _cancel_voice_idle_leave(guild.id)
    # The player message goes up first (first ayah, first word
    # underlined), then playback starts and edits it live.
    session["current"] = queue[0]["key"]
    session["current_item"] = queue[0]
    session["position"] = 1
    session["word_index"] = 0 if queue[0].get("words") else None
    player_sent = False
    send = player_sender or (
        lambda embed, view: text_channel.send(embed=embed, view=view))
    try:
        message = await send(_player_embed(session, session["word_index"]),
                             PlayerView())
        if message is not None:
            session["player_message"] = message
            player_sent = True
            session["throttle"].mark_sent(
                _player_signature(
                    session, _player_embed(session, session["word_index"]),
                    False),
                time.monotonic())
    except Exception:
        logger.exception("Voice: player message failed to send")
    # Playback re-pops the first ayah itself; reset the preview.
    session["current"] = None
    session["current_item"] = None
    session["position"] = 0
    await _voice_play_next(guild.id)
    return (
        f"now reciting — {queue[0]['key']}",
        f"{label} · {len(queue)} ayahs · {reciter}",
        player_sent,
    )

quran_group = app_commands.Group(name="quran", description="The Quran, from Quran.com")


@quran_group.command(name="verse", description="One ayah: Arabic, transliteration and translation")
@app_commands.describe(reference="Surah and ayah, e.g. 2:152")
async def quran_verse_slash(interaction: discord.Interaction, reference: str):
    await interaction.response.defer()
    title, body = await quran_verse_data(reference, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="surah", description="Read a surah, five verses at a time")
@app_commands.describe(surah="Surah number or name, e.g. 36 or Ya-Sin", page="Page of verses, 5 per page")
async def quran_surah_slash(interaction: discord.Interaction, surah: str, page: int = 1):
    await interaction.response.defer()
    title, body = await quran_list_data("chapter", surah, page, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="search", description="Search the Quran by word")
@app_commands.describe(query="A word or phrase, e.g. mercy")
async def quran_search_slash(interaction: discord.Interaction, query: str):
    await interaction.response.defer()
    title, body = await quran_search_data(query, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="random", description="A random ayah")
async def quran_random_slash(interaction: discord.Interaction):
    await interaction.response.defer()
    title, body, verse = await quran_random_verse(load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    audio = await recitation_file(verse) if verse else None
    await interaction.followup.send(
        embed=keepsake_embed(title, body),
        **({"file": audio} if audio else {}))


@quran_group.command(name="juz", description="Read a juz, five verses at a time")
@app_commands.describe(number="Juz number, 1 to 30", page="Page of verses, 5 per page")
async def quran_juz_slash(interaction: discord.Interaction, number: int, page: int = 1):
    await interaction.response.defer()
    title, body = await quran_list_data("juz", str(number), page, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="page", description="Read a Mushaf page, five verses at a time")
@app_commands.describe(number="Mushaf page, 1 to 604", page="Page of verses, 5 per page")
async def quran_page_slash(interaction: discord.Interaction, number: int, page: int = 1):
    await interaction.response.defer()
    title, body = await quran_list_data("page", str(number), page, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="audio", description="A listen link for one ayah")
@app_commands.describe(reference="Surah and ayah, e.g. 2:152", reciter="Reciter name, e.g. Afasy — blank for your saved reciter")
async def quran_audio_slash(interaction: discord.Interaction, reference: str, reciter: str | None = None):
    await interaction.response.defer()
    title, body = await quran_audio_data(reference, reciter, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="tafsir", description="A short tafsir excerpt for one ayah")
@app_commands.describe(reference="Surah and ayah, e.g. 2:152", source="Which tafsir")
@app_commands.choices(source=[
    app_commands.Choice(name="Ibn Kathir (Abridged)", value="ibn-kathir"),
    app_commands.Choice(name="Ma'arif al-Qur'an", value="maarif"),
])
async def quran_tafsir_slash(interaction: discord.Interaction, reference: str, source: str = "ibn-kathir"):
    await interaction.response.defer()
    title, body = await quran_tafsir_data(reference, source, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="words", description="One ayah, word by word")
@app_commands.describe(reference="Surah and ayah, e.g. 2:152")
async def quran_words_slash(interaction: discord.Interaction, reference: str):
    await interaction.response.defer()
    title, body = await quran_words_data(reference, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="info", description="A surah's background: name, revelation, theme")
@app_commands.describe(surah="Surah number or name, e.g. 36 or Ya-Sin")
async def quran_info_slash(interaction: discord.Interaction, surah: str):
    await interaction.response.defer()
    title, body = await quran_info_data(surah, load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="daily", description="Today's verse — the same one for both of you")
async def quran_daily_slash(interaction: discord.Interaction):
    await interaction.response.defer()
    title, body, verse = await quran_daily_verse(load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    audio = await recitation_file(verse) if verse else None
    await interaction.followup.send(
        embed=keepsake_embed(title, body),
        **({"file": audio} if audio else {}))


@quran_group.command(name="translation", description="Set the translation, or list them")
@app_commands.describe(name="Translation name, e.g. Saheeh International — blank to list")
async def quran_translation_slash(interaction: discord.Interaction, name: str | None = None):
    state = load_quran()
    if not name:
        lines = [f"{tid} — {tname}" for tid, tname in logic.QURAN_TRANSLATIONS_EN.items()]
        await interaction.response.send_message(
            embed=keepsake_embed(
                "translations",
                "\n".join(lines)
                + "\n\nSaheeh International is the default. Change it with "
                "/quran translation <name>.",
            ),
        )
        return
    if not logic.set_quran_translation(state, name):
        options = ", ".join(logic.QURAN_TRANSLATIONS_EN.values())
        await interaction.response.send_message(
            embed=message_embed(f"No translation by that name. Try one of: {options}."),
            ephemeral=True,
        )
        return
    save_quran(state)
    tid = state.get("translation_id", 20)
    await interaction.response.send_message(
        embed=message_embed(f"Translation is now {logic.QURAN_TRANSLATIONS_EN[tid]}."),
    )


@quran_group.command(name="reciter", description="Set the reciter, or list them")
@app_commands.describe(name="Reciter name, e.g. Afasy — blank to list them")
async def quran_reciter_slash(interaction: discord.Interaction,
                              name: str | None = None):
    state = load_quran()
    if not name:
        lines = [f"{rid} — {rname}" for rid, rname in logic.QURAN_RECITERS.items()]
        current = logic.QURAN_RECITERS.get(state.get("reciter_id", 1), "")
        await interaction.response.send_message(
            embed=keepsake_embed(
                "reciters",
                "\n".join(lines)
                + f"\n\nyours: {current}. Change it with /quran reciter <name>.",
            ),
        )
        return
    if not logic.set_quran_reciter(state, name):
        await interaction.response.send_message(
            embed=message_embed("No reciter by that name. Run /quran reciter to list them."),
            ephemeral=True,
        )
        return
    save_quran(state)
    rid = state.get("reciter_id", 1)
    await interaction.response.send_message(
        embed=message_embed(f"Reciter is now {logic.QURAN_RECITERS[rid]}."),
    )


@quran_group.command(name="bookmark", description="Save a verse to return to")
@app_commands.describe(reference="Surah and ayah, e.g. 2:152", note="A short note about why you saved it")
async def quran_bookmark_slash(interaction: discord.Interaction, reference: str, note: str | None = None):
    state = load_quran()
    status, _entry = logic.add_quran_bookmark(
        state, reference, note, interaction.user.id, interaction.user.display_name, now_iso()
    )
    if status == "bad":
        await interaction.response.send_message(
            embed=message_embed("Use a reference like 2:152."), ephemeral=True
        )
        return
    if status == "already":
        await interaction.response.send_message(
            embed=message_embed("That verse is already bookmarked."), ephemeral=True
        )
        return
    if status == "full":
        await interaction.response.send_message(
            embed=message_embed("You have 30 bookmarks already. Remove one first with /quran unbookmark."),
            ephemeral=True,
        )
        return
    save_quran(state)
    await interaction.response.send_message(
        embed=message_embed(f"Bookmarked {logic.quran_validate_ref(reference)[0]}."),
    )


@quran_group.command(name="bookmarks", description="Your saved verses")
async def quran_bookmarks_slash(interaction: discord.Interaction):
    state = load_quran()
    bookmarks = state.get("bookmarks", [])
    if not bookmarks:
        await interaction.response.send_message(
            embed=keepsake_embed("bookmarks", "No bookmarks yet. Save one with /quran bookmark 2:152."),
        )
        return
    lines = []
    for entry in bookmarks[:PAGE_SIZE]:
        lines.append(
            f"[{logic.format_quran_bookmark(entry)}]({logic.quran_verse_url(entry.get('key', ''))})"
        )
    body = "\n".join(lines)
    if len(bookmarks) > PAGE_SIZE:
        body += f"\n\nShowing {PAGE_SIZE} of {len(bookmarks)}."
    await interaction.response.send_message(
        embed=keepsake_embed("bookmarks", body)
    )


@quran_group.command(name="unbookmark", description="Remove a saved verse")
@app_commands.describe(reference="Surah and ayah, e.g. 2:152")
async def quran_unbookmark_slash(interaction: discord.Interaction, reference: str):
    state = load_quran()
    if not logic.remove_quran_bookmark(state, reference):
        await interaction.response.send_message(
            embed=message_embed("That verse is not bookmarked, or the reference is not right."),
            ephemeral=True,
        )
        return
    save_quran(state)
    await interaction.response.send_message(
        embed=message_embed(f"Removed the bookmark for {logic.quran_validate_ref(reference)[0]}."),
    )


@quran_group.command(name="plan", description="Quran in a Month: one juz a day for 30 days")
@app_commands.describe(start="Start a new 30-day plan today")
async def quran_plan_slash(interaction: discord.Interaction, start: bool = False):
    state = load_quran()
    today = datetime.now(timezone.utc).date().isoformat()
    if start:
        state["plan_start"] = today
        save_quran(state)
        await interaction.response.send_message(
            embed=keepsake_embed(
                "Quran in a Month",
                "Starts today — Juz 1 today.\n\nOne juz a day for 30 days. "
                "Check in with /quran plan, and read it with /quran juz 1.",
            )
        )
        return
    day, juz, finished = logic.quran_plan_day(state, today)
    if day is None:
        await interaction.response.send_message(
            embed=keepsake_embed(
                "Quran in a Month",
                "No plan running. Start one with /quran plan start:true — "
                "one juz a day for 30 days.",
            ),
        )
        return
    if finished:
        await interaction.response.send_message(
            embed=keepsake_embed(
                "Quran in a Month",
                "You finished the 30 days. Start again with /quran plan start:true.",
            )
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Quran in a Month",
            f"Day {day} of 30 — Juz {juz} today.\n\nRead it with /quran juz {juz}.",
        )
    )


@quran_group.command(name="join", description="Join the voice channel you are in")
async def quran_join_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    vc, error = await voice_join(interaction.user, interaction.guild)
    if error is not None:
        await interaction.response.send_message(embed=message_embed(error), ephemeral=True)
        return
    _cancel_voice_idle_leave(interaction.guild.id)
    await interaction.response.send_message(
        embed=keepsake_embed(
            "joined",
            f"in {vc.channel.mention}. /quran recite 36 when you're ready.",
        ),
    )


@quran_group.command(name="recite", description="Recite a surah in your voice channel, ayah by ayah")
@app_commands.describe(
    surah="Surah number or name, e.g. 36 or Ya-Sin",
    from_ayah="First ayah, blank for 1",
    to_ayah="Last ayah, blank for the end of the surah",
)
async def quran_recite_slash(
    interaction: discord.Interaction,
    surah: str,
    from_ayah: int | None = None,
    to_ayah: int | None = None,
):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    await interaction.response.defer()
    title, body, player_sent = await voice_recite(
        interaction.guild,
        interaction.user,
        interaction.channel,
        surah,
        from_ayah,
        to_ayah,
        load_quran(),
        player_sender=lambda embed, view: interaction.followup.send(
            embed=embed, view=view),
    )
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    if not player_sent:
        await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="stop", description="Stop the recitation, stay in the voice channel")
async def quran_stop_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    if voice_stop(interaction.guild.id):
        await interaction.response.send_message(
            embed=message_embed("stopped.")
        )
    else:
        await interaction.response.send_message(
            embed=message_embed("nothing is reciting right now."), ephemeral=True
        )


@quran_group.command(name="leave", description="Leave the voice channel")
async def quran_leave_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    if await voice_leave(interaction.guild.id, interaction.guild):
        await interaction.response.send_message(
            embed=message_embed("left voice.")
        )
    else:
        await interaction.response.send_message(
            embed=message_embed("i'm not in a voice channel."), ephemeral=True
        )


@quran_group.command(name="pause", description="Pause or resume the recitation")
async def quran_pause_slash(interaction: discord.Interaction):
    # One slot (Discord caps a group at 25 commands): pause
    # toggles. Prefix keeps ,quran pause and ,quran resume.
    if interaction.guild is not None and voice_pause(interaction.guild.id):
        await interaction.response.send_message(embed=message_embed("paused."))
    elif interaction.guild is not None and voice_resume(interaction.guild.id):
        await interaction.response.send_message(embed=message_embed("resumed."))
    else:
        await interaction.response.send_message(
            embed=message_embed("nothing is reciting right now."), ephemeral=True)


@quran_group.command(name="now", description="What is reciting right now")
async def quran_now_slash(interaction: discord.Interaction):
    now = voice_now(interaction.guild.id) if interaction.guild else None
    if now is None:
        await interaction.response.send_message(
            embed=message_embed("nothing is reciting right now."), ephemeral=True)
        return
    await interaction.response.send_message(embed=keepsake_embed(now[0], now[1]))


@quran_group.command(name="volume", description="Recitation volume, 0 to 150")
@app_commands.describe(level="Volume percent, 0 to 150 — blank to see it")
async def quran_volume_slash(interaction: discord.Interaction,
                             level: int | None = None):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    if level is None:
        current = logic.clamp_volume(load_quran().get("volume", 100))
        await interaction.response.send_message(
            embed=message_embed(f"volume is {current}%."), ephemeral=True)
        return
    volume = voice_set_volume(interaction.guild.id, level)
    await interaction.response.send_message(
        embed=message_embed(f"volume {volume}%."))


@quran_group.command(name="topic", description="Ayahs on a theme, e.g. patience")
@app_commands.describe(theme="Theme, e.g. patience, gratitude, parents")
async def quran_topic_slash(interaction: discord.Interaction, theme: str):
    await interaction.response.defer()
    title, body = await quran_topic_data(theme, load_quran())
    await interaction.followup.send(
        embed=keepsake_embed(title, body) if title else message_embed(body))


bot.tree.add_command(quran_group)


@bot.event
async def on_voice_state_update(member, before, after):
    """Auto-leave when the bot is left alone in voice; cancel
    that timer when someone joins it again."""
    guild = getattr(member, "guild", None)
    if guild is None:
        return
    vc = getattr(guild, "voice_client", None)
    if vc is None or not vc.is_connected() or vc.channel is None:
        return
    humans = [m for m in vc.channel.members if not m.bot]
    if humans:
        _cancel_voice_idle_leave(guild.id)
    else:
        _schedule_voice_idle_leave(guild.id, VOICE_EMPTY_LEAVE_SECONDS)


@bot.command(name="quran")
async def quran_prefix(ctx: commands.Context, *args: str):
    """,quran <what> — same as the /quran commands, in one prefix command."""
    state = load_quran()
    if not args:
        await ctx.send(embed=message_embed(
            "Use ,quran verse 2:152, ,quran surah 36, ,quran search mercy, "
            ",quran random, ,quran juz 1, ,quran page 1, ,quran audio 2:152, "
            ",quran tafsir 2:152, ,quran words 2:152, ,quran info 36, "
            ",quran daily, ,quran bookmark 2:152, ,quran bookmarks, "
            ",quran plan, ,quran translations, ,quran join, "
            ",quran recite 36, ,quran pause, ,quran resume, ,quran volume 80, ,quran now, ,quran stop, or ,quran leave."
        ))
        return
    sub = args[0].lower()
    rest = list(args[1:])

    async def _send(title_body):
        title, body = title_body
        if title is None:
            await ctx.send(embed=message_embed(body))
        else:
            await ctx.send(embed=keepsake_embed(title, body))

    if sub == "verse" and rest:
        await _send(await quran_verse_data(rest[0], state))
    elif sub == "surah" and rest:
        page = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else 1
        await _send(await quran_list_data("chapter", rest[0], page, state))
    elif sub == "search" and rest:
        await _send(await quran_search_data(" ".join(rest), state))
    elif sub == "topic" and rest:
        await _send(await quran_topic_data(" ".join(rest), state))
    elif sub == "random":
        await _send(await quran_random_data(state))
    elif sub == "juz" and rest:
        page = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else 1
        await _send(await quran_list_data("juz", rest[0], page, state))
    elif sub == "page" and rest:
        page = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else 1
        await _send(await quran_list_data("page", rest[0], page, state))
    elif sub == "audio" and rest:
        await _send(await quran_audio_data(rest[0], " ".join(rest[1:]) or None, state))
    elif sub == "tafsir" and rest:
        await _send(await quran_tafsir_data(rest[0], rest[1] if len(rest) > 1 else None, state))
    elif sub == "words" and rest:
        await _send(await quran_words_data(rest[0], state))
    elif sub == "info" and rest:
        await _send(await quran_info_data(" ".join(rest), state))
    elif sub == "daily":
        await _send(await quran_daily_data(state))
    elif sub == "translation" and rest:
        if logic.set_quran_translation(state, " ".join(rest)):
            save_quran(state)
            await ctx.send(embed=message_embed(
                f"Translation is now {logic.QURAN_TRANSLATIONS_EN[state['translation_id']]}."
            ))
        else:
            options = ", ".join(logic.QURAN_TRANSLATIONS_EN.values())
            await ctx.send(embed=message_embed(f"No translation by that name. Try one of: {options}."))
    elif sub == "translations":
        lines = [f"{tid} — {name}" for tid, name in logic.QURAN_TRANSLATIONS_EN.items()]
        await ctx.send(embed=keepsake_embed(
            "translations",
            "\n".join(lines) + "\n\nSaheeh International is the default. Change it with ,quran translation <name>.",
        ))
    elif sub == "reciter" and rest:
        if logic.set_quran_reciter(state, " ".join(rest)):
            save_quran(state)
            await ctx.send(embed=message_embed(
                f"Reciter is now {logic.QURAN_RECITERS[state['reciter_id']]}."
            ))
        else:
            await ctx.send(embed=message_embed("No reciter by that name. Try ,quran reciters."))
    elif sub == "reciters":
        lines = [f"{rid} — {name}" for rid, name in logic.QURAN_RECITERS.items()]
        await ctx.send(embed=keepsake_embed("reciters", "\n".join(lines)))
    elif sub == "join":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        vc, error = await voice_join(ctx.author, ctx.guild)
        if error is not None:
            await ctx.send(embed=message_embed(error))
            return
        _cancel_voice_idle_leave(ctx.guild.id)
        await ctx.send(embed=keepsake_embed(
            "joined",
            f"in {vc.channel.mention}. {ctx.prefix}quran recite 36 when you're ready.",
        ))
    elif sub == "recite" and rest:
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        from_ayah = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else None
        to_ayah = int(rest[2]) if len(rest) > 2 and rest[2].isdigit() else None
        title, body, player_sent = await voice_recite(
            ctx.guild, ctx.author, ctx.channel, rest[0], from_ayah, to_ayah, state
        )
        if title is None:
            await ctx.send(embed=message_embed(body))
        elif not player_sent:
            await ctx.send(embed=keepsake_embed(title, body))
    elif sub == "pause":
        if ctx.guild is not None and voice_pause(ctx.guild.id):
            await ctx.send(embed=message_embed("paused."))
        else:
            await ctx.send(embed=message_embed("nothing is reciting right now."))
    elif sub == "resume":
        if ctx.guild is not None and voice_resume(ctx.guild.id):
            await ctx.send(embed=message_embed("resumed."))
        else:
            await ctx.send(embed=message_embed("nothing is paused right now."))
    elif sub == "now":
        now = voice_now(ctx.guild.id) if ctx.guild else None
        if now is None:
            await ctx.send(embed=message_embed("nothing is reciting right now."))
        else:
            await ctx.send(embed=keepsake_embed(now[0], now[1]))
    elif sub == "volume":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        if rest and rest[0].lstrip("-").isdigit():
            volume = voice_set_volume(ctx.guild.id, int(rest[0]))
            await ctx.send(embed=message_embed(f"volume {volume}%."))
        elif rest:
            await ctx.send(embed=message_embed("Volume is a number, 0 to 150."))
        else:
            current = logic.clamp_volume(load_quran().get("volume", 100))
            await ctx.send(embed=message_embed(f"volume is {current}%."))
    elif sub == "stop":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        if voice_stop(ctx.guild.id):
            await ctx.send(embed=message_embed("stopped."))
        else:
            await ctx.send(embed=message_embed("nothing is reciting right now."))
    elif sub == "leave":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        if await voice_leave(ctx.guild.id, ctx.guild):
            await ctx.send(embed=message_embed("left voice."))
        else:
            await ctx.send(embed=message_embed("i'm not in a voice channel."))
    elif sub == "bookmark" and rest:
        status, _entry = logic.add_quran_bookmark(
            state, rest[0], " ".join(rest[1:]), ctx.author.id, ctx.author.display_name, now_iso()
        )
        if status == "bad":
            await ctx.send(embed=message_embed("Use a reference like 2:152."))
        elif status == "already":
            await ctx.send(embed=message_embed("That verse is already bookmarked."))
        elif status == "full":
            await ctx.send(embed=message_embed("You have 30 bookmarks already. Remove one first with ,quran unbookmark."))
        else:
            save_quran(state)
            await ctx.send(embed=message_embed(f"Bookmarked {logic.quran_validate_ref(rest[0])[0]}."))
    elif sub == "bookmarks":
        bookmarks = state.get("bookmarks", [])
        if not bookmarks:
            await ctx.send(embed=keepsake_embed("bookmarks", "No bookmarks yet. Save one with ,quran bookmark 2:152."))
            return
        lines = [
            f"[{logic.format_quran_bookmark(e)}]({logic.quran_verse_url(e.get('key', ''))})"
            for e in bookmarks[:PAGE_SIZE]
        ]
        body = "\n".join(lines)
        if len(bookmarks) > PAGE_SIZE:
            body += f"\n\nShowing {PAGE_SIZE} of {len(bookmarks)}."
        await ctx.send(embed=keepsake_embed("bookmarks", body))
    elif sub == "unbookmark" and rest:
        if logic.remove_quran_bookmark(state, rest[0]):
            save_quran(state)
            await ctx.send(embed=message_embed(f"Removed the bookmark for {logic.quran_validate_ref(rest[0])[0]}."))
        else:
            await ctx.send(embed=message_embed("That verse is not bookmarked, or the reference is not right."))
    elif sub == "plan":
        today = datetime.now(timezone.utc).date().isoformat()
        if rest and rest[0].lower() == "start":
            state["plan_start"] = today
            save_quran(state)
            await ctx.send(embed=keepsake_embed(
                "Quran in a Month",
                "Starts today — Juz 1 today.\n\nOne juz a day for 30 days. "
                "Check in with ,quran plan, and read it with ,quran juz 1.",
            ))
            return
        day, juz, finished = logic.quran_plan_day(state, today)
        if day is None:
            await ctx.send(embed=keepsake_embed(
                "Quran in a Month",
                "No plan running. Start one with ,quran plan start — one juz a day for 30 days.",
            ))
        elif finished:
            await ctx.send(embed=keepsake_embed(
                "Quran in a Month",
                "You finished the 30 days. Start again with ,quran plan start.",
            ))
        else:
            await ctx.send(embed=keepsake_embed(
                "Quran in a Month",
                f"Day {day} of 30 — Juz {juz} today.\n\nRead it with ,quran juz {juz}.",
            ))
    else:
        await ctx.send(embed=message_embed(
            "Use ,quran verse 2:152, ,quran surah 36, ,quran search mercy, "
            ",quran random, ,quran juz 1, ,quran page 1, ,quran audio 2:152, "
            ",quran tafsir 2:152, ,quran words 2:152, ,quran info 36, "
            ",quran daily, ,quran bookmark 2:152, ,quran bookmarks, "
            ",quran plan, ,quran translations, ,quran join, "
            ",quran recite 36, ,quran pause, ,quran resume, ,quran volume 80, ,quran now, ,quran stop, or ,quran leave."
        ))


# ---------------------------------------------------------------- slash + prefix: photo pot / game pot
#
# One command per pot, a random idea out of that pot, and both of
# you have to do it before the next draw. The ideas come from the
# 500-ideas list: category 4 "Photos & memories" (items 151-200)
# is the photo pot, category 6 "Fun & games for two" (items 251-300)
# is the game pot. No repeats until the pot is empty, then it
# reshuffles. Done means: react ✅ to the challenge message, or
# reply to it (a photo reply counts too). One person done alone
# never completes it — it only counts when both of you did it.


def pot_challenge_embed(kind: str, active: dict) -> discord.Embed:
    """The open challenge: what to do, and who did it so far."""
    done = logic.pot_done_names(active)
    if done:
        who = f"Done: {', '.join(done)} — waiting for the other person."
    else:
        who = "Nobody did it yet — waiting for both of you."
    return keepsake_embed(
        logic.POT_TITLES[kind],
        f"{logic.format_pot_entry(active)}\n\n{who}\n\n"
        "React ✅ to this message or reply to it when you did it. "
        "It only counts when both of you did it.",
    )


def pot_completed_embed(kind: str, finished: dict) -> discord.Embed:
    """The challenge message, rewritten once both of you did it."""
    return keepsake_embed(
        f"{logic.POT_TITLES[kind]} — done",
        f"{logic.format_pot_entry(finished)}\n\n"
        f"Both of you did it: {', '.join(finished.get('done_by_names', []))}.",
    )


async def refresh_pot_challenge(store: dict, kind: str) -> None:
    """Rewrite the open challenge message so it shows who did it."""
    active = logic.pot_state(store, kind).get("active")
    if not active or not active.get("message_id"):
        return
    try:
        channel = bot.get_channel(active.get("channel_id"))
        if channel is None:
            return
        message = await channel.fetch_message(active.get("message_id"))
        await message.edit(embed=pot_challenge_embed(kind, active))
    except discord.DiscordException:
        pass


async def pot_finish(channel: discord.TextChannel, finished: dict) -> None:
    """A pot challenge is done by both: mark its message done and say so."""
    kind = finished.get("kind", "photo")
    try:
        origin = bot.get_channel(finished.get("channel_id")) or channel
        message = await origin.fetch_message(finished.get("message_id"))
        await message.edit(embed=pot_completed_embed(kind, finished))
    except (discord.DiscordException, TypeError, ValueError):
        pass
    try:
        await channel.send(embed=keepsake_embed(
            f"{logic.POT_TITLES[kind]} — both done",
            f"{logic.format_pot_entry(finished)}\n\n"
            f"{', '.join(finished.get('done_by_names', []))} did it. "
            "Draw the next one whenever you like.",
        ))
    except discord.DiscordException:
        pass


async def pot_reaction_done(payload: discord.RawReactionActionEvent) -> None:
    """A ✅ reaction on a pot challenge message marks that person done."""
    store = load_pot()
    kind = logic.find_pot_by_message(store, payload.channel_id, payload.message_id)
    if kind is None:
        return
    guild = bot.get_guild(payload.guild_id)
    member = guild.get_member(payload.user_id) if guild is not None else None
    name = member.display_name if member is not None else f"user {payload.user_id}"
    status, entry = logic.mark_pot_done(store, kind, payload.user_id, name, now_iso())
    if status not in ("ok", "done"):
        return
    save_pot(store)
    channel = bot.get_channel(payload.channel_id)
    if not isinstance(channel, discord.TextChannel):
        return
    if status == "ok":
        await refresh_pot_challenge(store, kind)
    elif status == "done" and entry is not None:
        await pot_finish(channel, entry)


async def attach_pot_challenge(store: dict, kind: str, message: discord.Message) -> None:
    """Remember which message is the challenge, and put a ✅ on it
    so marking done is one tap on a phone. Best effort only."""
    logic.attach_pot_message(store, kind, message.channel.id, message.id)
    save_pot(store)
    try:
        await message.add_reaction("✅")
    except discord.DiscordException:
        pass


def pot_status_embed(store: dict) -> discord.Embed:
    """Both pots at a glance: what is open, who did it, how many finished."""
    parts = []
    for kind in ("photo", "game"):
        title, description = logic.pot_status_text(store, kind)
        parts.append(f"**{title}**\n{description}")
    return keepsake_embed("pots", "\n\n".join(parts))


@bot.tree.command(name="photo-pot", description="Draw a random photo challenge — both of you have to do it")
async def photo_pot_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    store = load_pot()
    status, entry = logic.draw_pot(store, "photo", now_iso())
    if status == "active":
        await interaction.response.send_message(
            embed=message_embed(f"Finish this one first: {logic.format_pot_entry(entry)}"),
            ephemeral=True,
        )
        return
    save_pot(store)
    await interaction.response.send_message(embed=pot_challenge_embed("photo", entry))
    message = await interaction.original_response()
    await attach_pot_challenge(store, "photo", message)


@bot.tree.command(name="game-pot", description="Draw a random game for two — both of you have to do it")
async def game_pot_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    store = load_pot()
    status, entry = logic.draw_pot(store, "game", now_iso())
    if status == "active":
        await interaction.response.send_message(
            embed=message_embed(f"Finish this one first: {logic.format_pot_entry(entry)}"),
            ephemeral=True,
        )
        return
    save_pot(store)
    await interaction.response.send_message(embed=pot_challenge_embed("game", entry))
    message = await interaction.original_response()
    await attach_pot_challenge(store, "game", message)


pot_group = app_commands.Group(name="pot", description="See your pot challenges")


@pot_group.command(name="status", description="See both pots: what is open, who did it, how many you finished")
async def pot_status_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=pot_status_embed(load_pot())
    )


bot.tree.add_command(pot_group)


@bot.command(name="photo-pot")
async def photo_pot_prefix(ctx: commands.Context):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("Run this inside your server."))
        return
    store = load_pot()
    status, entry = logic.draw_pot(store, "photo", now_iso())
    if status == "active":
        await ctx.send(embed=message_embed(f"Finish this one first: {logic.format_pot_entry(entry)}"))
        return
    save_pot(store)
    message = await ctx.send(embed=pot_challenge_embed("photo", entry))
    await attach_pot_challenge(store, "photo", message)


@bot.command(name="game-pot")
async def game_pot_prefix(ctx: commands.Context):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("Run this inside your server."))
        return
    store = load_pot()
    status, entry = logic.draw_pot(store, "game", now_iso())
    if status == "active":
        await ctx.send(embed=message_embed(f"Finish this one first: {logic.format_pot_entry(entry)}"))
        return
    save_pot(store)
    message = await ctx.send(embed=pot_challenge_embed("game", entry))
    await attach_pot_challenge(store, "game", message)


@bot.command(name="pot")
async def pot_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() != "status":
        await ctx.send(embed=message_embed("Use `,pot status`, `,photo-pot`, or `,game-pot`."))
        return
    await ctx.send(embed=pot_status_embed(load_pot()))



# ---------------------------------------------------------------- v10: search / backup / health
#
# Everything below is additive: existing commands keep their names,
# aliases and behaviour. /backup with no action still shows counts;
# full/list/restore are new actions on the same command.

import time as _time


async def _discord_attachment_fetcher(channel_id: int, message_id: int, url_hint: str):
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except discord.DiscordException:
            return None
    try:
        message = await channel.fetch_message(message_id)
    except (discord.DiscordException, AttributeError):
        return None
    if not message.attachments:
        return None
    hint_name = (url_hint or "").split("?")[0].rstrip("/").split("/")[-1]
    for attachment in message.attachments:
        if hint_name and attachment.filename == hint_name:
            return attachment.url
    return message.attachments[0].url


LINK_REFRESHER = LinkRefresher(fetcher=_discord_attachment_fetcher)


async def refresh_entries(entries: list, url_key: str = "url") -> list:
    return await LINK_REFRESHER.refresh_entries(list(entries), url_key)


async def refresh_day(day: dict) -> dict:
    if not isinstance(day, dict):
        return day
    out = dict(day)
    out["entries"] = await refresh_entries(day.get("entries") or [])
    return out


async def refresh_days(days: list) -> list:
    return [await refresh_day(d) for d in days]


def all_records_fresh() -> list:
    """Unified records, re-importing any JSON changed on disk.
    Falls back to projecting JSON directly when the DB is down."""
    if STORE.db_ok:
        STORE.migrate_all(STORE_FILES)
        return STORE.all_records()
    records = []
    for name, path in STORE_FILES.items():
        data = STORE.load(name, path, {})
        projected, _invalid = records_mod.extract_records(name, data)
        records.extend(projected)
    return records


def run_search(query: str, requester_id) -> list:
    started = _time.monotonic()
    records = all_records_fresh()
    parsed = records_mod.parse_query(query)
    fts_keys = STORE.fts_keys(parsed["terms"]) if STORE.db_ok else set()
    results = records_mod.search_records(
        records, query, requester_id=requester_id,
        tags_by_key=STORE.tags_by_key(), fts_keys=fts_keys)
    METRICS.search(_time.monotonic() - started)
    return results


class SearchView(discord.ui.View):
    """Search results one card at a time. Photo results show the
    actual image; everything else stays text."""

    def __init__(self, query: str, results: list, requester_id: int, page: int = 0):
        super().__init__(timeout=900)
        self.query = query
        self.results = results
        self.requester_id = requester_id
        self.page = page
        self._busy = False
        prev = discord.ui.Button(label="‹ prev", style=discord.ButtonStyle.secondary,
                                 custom_id="keepsake_search_prev")
        prev.callback = self.go_prev
        self.add_item(prev)
        nxt = discord.ui.Button(label="next ›", style=discord.ButtonStyle.secondary,
                                custom_id="keepsake_search_next")
        nxt.callback = self.go_next
        self.add_item(nxt)

    def embed(self) -> discord.Embed:
        total = max(1, len(self.results))
        page = self.page % total
        result = self.results[page]
        record = result["record"]
        tags = STORE.tags_by_key()
        line = records_mod.format_result_line(
            result, tags.get(record["dedupe_key"]))
        embed = keepsake_embed(f"search · {self.query}", line[:3900])
        url = record.get("url") or ""
        if url and not record.get("url_expired") and record.get("kind") in (
                "memory", "future_home", "pet", "sunset", "outfit", "cook",
                "datenight", "movienight"):
            embed.set_image(url=url)
        embed.set_footer(text=f"{page + 1} of {total}")
        return embed

    async def _turn(self, interaction, delta):
        if not is_authorized(interaction.user.id):
            await _deny_interaction(
                interaction, "Keepsake is private to its two people.")
            return
        if self._busy:
            return
        self._busy = True
        try:
            self.page = (self.page + delta) % max(1, len(self.results))
            await interaction.response.edit_message(embed=self.embed(), view=self)
        finally:
            self._busy = False

    async def go_prev(self, interaction: discord.Interaction):
        await self._turn(interaction, -1)

    async def go_next(self, interaction: discord.Interaction):
        await self._turn(interaction, 1)


async def do_search(query: str, requester_id: int):
    """(embed, view|None) for a unified search."""
    async with EXPENSIVE_SEMAPHORE:
        results = await asyncio.to_thread(run_search, query, requester_id)
    if not results:
        return keepsake_embed(
            "search",
            f"nothing found for “{query}” — try fewer words, a month "
            f"like 2026-12, or sunset, pets, movie, cooked"), None
    # Refresh photo URLs so cards show the actual image.
    records = [r["record"] for r in results]
    refreshed = await refresh_entries(records)
    for result, record in zip(results, refreshed):
        result["record"] = record
    view = SearchView(query, results, requester_id)
    return view.embed(), view


@bot.tree.command(name="search", description="Search everything you saved, in plain words")
@app_commands.describe(query="e.g. first sunset, pictures from December, the day we cooked")
async def search_slash(interaction: discord.Interaction, query: str):
    if rate_limited(interaction.user.id, "search"):
        await _deny_interaction(interaction, "Slow down a little — try again in a few seconds. Nothing was saved.")
        return
    await interaction.response.defer()
    embed, view = await do_search(query[:200], interaction.user.id)
    # followup.send rejects view=None (an empty result has no pager).
    await interaction.followup.send(embed=embed, **({} if view is None else {"view": view}))


@bot.command(name="search")
async def search_prefix(ctx: commands.Context, *, query: str = ""):
    if not query.strip():
        await ctx.send(embed=message_embed(
            "Tell me what to search: `,search first sunset` or `,search pictures from December`."))
        return
    if rate_limited(ctx.author.id, "search"):
        await ctx.send(embed=message_embed("Slow down a little — try again in a few seconds. Nothing was saved."))
        return
    embed, view = await do_search(query[:200], ctx.author.id)
    await ctx.send(embed=embed, view=view)


@bot.tree.command(name="timeline", description="Your memories month by month, or on this day")
@app_commands.describe(when="Leave blank for the timeline, or 'today' for on-this-day")
async def timeline_slash(interaction: discord.Interaction, when: str | None = None):
    await interaction.response.defer()
    text = await asyncio.to_thread(timeline_text_for, when, interaction.user.id)
    await interaction.followup.send(embed=keepsake_embed("timeline", text[:3900]))


def stats_text_paged(requester_id: int) -> str:
    """Stats from SQL aggregates; JSON-projection fallback."""
    if STORE.db_ok:
        STORE.migrate_all(STORE_FILES)
        agg = STORE.stats_aggregate(requester_id)
        if agg is not None:
            if not agg["total"]:
                return "Nothing saved yet."
            kinds = sorted(
                ((records_mod.KIND_LABELS.get(k, k), n) for k, n in agg["kinds"]),
                key=lambda x: -x[1])
            lines = [f"{agg['total']} memories across {len(kinds)} kinds"]
            lines += [f"{label}: {n}" for label, n in kinds]
            if agg["first"]:
                lines.append(f"First: {agg['first']} — Latest: {agg['latest']}")
            authors = sorted(agg["authors"], key=lambda x: -x[1])
            if authors:
                lines.append("By person: " + ", ".join(
                    f"{n} {a}" for a, n in authors))
            return "\n".join(lines)
    return records_mod.stats_text(all_records_fresh(), requester_id=requester_id)


def timeline_text_for(when: str | None, requester_id: int) -> str:
    if not (when and when.strip().lower() in ("today", "on this day", "on-this-day")) \
            and STORE.db_ok:
        STORE.migrate_all(STORE_FILES)
        months = STORE.timeline_months()
        if not months:
            return "No dated memories saved yet."
        lines = []
        for entry in months:
            summary = ", ".join(
                f"{n} {records_mod.KIND_LABELS.get(k, k).lower()}"
                for k, n in entry["kinds"][:4])
            lines.append(f"{entry['month']} — {entry['count']} saved ({summary})")
            for date, title in entry["sample"]:
                lines.append(f"  {date} {(title or '')[:60]}")
        return "\n".join(lines)
    records = all_records_fresh()
    if when and when.strip().lower() in ("today", "on this day", "on-this-day"):
        today = datetime.now(timezone.utc).date().isoformat()
        found = records_mod.on_this_day(records, today, requester_id=requester_id)
        if not found:
            return "Nothing saved on this day in earlier years yet."
        tags = STORE.tags_by_key()
        return "\n\n".join(
            records_mod.format_result_line({"record": r, "reasons": ["on this day"]},
                                           tags.get(r["dedupe_key"]))
            for r in found[:PAGE_SIZE])
    return records_mod.timeline_text(records, requester_id=requester_id)


@bot.command(name="timeline")
async def timeline_prefix(ctx: commands.Context, *, when: str = ""):
    text = await asyncio.to_thread(timeline_text_for, when or None, ctx.author.id)
    await ctx.send(embed=keepsake_embed("timeline", text[:3900]))


@bot.tree.command(name="stats", description="How much you have saved, by kind")
async def stats_slash(interaction: discord.Interaction):
    text = await asyncio.to_thread(
        lambda: stats_text_paged(interaction.user.id))
    await interaction.response.send_message(embed=keepsake_embed("stats", text[:3900]))


@bot.command(name="stats")
async def stats_prefix(ctx: commands.Context):
    text = await asyncio.to_thread(
        lambda: stats_text_paged(ctx.author.id))
    await ctx.send(embed=keepsake_embed("stats", text[:3900]))


def _record_for_link(link_or_id: str):
    message_id = logic.parse_message_link_or_id(link_or_id or "")
    if message_id is None:
        return None
    for record in all_records_fresh():
        if record.get("message_id") == message_id:
            return record
    return None


tag_group = app_commands.Group(name="tag", description="Tag memories so search can find them")


@tag_group.command(name="add", description="Tag a saved photo")
@app_commands.describe(message_link="Message link or id of the photo", tag="One word, e.g. beach")
async def tag_add_slash(interaction: discord.Interaction, message_link: str, tag: str):
    record = _record_for_link(message_link)
    if record is None:
        await interaction.response.send_message(
            embed=message_embed("I could not find that saved photo. Copy its message link and try again. Nothing was saved."),
            ephemeral=True)
        return
    clean = tag.strip().lower().lstrip("#")[:40]
    if not clean or not STORE.add_tag(record["dedupe_key"], clean, interaction.user.id):
        await interaction.response.send_message(
            embed=message_embed("That tag is already on it, or Keepsake could not save it. Try again in a moment."),
            ephemeral=True)
        return
    await interaction.response.send_message(
        embed=keepsake_embed("tagged", f"Tagged #{clean}. Find it with /search tag:{clean}"))


@tag_group.command(name="list", description="Every tag you have used")
async def tag_list_slash(interaction: discord.Interaction):
    tags = STORE.all_tags()
    text = "\n".join(f"#{tag} — {n}" for tag, n in tags) or "No tags yet. Tag a photo with /tag add."
    await interaction.response.send_message(embed=keepsake_embed("tags", text[:3900]))


bot.tree.add_command(tag_group)


@bot.command(name="tag")
async def tag_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "list":
        tags = STORE.all_tags()
        text = "\n".join(f"#{tag} — {n}" for tag, n in tags) or "No tags yet. Tag a photo with `,tag add <link> <tag>`."
        await ctx.send(embed=keepsake_embed("tags", text[:3900]))
        return
    if len(args) >= 3 and args[0].lower() == "add":
        record = _record_for_link(args[1])
        clean = args[2].strip().lower().lstrip("#")[:40]
        if record is None or not STORE.add_tag(record["dedupe_key"], clean, ctx.author.id):
            await ctx.send(embed=message_embed("Could not tag that. Check the photo link, or it is already tagged. Nothing was saved."))
            return
        await ctx.send(embed=keepsake_embed("tagged", f"Tagged #{clean}. Find it with `,search tag:{clean}`"))
        return
    await ctx.send(embed=message_embed("Use `,tag add <photo link> <tag>` or `,tag list`."))


@bot.tree.command(name="relate", description="Link two saved memories together")
@app_commands.describe(first_link="Message link or id of the first memory",
                       second_link="Message link or id of the second memory",
                       relation="How they relate, e.g. same-day")
async def relate_slash(interaction: discord.Interaction, first_link: str,
                       second_link: str, relation: str = "related"):
    first = _record_for_link(first_link)
    second = _record_for_link(second_link)
    if first is None or second is None:
        await interaction.response.send_message(
            embed=message_embed("I could not find both of those saved memories. Check the links. Nothing was saved."),
            ephemeral=True)
        return
    if not STORE.add_relationship(first["dedupe_key"], second["dedupe_key"],
                                  relation, interaction.user.id):
        await interaction.response.send_message(
            embed=message_embed("Those are already linked, or Keepsake could not save it. Try again in a moment."),
            ephemeral=True)
        return
    await interaction.response.send_message(
        embed=keepsake_embed("linked", f"Linked: {first['title'][:60]} ↔ {second['title'][:60]}"))


@bot.command(name="relate")
async def relate_prefix(ctx: commands.Context, *args: str):
    if len(args) < 2:
        await ctx.send(embed=message_embed("Use `,relate <photo link> <photo link> [relation]`."))
        return
    first = _record_for_link(args[0])
    second = _record_for_link(args[1])
    relation = args[2] if len(args) > 2 else "related"
    if first is None or second is None or not STORE.add_relationship(
            first["dedupe_key"], second["dedupe_key"], relation, ctx.author.id):
        await ctx.send(embed=message_embed("Could not link those. Check both links, or they are already linked. Nothing was saved."))
        return
    await ctx.send(embed=keepsake_embed("linked", f"Linked: {first['title'][:60]} ↔ {second['title'][:60]}"))


anniversary_group = app_commands.Group(name="anniversary", description="Important dates")


@anniversary_group.command(name="add", description="Save an important date")
@app_commands.describe(date="Date like 2026-12-02", label="What the date is")
async def anniversary_add_slash(interaction: discord.Interaction, date: str, label: str):
    ok, text = add_anniversary(date, label, interaction.user)
    await interaction.response.send_message(
        embed=keepsake_embed("date", text) if ok else message_embed(text),
        ephemeral=not ok)


@anniversary_group.command(name="list", description="Your important dates")
async def anniversary_list_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=keepsake_embed("dates", anniversary_list_text()))


bot.tree.add_command(anniversary_group)


def add_anniversary(date_text: str, label: str, user) -> tuple[bool, str]:
    cleaned = (date_text or "").strip().replace("/", "-")
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError:
        return False, "Use a date like 2026-12-02. Nothing was saved."
    if not (label or "").strip():
        return False, "Give the date a label. Nothing was saved."
    dates = load_anniversaries()
    entry = {"date": parsed.isoformat(), "label": label.strip()[:120],
             "added_by_id": user.id, "added_by_name": user.display_name,
             "created_at": now_iso()}
    if any(d.get("date") == entry["date"] and d.get("label") == entry["label"] for d in dates):
        return False, "That date is already saved."
    dates.append(entry)
    save_anniversaries(dates)
    return True, f"{entry['label']} · {v103_mod.human_date(entry['date'])} · countdown in #countdowns"


def anniversary_list_text() -> str:
    dates = sorted(load_anniversaries(), key=lambda d: d.get("date") or "")
    if not dates:
        return "none yet — /anniversary add"
    today = datetime.now(timezone.utc).date()
    lines = []
    for entry in dates:
        try:
            when = datetime.strptime(entry["date"], "%Y-%m-%d").date()
            years = today.year - when.year - ((today.month, today.day) < (when.month, when.day))
            suffix = f" — {years} year(s)" if years > 0 else ""
        except (ValueError, KeyError):
            suffix = ""
        lines.append(f"{v103_mod.human_date(entry.get('date'))} · {entry.get('label')}{suffix}")
    return "\n".join(lines)


@bot.command(name="anniversary")
async def anniversary_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "add" and len(args) >= 3:
        ok, text = add_anniversary(args[1], " ".join(args[2:]), ctx.author)
        await ctx.send(embed=keepsake_embed("date", text) if ok else message_embed(text))
        return
    if not args or args[0].lower() == "list":
        await ctx.send(embed=keepsake_embed("dates", anniversary_list_text()))
        return
    await ctx.send(embed=message_embed("Use `,anniversary add 2026-12-02 <label>` or `,anniversary list`."))


# ---------------------------------------------------------------- backup actions

def create_full_backup(kind: str = "manual"):
    path = backup_mod.create_backup(DATA_DIR, STORE_FILES, store=STORE, kind=kind)
    backup_mod.prune_backups(DATA_DIR, SETTINGS.backup_keep)
    return path


class RestoreConfirmView(discord.ui.View):
    def __init__(self, backup_name: str, requester_id: int):
        super().__init__(timeout=120)
        self.backup_name = backup_name
        self.requester_id = requester_id
        self._done = False
        confirm = discord.ui.Button(label="Restore it", style=discord.ButtonStyle.danger,
                                    custom_id=f"keepsake_restore_confirm:{backup_name}")
        confirm.callback = self.confirm
        self.add_item(confirm)
        cancel = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.secondary,
                                   custom_id="keepsake_restore_cancel")
        cancel.callback = self.cancel
        self.add_item(cancel)

    async def confirm(self, interaction: discord.Interaction):
        if interaction.user.id != self.requester_id or self._done:
            await _deny_interaction(interaction, "Only the person who asked can confirm this restore.")
            return
        self._done = True
        await interaction.response.defer()
        path = backup_mod.backups_dir(DATA_DIR) / self.backup_name
        ok, text = await asyncio.to_thread(
            backup_mod.restore_backup, DATA_DIR, path, STORE_FILES, store=STORE)
        await interaction.followup.send(
            embed=keepsake_embed("restore", text) if ok else message_embed(text))

    async def cancel(self, interaction: discord.Interaction):
        self._done = True
        await interaction.response.edit_message(
            embed=message_embed("Restore cancelled. Nothing was changed."), view=None)


async def handle_backup_action(send, user, guild, action: str,
                               name: str | None = None, confirm: bool = False):
    """send(embed=..., view=..., files=...) coroutine callable."""
    action = (action or "counts").strip().lower()
    if action == "counts":
        return False  # caller renders the original counts view
    if not is_sensitive_user(user.id, guild):
        await send(embed=message_embed(
            "Full backup, list and restore are owner-only. "
            "Nothing was changed."))
        return True
    if action == "weekly":
        state = load_v103()
        choice = (name or "").strip().lower()
        if choice in ("on", "off"):
            state["weekly_backup"]["enabled"] = choice == "on"
            save_v103(state)
        status = "on" if state["weekly_backup"]["enabled"] else "off"
        await send(embed=keepsake_embed(
            "backup",
            f"weekly backup DM: {status}"
            + (" — one DM each week with the full backup" if status == "on"
               else " — /backup weekly on to turn it back on")))
        return True
    if rate_limited(user.id, "backup"):
        await send(embed=message_embed("Slow down a little — try again in a few seconds. Nothing was changed."))
        return True
    if action == "full":
        async with EXPENSIVE_SEMAPHORE:
            path = await asyncio.to_thread(create_full_backup, "manual")
        size_kb = max(1, path.stat().st_size // 1024)
        files = None
        if path.stat().st_size <= 8 * 1024 * 1024:
            files = [discord.File(str(path), filename=path.name)]
        await send(
            embed=keepsake_embed(
                "Full backup saved",
                f"{path.name} ({size_kb} KB) — everything, saved."
                + ("\nAttached here too — save it somewhere safe." if files
                   else "\nToo large to attach here, but it is saved.")),
            files=files)
        return True
    if action == "list":
        backups = backup_mod.list_backups(DATA_DIR)
        if not backups:
            await send(embed=keepsake_embed("backups", "No full backups yet. Run /backup full."))
            return True
        lines = [f"{p.name} — {max(1, p.stat().st_size // 1024)} KB" for p in backups[:PAGE_SIZE]]
        await send(embed=keepsake_embed("backups", "\n".join(lines)))
        return True
    if action == "restore":
        backups = backup_mod.list_backups(DATA_DIR)
        target = None
        if name:
            target = next((p for p in backups if p.name == name), None)
        elif backups:
            target = backups[0]
        if target is None:
            await send(embed=message_embed("No backup with that name. Run /backup list first. Nothing was changed."))
            return True
        ok, message, _manifest = await asyncio.to_thread(backup_mod.validate_backup, target)
        if not ok:
            await send(embed=message_embed(f"{message} Nothing was changed."))
            return True
        if not confirm:
            await send(
                embed=keepsake_embed(
                    "Restore this backup?",
                    f"{target.name}\n\nThis replaces current data with the backup. "
                    "A safety snapshot of current data is taken first, so it can be undone."),
                view=RestoreConfirmView(target.name, user.id))
            return True
        ok, text = await asyncio.to_thread(
            backup_mod.restore_backup, DATA_DIR, target, STORE_FILES, store=STORE)
        await send(embed=keepsake_embed("restore", text) if ok else message_embed(text))
        return True
    await send(embed=message_embed(
        "use /backup, /backup full, /backup list, /backup restore, or /backup weekly on"))
    return True


# ---------------------------------------------------------------- onboarding

def _onboard_lines(guild) -> tuple[str, str]:
    auth_line = (
        "locked to the two of you."
        if (AUTH.configured or v103_mod.is_locked(load_v103())) else
        "not locked yet — the owner can run /lock.")
    if guild is None:
        channel_line = "Run this inside your server to see channel status."
    else:
        present, missing = [], []
        for key, name in CHANNEL_NAMES.items():
            channel = routed_channel(guild, key)
            (present if channel is not None else missing).append(f"#{name}")
        channel_line = "Ready: " + (", ".join(present) or "none yet")
        if missing:
            channel_line += "\nMissing: " + ", ".join(missing) + " (owner: /setup)"
    return auth_line, channel_line


class OnboardView(discord.ui.View):
    """Guided tour. Progress persists per user in the onboarding
    store, so it resumes after restarts; only the person who
    started it can tap through theirs."""

    def __init__(self, user_id: int, guild):
        super().__init__(timeout=900)
        self.user_id = user_id
        self.guild = guild
        self._busy = False
        for label, delta in (("‹ Back", -1), ("Next ›", 1)):
            button = discord.ui.Button(
                label=label, style=discord.ButtonStyle.secondary,
                custom_id=f"keepsake_onboard_{'back' if delta < 0 else 'next'}")
            button.callback = self._make_callback(delta)
            self.add_item(button)
        restart = discord.ui.Button(
            label="Restart", style=discord.ButtonStyle.secondary,
            custom_id="keepsake_onboard_restart")
        restart.callback = self._restart
        self.add_item(restart)

    def embed(self) -> discord.Embed:
        auth_line, channel_line = _onboard_lines(self.guild)
        title, body, step, total = onboarding_mod.render_step(
            load_onboarding(), self.user_id,
            auth_line=auth_line, channel_line=channel_line)
        embed = keepsake_embed(title, body)
        embed.set_footer(text=f"Step {step + 1} of {total}")
        return embed

    async def _guard(self, interaction) -> bool:
        if not is_authorized(interaction.user.id):
            await _deny_interaction(interaction, "Keepsake is private to its two people.")
            return False
        if interaction.user.id != self.user_id:
            await _deny_interaction(
                interaction, "That tour is someone else's — run /onboard for yours.")
            return False
        if self._busy:
            return False
        self._busy = True
        return True

    def _make_callback(self, delta: int):
        async def callback(interaction: discord.Interaction):
            if not await self._guard(interaction):
                return
            try:
                state = load_onboarding()
                onboarding_mod.advance(state, self.user_id, delta, now_iso())
                save_onboarding(state)
                await interaction.response.edit_message(embed=self.embed(), view=self)
            finally:
                self._busy = False
        return callback

    async def _restart(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return
        try:
            state = load_onboarding()
            onboarding_mod.restart(state, self.user_id, now_iso())
            save_onboarding(state)
            await interaction.response.edit_message(embed=self.embed(), view=self)
        finally:
            self._busy = False

    async def on_timeout(self) -> None:
        # Progress is already persisted; /onboard resumes the tour.
        pass


@bot.tree.command(name="onboard", description="Guided tour: what Keepsake is and how to use it")
async def onboard_slash(interaction: discord.Interaction):
    view = OnboardView(interaction.user.id, interaction.guild)
    await interaction.response.send_message(embed=view.embed(), view=view)


@bot.command(name="onboard")
async def onboard_prefix(ctx: commands.Context):
    view = OnboardView(ctx.author.id, ctx.guild)
    await ctx.send(embed=view.embed(), view=view)


# ---------------------------------------------------------------- reminders

remind_group = app_commands.Group(name="remind", description="Reminders for you or both of you")


def _create_reminder(user, guild, channel_id, text, when, repeat, who,
                     timezone_name):
    """(reminder, error). Shared by slash + prefix."""
    if guild is None:
        return None, "Run this inside your server."
    if not (text or "").strip():
        return None, "Tell me what to remind you about. Nothing was saved."
    state = load_reminders()
    tz_name = timezone_name or (state.get("tz") or {}).get(str(user.id))
    now = datetime.now(timezone.utc)
    due, label_or_error = reminders_mod.parse_when(when, now, tz_name)
    if due is None:
        return None, label_or_error
    if timezone_name:
        state.setdefault("tz", {})[str(user.id)] = timezone_name
    targets = human_member_ids(guild) if who == "both" else [user.id]
    reminder = reminders_mod.add_reminder(
        state, user_id=user.id, user_name=user.display_name,
        channel_id=channel_id, guild_id=guild.id, text=text,
        due_utc=due, repeat=repeat or "none", who=who or "self",
        target_ids=targets, tz_label=label_or_error, now=now)
    save_reminders(state)
    return reminder, None


@remind_group.command(name="add", description="Set a reminder")
@app_commands.describe(
    text="What to remind you about",
    when="e.g. in 2h, tomorrow 9am, 19:30 PST, 2026-01-01 09:00",
    repeat="none, daily, or weekly",
    who="self or both",
    timezone="Your timezone, e.g. America/Los_Angeles (saved for next time)",
)
@app_commands.choices(
    repeat=[app_commands.Choice(name=r, value=r) for r in reminders_mod.REPEATS],
    who=[app_commands.Choice(name="just me", value="self"),
         app_commands.Choice(name="both of us", value="both")],
)
async def remind_add_slash(interaction: discord.Interaction, text: str, when: str,
                           repeat: str = "none", who: str = "self",
                           timezone: str | None = None):
    if rate_limited(interaction.user.id, "remind"):
        await _deny_interaction(interaction, "Slow down a little — try again in a few seconds. Nothing was saved.")
        return
    reminder, error = _create_reminder(
        interaction.user, interaction.guild, interaction.channel_id,
        text, when, repeat, who, timezone)
    if reminder is None:
        await interaction.response.send_message(
            embed=message_embed(error), ephemeral=True)
        return
    await interaction.response.send_message(embed=keepsake_embed(
        "Reminder set", reminders_mod.format_reminder(reminder)))


@remind_group.command(name="list", description="Your reminders")
async def remind_list_slash(interaction: discord.Interaction):
    mine = reminders_mod.list_reminders(load_reminders(), interaction.user.id)
    if not mine:
        await interaction.response.send_message(embed=keepsake_embed(
            "reminders", "No reminders set. Try /remind add."))
        return
    lines = [reminders_mod.format_reminder(r) for r in mine[:PAGE_SIZE]]
    if len(mine) > PAGE_SIZE:
        lines.append(f"\nShowing {PAGE_SIZE} of {len(mine)}.")
    await interaction.response.send_message(
        embed=keepsake_embed("reminders", "\n".join(lines)))


@remind_group.command(name="cancel", description="Cancel a reminder by its id")
@app_commands.describe(reminder_id="The id shown in /remind list")
async def remind_cancel_slash(interaction: discord.Interaction, reminder_id: str):
    state = load_reminders()
    if not reminders_mod.cancel_reminder(state, reminder_id, interaction.user.id):
        await interaction.response.send_message(embed=message_embed(
            "No reminder with that id that you created. Nothing was changed."),
            ephemeral=True)
        return
    save_reminders(state)
    await interaction.response.send_message(
        embed=keepsake_embed("reminders", "Cancelled."))


bot.tree.add_command(remind_group)


@bot.command(name="remind")
async def remind_prefix(ctx: commands.Context, *args: str):
    """`,remind add in 2h | call mum`, `,remind list`,
    `,remind cancel <id>`, `,remind tz America/Los_Angeles`."""
    if not args or args[0].lower() == "list":
        mine = reminders_mod.list_reminders(load_reminders(), ctx.author.id)
        text = "\n".join(reminders_mod.format_reminder(r) for r in mine[:PAGE_SIZE]) \
            or "No reminders set. Try `,remind add in 2h | call mum`."
        await ctx.send(embed=keepsake_embed("reminders", text))
        return
    sub = args[0].lower()
    if sub == "cancel" and len(args) > 1:
        state = load_reminders()
        if reminders_mod.cancel_reminder(state, args[1], ctx.author.id):
            save_reminders(state)
            await ctx.send(embed=keepsake_embed("reminders", "Cancelled."))
        else:
            await ctx.send(embed=message_embed(
                "No reminder with that id that you created. Nothing was changed."))
        return
    if sub == "tz" and len(args) > 1:
        tz, label_or_error = reminders_mod.resolve_tz(args[1])
        if tz is None:
            await ctx.send(embed=message_embed(label_or_error))
            return
        state = load_reminders()
        state.setdefault("tz", {})[str(ctx.author.id)] = args[1]
        save_reminders(state)
        await ctx.send(embed=keepsake_embed(
            "reminders", f"Your timezone is saved as {label_or_error}."))
        return
    if sub == "add":
        rest = " ".join(args[1:])
        if "|" not in rest:
            await ctx.send(embed=message_embed(
                "Use `,remind add in 2h | call mum` — when, a |, then what. "
                "Add `daily` or `weekly` before the | to repeat, and "
                "`both` to remind both of you."))
            return
        when_part, text = (part.strip() for part in rest.split("|", 1))
        repeat = "none"
        who = "self"
        words = when_part.split()
        cleaned = []
        for word in words:
            if word.lower() in ("daily", "weekly"):
                repeat = word.lower()
            elif word.lower() == "both":
                who = "both"
            else:
                cleaned.append(word)
        if rate_limited(ctx.author.id, "remind"):
            await ctx.send(embed=message_embed(
                "Slow down a little — try again in a few seconds. Nothing was saved."))
            return
        reminder, error = _create_reminder(
            ctx.author, ctx.guild, ctx.channel.id, text,
            " ".join(cleaned), repeat, who, None)
        if reminder is None:
            await ctx.send(embed=message_embed(error))
            return
        await ctx.send(embed=keepsake_embed(
            "reminder", reminders_mod.format_reminder(reminder)))
        return
    await ctx.send(embed=message_embed(
        "Use `,remind add in 2h | call mum`, `,remind list`, "
        "`,remind cancel <id>`, or `,remind tz America/Los_Angeles`."))



# ---------------------------------------------------------------- health / admin / delete

def health_text(guild=None) -> str:
    backups = backup_mod.list_backups(DATA_DIR)
    voice = {"status": "ready" if voice_ready() and voice_self_check() else "not ready"}
    tasks_status = {
        "adhan": adhan_loop.is_running(),
        "backup": backup_loop.is_running(),
        "daily-memory": daily_memory_loop.is_running(),
        "reading": reading_task is not None and not reading_task.done(),
        "reminders": reminder_loop.is_running(),
        "metrics": metrics_loop.is_running(),
        "daily-posts": v103_loop.is_running(),
    }
    shard = "single process"
    if SETTINGS.shard_count:
        shard = f"sharded x{SETTINGS.shard_count}"
        if getattr(bot, "shards", None):
            shard += f" ({len(bot.shards)} connected)"
    text = health_mod.health_lines(
        version=KEEPSAKE_VERSION,
        discord_ok=bot.is_ready(),
        guild_count=len(bot.guilds),
        store=STORE, data_dir=DATA_DIR, auth_mode=SETTINGS.auth_mode,
        tasks=tasks_status, voice=voice,
        backup_count=len(backups),
        last_backup=backups[0].name if backups else None,
        api_status={"Gateway": shard,
                    "Liveness": "process running",
                    "Readiness": "ready" if bot.is_ready() and STORE.db_ok else
                                 ("ready (JSON-only)" if bot.is_ready() else "starting")})
    return text + "\n\n" + METRICS.text()


@bot.tree.command(name="health", description="Check Keepsake is working")
@app_commands.describe(export="Attach the latest metrics snapshot file (owner only)")
async def health_slash(interaction: discord.Interaction, export: bool = False):
    if not is_sensitive_user(interaction.user.id, interaction.guild):
        await _deny_interaction(interaction, "Health is owner-only.")
        return
    files = []
    if export:
        path = await asyncio.to_thread(METRICS.write_snapshot, DATA_DIR)
        files = [discord.File(str(path), filename=path.name)]
    await interaction.response.send_message(
        embed=keepsake_embed("health", health_text(interaction.guild)[:3900]),
        files=files, ephemeral=True)


@bot.command(name="health")
async def health_prefix(ctx: commands.Context, *args: str):
    if not is_sensitive_user(ctx.author.id, ctx.guild):
        await ctx.send(embed=message_embed("Health is owner-only."))
        return
    files = []
    if args and args[0].lower() == "export":
        path = await asyncio.to_thread(METRICS.write_snapshot, DATA_DIR)
        files = [discord.File(str(path), filename=path.name)]
    await ctx.send(embed=keepsake_embed("health", health_text(ctx.guild)[:3900]),
                   files=files)


def delete_user_data(user_id: int) -> dict:
    """Remove one person's own entries across stores (confirmed,
    owner-run). Letters/duas they received stay sealed to others;
    shared history entries are kept but anonymised where they are
    the sole author. Returns counts per store."""
    uid = int(user_id)
    counts = {}
    memories = [m for m in load_memories() if m.get("author_id") != uid]
    counts["memories"] = len(load_memories()) - len(memories)
    save_memories(memories)
    journal = [n for n in load_journal() if n.get("author_id") != uid]
    counts["journal"] = len(load_journal()) - len(journal)
    save_journal(journal)
    letters = [x for x in load_letters() if x.get("author_id") != uid]
    counts["letters"] = len(load_letters()) - len(letters)
    save_letters(letters)
    duas = [x for x in load_duas() if x.get("author_id") != uid]
    counts["duas"] = len(load_duas()) - len(duas)
    save_duas(duas)
    notes = [n for n in load_love_notes() if n.get("author_id") != uid]
    counts["lovenotes"] = len(load_love_notes()) - len(notes)
    save_love_notes(notes)
    home = [p for p in load_future_home() if p.get("author_id") != uid]
    counts["future_home"] = len(load_future_home()) - len(home)
    save_future_home(home)
    pets = [p for p in load_pets() if p.get("author_id") != uid]
    counts["pets"] = len(load_pets()) - len(pets)
    save_pets(pets)
    dua_list = [d for d in load_dua_list() if d.get("author_id") != uid]
    counts["dua_list"] = len(load_dua_list()) - len(dua_list)
    save_dua_list(dua_list)
    return counts



@bot.tree.command(name="forget", description="Delete one person's saved entries (owner only)")
@app_commands.describe(user_id="Discord user id whose entries to delete",
                       confirm="Must be true — this cannot be undone except from a backup")
async def forget_slash(interaction: discord.Interaction, user_id: str, confirm: bool = False):
    if not is_sensitive_user(interaction.user.id, interaction.guild):
        await _deny_interaction(interaction, "Deleting data is owner-only. Nothing was changed.")
        return
    if not confirm or not user_id.strip().isdigit():
        await _deny_interaction(
            interaction,
            "Nothing was deleted. Run /forget with the user id and confirm=true. "
            "A full backup is taken first.")
        return
    await interaction.response.defer(ephemeral=True)
    await asyncio.to_thread(create_full_backup, "pre-delete")
    counts = await asyncio.to_thread(delete_user_data, int(user_id.strip()))
    total = sum(counts.values())
    await interaction.followup.send(
        embed=keepsake_embed("deleted", f"Removed {total} entries for that person. "
                             "A backup from before the deletion was saved."),
        ephemeral=True)


@bot.command(name="forget")
async def forget_prefix(ctx: commands.Context, *args: str):
    if not is_sensitive_user(ctx.author.id, ctx.guild):
        await ctx.send(embed=message_embed("Deleting data is owner-only. Nothing was changed."))
        return
    if len(args) < 2 or not args[0].isdigit() or args[1].lower() != "confirm":
        await ctx.send(embed=message_embed(
            "Nothing was deleted. Use `,forget <user id> confirm`. A full backup is taken first."))
        return
    await asyncio.to_thread(create_full_backup, "pre-delete")
    counts = await asyncio.to_thread(delete_user_data, int(args[0]))
    await ctx.send(embed=keepsake_embed(
        "Deleted", f"Removed {sum(counts.values())} entries for that person. "
        "A backup from before the deletion was saved."))


# ---------------------------------------------------------------- goals, boards, check-in, daily posts

def _today_local(guild=None):
    tz_name = primary_tz_name(guild)
    return v103_mod.local_now(datetime.now(timezone.utc), tz_name).date()


def ensure_nikahprep_board(guild=None):
    """Migrate the live nikah prep goal to its own board (separate
    from deen goals). Returns the board goal or None."""
    active = load_nikahprep().get("active")
    if not active:
        return None
    state = load_goals()
    before = len(state["goals"])
    goal = goals_mod.migrate_nikahprep(state, active, goal_people(guild))
    if goal is not None and len(state["goals"]) != before:
        save_goals(state)
    return goal


def board_embed(goal: dict, today=None) -> discord.Embed:
    today = today or _today_local()
    title = "nikah prep" if goal.get("kind") == "nikahprep" else "deen goal"
    return keepsake_embed(title, goals_mod.board_text(goal, today)[:3900])


def chart_file(goal: dict, today=None) -> discord.File:
    today = today or _today_local()
    return discord.File(io.BytesIO(goals_mod.chart_png(goal, today)),
                        filename=f"chart-{goal['id']}.png")


async def update_goal_board(guild, goal: dict) -> bool:
    """Create or edit-in-place the goal's board in #deen, chart
    attached. Recreated if the message was deleted."""
    if guild is None:
        return False
    channel = deen_channel(guild)
    if channel is None:
        return False
    today = _today_local(guild)
    goals_mod.backfill_missed(goal, today)
    goals_mod.refresh_status(goal, today)
    embed = board_embed(goal, today)
    board = goal.setdefault("board", {})
    message = None
    if board.get("message_id") and board.get("channel_id"):
        try:
            board_channel = guild.get_channel(int(board["channel_id"])) or channel
            message = await board_channel.fetch_message(int(board["message_id"]))
        except Exception:
            message = None
    try:
        if message is not None:
            await message.edit(embed=embed, attachments=[chart_file(goal, today)])
        else:
            message = await channel.send(embed=embed, file=chart_file(goal, today))
    except Exception:
        logger.exception("Goal board update failed for %s", goal.get("id"))
        return False
    board.update({"guild_id": guild.id, "channel_id": channel.id,
                  "message_id": message.id})
    state = load_goals()
    stored = goals_mod.find_goal(state, goal["id"])
    if stored is not None:
        stored.update(goal)
        save_goals(state)
    return True


async def log_goal_day(guild, goal: dict, user, status: str) -> None:
    today = _today_local(guild)
    goals_mod.log_day(goal, user.id, today, status)
    state = load_goals()
    stored = goals_mod.find_goal(state, goal["id"])
    if stored is not None:
        stored.update(goal)
        save_goals(state)
    await update_goal_board(guild, goal)


def checkin_items(user_id, guild=None, today=None) -> list[dict]:
    """Today's open items for one person. Only things that exist."""
    today = today or _today_local(guild)
    items = []
    ensure_nikahprep_board(guild)
    for goal in goals_mod.active_goals(load_goals()):
        if today.isoformat() < goal["start"] or today.isoformat() > goal["end"]:
            continue
        status = ((goal.get("log") or {}).get(today.isoformat()) or {}).get(str(user_id))
        if status == goals_mod.DONE:
            continue
        label = ("nikah prep" if goal["kind"] == "nikahprep" else "deen goal")
        items.append({"id": f"goal:{goal['id']}", "kind": "goal",
                      "goal_id": goal["id"],
                      "label": f"{label} — {goal['title']}"})
    surah = load_surah().get("active")
    if surah and int(user_id) not in [int(i) for i in surah.get("done_by") or []]:
        items.append({"id": "surah", "kind": "surah",
                      "label": f"surah — {surah.get('surah')}"})
    state = load_v103()
    done_today = ((state.get("checkins") or {}).get(str(user_id)) or {}).get(
        today.isoformat()) or {}
    if load_pray().get("times") and done_today.get("pray") != "done":
        times = ", ".join(t.get("time", "") for t in load_pray()["times"])
        items.append({"id": "pray", "kind": "pray",
                      "label": f"pray together — {times}"})
    open_duas = [d for d in load_dua_list() if not d.get("answered")]
    if open_duas and done_today.get("duas") != "done":
        items.append({"id": "duas", "kind": "duas",
                      "label": f"duas — {len(open_duas)} open"})
    reminders = [r for r in load_reminders().get("reminders") or []
                 if int(user_id) in [int(i) for i in r.get("target_ids") or []]
                 and (r.get("due_at") or "")[:10] == today.isoformat()]
    for reminder in reminders[:3]:
        if done_today.get(f"reminder:{reminder['id']}") == "done":
            continue
        items.append({"id": f"reminder:{reminder['id']}", "kind": "reminder",
                      "reminder_id": reminder["id"],
                      "label": f"reminder — {reminder.get('text', '')[:60]}"})
    return items


def checkin_embed(user_id, items: list, today=None) -> discord.Embed:
    today = today or _today_local()
    state = load_v103()
    done_today = ((state.get("checkins") or {}).get(str(user_id)) or {}).get(
        today.isoformat()) or {}
    lines = []
    for item in items:
        status = done_today.get(item["id"])
        if item["kind"] == "goal":
            goal = goals_mod.find_goal(load_goals(), item["goal_id"])
            status = ((goal.get("log") or {}).get(today.isoformat()) or {}).get(
                str(user_id)) if goal else status
        mark = "✓" if status == "done" else ("·" if status == "notyet" else "□")
        lines.append(f"{mark} {item['label']}")
    return keepsake_embed("today", "\n".join(lines) or "all done")


class CheckinView(discord.ui.View):
    """Done / not yet per item. Only that person can tap theirs."""

    def __init__(self, user_id=None, items: list | None = None, guild=None):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.items = items or []
        self.guild = guild
        for item in self.items[:5]:
            for status, label in (("done", "done"), ("notyet", "not yet")):
                button = discord.ui.Button(
                    label=f"{label} · {item['label'][:40]}",
                    style=(discord.ButtonStyle.secondary if status == "done"
                           else discord.ButtonStyle.secondary),
                    custom_id=f"keepsake_checkin:{item['id']}:{status}")
                button.callback = self._make_callback(item, status)
                self.add_item(button)

    def _make_callback(self, item, status):
        async def callback(interaction: discord.Interaction):
            if self.user_id is not None and interaction.user.id != self.user_id:
                await _deny_interaction(interaction, "this check-in is not yours")
                return
            if not is_authorized(interaction.user.id):
                await _deny_interaction(
                    interaction, "Keepsake is private to its two people.")
                return
            guild = self.guild or interaction.guild
            if guild is None and bot.guilds:
                guild = bot.guilds[0]
            await apply_checkin(guild, interaction.user, item, status)
            items = self.items or checkin_items(interaction.user.id, guild)
            await interaction.response.edit_message(
                embed=checkin_embed(interaction.user.id, items), view=self)
        return callback


async def apply_checkin(guild, user, item: dict, status: str) -> None:
    today = _today_local(guild)
    state = load_v103()
    v103_mod.record_checkin(state, user.id, today.isoformat(), item["id"], status)
    save_v103(state)
    if item["kind"] == "goal":
        goal = goals_mod.find_goal(load_goals(), item["goal_id"])
        if goal is not None:
            await log_goal_day(guild, goal, user,
                               goals_mod.DONE if status == "done"
                               else goals_mod.NOTYET)
    elif item["kind"] == "surah" and status == "done":
        surah_state = load_surah()
        logic.mark_surah_done(surah_state, user.id, user.display_name, now_iso())
        save_surah(surah_state)
        if guild is not None:
            await post_to_deen(guild, keepsake_embed(
                "surah", f"{user.display_name} marked it done"))
    elif item["kind"] == "reminder" and status == "done":
        reminders = load_reminders()
        if reminders_mod.cancel_reminder(reminders, item["reminder_id"], user.id):
            save_reminders(reminders)


async def send_checkin(guild, user_id: int, now_utc: datetime) -> bool:
    """One DM, exactly once per person per day, skipped when
    nothing is open. Closed DMs are fine — no nagging."""
    state = load_v103()
    tz_name = user_tz_name(user_id, guild)
    day_key = v103_mod.checkin_due(state, user_id, now_utc, tz_name)
    if day_key is None:
        return False
    today = date_from_iso(day_key)
    items = checkin_items(user_id, guild, today)
    if not items:
        return False
    if not v103_mod.claim_once(state, f"checkin:{user_id}", day_key,
                               now_utc.isoformat()):
        return False
    save_v103(state)
    user = bot.get_user(user_id)
    if user is None:
        try:
            user = await bot.fetch_user(user_id)
        except Exception:
            return False
    try:
        await user.send(embed=checkin_embed(user_id, items, today),
                        view=CheckinView(user_id, items, guild))
        return True
    except Exception:
        return False


def date_from_iso(text: str):
    from datetime import date as _date
    return _date.fromisoformat(text[:10])


# ---------------------------------------------------------------- daily channel posts

async def _send_channel(channel, embed, content=None, file=None):
    kwargs = {"embed": embed}
    if content:
        kwargs["content"] = content
        kwargs["allowed_mentions"] = discord.AllowedMentions(
            users=True, everyone=False, roles=False)
    if file is not None:
        kwargs["file"] = file
    await channel.send(**kwargs)


async def daily_quran_post(guild, state: dict, day_key: str) -> bool:
    channel = quran_channel(guild)
    if channel is None:
        return False
    quran_state = load_quran()
    key = v103_mod.pick_ayah_key(
        state.get("recent_ayahs") or [], __import__("random"),
        logic.QURAN_TOTAL_VERSES, logic.quran_index_to_key)
    tid = quran_state.get("translation_id", 20)
    payload = await fetch_quran(
        f"/verses/by_key/{key}",
        {"translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
         "audio": logic.quran_api_audio_id(quran_state.get("reciter_id", 1)),
         "fields": "text_uthmani"},
        cache_hours=24 * 30)
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None or not verse.get("arabic"):
        return False  # honest failure: retry later, never invent
    _apply_reciter_audio(verse, quran_state.get("reciter_id", 1))
    if not v103_mod.claim_once(state, "quran", day_key, now_iso()):
        return True
    v103_mod.remember_ayah(state, verse["key"])
    save_v103(state)
    chapter = logic.quran_chapter_by_number(verse["surah"])
    title = f"{chapter['name_simple']} {verse['key']}" if chapter else verse["key"]
    body = _quran_verse_body(verse, quran_state)
    audio = await recitation_file(verse)
    if audio is None:
        body += "\n\nrecitation could not be attached today — the listen link above works"
    await _send_channel(channel, keepsake_embed(title, body), file=audio)
    return True


async def recitation_file(verse: dict):
    """Recitation audio as a Discord attachment (voice memo style),
    or None when it cannot be fetched. Never blocks the text."""
    url = (verse or {}).get("audio_url")
    if not url:
        return None
    data = await fetch_bytes(url, timeout=SETTINGS.http_timeout,
                             max_bytes=v103_mod.AUDIO_MAX_BYTES)
    if not data:
        return None
    return discord.File(io.BytesIO(data),
                        filename=v103_mod.audio_filename(verse["key"]))


# ---------------------------------------------------------------- islamic.app, sunnah, ask
# Hadith / duas / topics from islamic.app (free, no key), optional
# SunnahSource lookup when its key is set in the environment
# (operator-only; never mentioned in Discord), AlQuran.cloud as
# fallback when Quran.com does not answer, and the /ask engine.
# Nothing here invents text: failures are said plainly.

ISLAMIC_NOT_ANSWERING = (
    "The hadith source is not answering right now. "
    "Try again in a little while."
)
ASK_MEMORY: dict = {}  # user_id -> {topic, intent, question}


async def fetch_islamic(path: str, params: dict | None = None,
                        cache_hours: float = 24) -> dict | None:
    """One islamic.app call, cached like Quran responses."""
    url = f"{islamic_mod.ISLAMIC_API_BASE}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    if cache_hours > 0:
        cache = load_quran_cache()
        cached = logic.quran_cache_get(cache, url, cache_hours, now_iso())
        if cached is not None:
            return cached
    payload = await fetch_json(url, timeout=SETTINGS.http_timeout,
                               retries=SETTINGS.http_retries)
    if payload is None:
        METRICS.api_failure("islamic.app")
        return None
    if cache_hours > 0:
        cache = load_quran_cache()
        logic.quran_cache_put(cache, url, payload, now_iso())
        save_quran_cache(cache)
    return payload


def sunnahsource_api_key() -> str:
    """SunnahSource key from env. SUNNAH_API_KEY kept as alias
    (that is the name Jiah was told to set in Railway)."""
    return (os.environ.get("SUNNAHSOURCE_API_KEY", "").strip()
            or os.environ.get("SUNNAH_API_KEY", "").strip())


def sunnahsource_base_url() -> str:
    base = os.environ.get("SUNNAHSOURCE_BASE_URL", "").strip() \
        or islamic_mod.SUNNAHSOURCE_API_BASE
    return base if base.endswith("/") else base + "/"


def _fetch_sunnahsource_sync(params: dict, key: str):
    """One hadith.php call. Key in X-API-Key header only, never
    in the URL (logs). Endpoint confirmed live: hadith.php
    returns 401 JSON without/with a bad key; action names are
    not in the public docs, so callers try the documented
    .php?action= pattern variants and fall back cleanly."""
    url = sunnahsource_base_url() + "hadith.php?" \
        + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url, headers={"X-API-Key": key,
                      "Accept": "application/json"})
    try:
        with urllib.request.urlopen(
                request, timeout=SETTINGS.http_timeout) as response:
            return json.loads(response.read().decode("utf-8", "replace"))
    except Exception:
        return None


async def _sunnahsource_call(variants: list):
    key = sunnahsource_api_key()
    if not key:
        return None
    for params in variants:
        payload = await asyncio.to_thread(
            _fetch_sunnahsource_sync, params, key)
        if payload is not None:
            return payload
    METRICS.api_failure("sunnahsource.org")
    return None


async def fetch_sunnahsource_hadith(collection: str, number: str):
    """Optional SunnahSource single-hadith lookup. No key in
    env = no call; any failure = None and islamic.app serves."""
    if not sunnahsource_api_key():
        return None
    base_params = {"collection": collection, "number": number,
                   "hadith_number": number, "lang": "en"}
    variants = [dict(base_params, action=action)
                for action in ("hadith", "get", "single")]
    variants.append(base_params)
    for params in variants:
        payload = await _sunnahsource_call([params])
        parsed = islamic_mod.parse_sunnahsource_hadith(
            payload, collection, number) if payload else None
        if parsed:
            return parsed
    return None


# Old name kept for existing callers/tests.
async def fetch_sunnah_hadith(collection: str, number: str):
    return await fetch_sunnahsource_hadith(collection, number)


async def fetch_sunnahsource_search(words: str, limit: int = 3) -> list:
    if not sunnahsource_api_key():
        return []
    base_params = {"q": words, "query": words, "keyword": words,
                   "limit": limit, "lang": "en"}
    for params in (dict(base_params, action="search"), base_params):
        payload = await _sunnahsource_call([params])
        results = islamic_mod.parse_sunnahsource_list(payload) \
            if payload else []
        if results:
            return results[:limit]
    return []


async def fetch_sunnahsource_random(collection: str | None = None):
    if not sunnahsource_api_key():
        return None
    params = {"action": "random", "lang": "en"}
    if collection:
        params["collection"] = collection
    payload = await _sunnahsource_call([params])
    parsed = islamic_mod.parse_sunnahsource_hadith(payload) \
        if payload else None
    if parsed and collection and parsed["collection"] \
            and parsed["collection"] != collection:
        return None
    return parsed


async def hadith_random_data(collection: str | None = None):
    if collection:
        slug = islamic_mod.collection_slug(collection)
        if slug is None:
            return None, ("No collection by that name. Try bukhari, "
                          "muslim, tirmidhi, abudawud, nasai, ibnmajah, "
                          "malik, riyad, nawawi.")
        sourced = await fetch_sunnahsource_random(slug)
        if sourced:
            return islamic_mod.format_hadith(sourced)
        payload = await fetch_islamic(
            "/hadith/search",
            {"q": "Allah", "collection": slug, "limit": 20},
            cache_hours=0)
        results = islamic_mod.parse_hadith_search(payload) if payload else []
        results = [h for h in results if h["collection"] == slug]
        if not results:
            return None, ISLAMIC_NOT_ANSWERING
        return islamic_mod.format_hadith(random.choice(results))
    sourced = await fetch_sunnahsource_random()
    if sourced:
        return islamic_mod.format_hadith(sourced)
    payload = await fetch_islamic("/hadith/random", cache_hours=0)
    hadith = islamic_mod.parse_hadith_payload(payload) if payload else None
    if hadith is None:
        return None, ISLAMIC_NOT_ANSWERING
    return islamic_mod.format_hadith(hadith)


async def hadith_search_data(words: str):
    words = (words or "").strip()
    if not words:
        return None, "Tell me what to search for, e.g. patience."
    results = await fetch_sunnahsource_search(words, limit=3)
    if not results:
        payload = await fetch_islamic(
            "/hadith/search", {"q": words, "limit": 3}, cache_hours=24)
        if payload is None:
            return None, ISLAMIC_NOT_ANSWERING
        results = islamic_mod.parse_hadith_search(payload)
    if not results:
        return f"Hadith: {words}", "No hadith found for that. Try another word."
    parts = []
    for hadith in results:
        title, body = islamic_mod.format_hadith(hadith, limit=900)
        parts.append(f"**{title}**\n{body}")
    return f"Hadith: {words}", "\n\n".join(parts)


async def hadith_get_data(collection: str, number: str):
    slug = islamic_mod.collection_slug(collection)
    if slug is None:
        return None, ("No collection by that name. Try bukhari, muslim, "
                      "tirmidhi, abudawud, nasai, ibnmajah, malik, "
                      "riyad, nawawi.")
    number = str(number or "").strip()
    if not number.isdigit():
        return None, "Give a hadith number, e.g. /hadith get bukhari 1."
    hadith = await fetch_sunnah_hadith(slug, number)
    if hadith is None:
        # islamic.app keys hadith by book + number; search the
        # collection and match the number exactly.
        payload = await fetch_islamic(
            "/hadith/search",
            {"q": number, "collection": slug, "limit": 20},
            cache_hours=24 * 7)
        results = islamic_mod.parse_hadith_search(payload) if payload else []
        hadith = next(
            (h for h in results
             if h["collection"] == slug and h["number"] == number), None)
        if hadith is None and slug in ("bukhari", "muslim"):
            # Book 1 covers the famous early numbers directly.
            payload = await fetch_islamic(
                f"/hadith/collections/{slug}/books/1/hadiths/{number}",
                cache_hours=24 * 30)
            hadith = islamic_mod.parse_hadith_payload(payload) if payload else None
    if hadith is None:
        return None, (f"Couldn't find {islamic_mod.HADITH_COLLECTIONS[slug]} "
                      f"{number}. Check the number, or search by words "
                      "with /hadith search.")
    return islamic_mod.format_hadith(hadith)


async def dua_data(occasion: str | None = None):
    occasion = (occasion or "").strip().lower()
    if not occasion:
        payload = await fetch_islamic("/dhikr/random", cache_hours=0)
        dua = islamic_mod.parse_dua_payload(payload) if payload else None
        if dua is None:
            return None, ISLAMIC_NOT_ANSWERING
        return islamic_mod.format_dua(dua)
    shortcut = occasion.replace(" ", "-")
    if shortcut in islamic_mod.DHIKR_SHORTCUTS:
        payload = await fetch_islamic(f"/dhikr/{shortcut}", cache_hours=24 * 7)
        duas = islamic_mod.parse_dua_list(payload) if payload else []
        if not duas:
            return None, ISLAMIC_NOT_ANSWERING
        title, body = islamic_mod.format_dua(duas[0])
        if len(duas) > 1:
            body += (f"\n\n{len(duas)} duas in {occasion} adhkar — "
                     "the daily post in #deen carries them, or ask "
                     "again for another occasion.")
        return title, body
    payload = await fetch_islamic("/dhikr", cache_hours=24 * 7)
    categories = islamic_mod.parse_dhikr_categories(payload) if payload else []
    match = islamic_mod.match_dhikr_category(categories, occasion)
    if match is None:
        return None, ("No dua category for that. Try morning, evening, "
                      "anxiety, travel, food, before sleep, waking up, "
                      "protection, forgiveness.")
    payload = await fetch_islamic(
        f"/dhikr/{match['number']}", cache_hours=24 * 7)
    duas = islamic_mod.parse_dua_list(payload) if payload else []
    if not duas:
        return None, ISLAMIC_NOT_ANSWERING
    return islamic_mod.format_dua(random.choice(duas))


async def quran_topic_data(theme: str, state: dict):
    theme = (theme or "").strip()
    if not theme:
        return None, "Give a theme, e.g. /quran topic patience."
    payload = await fetch_islamic(
        "/topics/search", {"q": theme}, cache_hours=24 * 7)
    if payload is None:
        return None, ISLAMIC_NOT_ANSWERING
    topics = islamic_mod.parse_topic_search(payload)
    if not topics:
        return f"Topic: {theme}", "No topic found for that. Try another word."
    payload = await fetch_islamic(
        f"/topics/{topics[0]['slug']}", {"per_page": 5},
        cache_hours=24 * 7)
    topic = islamic_mod.parse_topic(payload) if payload else None
    if topic is None or not topic["ayahs"]:
        return None, ISLAMIC_NOT_ANSWERING
    tid = state.get("translation_id", 20)
    parts = []
    if topic.get("description"):
        parts.append(topic["description"])
    for ayah in topic["ayahs"][:5]:
        verse_payload = await fetch_quran(
            f"/verses/by_key/{ayah['key']}",
            {"translations": tid, "fields": "text_uthmani"},
            cache_hours=24 * 30)
        verse = logic.parse_quran_verse(verse_payload, tid) \
            if verse_payload else None
        lines = [f"[{ayah['key']}]({logic.quran_verse_url(ayah['key'])})"]
        arabic = (verse or {}).get("arabic") or ayah["arabic"]
        if arabic:
            lines.append(arabic)
        if verse and verse.get("translation"):
            lines.append(
                f"{verse['translation']} — "
                f"{logic.QURAN_TRANSLATIONS_EN.get(tid, 'translation')}")
        parts.append("\n".join(lines))
    total = topic.get("total")
    if total:
        parts.append(f"{total} ayahs on this theme · source: islamic.app topics")
    return f"Topic: {topic['name']}", "\n\n".join(parts)


ASK_FILE = DATA_DIR / "ask.json"


def _ask_state() -> dict:
    state = load_json(ASK_FILE, {"users": {}})
    state.setdefault("users", {})
    return state


def _ask_remember(user_id: int, topic: str, intent: str,
                  question: str, key: str | None) -> None:
    """Persisted multi-turn memory (survives redeploy): last
    topic + a short history per person."""
    try:
        state = _ask_state()
        record = state["users"].setdefault(str(user_id), {})
        record["topic"] = topic
        record["intent"] = intent
        record["question"] = question
        record["key"] = key
        history = record.setdefault("history", [])
        history.append({"question": question, "topic": topic,
                        "key": key, "at": now_iso()})
        record["history"] = history[-12:]
        save_json(ASK_FILE, state)
        ASK_MEMORY[user_id] = record
    except Exception:
        logger.exception("ask: could not save memory")


def _ask_memory(user_id: int) -> dict | None:
    if user_id in ASK_MEMORY:
        return ASK_MEMORY[user_id]
    record = _ask_state()["users"].get(str(user_id))
    if record:
        ASK_MEMORY[user_id] = record
    return record


async def _ask_retrieve(question: str, entry: dict | None,
                        intent: str, tid: int) -> dict:
    """Multi-formulation retrieval: Quran topics + word search,
    hadith across collections, duas when asked, tafsir for the
    top ayah on deep/verse questions. Ranked and filtered by
    relevance before composing."""
    evidence = {"ayahs": [], "hadith": [], "duas": [], "tafsir": []}
    queries = ask_mod.search_queries(question, entry)
    # The pack's own cited evidence first — fetched live, always
    # on-topic, ranked above loose search matches.
    for citation in (entry or {}).get("citations") or []:
        match = re.match(r"Quran (\d+):(\d+)(?:-(\d+))?$", citation)
        if match and len(evidence["ayahs"]) < 3:
            key = f"{match.group(1)}:{match.group(2)}"
            try:
                payload = await fetch_quran(
                    f"/verses/by_key/{key}",
                    {"translations": tid, "fields": "text_uthmani"},
                    cache_hours=24 * 30)
                verse = logic.parse_quran_verse(payload, tid) \
                    if payload else None
                if verse and verse.get("translation"):
                    evidence["ayahs"].append({
                        "key": key, "arabic": verse.get("arabic", ""),
                        "translation": verse["translation"],
                        "cited": True})
            except Exception:
                logger.exception("ask: cited verse fetch failed")
            continue
        match = re.match(r"(.+?) (\d+)$", citation)
        if match and len(evidence["hadith"]) < 2:
            slug = islamic_mod.collection_slug(match.group(1))
            if slug:
                try:
                    found = await fetch_sunnah_hadith(
                        slug, match.group(2))
                    if found is None:
                        payload = await fetch_islamic(
                            "/hadith/search",
                            {"q": (entry or {}).get("search")
                             or match.group(2),
                             "collection": slug, "limit": 20},
                            cache_hours=24 * 7)
                        found = next(
                            (h for h in (
                                islamic_mod.parse_hadith_search(
                                    payload) if payload else [])
                             if h["collection"] == slug
                             and h["number"] == match.group(2)),
                            None)
                    if found:
                        found = dict(found, cited=True)
                        evidence["hadith"].append(found)
                except Exception:
                    logger.exception("ask: cited hadith fetch failed")
    # Quran: topic ayahs for the best query, then word search
    # across formulations until we have enough.
    try:
        for query in queries[:2]:
            if len(evidence["ayahs"]) >= 4:
                break
            payload = await fetch_islamic(
                "/topics/search", {"q": query}, cache_hours=24 * 7)
            topics = islamic_mod.parse_topic_search(payload) \
                if payload else []
            if topics:
                payload = await fetch_islamic(
                    f"/topics/{topics[0]['slug']}", {"per_page": 4},
                    cache_hours=24 * 7)
                found = islamic_mod.parse_topic(payload) if payload else None
                for ayah in (found or {}).get("ayahs", [])[:4]:
                    if any(a["key"] == ayah["key"]
                           for a in evidence["ayahs"]):
                        continue
                    verse_payload = await fetch_quran(
                        f"/verses/by_key/{ayah['key']}",
                        {"translations": tid, "fields": "text_uthmani"},
                        cache_hours=24 * 30)
                    verse = logic.parse_quran_verse(verse_payload, tid) \
                        if verse_payload else None
                    evidence["ayahs"].append({
                        "key": ayah["key"],
                        "arabic": (verse or {}).get("arabic")
                        or ayah["arabic"],
                        "translation": (verse or {}).get("translation", ""),
                    })
        for query in queries:
            if len(evidence["ayahs"]) >= 4:
                break
            payload = await fetch_quran(
                "/search", {"q": query, "size": 4}, cache_hours=24)
            results, _total = logic.parse_quran_search(payload) \
                if payload else ([], 0)
            for item in results:
                if item.get("translation") and not any(
                        a["key"] == item["key"]
                        for a in evidence["ayahs"]):
                    evidence["ayahs"].append(item)
    except Exception:
        logger.exception("ask: quran retrieval failed")
    # Hadith across formulations; ranking puts sahih first.
    try:
        for query in queries[:2]:
            if len(evidence["hadith"]) >= 5:
                break
            payload = await fetch_islamic(
                "/hadith/search", {"q": query, "limit": 4},
                cache_hours=24)
            for item in (islamic_mod.parse_hadith_search(payload)
                         if payload else []):
                if not any(h["collection_name"] == item["collection_name"]
                           and h["number"] == item["number"]
                           for h in evidence["hadith"]):
                    evidence["hadith"].append(item)
    except Exception:
        logger.exception("ask: hadith retrieval failed")
    if intent == "dua":
        try:
            title, body = await dua_data(
                ask_mod.extract_topic(question, entry))
            if title:
                evidence["duas"].append(
                    {"category": title, "translation": body})
        except Exception:
            logger.exception("ask: dua retrieval failed")
    evidence = ask_mod.rank_evidence(evidence, question, entry)
    # Tafsir for the strongest ayah on deep/verse/misconception
    # questions, from the same verified Quran.com endpoint the
    # /quran tafsir command uses.
    if intent in ("verse", "misconception") or ask_mod.is_deep(
            question, intent):
        if evidence["ayahs"]:
            key = evidence["ayahs"][0]["key"]
            try:
                payload = await fetch_quran(
                    f"/verses/by_key/{key}",
                    {"translations": tid, "tafsirs": 169,
                     "fields": "text_uthmani"},
                    cache_hours=24 * 30)
                text = logic.parse_quran_tafsir(payload, 169) \
                    if payload else None
                if text:
                    name = logic.QURAN_TAFSIRS.get(
                        169, ("Tafsir Ibn Kathir", ""))[0]
                    evidence["tafsir"].append(
                        {"key": key, "name": name, "text": text})
            except Exception:
                logger.exception("ask: tafsir retrieval failed")
    return evidence


async def _ask_one(user_id: int, question: str,
                   memory: dict | None) -> tuple[str, str, str | None]:
    """Answer one (sub-)question. Returns (body, topic, pack key)."""
    intent = ask_mod.classify(question)
    if intent == "bait":
        return ask_mod.compose(question, intent, None, {}), "", None
    followup = ask_mod.resolve_followup(question, memory)
    key, entry = ask_mod.pack_entry(question)
    if entry is None and followup is not None:
        key, entry = ask_mod.pack_entry(followup.get("question", ""))
        if entry is None and followup.get("key"):
            key = followup["key"]
            entry = ask_mod.KNOWLEDGE.get(key)
    deep = ask_mod.is_deep(question, intent) or \
        ask_mod.wants_more_detail(question)
    state = load_quran()
    tid = state.get("translation_id", 20)
    evidence = await _ask_retrieve(question, entry, intent, tid)
    if intent == "dua" and entry is None and evidence["duas"]:
        entry = {"answer": "Here is a dua for that, from "
                           "Hisn al-Muslim:", "citations": []}
    topic = ask_mod.extract_topic(question, entry)
    if followup is not None and not entry:
        topic = followup.get("topic", topic)
    body = ask_mod.compose(question, intent, entry, evidence, deep=deep)
    return body, topic, key


async def ask_answer(user_id: int, question: str) -> str:
    """Keepsake's own Islam engine: 200+ entry cited knowledge
    pack + multi-formulation retrieval with relevance ranking +
    persisted follow-ups. No AI providers. Compound questions
    are split and each part answered; comparisons answer both
    sides."""
    question = (question or "").strip()
    if not question:
        return ("Ask me something — for example \"what does Islam say "
                "about patience\", \"hadith about intentions\", or "
                "\"dua for anxiety\".")
    memory = _ask_memory(user_id)
    intent = ask_mod.classify(question)
    if intent == "comparison":
        entries = ask_mod.pack_entries(question, limit=2)
        if len(entries) >= 2:
            parts = []
            for key, entry in entries:
                body, _topic, _key = await _ask_one(
                    user_id, key, memory)
                parts.append(f"**{key}**\n{body}")
            _ask_remember(user_id, entries[0][0], intent, question,
                          entries[0][0])
            return "\n\n—\n\n".join(parts)[:3900]
    parts = ask_mod.split_compound(question)
    if len(parts) > 1:
        answers, last_topic, last_key = [], "", None
        for part in parts[:3]:
            body, topic, key = await _ask_one(user_id, part, memory)
            answers.append(body)
            last_topic, last_key = topic or last_topic, key or last_key
        _ask_remember(user_id, last_topic, intent, question, last_key)
        return "\n\n—\n\n".join(answers)[:3900]
    body, topic, key = await _ask_one(user_id, question, memory)
    _ask_remember(user_id, topic, intent, question, key)
    return body



hadith_group = app_commands.Group(
    name="hadith", description="Hadith: random, search, or by number")


@hadith_group.command(name="random", description="A random hadith")
@app_commands.describe(collection="Optional, e.g. bukhari")
async def hadith_random_slash(interaction: discord.Interaction,
                              collection: str | None = None):
    await interaction.response.defer()
    title, body = await hadith_random_data(collection)
    await interaction.followup.send(
        embed=keepsake_embed(title, body) if title else message_embed(body))


@hadith_group.command(name="search", description="Search hadith by words")
@app_commands.describe(words="Words to search, e.g. patience")
async def hadith_search_slash(interaction: discord.Interaction, words: str):
    await interaction.response.defer()
    title, body = await hadith_search_data(words)
    await interaction.followup.send(
        embed=keepsake_embed(title, body) if title else message_embed(body))


@hadith_group.command(name="get", description="A hadith by collection and number")
@app_commands.describe(collection="e.g. bukhari, muslim, tirmidhi",
                       number="Hadith number")
async def hadith_get_slash(interaction: discord.Interaction,
                           collection: str, number: str):
    await interaction.response.defer()
    title, body = await hadith_get_data(collection, number)
    await interaction.followup.send(
        embed=keepsake_embed(title, body) if title else message_embed(body))


@dua_group.command(name="find", description="A dua for an occasion, from Hisn al-Muslim")
@app_commands.describe(occasion="e.g. morning, evening, anxiety, travel — blank for random")
async def dua_find_slash(interaction: discord.Interaction,
                         occasion: str | None = None):
    await interaction.response.defer()
    title, body = await dua_data(occasion)
    await interaction.followup.send(
        embed=keepsake_embed(title, body) if title else message_embed(body))


@bot.tree.command(name="ask", description="Ask about Islam — answered with sources")
@app_commands.describe(question="Your question")
async def ask_slash(interaction: discord.Interaction, question: str):
    await interaction.response.defer()
    body = await ask_answer(interaction.user.id, question)
    await interaction.followup.send(embed=keepsake_embed("ask", body))


@bot.command(name="hadith")
async def hadith_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "random":
        title, body = await hadith_random_data(
            " ".join(args[1:]) or None)
    elif args[0].lower() == "search":
        title, body = await hadith_search_data(" ".join(args[1:]))
    elif len(args) >= 2:
        title, body = await hadith_get_data(" ".join(args[:-1]), args[-1])
    else:
        title, body = None, ("Use ,hadith random, ,hadith search "
                             "<words>, or ,hadith bukhari 1.")
    await ctx.send(embed=keepsake_embed(title, body) if title
                   else message_embed(body))


@bot.command(name="adhkar")
async def adhkar_prefix(ctx: commands.Context, *, occasion: str = ""):
    title, body = await dua_data(occasion or None)
    await ctx.send(embed=keepsake_embed(title, body) if title
                   else message_embed(body))


@bot.command(name="ask")
async def ask_prefix(ctx: commands.Context, *, question: str = ""):
    body = await ask_answer(ctx.author.id, question)
    await ctx.send(embed=keepsake_embed("ask", body))


async def daily_hadith_post(guild, state: dict, day_key: str) -> bool:
    channel = deen_channel(guild)
    if channel is None:
        return False
    payload = await fetch_islamic("/hadith/today", cache_hours=0)
    hadith = islamic_mod.parse_hadith_payload(payload) if payload else None
    if hadith is None:
        payload = await fetch_islamic("/hadith/random", cache_hours=0)
        hadith = islamic_mod.parse_hadith_payload(payload) if payload else None
    if hadith is None:
        return False  # honest failure: retry later, never invent
    if not v103_mod.claim_once(state, "hadith", day_key, now_iso()):
        return True
    save_v103(state)
    title, body = islamic_mod.format_hadith(hadith)
    await _send_channel(
        channel, keepsake_embed(f"hadith of the day — {title}", body))
    return True


async def daily_adhkar_post(guild, state: dict, kind: str,
                            day_key: str) -> bool:
    channel = deen_channel(guild)
    if channel is None:
        return False
    shortcut = "morning" if kind == "adhkar-morning" else "evening"
    payload = await fetch_islamic(f"/dhikr/{shortcut}", cache_hours=24 * 7)
    duas = islamic_mod.parse_dua_list(payload) if payload else []
    if not duas:
        return False
    if not v103_mod.claim_once(state, kind, day_key, now_iso()):
        return True
    save_v103(state)
    parts = []
    for dua in duas[:5]:
        _title, body = islamic_mod.format_dua(dua, limit=700)
        parts.append(body)
    body = "\n\n—\n\n".join(parts)
    if len(duas) > 5:
        body += (f"\n\n{len(duas)} duas in the full {shortcut} adhkar — "
                 f"/dua {shortcut} starts them.")
    body = logic.truncate_text(body, 3900)
    await _send_channel(
        channel, keepsake_embed(f"{shortcut} adhkar", body))
    return True


bot.tree.add_command(hadith_group)


async def v103_check_once(now_utc: datetime | None = None) -> None:
    """Supervised minute loop body: countdowns, daily quran,
    daily memory, adhan morning posts, weekly backup DM, evening
    check-ins, goal backfill/finalise. Every post is claimed in
    saved state before sending, so restarts never duplicate."""
    now_utc = now_utc or datetime.now(timezone.utc)
    if v103_check_once._lock.locked():
        return
    async with v103_check_once._lock:
        for guild in list(bot.guilds):
            try:
                await _v103_guild_once(guild, now_utc)
            except Exception:
                logger.exception("Daily posts check failed")


v103_check_once._lock = asyncio.Lock()


async def _v103_guild_once(guild, now_utc: datetime) -> None:
    state = load_v103()
    tz_name = primary_tz_name(guild)
    today = v103_mod.local_now(now_utc, tz_name).date()

    # Goals: backfill missed days, finalise finished timelines,
    # keep boards current (also migrates nikah prep board in).
    ensure_nikahprep_board(guild)
    goals_state = load_goals()
    goals_changed = False
    for goal in goals_state["goals"]:
        if goal.get("status") != "active":
            continue
        filled = goals_mod.backfill_missed(goal, today)
        finished = goals_mod.refresh_status(goal, today)
        if filled or finished or not (goal.get("board") or {}).get("message_id"):
            goals_changed = True
            save_goals(goals_state)
            await update_goal_board(guild, goal)
            goals_state = load_goals()
    if goals_changed:
        save_goals(goals_state)

    # Countdowns.
    day_key = v103_mod.daily_due(state, "countdowns", now_utc, tz_name)
    if day_key:
        body, ping = v103_mod.countdown_text(load_anniversaries(), today)
        channel = countdowns_channel(guild)
        if body and channel is not None:
            if v103_mod.claim_once(state, "countdowns", day_key, now_iso()):
                save_v103(state)
                content = None
                if ping:
                    content = " ".join(f"<@{uid}>" for uid in human_member_ids(guild))
                await _send_channel(
                    channel, keepsake_embed("countdowns", body), content=content)

    # Daily quran + recitation.
    day_key = v103_mod.daily_due(state, "quran", now_utc, tz_name)
    if day_key and v103_mod.attempt_due(state, "quran", now_utc):
        if not await daily_quran_post(guild, state, day_key):
            v103_mod.mark_attempt(state, "quran", now_utc.isoformat())
            save_v103(state)

    # Hadith of the day + morning/evening adhkar in #deen.
    for kind, poster in (("hadith", daily_hadith_post),
                         ("adhkar-morning", daily_adhkar_post),
                         ("adhkar-evening", daily_adhkar_post)):
        day_key = v103_mod.daily_due(state, kind, now_utc, tz_name)
        if day_key and v103_mod.attempt_due(state, kind, now_utc):
            if kind == "hadith":
                ok = await poster(guild, state, day_key)
            else:
                ok = await poster(guild, state, kind, day_key)
            if not ok:
                v103_mod.mark_attempt(state, kind, now_utc.isoformat())
                save_v103(state)

    # Daily memory (on this day).
    day_key = v103_mod.daily_due(state, "daily-memory", now_utc, tz_name)
    if day_key:
        channel_id = state["daily_memory"].get("channel_id") \
            or SETTINGS.daily_memory_channel_id
        channel = guild.get_channel(int(channel_id)) if channel_id else None
        if channel is not None and v103_mod.claim_once(
                state, "daily-memory", day_key, now_iso()):
            save_v103(state)
            found = await asyncio.to_thread(
                lambda: records_mod.on_this_day(
                    all_records_fresh(), day_key))
            anniversaries = [d for d in load_anniversaries()
                             if (d.get("date") or "")[5:10] == day_key[5:10]]
            if found or anniversaries:
                lines = []
                for entry in anniversaries:
                    lines.append(f"{entry.get('label')} · "
                                 f"{v103_mod.human_date(entry.get('date'))}")
                tags = STORE.tags_by_key()
                for record in found[:5]:
                    lines.append(records_mod.format_result_line(
                        {"record": record, "reasons": ["on this day"]},
                        tags.get(record["dedupe_key"])))
                photo = next((r for r in found if r.get("url")), None)
                embed = keepsake_embed("on this day", "\n\n".join(lines)[:3900])
                if photo:
                    refreshed = await refresh_entries([photo])
                    if refreshed and refreshed[0].get("url"):
                        embed.set_image(url=refreshed[0]["url"])
                await _send_channel(channel, embed)

    # Adhan morning post, per person in their own timezone.
    if state["posts"]["adhan"]["enabled"]:
        await adhan_morning_posts(guild, state, now_utc)

    # Weekly backup DM to the owner.
    week = v103_mod.weekly_backup_due(state, now_utc, tz_name)
    if week:
        owner, _second = v103_mod.lock_pair(state)
        owner_id = owner or guild.owner_id
        if owner_id:
            state["weekly_backup"]["last_week"] = week
            save_v103(state)
            path = await asyncio.to_thread(create_full_backup, "weekly")
            user = bot.get_user(int(owner_id))
            if user is None:
                try:
                    user = await bot.fetch_user(int(owner_id))
                except Exception:
                    user = None
            if user is not None:
                try:
                    if path.stat().st_size <= 8 * 1024 * 1024:
                        await user.send(
                            embed=keepsake_embed(
                                "backup", "this week's backup, attached"),
                            file=discord.File(str(path), filename=path.name))
                    else:
                        await user.send(embed=keepsake_embed(
                            "backup",
                            "this week's backup is saved, but too large "
                            "to attach here — /backup full in the server"))
                except Exception:
                    pass

    # Evening check-ins, one DM each.
    for uid in human_member_ids(guild):
        await send_checkin(guild, int(uid), now_utc)


async def adhan_morning_posts(guild, state: dict, now_utc: datetime) -> None:
    channel = adhan_channel(guild)
    if channel is None:
        return
    settings = load_adhan()
    for user in list((settings.get("users") or {}).values()):
        if not user.get("enabled"):
            continue
        tz_name = user.get("tz")
        local = v103_mod.local_now(now_utc, tz_name)
        due_at = v103_mod.parse_time(state["posts"]["adhan"]["time"])
        if due_at is None or local.time() < due_at:
            continue
        day_key = f"{user['user_id']}:{local.date().isoformat()}"
        if v103_mod.already_claimed(state, "adhan-morning", day_key):
            continue
        if not v103_mod.attempt_due(state, f"adhan-morning:{user['user_id']}",
                                    now_utc):
            continue
        entry = await ensure_adhan_cache(settings, user)
        if entry is None:
            v103_mod.mark_attempt(state, f"adhan-morning:{user['user_id']}",
                                  now_utc.isoformat())
            save_v103(state)
            continue
        if not v103_mod.claim_once(state, "adhan-morning", day_key, now_iso()):
            continue
        save_v103(state)
        body = logic.format_adhan_day(user, entry["timings"])
        await _send_channel(
            channel,
            keepsake_embed(f"prayer times · {user.get('city', '')}", body),
            content=f"<@{user['user_id']}>")



# ---------------------------------------------------------------- background tasks

@tasks.loop(minutes=1)
async def v103_loop() -> None:
    await v103_check_once()


@v103_loop.before_loop
async def _before_v103_loop():
    await bot.wait_until_ready()


@v103_loop.error
async def _v103_loop_error(error: Exception) -> None:
    logger.exception("Daily posts loop error (loop keeps running): %s", error)


@tasks.loop(hours=24)
async def backup_loop() -> None:
    if not SETTINGS.backup_daily:
        return
    try:
        path = await asyncio.to_thread(create_full_backup, "daily")
        logger.info("Daily backup saved: %s", path.name)
        if SETTINGS.backup_dm_owner:
            for owner_id in sorted(SETTINGS.owner_ids):
                user = bot.get_user(owner_id)
                if user is not None and path.stat().st_size <= 8 * 1024 * 1024:
                    try:
                        await user.send(
                            embed=keepsake_embed("backup", path.name),
                            file=discord.File(str(path), filename=path.name))
                    except discord.DiscordException:
                        pass
    except Exception:
        logger.exception("Daily backup failed")


@backup_loop.before_loop
async def _before_backup_loop():
    await bot.wait_until_ready()


@tasks.loop(hours=24)
async def daily_memory_loop() -> None:
    # Replaced by v103_loop (exactly-once, /daily toggle). Kept as
    # a no-op so health reporting stays stable.
    return


@daily_memory_loop.before_loop
async def _before_daily_memory_loop():
    await bot.wait_until_ready()


@tasks.loop(seconds=30)
async def reminder_loop() -> None:
    """Fire due reminders exactly once: state is advanced and
    saved before sending, so a restart cannot re-fire them."""
    try:
        state = load_reminders()
        due = reminders_mod.due_reminders(state, datetime.now(timezone.utc))
        if not due:
            return
        save_reminders(state)
        for reminder in due:
            channel = bot.get_channel(reminder.get("channel_id") or 0)
            if channel is None:
                logger.warning("Reminder %s channel gone; dropped after firing",
                               reminder.get("id"))
                continue
            mentions = " ".join(f"<@{uid}>" for uid in reminder.get("target_ids") or [])
            try:
                await channel.send(
                    content=mentions or None,
                    embed=keepsake_embed(
                        "Reminder", reminder.get("text") or ""),
                    allowed_mentions=discord.AllowedMentions(
                        users=True, everyone=False, roles=False))
            except discord.DiscordException:
                logger.exception("Reminder %s send failed", reminder.get("id"))
    except Exception:
        logger.exception("Reminder loop failed")


@reminder_loop.before_loop
async def _before_reminder_loop():
    await bot.wait_until_ready()


@reminder_loop.error
async def _reminder_loop_error(error: Exception) -> None:
    logger.exception("Reminder loop error (loop keeps running): %s", error)
    METRICS.api_failure("reminder-loop")


@tasks.loop(hours=1)
async def metrics_loop() -> None:
    """Periodic bounded metrics snapshot under DATA_DIR/metrics/."""
    try:
        await asyncio.to_thread(METRICS.write_snapshot, DATA_DIR)
    except Exception:
        logger.exception("Metrics snapshot failed")


@metrics_loop.before_loop
async def _before_metrics_loop():
    await bot.wait_until_ready()


@tasks.loop(seconds=30)
async def loop_lag_loop() -> None:
    started = _time.monotonic()
    await asyncio.sleep(0)
    METRICS.loop_lag(_time.monotonic() - started)


@adhan_loop.error
async def _adhan_loop_error(error: Exception) -> None:
    logger.exception("Adhan loop error (loop keeps running): %s", error)
    METRICS.api_failure("adhan-loop")


# ---------------------------------------------------------------- main

def _install_signal_handlers() -> None:
    """Railway sends SIGTERM on redeploy: close cleanly so the DB
    WAL checkpoints and no write is cut in half."""
    import signal

    def _handle(signum, _frame):
        logger.info("Received signal %s; shutting down cleanly.", signum)
        try:
            STORE.close()
        finally:
            raise SystemExit(0)

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, _handle)
        except (ValueError, OSError):
            pass


if __name__ == "__main__":
    if not TOKEN:
        logger.error(
            "DISCORD_TOKEN is not set. On Railway: service -> Variables -> "
            "add DISCORD_TOKEN, and mount a Volume at /data with "
            "DATA_DIR=/data. Keepsake cannot start without the token.")
        raise SystemExit(2)
    _install_signal_handlers()
    logger.info("Keepsake v%s starting (env=%s, auth=%s, db=%s, data=%s)",
                KEEPSAKE_VERSION, SETTINGS.environment, SETTINGS.auth_mode,
                "sqlite" if STORE.db_ok else "json-only", DATA_DIR)
    bot.run(TOKEN)

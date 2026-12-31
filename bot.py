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
  18. Dua List — a shared list of duas in #dua-list, mark them answered.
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
"Our Memories" with #memories, #journal, #letters and #love-notes, reusing any
that already exist. No channel IDs or config to fill in by hand.

Run: python bot.py   (needs DISCORD_TOKEN in the environment)
"""

from __future__ import annotations

import asyncio
import ctypes.util
import io
import json
import os
import shutil
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

import logic
from keepsake import __version__ as KEEPSAKE_VERSION
from keepsake import backup as backup_mod
from keepsake import crypto as crypto_mod
from keepsake import onboarding as onboarding_mod
from keepsake import reminders as reminders_mod
from keepsake import health as health_mod
from keepsake import records as records_mod
from keepsake.auth import AuthPolicy, RateLimiter
from keepsake.config import load_settings
from keepsake.httpclient import fetch_json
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
    logger.warning(
        "KEEPSAKE_USER_IDS/KEEPSAKE_OWNER_IDS not set: running in open "
        "private-server mode (anyone in the server can use Keepsake; "
        "backup/restore/health require the server owner).")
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
    "channels": CHANNELS_FILE,
}
_FILE_TO_STORE = {str(path): name for name, path in STORE_FILES.items()}

CRYPTO = crypto_mod.SealedCrypto(SETTINGS.encryption_key)
if CRYPTO.status == "disabled":
    logger.warning(
        "Encryption at rest is OFF: sealed letters/duas are access-"
        "controlled plaintext. Set KEEPSAKE_ENCRYPTION_KEY to encrypt "
        "them (see README; losing the key loses the letters).")
elif not CRYPTO.enabled:
    logger.error("Encryption key problem: %s. Sealed features are "
                 "blocked until this is fixed; the rest of Keepsake runs.",
                 CRYPTO.detail)
STORE = Store(DATA_DIR, enabled=SETTINGS.db_enabled, crypto=CRYPTO)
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
CHANNEL_NAMES = {
    "memories": "memories",
    "journal": "journal",
    "letters": "letters",
    "lovenotes": "love-notes",
    "futurehome": "future-home",
    "pets": "pets",
    "duas": "dua-list",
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


# ---------------------------------------------------------------- setup

def find_channel(guild: discord.Guild, name: str) -> discord.TextChannel | None:
    for channel in guild.text_channels:
        if channel.name.lower() == name.lower():
            return channel
    return None


def find_category(guild: discord.Guild, name: str) -> discord.CategoryChannel | None:
    for category in guild.categories:
        if category.name.lower() == name.lower():
            return category
    return None


async def do_setup(guild: discord.Guild) -> dict:
    """Create (or reuse) the category + 6 channels. Idempotent.

    Returns {"category": ..., "channels": {"memories": ..., ...},
             "created": [names created this run]}.
    """
    category = find_category(guild, CATEGORY_NAME)
    if category is None:
        category = await guild.create_category(CATEGORY_NAME)
    channels: dict[str, discord.TextChannel] = {}
    created: list[str] = []
    for key, name in CHANNEL_NAMES.items():
        existing = find_channel(guild, name)
        if existing is not None:
            channels[key] = existing
        else:
            channels[key] = await guild.create_text_channel(name, category=category)
            created.append(f"#{name}")
    try:
        _persist_channel_ids(
            guild.id, {key: channel.id for key, channel in channels.items()})
    except Exception:
        logger.exception("Could not persist channel ids from setup")
    return {"category": category, "channels": channels, "created": created}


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


def human_member_ids(guild: discord.Guild) -> list[int]:
    # When an allowlist is configured it defines the pair; otherwise
    # preserve the original private-server behaviour.
    if AUTH.configured:
        return sorted(AUTH.user_ids | AUTH.owner_ids)
    return [m.id for m in guild.members if not m.bot]


def is_authorized(user_id) -> bool:
    return AUTH.is_authorized(user_id)


def is_sensitive_user(user_id, guild=None) -> bool:
    owner_id = guild.owner_id if guild is not None else None
    return AUTH.is_owner(user_id, owner_id)


def sealed_available() -> tuple[bool, str]:
    """(ok, error). Sealed features fail loudly — and only sealed
    features — when encrypted content cannot be read or a key is
    configured but unusable. Plaintext mode (no key, no ciphertext)
    keeps working with the startup/health warning."""
    if STORE.sealed_error:
        return False, (
            "Sealed letters/duas cannot be read right now "
            f"({STORE.sealed_error}). Nothing was changed. "
            "Check KEEPSAKE_ENCRYPTION_KEY on Railway.")
    if SETTINGS.encryption_key and not CRYPTO.enabled:
        return False, (
            f"Encryption is misconfigured ({CRYPTO.detail}). "
            "Sealed features are paused so nothing is written "
            "unreadably; the rest of Keepsake works.")
    return True, ""


def check_sealed_at_startup() -> None:
    """Detect wrong/missing key against existing ciphertext, and
    migrate plaintext sealed bodies to encrypted when a key is set
    (backup first, verify round-trip, idempotent)."""
    for name, path in (("letters", LETTERS_FILE), ("duas", DUAS_FILE)):
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except (ValueError, OSError):
            continue
        encrypted, plain = crypto_mod.count_sealed(name, raw)
        if encrypted:
            list_key, field = crypto_mod.SEALED_FIELDS[name]
            for item in raw.get(list_key) or []:
                value = item.get(field) if isinstance(item, dict) else None
                if crypto_mod.is_encrypted(value) and not CRYPTO.verify(value):
                    STORE.sealed_error = (
                        "encrypted sealed content does not decrypt with "
                        "the configured KEEPSAKE_ENCRYPTION_KEY")
                    logger.error(
                        "Sealed content in %s does not decrypt with the "
                        "configured key. Sealed features are blocked; "
                        "ciphertext is preserved untouched.", name)
                    return
        if plain and CRYPTO.enabled:
            try:
                create_full_backup("pre-encryption")
                data = load_json(path, {})
                # Verify every body round-trips before rewriting.
                encrypted_data, changed = crypto_mod.transform_sealed(
                    name, data, CRYPTO, "encrypt")
                back, _ = crypto_mod.transform_sealed(
                    name, encrypted_data, CRYPTO, "decrypt")
                if back != data:
                    raise RuntimeError("encryption round-trip mismatch")
                save_json(path, data)  # store layer writes ciphertext
                logger.info("Encrypted %s sealed bodies in %s "
                            "(backup taken first)", changed, name)
            except Exception:
                logger.exception(
                    "Sealed encryption migration for %s failed; "
                    "plaintext left untouched", name)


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
    date = (letter.get("created_at") or "")[:10]
    status = "Sealed" if letter.get("sealed") else "Opened"
    return keepsake_embed(
        "A sealed letter",
        f"From {letter.get('author_name', 'unknown')} — {date}\n"
        f"Status: {status}\n\n"
        "Only the two of you can open it. Tap Open below.",
    )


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
    date = (dua.get("created_at") or "")[:10]
    status = "Sealed" if dua.get("sealed") else "Opened"
    return keepsake_embed(
        "A sealed dua",
        f"From {dua.get('author_name', 'unknown')} — {date}\n"
        f"Status: {status}\n\n"
        "Only the person it was written for can open it. Tap Open below.",
    )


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
        return None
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
ADHAN_SET_PING_LINE = "I will ping you here and in DMs at prayer time."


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
    for key, user in list((settings.get("users") or {}).items()):
        if not user.get("enabled"):
            continue
        entry = await ensure_adhan_cache(settings, user)
        if entry is None:
            continue
        due = logic.adhan_due(entry, now)
        if not due:
            continue
        save_adhan(settings)
        guild = bot.get_guild(user.get("guild_id")) if user.get("guild_id") else None
        channel = guild.get_channel(user.get("channel_id")) if guild else None
        if not isinstance(channel, discord.TextChannel):
            continue
        for prayer in due:
            time_str = entry["timings"].get(prayer, "")
            reminder = keepsake_embed(
                f"{prayer} — {user.get('city', '')}",
                f"<@{user['user_id']}> — {prayer} is now, "
                f"{user.get('city', '')} ({time_str}).",
            )
            try:
                await channel.send(embed=reminder)
            except discord.DiscordException:
                pass
            # The same reminder in DMs, so they get it either way.
            # A closed DM just means False — never an error, never
            # a lost channel ping.
            await dm_user(user["user_id"], reminder)
    pray_store = load_pray()
    due_pray = logic.pray_due(pray_store, now)
    if not due_pray:
        return
    save_pray(pray_store)
    for entry in due_pray:
        guild = bot.get_guild(entry.get("guild_id")) if entry.get("guild_id") else None
        channel = guild.get_channel(entry.get("channel_id")) if guild else None
        if guild is None or not isinstance(channel, discord.TextChannel):
            continue
        mentions = " ".join(f"<@{mid}>" for mid in human_member_ids(guild))
        reminder = keepsake_embed(
            "Time to pray together",
            f"{mentions}\n\nIt is {entry.get('time')} — time to pray together.",
        )
        try:
            await channel.send(embed=reminder)
        except discord.DiscordException:
            pass
        for member_id in human_member_ids(guild):
            await dm_user(member_id, reminder)


@tasks.loop(minutes=1)
async def adhan_loop() -> None:
    await adhan_check_once()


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
    """Print one startup line: ffmpeg / opus / nacl. This is how
    we confirm from Railway logs whether PyNaCl is actually
    installed on the host — the live ,quran join failure only
    showed the exception class in Discord. Never raises: a
    logging failure must not break startup."""
    try:
        ffmpeg = "yes" if shutil.which("ffmpeg") else "no"
        voice_ensure_opus()
        opus = "yes" if discord.opus.is_loaded() else "no"
        nacl = _nacl_status()
        print(f"Voice ready: ffmpeg={ffmpeg} opus={opus} nacl={nacl}")
    except Exception:
        pass


# ---------------------------------------------------------------- bot

# Scale-ready: single-process by default (current deployment);
# KEEPSAKE_SHARD_COUNT switches to AutoShardedBot without code changes.
_BotBase = commands.AutoShardedBot if SETTINGS.shard_count else commands.Bot


async def _tree_interaction_check(interaction: discord.Interaction) -> bool:
    if is_authorized(interaction.user.id):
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
                           "reminder_loop", "metrics_loop"):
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


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or message.guild is None:
        await bot.process_commands(message)
        return
    if not is_authorized(message.author.id):
        await bot.process_commands(message)
        return
    # Memory Vault: index every photo posted in #memories.
    # Before /setup has run there is no #memories yet, so index photos
    # anywhere in the server instead of losing them.
    channel = memories_channel(message.guild)
    in_memories = channel is None or message.channel.id == channel.id
    if in_memories and message.attachments:
        memories = load_memories()
        added = False
        for attachment in message.attachments:
            if not logic.is_image_filename(attachment.filename, attachment.content_type):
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
                attachment_id=attachment.id,
            )
            added = logic.add_memory(memories, entry) or added
        if added:
            save_memories(memories)
    # Love Notes: a voice message / audio attachment in #love-notes is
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
    # Future Home: photos in #future-home go to their own board,
    # separate from the Memory Vault.
    home_channel = future_home_channel(message.guild)
    if home_channel is not None and message.channel.id == home_channel.id:
        photos = load_future_home()
        added_home = False
        for attachment in message.attachments:
            if not logic.is_image_filename(attachment.filename, attachment.content_type):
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
                attachment_id=attachment.id,
            )
            added_home = logic.add_memory(photos, entry) or added_home
        if added_home:
            save_future_home(photos)
    # Pets: photos in #pets are saved as pet memories automatically.
    pet_channel = pets_channel(message.guild)
    if pet_channel is not None and message.channel.id == pet_channel.id:
        pets = load_pets()
        added_pet = False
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
                )
            )
            added_pet = logic.add_memory(pets, entry) or added_pet
        if added_pet:
            save_pets(pets)
    # Dua List: any dua posted in #dua-list is saved to the shared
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
                        embed=keepsake_embed("Reading hour", logic.format_reading_entry(completed))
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


# ---------------------------------------------------------------- slash: setup / help

@bot.tree.command(name="setup", description="Create the memory channels")
async def setup_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run /setup inside your server, not in DMs."), ephemeral=True)
        return
    if not is_sensitive_user(interaction.user.id, interaction.guild):
        await _deny_interaction(interaction, "Setup is owner-only. Nothing was changed.")
        return
    if not interaction.guild.me.guild_permissions.manage_channels:
        await interaction.response.send_message(
            embed=message_embed(
                "I need the Manage Channels permission to set up. "
                "Re-invite me with that permission, then run /setup again."
            ),
            ephemeral=True,
        )
        return
    await interaction.response.defer()
    try:
        result = await do_setup(interaction.guild)
    except discord.Forbidden:
        await interaction.followup.send(
            embed=message_embed("I could not create the channels. Check I have Manage Channels."),
            ephemeral=True,
        )
        return
    channels = result["channels"]
    created = result["created"]
    if created:
        note = "Created " + ", ".join(created) + "."
    else:
        note = "Everything was already there, so I reused it."
    await interaction.followup.send(
        embed=keepsake_embed(
            "Keepsake is set up",
            f"{note}\n\n"
            f"Post photos in {channels['memories'].mention}\n"
            f"Notes live in {channels['journal'].mention}\n"
            f"Letters live in {channels['letters'].mention}\n"
            f"Love notes live in {channels['lovenotes'].mention}\n"
            f"Future home lives in {channels['futurehome'].mention}\n"
            f"Pet photos live in {channels['pets'].mention}\n"
            f"Shared duas live in {channels['duas'].mention}\n\n"
            "Try it: post a photo in #memories, then run /vault list.\n"
            "Invite the other person to this private server, then run /help. "
            "Keepsake is private: sealed letters and duas only open for the "
            "people they are for. To lock Keepsake to just the two of you, "
            "set KEEPSAKE_USER_IDS on Railway (optional).",
        ),
    )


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
    title, description = vault_list_paged(month) or vault_list_text(load_memories(), month)
    await interaction.response.send_message(
        embed=keepsake_embed(title, description)
    )


@vault_group.command(name="search", description="Search saved photos by word, name or date")
@app_commands.describe(query="A word, a name, 2026-12, or 2026-12-02")
async def vault_search_slash(interaction: discord.Interaction, query: str):
    title, description = search_text_paged(query) or search_text(load_memories(), query)
    await interaction.response.send_message(
        embed=keepsake_embed(title, description)
    )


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
    if photo is not None:
        target, error, from_attachment = await resolve_photo_target(
            interaction, photo, None, channel, caption or "")
    else:
        target = await resolve_photo_message(interaction.guild, message_link, None)
        from_attachment = False
        error = None if (target is not None and has_photo(target)) else (
            "I could not find a photo at that link. Nothing was saved. "
            "Copy the message link from the photo itself, or pick the "
            "photo from your camera roll instead.")
        if error:
            target = None
    if target is None:
        await _reply(interaction, message_embed(error or "I could not find that photo."),
                     ephemeral=True)
        return
    photos = load()
    entry = _entry_from_target(interaction, target, from_attachment, caption)
    if not logic.add_memory(photos, entry):
        await _reply(interaction,
                     message_embed(f"That photo is already saved in {board_name}."),
                     ephemeral=True)
        return
    save(photos)
    await _reply(interaction, keepsake_embed(
        title, f"Saved. {entry['jump_url']}".strip()))


@vault_group.command(name="add", description="Add a photo from your camera roll")
@app_commands.describe(
    photo=PHOTO_DESCRIBE,
    caption="What you want to remember about this photo",
    message_link="Or paste a photo's message link instead of picking a photo",
)
async def vault_add_slash(
    interaction: discord.Interaction,
    photo: discord.Attachment | None = None,
    caption: str | None = None,
    message_link: str | None = None,
):
    channel = None
    if interaction.guild is not None:
        channel = memories_channel(interaction.guild) or interaction.channel
    await _add_board_photo(
        interaction, photo, caption, message_link, channel,
        load_memories, save_memories, "Photo saved", "the vault")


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
        embed=keepsake_embed("Note saved", f"Saved on the photo from {target.author.display_name}."),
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
            embed=keepsake_embed("Journal", "No notes on that photo yet."),
        )
        return
    lines = [
        f"{(n.get('created_at') or '')[:10]} — {n.get('author_name', 'unknown')}: {n.get('note', '')}"
        for n in notes
    ]
    await interaction.response.send_message(
        embed=keepsake_embed("Journal", "\n".join(lines))
    )


bot.tree.add_command(journal_group)


# ---------------------------------------------------------------- slash: find / backup / export

@bot.tree.command(name="find", description="Find a saved photo by word, name or date")
@app_commands.describe(query="A word, a name, 2026-12, or 2026-12-02")
async def find_slash(interaction: discord.Interaction, query: str):
    title, description = search_text_paged(query) or search_text(load_memories(), query)
    await interaction.response.send_message(
        embed=keepsake_embed(title, description)
    )


@bot.tree.command(name="backup", description="Counts, or a full backup, list and restore")
@app_commands.describe(action="counts (default), full, list, or restore",
                       name="Backup filename for restore (blank = latest)",
                       confirm="For restore: confirm replacing current data")
async def backup_slash(interaction: discord.Interaction, action: str = "counts",
                       name: str | None = None, confirm: bool = False):
    if (action or "counts").strip().lower() != "counts":
        async def _send(embed=None, view=None, files=None):
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, view=view, files=files or [])
            else:
                await interaction.response.send_message(
                    embed=embed, view=view, files=files or [], ephemeral=True)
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
            "Backup",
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


@bot.tree.command(name="export", description="Download one month of photos as a list")
@app_commands.describe(month="Month like 2026-12. Leave blank for the latest month.")
async def export_slash(interaction: discord.Interaction, month: str | None = None):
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
    entries = [m for m in memories if m.get("month") == month]
    entries = await refresh_entries(entries)
    text = logic.export_month_text(entries, month)
    payload = json.dumps(entries, indent=2, ensure_ascii=False)
    await interaction.response.send_message(
        embed=keepsake_embed(f"Export — {month}", f"{len(entries)} photos"),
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
)
async def letter_write_slash(
    interaction: discord.Interaction,
    text: str,
    photo: discord.Attachment | None = None,
    photo_link: str | None = None,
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
        text, photo_id, allowed, now_iso(),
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
        "Letter sealed", "Posted as a sealed letter. Only the two of you can open it."))


bot.tree.add_command(letter_group)


@bot.tree.command(name="letters", description="List sealed and opened letters")
async def letters_slash(interaction: discord.Interaction):
    letters = load_letters()
    if not letters:
        await interaction.response.send_message(
            embed=keepsake_embed("Letters", "No letters yet. Try /letter write."),
        )
        return
    letters_sorted = sorted(letters, key=lambda x: x.get("created_at") or "", reverse=True)
    lines = []
    for letter in letters_sorted[:PAGE_SIZE]:
        status = "Sealed" if letter.get("sealed") else "Opened"
        lines.append(
            f"{(letter.get('created_at') or '')[:10]} — {letter.get('author_name', 'unknown')} — {status}"
        )
    description = "\n".join(lines)
    if len(letters) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(letters)}."
    await interaction.response.send_message(
        embed=keepsake_embed("Letters", description)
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
        embed=keepsake_embed("Date night", f"Added: {idea.strip()}"),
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
        embed=keepsake_embed("Movie night", f"Added: {title.strip()}"),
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
        embed=keepsake_embed("Movie night", f"Rated {picked}: {rating}/5"),
    )


bot.tree.add_command(movienight_group)


# ---------------------------------------------------------------- slash: love notes

LOVENOTE_MAX = 280


def lovenote_list_text(notes: list) -> tuple[str, str]:
    if not notes:
        return "Love notes", "No love notes yet. Try /lovenote add, or post a voice message in #love-notes."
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
        embed=keepsake_embed("Love note saved", text.strip())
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


async def repost_photo_attachment(interaction, photo, channel, caption: str = ""):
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
        embed=keepsake_embed("Cook together", f"Added: {dish.strip()}"),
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
                 keepsake_embed("Cook together", f"Your photo is saved on {dish}."))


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
        embed=keepsake_embed("Line saved", "Saved. Waiting for the other person's line."),
    )
    if completed is not None and isinstance(interaction.channel, discord.TextChannel):
        try:
            await interaction.channel.send(
                embed=keepsake_embed("Reading hour", logic.format_reading_entry(completed))
            )
        except discord.DiscordException:
            pass


@reading_group.command(name="list", description="See past reading hours")
async def reading_list_slash(interaction: discord.Interaction):
    history = load_reading().get("history", [])
    if not history:
        await interaction.response.send_message(
            embed=keepsake_embed("Reading hour", "No reading hours saved yet. Try /reading start."),
        )
        return
    entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
    text = "\n\n".join(logic.format_reading_entry(e) for e in entries[:PAGE_SIZE])
    if len(history) > PAGE_SIZE:
        text += f"\n\nShowing {PAGE_SIZE} of {len(history)}."
    await interaction.response.send_message(
        embed=keepsake_embed("Reading hour", text)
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
        embed=keepsake_embed("Reading hour", "Cancelled."),
    )


bot.tree.add_command(reading_group)


home_group = app_commands.Group(name="home", description="Your future-home board")


@home_group.command(name="list", description="See your future-home board")
async def home_list_slash(interaction: discord.Interaction):
    paged = paged_photo_text("future_home")
    if paged is not None:
        lines, total = paged
        if not total:
            await interaction.response.send_message(
                embed=keepsake_embed("Future home", "Nothing on the board yet. Post a photo in #future-home."))
            return
        description = "\n".join(lines)
        if total > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {total}."
        await interaction.response.send_message(
            embed=keepsake_embed("Future home", description))
        return
    photos = load_future_home()
    if not photos:
        await interaction.response.send_message(
            embed=keepsake_embed("Future home", "Nothing on the board yet. Post a photo in #future-home."),
        )
        return
    entries = sorted(photos, key=lambda e: e.get("created_at") or "", reverse=True)
    lines = [logic.format_memory_line(e) for e in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(entries) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
    await interaction.response.send_message(
        embed=keepsake_embed("Future home", description)
    )


@home_group.command(name="search", description="Search the future-home board")
@app_commands.describe(query="A word, a name, or a date")
async def home_search_slash(interaction: discord.Interaction, query: str):
    paged = paged_photo_text("future_home", query=query)
    if paged is not None:
        lines, total = paged
        if not total:
            await interaction.response.send_message(
                embed=keepsake_embed("Future home", f"Nothing found for '{query}'."))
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
            embed=keepsake_embed("Future home", f"Nothing found for '{query}'."),
        )
        return
    lines = [logic.format_memory_line(e) for e in results[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(results) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(results)}."
    await interaction.response.send_message(
        embed=keepsake_embed(f"Future home — {query}", description)
    )


@home_group.command(name="add", description="Add a future-home photo from your camera roll")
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
        load_future_home, save_future_home, "Future home", "the future-home board")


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
    if not logic.add_memory(pets, entry):
        await _reply(interaction,
                     message_embed("That photo is already saved as a pet memory."),
                     ephemeral=True)
        return
    save_pets(pets)
    name = f" — {pet_name.strip()}" if pet_name and pet_name.strip() else ""
    await _reply(interaction, keepsake_embed("Pet memory saved", f"Saved{name}."))


@pets_group.command(name="list", description="See your pet photos")
async def pets_list_slash(interaction: discord.Interaction):
    paged = paged_photo_text("pet")
    if paged is not None:
        lines, total = paged
        if not total:
            await interaction.response.send_message(
                embed=keepsake_embed("Pets", "No pet photos yet. Post one in #pets, or react 🐾 to a photo in #memories."))
            return
        description = "\n".join(lines)
        if total > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {total}."
        await interaction.response.send_message(
            embed=keepsake_embed("Pets", description))
        return
    pets = load_pets()
    if not pets:
        await interaction.response.send_message(
            embed=keepsake_embed("Pets", "No pet photos yet. Post one in #pets, or react 🐾 to a photo in #memories."),
        )
        return
    entries = sorted(pets, key=lambda e: e.get("created_at") or "", reverse=True)
    lines = [logic.format_pet_line(e) for e in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(entries) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
    await interaction.response.send_message(
        embed=keepsake_embed("Pets", description)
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
    await _reply(interaction, keepsake_embed("Sunset for two", text))


@sunset_group.command(name="today", description="See today's sunset pair")
async def sunset_today_slash(interaction: discord.Interaction):
    store = load_sunsets()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await interaction.response.send_message(
            embed=keepsake_embed("Sunset for two", "No sunsets today yet. Add one with /sunset add."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed("Sunset for two", logic.format_sunset_day(await refresh_day(day)))
    )


@sunset_group.command(name="list", description="See past sunset days")
async def sunset_list_slash(interaction: discord.Interaction):
    store = load_sunsets()
    days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
    if not days:
        await interaction.response.send_message(
            embed=keepsake_embed("Sunset for two", "No sunsets saved yet. Add one with /sunset add."),
        )
        return
    text = "\n\n".join(logic.format_sunset_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
    if len(days) > PAGE_SIZE:
        text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
    await interaction.response.send_message(
        embed=keepsake_embed("Sunset for two", text)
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
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Favourite verse",
            logic.format_verse_entry(completed) + (f"\n\nRead them: {refs}" if refs else ""),
        )
    )


@verse_group.command(name="list", description="See past verse pairs")
async def verse_list_slash(interaction: discord.Interaction):
    state = load_verses()
    history = state.get("history", [])
    pending = (state.get("pending") or {}).get("entries", {})
    if not history and not pending:
        await interaction.response.send_message(
            embed=keepsake_embed("Favourite verse", "No verses yet. Try /verse add."),
        )
        return
    parts = []
    entries = sorted(history, key=lambda e: e.get("date") or "", reverse=True)
    parts.extend(logic.format_verse_entry(e) for e in entries[:PAGE_SIZE])
    if pending:
        names = ", ".join(v.get("user_name", "unknown") for v in pending.values())
        parts.append(f"Waiting for the other person — so far: {names}.")
    await interaction.response.send_message(
        embed=keepsake_embed("Favourite verse", "\n\n".join(parts))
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
        embed=keepsake_embed("Dua sealed", "Posted as a sealed dua. Only the person it was written for can open it."),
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
        embed=keepsake_embed("Duas", "\n".join(lines))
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
    await _reply(interaction, keepsake_embed("Matching outfits", text))


@outfit_group.command(name="today", description="See today's outfit pair")
async def outfit_today_slash(interaction: discord.Interaction):
    store = load_outfits()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await interaction.response.send_message(
            embed=keepsake_embed("Matching outfits", "No outfits today yet. Add one with /outfit add."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed("Matching outfits", logic.format_outfit_day(await refresh_day(day)))
    )


@outfit_group.command(name="list", description="See past outfit days")
async def outfit_list_slash(interaction: discord.Interaction):
    store = load_outfits()
    days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
    if not days:
        await interaction.response.send_message(
            embed=keepsake_embed("Matching outfits", "No outfits saved yet. Add one with /outfit add."),
        )
        return
    text = "\n\n".join(logic.format_outfit_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
    if len(days) > PAGE_SIZE:
        text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
    await interaction.response.send_message(
        embed=keepsake_embed("Matching outfits", text)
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
            "Pray together",
            f"I will ping you both at {parsed}{tz_note}.",
        ),
    )


@pray_group.command(name="list", description="See your agreed prayer times")
async def pray_list_slash(interaction: discord.Interaction):
    times = load_pray().get("times", [])
    if not times:
        await interaction.response.send_message(
            embed=keepsake_embed("Pray together", "No agreed times yet. Try /pray set 19:30."),
        )
        return
    lines = [
        f"{t.get('time')} ({t.get('tz', 'UTC')}) — set by {t.get('set_by_name', 'unknown')}"
        for t in sorted(times, key=lambda x: x.get("time") or "")
    ]
    await interaction.response.send_message(
        embed=keepsake_embed("Pray together", "\n".join(lines))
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
            embed=keepsake_embed("Pray together", f"Cancelled {removed} agreed time(s)."),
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
        embed=keepsake_embed("Pray together", f"Cancelled {parsed}."),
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
            "Adhan set",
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
    await interaction.followup.send(embed=keepsake_embed("Prayer times — today", text))


@adhan_group.command(name="next", description="The next prayer for each of you")
async def adhan_next_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(embed=message_embed("Run this inside your server."), ephemeral=True)
        return
    await interaction.response.defer()
    text = await adhan_next_text(interaction.guild)
    await interaction.followup.send(embed=keepsake_embed("Next prayer", text))


@adhan_group.command(name="methods", description="The prayer-time calculation methods")
async def adhan_methods_slash(interaction: discord.Interaction):
    lines = [
        f"{num} — {name}"
        for num, name in sorted(logic.ADHAN_METHODS.items())
    ]
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Adhan methods",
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
        embed=keepsake_embed("Adhan off", "No more prayer-time pings for you. Run /adhan set again to turn them back on."),
    )


bot.tree.add_command(adhan_group)


# ---------------------------------------------------------------- slash: duas / names / nikahprep / surah

duas_group = app_commands.Group(name="duas", description="Your shared dua list")


@duas_group.command(name="list", description="See the shared dua list")
async def duas_list_slash(interaction: discord.Interaction):
    duas = load_dua_list()
    if not duas:
        await interaction.response.send_message(
            embed=keepsake_embed("Dua list", "No duas yet. Post one in #dua-list."),
        )
        return
    entries = sorted(duas, key=lambda d: d.get("created_at") or "", reverse=True)
    lines = [logic.format_dua_list_line(d) for d in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(duas) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(duas)}."
    await interaction.response.send_message(
        embed=keepsake_embed("Dua list", description)
    )


@duas_group.command(name="search", description="Search the shared dua list")
@app_commands.describe(query="A word, a name, or a date")
async def duas_search_slash(interaction: discord.Interaction, query: str):
    results = logic.search_dua_list(load_dua_list(), query)
    if not results:
        await interaction.response.send_message(
            embed=keepsake_embed("Dua list", f"Nothing found for '{query}'."),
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
@app_commands.describe(message_link="Message link or id of the dua in #dua-list")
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
        embed=keepsake_embed("Dua list", "Marked as answered."),
    )


bot.tree.add_command(duas_group)


names_group = app_commands.Group(name="names", description="Learn the 99 Names of Allah together")


@names_group.command(name="today", description="The next Name of Allah, one at a time")
async def names_today_slash(interaction: discord.Interaction):
    state = load_names()
    pending = logic.start_name(state)
    if pending is None:
        await interaction.response.send_message(
            embed=keepsake_embed("Allah's Names", "You learned all 99 Names."),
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
            embed=keepsake_embed("Name saved", "Saved. Waiting for the other person's reflection."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed("Allah's Names", logic.format_name_entry(completed))
    )


@names_group.command(name="list", description="The Names you learned together")
async def names_list_slash(interaction: discord.Interaction):
    learned = load_names().get("learned", [])
    if not learned:
        await interaction.response.send_message(
            embed=keepsake_embed("Allah's Names", "No Names learned yet. Try /names today."),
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


nikahprep_group = app_commands.Group(name="nikahprep", description="One deen goal every 2 weeks")


@nikahprep_group.command(name="set", description="Set one deen goal for the next 14 days")
@app_commands.describe(goal="One goal, e.g. pray Fajr on time together")
async def nikahprep_set_slash(interaction: discord.Interaction, goal: str):
    state = load_nikahprep()
    status, entry = logic.set_nikahprep_goal(
        state, interaction.user.id, interaction.user.display_name, goal, now_iso()
    )
    if status == "empty":
        await interaction.response.send_message(
            embed=message_embed("Write the goal first."),
            ephemeral=True,
        )
        return
    if status == "active":
        days = logic.nikahprep_days_left(entry, now_iso())
        await interaction.response.send_message(
            embed=message_embed(
                f"A goal is already running: {entry.get('goal')}\n"
                f"{days} day(s) left. Cancel it with /nikahprep cancel to set a new one."
            ),
            ephemeral=True,
        )
        return
    save_nikahprep(state)
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Deen prep",
            f"Goal for the next 14 days: {entry['goal']}\n\n"
            f"Runs until {entry['end_date']}. Mark your part done with /nikahprep done.",
        )
    )


@nikahprep_group.command(name="check", description="See the goal and how many days are left")
async def nikahprep_check_slash(interaction: discord.Interaction):
    state = load_nikahprep()
    logic.refresh_nikahprep(state, now_iso())
    save_nikahprep(state)
    active = state.get("active")
    if not active:
        done = len([h for h in state.get("history", []) if h.get("completed")])
        await interaction.response.send_message(
            embed=keepsake_embed(
                "Deen prep",
                f"No goal running right now. Set one with /nikahprep set.\n\nGoals completed so far: {done}.",
            ),
        )
        return
    days = logic.nikahprep_days_left(active, now_iso())
    done_names = active.get("done_by_names") or []
    text = (
        f"Goal: {active.get('goal')}\n"
        f"Days left: {days} (ends {active.get('end_date')})\n"
        f"Set by: {active.get('set_by_name', 'unknown')}\n"
    )
    if done_names:
        text += f"Done so far: {', '.join(done_names)}."
    else:
        text += "Nobody marked it done yet."
    await interaction.response.send_message(
        embed=keepsake_embed("Deen prep", text)
    )


@nikahprep_group.command(name="done", description="Mark your part of the goal done")
async def nikahprep_done_slash(interaction: discord.Interaction):
    state = load_nikahprep()
    status, completed = logic.mark_nikahprep_done(
        state, interaction.user.id, interaction.user.display_name, now_iso()
    )
    if status == "none":
        await interaction.response.send_message(
            embed=message_embed("No goal is running. Set one with /nikahprep set."),
            ephemeral=True,
        )
        return
    if status == "expired":
        await interaction.response.send_message(
            embed=message_embed("The 14 days are up. Set a new goal with /nikahprep set."),
            ephemeral=True,
        )
        return
    if status == "already":
        await interaction.response.send_message(
            embed=message_embed("You already marked this one done. Waiting for the other person."),
            ephemeral=True,
        )
        return
    save_nikahprep(state)
    if completed is None:
        await interaction.response.send_message(
            embed=keepsake_embed("Deen prep", "Marked done. Waiting for the other person to mark it too."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Deen prep",
            f"Goal complete: {completed.get('goal')}\n\nBoth of you did it.",
        )
    )


@nikahprep_group.command(name="cancel", description="Cancel the running goal")
async def nikahprep_cancel_slash(interaction: discord.Interaction):
    state = load_nikahprep()
    if not logic.cancel_nikahprep(state):
        await interaction.response.send_message(
            embed=message_embed("No goal is running."),
            ephemeral=True,
        )
        return
    save_nikahprep(state)
    await interaction.response.send_message(
        embed=keepsake_embed("Deen prep", "Cancelled. You can set a new goal now."),
    )


bot.tree.add_command(nikahprep_group)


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
    read_hint = f"\nRead it: /quran surah {chapter['name_simple']}" if chapter else ""
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Surah challenge",
            f"Memorise {entry['surah']} together.\n\n"
            "Update your progress with /surah progress, and mark it done with /surah done."
            + read_hint,
        )
    )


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
            "Surah challenge",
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
            embed=keepsake_embed("Surah challenge", "Marked done. Waiting for the other person to mark it too."),
        )
        return
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Surah challenge",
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
            embed=keepsake_embed("Surah challenge", "No challenges yet. Try /surah challenge Al-Ikhlas."),
        )
        return
    parts = []
    if active:
        parts.append("Running now:\n" + logic.format_surah_challenge(active))
    entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
    parts.extend(logic.format_surah_challenge(e) for e in entries[:PAGE_SIZE])
    await interaction.response.send_message(
        embed=keepsake_embed("Surah challenge", "\n\n".join(parts))
    )


bot.tree.add_command(surah_group)


# ---------------------------------------------------------------- prefix versions

@bot.command(name="setup")
async def setup_prefix(ctx: commands.Context):
    if ctx.guild is None:
        await ctx.send(embed=message_embed("Run ,setup inside your server, not in DMs."))
        return
    if not is_sensitive_user(ctx.author.id, ctx.guild):
        await ctx.send(embed=message_embed("Setup is owner-only. Nothing was changed."))
        return
    if not ctx.guild.me.guild_permissions.manage_channels:
        await ctx.send(embed=message_embed("I need the Manage Channels permission to set up."))
        return
    result = await do_setup(ctx.guild)
    channels = result["channels"]
    created = result["created"]
    note = "Created " + ", ".join(created) + "." if created else "Everything was already there, so I reused it."
    await ctx.send(
        embed=keepsake_embed(
            "Keepsake is set up",
            f"{note}\n\nPost photos in {channels['memories'].mention}\n"
            f"Notes live in {channels['journal'].mention}\n"
            f"Letters live in {channels['letters'].mention}\n"
            f"Love notes live in {channels['lovenotes'].mention}\n"
            f"Future home lives in {channels['futurehome'].mention}\n"
            f"Pet photos live in {channels['pets'].mention}\n"
            f"Shared duas live in {channels['duas'].mention}",
        )
    )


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
                                "Photo saved", "the vault")
        return
    memories = load_memories()
    if args and args[0].lower() == "search" and len(args) > 1:
        title, description = search_text(memories, " ".join(args[1:]))
    elif args:
        month = logic.parse_month_input(args[0])
        if month is None:
            await ctx.send(embed=message_embed("Use a month like 2026-12, or `,vault search <word>`."))
            return
        title, description = vault_list_text(memories, month)
    else:
        title, description = vault_list_text(memories, None)
    await ctx.send(embed=keepsake_embed(title, description))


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
            await ctx.send(embed=keepsake_embed("Journal", "No notes on that photo yet."))
            return
        lines = [
            f"{(n.get('created_at') or '')[:10]} — {n.get('author_name', 'unknown')}: {n.get('note', '')}"
            for n in notes
        ]
        await ctx.send(embed=keepsake_embed("Journal", "\n".join(lines)))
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
    await ctx.send(embed=keepsake_embed("Note saved", f"Saved on the photo from {target.author.display_name}."))


@bot.command(name="find")
async def find_prefix(ctx: commands.Context, *, query: str = ""):
    if not query.strip():
        await ctx.send(embed=message_embed("Tell me what to find: `,find <word or date>`."))
        return
    title, description = search_text_paged(query) or search_text(load_memories(), query)
    await ctx.send(embed=keepsake_embed(title, description))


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
            "Backup",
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
async def export_prefix(ctx: commands.Context, month: str | None = None):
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
    entries = [m for m in memories if m.get("month") == month]
    entries = await refresh_entries(entries)
    text = logic.export_month_text(entries, month)
    payload = json.dumps(entries, indent=2, ensure_ascii=False)
    await ctx.send(
        embed=keepsake_embed(f"Export — {month}", f"{len(entries)} photos"),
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
        text, photo_id, allowed, now_iso(),
    )
    letters.append(letter)
    save_letters(letters)
    channel = letters_channel(ctx.guild) or ctx.channel
    await channel.send(embed=letter_sealed_embed(letter), view=LetterView(letter["id"]))
    await ctx.send(embed=keepsake_embed("Letter sealed", "Posted as a sealed letter. Only the two of you can open it."))


@bot.command(name="letters")
async def letters_prefix(ctx: commands.Context):
    letters = load_letters()
    if not letters:
        await ctx.send(embed=keepsake_embed("Letters", "No letters yet. Try /letter write."))
        return
    letters_sorted = sorted(letters, key=lambda x: x.get("created_at") or "", reverse=True)
    lines = [
        f"{(x.get('created_at') or '')[:10]} — {x.get('author_name', 'unknown')} — "
        f"{'Sealed' if x.get('sealed') else 'Opened'}"
        for x in letters_sorted[:PAGE_SIZE]
    ]
    await ctx.send(embed=keepsake_embed("Letters", "\n".join(lines)))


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
        await ctx.send(embed=keepsake_embed("Date night", f"Added: {idea}"))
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
        await ctx.send(embed=keepsake_embed("Movie night", f"Added: {title}"))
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
        await ctx.send(embed=keepsake_embed("Movie night", f"Rated {picked}: {rating}/5"))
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
                await ctx.send(embed=keepsake_embed("Love note saved", "Voice note saved."))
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
    await ctx.send(embed=keepsake_embed("Love note saved", text))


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
        await ctx.send(embed=keepsake_embed("Cook together", f"Added: {dish}"))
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
        await ctx.send(embed=keepsake_embed("Cook together", f"Your photo is saved on {dish}."))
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
            await ctx.send(embed=keepsake_embed("Reading hour", "No reading hours saved yet. Try ,reading start."))
            return
        entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
        text = "\n\n".join(logic.format_reading_entry(e) for e in entries[:PAGE_SIZE])
        if len(history) > PAGE_SIZE:
            text += f"\n\nShowing {PAGE_SIZE} of {len(history)}."
        await ctx.send(embed=keepsake_embed("Reading hour", text))
        return
    if sub == "cancel":
        state = load_reading()
        if not logic.cancel_reading(state):
            await ctx.send(embed=message_embed("No reading hour is running."))
            return
        cancel_reading_task()
        save_reading(state)
        await ctx.send(embed=keepsake_embed("Reading hour", "Cancelled."))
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
        await ctx.send(embed=keepsake_embed("Line saved", "Saved. Waiting for the other person's line."))
        if completed is not None:
            try:
                await ctx.channel.send(embed=keepsake_embed("Reading hour", logic.format_reading_entry(completed)))
            except discord.DiscordException:
                pass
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
    if not logic.add_memory(photos, entry):
        await ctx.send(embed=message_embed(
            f"That photo is already saved in {board_name}."))
        return
    save(photos)
    await ctx.send(embed=keepsake_embed(title, f"Saved. {entry['jump_url']}".strip()))


@bot.command(name="home")
async def home_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "add":
        await _prefix_board_add(ctx, args[1:], load_future_home, save_future_home,
                                "Future home", "the future-home board")
        return
    if args and args[0].lower() == "search" and len(args) > 1:
        query = " ".join(args[1:])
        results = logic.search_memories(load_future_home(), query)
        if not results:
            await ctx.send(embed=keepsake_embed("Future home", f"Nothing found for '{query}'."))
            return
        lines = [logic.format_memory_line(e) for e in results[:PAGE_SIZE]]
        description = "\n".join(lines)
        if len(results) > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {len(results)}."
        await ctx.send(embed=keepsake_embed(f"Future home — {query}", description))
        return
    photos = load_future_home()
    if not photos:
        await ctx.send(embed=keepsake_embed("Future home", "Nothing on the board yet. Post a photo in #future-home."))
        return
    entries = sorted(photos, key=lambda e: e.get("created_at") or "", reverse=True)
    lines = [logic.format_memory_line(e) for e in entries[:PAGE_SIZE]]
    description = "\n".join(lines)
    if len(entries) > PAGE_SIZE:
        description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
    await ctx.send(embed=keepsake_embed("Future home", description))


@bot.command(name="pets")
async def pets_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        pets = load_pets()
        if not pets:
            await ctx.send(embed=keepsake_embed("Pets", "No pet photos yet. Post one in #pets, or react 🐾 to a photo in #memories."))
            return
        entries = sorted(pets, key=lambda e: e.get("created_at") or "", reverse=True)
        lines = [logic.format_pet_line(e) for e in entries[:PAGE_SIZE]]
        description = "\n".join(lines)
        if len(entries) > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {len(entries)}."
        await ctx.send(embed=keepsake_embed("Pets", description))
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
        await ctx.send(embed=keepsake_embed("Pet memory saved", f"Saved{name}."))
        return
    await ctx.send(embed=message_embed("Use `,pets add [message link] [pet name]`, or `,pets list`."))


@bot.command(name="sunset")
async def sunset_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "list":
        store = load_sunsets()
        days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
        if not days:
            await ctx.send(embed=keepsake_embed("Sunset for two", "No sunsets saved yet. Add one with ,sunset add."))
            return
        text = "\n\n".join(logic.format_sunset_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
        if len(days) > PAGE_SIZE:
            text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
        await ctx.send(embed=keepsake_embed("Sunset for two", text))
        return
    if args and args[0].lower() == "today":
        store = load_sunsets()
        day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
        if not day:
            await ctx.send(embed=keepsake_embed("Sunset for two", "No sunsets today yet. Add one with ,sunset add."))
            return
        await ctx.send(embed=keepsake_embed("Sunset for two", logic.format_sunset_day(await refresh_day(day))))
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
        await ctx.send(embed=keepsake_embed("Sunset for two", text))
        return
    # ,sunset on its own = today.
    store = load_sunsets()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await ctx.send(embed=keepsake_embed("Sunset for two", "No sunsets today yet. Add one with ,sunset add."))
        return
    await ctx.send(embed=keepsake_embed("Sunset for two", logic.format_sunset_day(await refresh_day(day))))


# ---------------------------------------------------------------- prefix: verse / dua / outfit / pray / adhan

@bot.command(name="verse")
async def verse_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        state = load_verses()
        history = state.get("history", [])
        pending = (state.get("pending") or {}).get("entries", {})
        if not history and not pending:
            await ctx.send(embed=keepsake_embed("Favourite verse", "No verses yet. Try ,verse add 2:152 your line."))
            return
        parts = []
        entries = sorted(history, key=lambda e: e.get("date") or "", reverse=True)
        parts.extend(logic.format_verse_entry(e) for e in entries[:PAGE_SIZE])
        if pending:
            names = ", ".join(v.get("user_name", "unknown") for v in pending.values())
            parts.append(f"Waiting for the other person — so far: {names}.")
        await ctx.send(embed=keepsake_embed("Favourite verse", "\n\n".join(parts)))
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
            "Favourite verse",
            logic.format_verse_entry(completed) + (f"\n\nRead them: {refs}" if refs else ""),
        ))
        return
    await ctx.send(embed=message_embed("Use ,verse add 2:152 your line, or ,verse list."))


@bot.command(name="dua")
async def dua_prefix(ctx: commands.Context, *args: str):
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
        await ctx.send(embed=keepsake_embed("Duas", "\n".join(lines)))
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
    await ctx.send(embed=keepsake_embed("Dua sealed", "Posted as a sealed dua. Only the person it was written for can open it."))


@bot.command(name="outfit")
async def outfit_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "list":
        store = load_outfits()
        days = sorted(store.get("days", {}).values(), key=lambda d: d.get("date") or "", reverse=True)
        if not days:
            await ctx.send(embed=keepsake_embed("Matching outfits", "No outfits saved yet. Add one with ,outfit add."))
            return
        text = "\n\n".join(logic.format_outfit_day(d) for d in await refresh_days(days[:PAGE_SIZE]))
        if len(days) > PAGE_SIZE:
            text += f"\n\nShowing {PAGE_SIZE} of {len(days)}."
        await ctx.send(embed=keepsake_embed("Matching outfits", text))
        return
    if args and args[0].lower() == "today":
        store = load_outfits()
        day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
        if not day:
            await ctx.send(embed=keepsake_embed("Matching outfits", "No outfits today yet. Add one with ,outfit add."))
            return
        await ctx.send(embed=keepsake_embed("Matching outfits", logic.format_outfit_day(await refresh_day(day))))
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
        await ctx.send(embed=keepsake_embed("Matching outfits", text))
        return
    # ,outfit on its own = today.
    store = load_outfits()
    day = store["days"].get(datetime.now(timezone.utc).date().isoformat())
    if not day:
        await ctx.send(embed=keepsake_embed("Matching outfits", "No outfits today yet. Add one with ,outfit add."))
        return
    await ctx.send(embed=keepsake_embed("Matching outfits", logic.format_outfit_day(await refresh_day(day))))


@bot.command(name="pray")
async def pray_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        times = load_pray().get("times", [])
        if not times:
            await ctx.send(embed=keepsake_embed("Pray together", "No agreed times yet. Try ,pray set 19:30."))
            return
        lines = [
            f"{t.get('time')} ({t.get('tz', 'UTC')}) — set by {t.get('set_by_name', 'unknown')}"
            for t in sorted(times, key=lambda x: x.get("time") or "")
        ]
        await ctx.send(embed=keepsake_embed("Pray together", "\n".join(lines)))
        return
    if args[0].lower() == "cancel":
        store = load_pray()
        if len(args) < 2:
            removed = logic.cancel_pray_time(store)
            if not removed:
                await ctx.send(embed=message_embed("No agreed times to cancel."))
                return
            save_pray(store)
            await ctx.send(embed=keepsake_embed("Pray together", f"Cancelled {removed} agreed time(s)."))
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
        await ctx.send(embed=keepsake_embed("Pray together", f"Cancelled {parsed}."))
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
        await ctx.send(embed=keepsake_embed("Pray together", f"I will ping you both at {parsed}{tz_note}."))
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
        await ctx.send(embed=keepsake_embed("Adhan methods", "ISNA (2) is the default — it fits the US.\n\n" + "\n".join(lines)))
        return
    if sub == "today":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        text = await adhan_day_text(ctx.guild)
        await ctx.send(embed=keepsake_embed("Prayer times — today", text))
        return
    if sub == "next":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        text = await adhan_next_text(ctx.guild)
        await ctx.send(embed=keepsake_embed("Next prayer", text))
        return
    if sub == "off":
        settings = load_adhan()
        user = logic.adhan_user(settings, ctx.author.id)
        if user is None or not user.get("enabled"):
            await ctx.send(embed=message_embed("You do not have Adhan pings on. Set a city with ,adhan set first."))
            return
        user["enabled"] = False
        save_adhan(settings)
        await ctx.send(embed=keepsake_embed("Adhan off", "No more prayer-time pings for you. Run ,adhan set again to turn them back on."))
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
            "Adhan set",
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
            await ctx.send(embed=keepsake_embed("Dua list", "No duas yet. Post one in #dua-list."))
            return
        entries = sorted(duas, key=lambda d: d.get("created_at") or "", reverse=True)
        lines = [logic.format_dua_list_line(d) for d in entries[:PAGE_SIZE]]
        description = "\n".join(lines)
        if len(duas) > PAGE_SIZE:
            description += f"\n\nShowing {PAGE_SIZE} of {len(duas)}."
        await ctx.send(embed=keepsake_embed("Dua list", description))
        return
    if args[0].lower() == "search" and len(args) > 1:
        query = " ".join(args[1:])
        results = logic.search_dua_list(load_dua_list(), query)
        if not results:
            await ctx.send(embed=keepsake_embed("Dua list", f"Nothing found for '{query}'."))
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
        await ctx.send(embed=keepsake_embed("Dua list", "Marked as answered."))
        return
    await ctx.send(embed=message_embed("Use ,duas list, ,duas search <word>, or ,duas answered <message link>."))


@bot.command(name="names")
async def names_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "today":
        state = load_names()
        pending = logic.start_name(state)
        if pending is None:
            await ctx.send(embed=keepsake_embed("Allah's Names", "You learned all 99 Names."))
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
            await ctx.send(embed=keepsake_embed("Allah's Names", "No Names learned yet. Try ,names today."))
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
            await ctx.send(embed=keepsake_embed("Name saved", "Saved. Waiting for the other person's reflection."))
            return
        await ctx.send(embed=keepsake_embed("Allah's Names", logic.format_name_entry(completed)))
        return
    await ctx.send(embed=message_embed("Use ,names today, ,names learn <name> | <what it means to you>, or ,names list."))


@bot.command(name="nikahprep")
async def nikahprep_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "check":
        state = load_nikahprep()
        logic.refresh_nikahprep(state, now_iso())
        save_nikahprep(state)
        active = state.get("active")
        if not active:
            done = len([h for h in state.get("history", []) if h.get("completed")])
            await ctx.send(embed=keepsake_embed(
                "Deen prep",
                f"No goal running right now. Set one with ,nikahprep set <goal>.\n\nGoals completed so far: {done}.",
            ))
            return
        days = logic.nikahprep_days_left(active, now_iso())
        done_names = active.get("done_by_names") or []
        text = (
            f"Goal: {active.get('goal')}\n"
            f"Days left: {days} (ends {active.get('end_date')})\n"
            f"Set by: {active.get('set_by_name', 'unknown')}\n"
        )
        text += f"Done so far: {', '.join(done_names)}." if done_names else "Nobody marked it done yet."
        await ctx.send(embed=keepsake_embed("Deen prep", text))
        return
    if args[0].lower() == "set":
        goal = " ".join(args[1:]).strip()
        state = load_nikahprep()
        status, entry = logic.set_nikahprep_goal(
            state, ctx.author.id, ctx.author.display_name, goal, now_iso()
        )
        if status == "empty":
            await ctx.send(embed=message_embed("Write the goal after ,nikahprep set."))
            return
        if status == "active":
            days = logic.nikahprep_days_left(entry, now_iso())
            await ctx.send(embed=message_embed(
                f"A goal is already running: {entry.get('goal')}\n"
                f"{days} day(s) left. Cancel it with ,nikahprep cancel to set a new one."
            ))
            return
        save_nikahprep(state)
        await ctx.send(embed=keepsake_embed(
            "Deen prep",
            f"Goal for the next 14 days: {entry['goal']}\n\n"
            f"Runs until {entry['end_date']}. Mark your part done with ,nikahprep done.",
        ))
        return
    if args[0].lower() == "done":
        state = load_nikahprep()
        status, completed = logic.mark_nikahprep_done(
            state, ctx.author.id, ctx.author.display_name, now_iso()
        )
        if status == "none":
            await ctx.send(embed=message_embed("No goal is running. Set one with ,nikahprep set."))
            return
        if status == "expired":
            await ctx.send(embed=message_embed("The 14 days are up. Set a new goal with ,nikahprep set."))
            return
        if status == "already":
            await ctx.send(embed=message_embed("You already marked this one done. Waiting for the other person."))
            return
        save_nikahprep(state)
        if completed is None:
            await ctx.send(embed=keepsake_embed("Deen prep", "Marked done. Waiting for the other person to mark it too."))
            return
        await ctx.send(embed=keepsake_embed(
            "Deen prep",
            f"Goal complete: {completed.get('goal')}\n\nBoth of you did it.",
        ))
        return
    if args[0].lower() == "cancel":
        state = load_nikahprep()
        if not logic.cancel_nikahprep(state):
            await ctx.send(embed=message_embed("No goal is running."))
            return
        save_nikahprep(state)
        await ctx.send(embed=keepsake_embed("Deen prep", "Cancelled. You can set a new goal now."))
        return
    await ctx.send(embed=message_embed("Use ,nikahprep set <goal>, ,nikahprep check, ,nikahprep done, or ,nikahprep cancel."))


@bot.command(name="surah")
async def surah_prefix(ctx: commands.Context, *args: str):
    if not args or args[0].lower() == "list":
        state = load_surah()
        history = state.get("history", [])
        active = state.get("active")
        if not history and not active:
            await ctx.send(embed=keepsake_embed("Surah challenge", "No challenges yet. Try ,surah challenge Al-Ikhlas."))
            return
        parts = []
        if active:
            parts.append("Running now:\n" + logic.format_surah_challenge(active))
        entries = sorted(history, key=lambda e: e.get("started_at") or "", reverse=True)
        parts.extend(logic.format_surah_challenge(e) for e in entries[:PAGE_SIZE])
        await ctx.send(embed=keepsake_embed("Surah challenge", "\n\n".join(parts)))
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
            "Surah challenge",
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
            "Surah challenge",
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
            await ctx.send(embed=keepsake_embed("Surah challenge", "Marked done. Waiting for the other person to mark it too."))
            return
        await ctx.send(embed=keepsake_embed(
            "Surah challenge",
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
    body += "\n\n" + " · ".join(meta)
    links = []
    if verse.get("audio_url"):
        links.append(f"[Listen]({verse['audio_url']})")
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
            "audio": state.get("reciter_id", 1),
            "fields": "text_uthmani",
        },
        cache_hours=24 * 30,
    )
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None:
        return None, QURAN_NOT_ANSWERING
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
            "audio": state.get("reciter_id", 1),
            "fields": "text_uthmani",
        },
    )
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None:
        return None, QURAN_NOT_ANSWERING
    return f"Random ayah — {verse['key']}", _quran_verse_body(verse, state)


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
            return None, "No reciter by that name. Try /quran reciters."
    tid = state.get("translation_id", 20)
    payload = await fetch_quran(
        f"/verses/by_key/{key}",
        {
            "translations": f"{tid},{logic.QURAN_TRANSLITERATION_ID}",
            "audio": rid,
            "fields": "text_uthmani",
        },
        cache_hours=24 * 30,
    )
    verse = logic.parse_quran_verse(payload, tid) if payload else None
    if verse is None or not verse.get("audio_url"):
        return None, QURAN_NOT_ANSWERING
    name = logic.QURAN_RECITERS.get(rid, "Reciter")
    body = logic.format_quran_verse(verse)
    body += f"\n\n[Listen — {name}]({verse['audio_url']})"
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
# What it needs on the host: ffmpeg (for the audio) and libopus
# (for encoding it to Discord). On Railway both come from the
# image: nixpacks.toml adds ffmpeg, and libopus is found the same
# way discord.py finds it locally. If either is missing the bot
# says so plainly instead of crashing — voice_ffmpeg_ready and
# voice_ensure_opus are the checks, and every voice command
# answers with a plain error when they fail.
#
# One recitation at a time, no queue: starting a new one stops
# the old one. When the last ayah finishes, the bot says so in
# the channel and stays connected until /quran leave. Each
# recitation gets a generation id, so an after-callback from an
# old recitation can never start playing over a new one.

voice_sessions: dict[int, dict] = {}


def make_ffmpeg_source(url: str) -> discord.FFmpegPCMAudio:
    """One ayah's audio as a source discord.py can play. A tiny
    function so tests can swap it for a fake without spawning
    ffmpeg."""
    return discord.FFmpegPCMAudio(
        url,
        before_options="-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
        options="-vn",
    )


def voice_ffmpeg_ready() -> bool:
    """True when an ffmpeg binary is on this host."""
    return shutil.which("ffmpeg") is not None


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
        return (
            "Voice is not ready on this host — the opus library "
            "could not be loaded. It needs ffmpeg and libopus installed."
        )
    if not discord.opus.is_loaded():
        return (
            "Voice is not ready on this host — the opus library "
            "could not be loaded. It needs ffmpeg and libopus installed."
        )
    return None


async def fetch_quran_recitation(surah_text, from_ayah, to_ayah, reciter_id) -> tuple[list, str | None]:
    """[(verse key, audio url)] for a recitation range, in order.
    One API request for the whole surah, audio for every ayah.
    Returns ([], error) when the range is bad or Quran.com does
    not answer."""
    refs, error = logic.quran_recite_range(surah_text, from_ayah, to_ayah)
    if error is not None:
        return [], error
    chapter = logic.quran_chapter_by_name(surah_text)
    payload = await fetch_quran(
        f"/verses/by_chapter/{chapter['id']}",
        {
            "audio": reciter_id,
            "fields": "text_uthmani",
            "per_page": chapter["verses_count"],
        },
        cache_hours=24 * 30,
    )
    verses, _pagination = logic.parse_quran_verses(payload, 20) if payload else ([], None)
    if not verses:
        return [], QURAN_NOT_ANSWERING
    by_key = {verse["key"]: verse for verse in verses}
    ordered = [by_key[ref] for ref in refs if ref in by_key]
    queue, _skipped = logic.quran_recite_plan(ordered)
    if not queue:
        return [], QURAN_NOT_ANSWERING
    return queue, None


def voice_error_detail(exc: Exception) -> str:
    """'RuntimeError: PyNaCl library is not installed.' — the
    exception class plus its message, so the user sees the
    reason in Discord instead of only the class. Class only
    when the message is empty. Capped at ~120 chars and kept to
    one line, so a weird traceback line cannot flood the
    channel."""
    message = str(exc).replace("\n", " ").replace("\r", " ").strip()
    if not message:
        return type(exc).__name__
    if len(message) > 120:
        message = message[:117] + "..."
    return f"{type(exc).__name__}: {message}"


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
    if not voice_ffmpeg_ready():
        return None, "Voice is not ready on this host — ffmpeg is missing."
    opus_error = voice_ensure_opus()
    if opus_error is not None:
        return None, opus_error
    me = guild.me
    perms = channel.permissions_for(me) if me is not None else None
    if perms is not None and not logic.voice_permissions_ok(perms.connect, perms.speak):
        return None, "I need Connect and Speak in that voice channel. Re-invite me with those permissions."
    existing = guild.voice_client
    if existing is not None and existing.is_connected():
        if existing.channel == channel:
            return existing, None
        try:
            await existing.move_to(channel)
        except Exception as exc:
            return None, f"I could not move to that voice channel ({voice_error_detail(exc)})."
        return existing, None
    try:
        return await channel.connect(), None
    except Exception as exc:
        # channel.connect() can fail with things that are NOT
        # discord.DiscordException — e.g. asyncio.TimeoutError on
        # the voice handshake, or RuntimeError("PyNaCl library
        # is not installed."). Catching only DiscordException let
        # those escape to the generic error handler, which is how
        # ,quran join answered "Something went wrong." with no
        # reason at all. Say plainly what happened instead — the
        # class AND its message, so the cause is visible in
        # Discord without digging through Railway logs.
        return None, f"I could not join that voice channel ({voice_error_detail(exc)}). Check I have Connect and Speak there."


def _voice_after(guild_id: int, generation: str) -> None:
    """Called by discord.py (from the voice thread) when one ayah
    finishes — schedule the next one on the bot loop. Ignored
    when the recitation was stopped or replaced since this ayah
    started playing (the generation no longer matches)."""
    session = voice_sessions.get(guild_id)
    if session is None or session.get("stopped") or session.get("gen") != generation:
        return
    loop = session.get("loop")
    if loop is None or loop.is_closed():
        return
    asyncio.run_coroutine_threadsafe(_voice_play_next(guild_id), loop)


async def _voice_play_next(guild_id: int) -> None:
    """Play the next ayah in this guild's recitation queue. When
    the queue runs out, say so in the text channel and stop. When
    nothing at all would play (every ayah's audio failed to load),
    say that plainly instead of claiming it finished."""
    session = voice_sessions.get(guild_id)
    if session is None or session.get("stopped"):
        return
    vc = session.get("voice_client")
    if vc is None or not vc.is_connected():
        voice_sessions.pop(guild_id, None)
        return
    if vc.is_playing():
        return
    queue = session.get("queue") or []
    if not queue:
        session["current"] = None
        channel = session.get("text_channel")
        if channel is not None:
            try:
                if not session.get("played") and session.get("skipped", 0) > 0:
                    await channel.send(
                        embed=message_embed(
                            "I could not play that recitation — the audio would not load. Try again."
                        )
                    )
                else:
                    await channel.send(
                        embed=keepsake_embed(
                            "Finished reciting",
                            f"That was {session.get('label', 'the recitation')}.",
                        )
                    )
            except discord.DiscordException:
                pass
        return
    key, url = queue.pop(0)
    session["current"] = key
    try:
        source = make_ffmpeg_source(url)
    except Exception:
        # A broken source must not stall the recitation — skip
        # that ayah and try the next one.
        session["skipped"] = session.get("skipped", 0) + 1
        await _voice_play_next(guild_id)
        return
    generation = session.get("gen", "")
    try:
        vc.play(source, after=lambda _error: _voice_after(guild_id, generation))
    except Exception:
        # Playing itself failed (bad source, client gone) — skip
        # that ayah and try the next one, same as a bad source.
        session["skipped"] = session.get("skipped", 0) + 1
        await _voice_play_next(guild_id)
        return
    session["played"] = True


def voice_stop(guild_id: int) -> bool:
    """Stop the recitation, stay in the voice channel. Returns
    False when nothing was reciting."""
    session = voice_sessions.get(guild_id)
    if session is None:
        return False
    session["stopped"] = True
    session["queue"] = []
    session["current"] = None
    vc = session.get("voice_client")
    if vc is not None and vc.is_playing():
        try:
            vc.stop()
        except Exception:
            # A disconnected client must not turn a stop into a
            # crash — the recitation is already marked stopped.
            pass
    return True


async def voice_leave(guild_id: int) -> bool:
    """Leave the voice channel. Returns False when the bot was
    not in one."""
    session = voice_sessions.pop(guild_id, None)
    vc = session.get("voice_client") if session else None
    if vc is None:
        return False
    try:
        await vc.disconnect()
    except Exception:
        # Already gone, or the disconnect itself failed — either
        # way the session is cleared and the bot is out.
        pass
    return True


async def voice_recite(guild, member, text_channel, surah_text, from_ayah, to_ayah, state) -> tuple[str | None, str]:
    """Join (if needed) and start reciting a range. Returns
    (title, body), or (None, plain error) when it cannot start.
    Starting a new recitation stops any old one."""
    queue, error = await fetch_quran_recitation(
        surah_text, from_ayah, to_ayah, state.get("reciter_id", 1)
    )
    if error is not None:
        return None, error
    vc, join_error = await voice_join(member, guild)
    if join_error is not None:
        return None, join_error
    chapter = logic.quran_chapter_by_name(surah_text)
    label = f"{chapter['name_simple']} {queue[0][0]}–{queue[-1][0]}"
    old = voice_sessions.get(guild.id)
    if old is not None:
        old["stopped"] = True
        old_vc = old.get("voice_client")
        if old_vc is not None and old_vc.is_playing():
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
    voice_sessions[guild.id] = {
        "voice_client": vc,
        "queue": list(queue),
        "current": None,
        "text_channel": text_channel,
        "label": label,
        "loop": loop,
        "gen": uuid.uuid4().hex,
        "stopped": False,
        "played": False,
        "skipped": 0,
    }
    reciter = logic.QURAN_RECITERS.get(state.get("reciter_id", 1), "Reciter")
    await _voice_play_next(guild.id)
    return (
        f"Reciting — {label}",
        f"{len(queue)} ayahs, recited by {reciter}.\n\n"
        "Stop it with /quran stop, leave with /quran leave.",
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
    title, body = await quran_random_data(load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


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
    title, body = await quran_daily_data(load_quran())
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
    await interaction.followup.send(embed=keepsake_embed(title, body))


@quran_group.command(name="translation", description="Set the translation for Quran text")
@app_commands.describe(name="Translation name, e.g. Saheeh International")
async def quran_translation_slash(interaction: discord.Interaction, name: str):
    state = load_quran()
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


@quran_group.command(name="translations", description="The translations the bot can use")
async def quran_translations_slash(interaction: discord.Interaction):
    lines = [
        f"{tid} — {name}" for tid, name in logic.QURAN_TRANSLATIONS_EN.items()
    ]
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Translations",
            "\n".join(lines)
            + "\n\nSaheeh International is the default. Change it with "
            "/quran translation <name>. Quran.com has many more in other "
            "languages — ask for one and it can be added.",
        ),
    )


@quran_group.command(name="reciter", description="Set the reciter for Quran audio")
@app_commands.describe(name="Reciter name, e.g. Afasy")
async def quran_reciter_slash(interaction: discord.Interaction, name: str):
    state = load_quran()
    if not logic.set_quran_reciter(state, name):
        await interaction.response.send_message(
            embed=message_embed("No reciter by that name. Try /quran reciters."),
            ephemeral=True,
        )
        return
    save_quran(state)
    rid = state.get("reciter_id", 1)
    await interaction.response.send_message(
        embed=message_embed(f"Reciter is now {logic.QURAN_RECITERS[rid]}."),
    )


@quran_group.command(name="reciters", description="The reciters the bot can use")
async def quran_reciters_slash(interaction: discord.Interaction):
    lines = [
        f"{rid} — {name}" for rid, name in logic.QURAN_RECITERS.items()
    ]
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Reciters",
            "\n".join(lines)
            + "\n\nChange yours with /quran reciter <name>.",
        ),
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
            embed=keepsake_embed("Quran bookmarks", "No bookmarks yet. Save one with /quran bookmark 2:152."),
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
        embed=keepsake_embed("Quran bookmarks", body)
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
    await interaction.response.send_message(
        embed=keepsake_embed(
            "Joined voice",
            f"I joined {vc.channel.mention}. Recite with /quran recite 36.",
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
    title, body = await voice_recite(
        interaction.guild,
        interaction.user,
        interaction.channel,
        surah,
        from_ayah,
        to_ayah,
        load_quran(),
    )
    if title is None:
        await interaction.followup.send(embed=message_embed(body), ephemeral=True)
        return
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
            embed=message_embed("Recitation stopped.")
        )
    else:
        await interaction.response.send_message(
            embed=message_embed("Nothing is reciting right now."), ephemeral=True
        )


@quran_group.command(name="leave", description="Leave the voice channel")
async def quran_leave_slash(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            embed=message_embed("Run this inside your server."), ephemeral=True
        )
        return
    if await voice_leave(interaction.guild.id):
        await interaction.response.send_message(
            embed=message_embed("Left the voice channel.")
        )
    else:
        await interaction.response.send_message(
            embed=message_embed("I am not in a voice channel."), ephemeral=True
        )


bot.tree.add_command(quran_group)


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
            ",quran recite 36, ,quran stop, or ,quran leave."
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
            "Translations",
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
        await ctx.send(embed=keepsake_embed("Reciters", "\n".join(lines)))
    elif sub == "join":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        vc, error = await voice_join(ctx.author, ctx.guild)
        if error is not None:
            await ctx.send(embed=message_embed(error))
            return
        await ctx.send(embed=keepsake_embed(
            "Joined voice",
            f"I joined {vc.channel.mention}. Recite with {ctx.prefix}quran recite 36.",
        ))
    elif sub == "recite" and rest:
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        from_ayah = int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else None
        to_ayah = int(rest[2]) if len(rest) > 2 and rest[2].isdigit() else None
        await _send(await voice_recite(
            ctx.guild, ctx.author, ctx.channel, rest[0], from_ayah, to_ayah, state
        ))
    elif sub == "stop":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        if voice_stop(ctx.guild.id):
            await ctx.send(embed=message_embed("Recitation stopped."))
        else:
            await ctx.send(embed=message_embed("Nothing is reciting right now."))
    elif sub == "leave":
        if ctx.guild is None:
            await ctx.send(embed=message_embed("Run this inside your server."))
            return
        if await voice_leave(ctx.guild.id):
            await ctx.send(embed=message_embed("Left the voice channel."))
        else:
            await ctx.send(embed=message_embed("I am not in a voice channel."))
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
            await ctx.send(embed=keepsake_embed("Quran bookmarks", "No bookmarks yet. Save one with ,quran bookmark 2:152."))
            return
        lines = [
            f"[{logic.format_quran_bookmark(e)}]({logic.quran_verse_url(e.get('key', ''))})"
            for e in bookmarks[:PAGE_SIZE]
        ]
        body = "\n".join(lines)
        if len(bookmarks) > PAGE_SIZE:
            body += f"\n\nShowing {PAGE_SIZE} of {len(bookmarks)}."
        await ctx.send(embed=keepsake_embed("Quran bookmarks", body))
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
            ",quran recite 36, ,quran stop, or ,quran leave."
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
    return keepsake_embed("Pots", "\n\n".join(parts))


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
    """Paged search results. Stateless enough to rebuild: results
    are held on the view; duplicate taps are harmless re-renders."""

    def __init__(self, query: str, results: list, requester_id: int, page: int = 0):
        super().__init__(timeout=600)
        self.query = query
        self.results = results
        self.requester_id = requester_id
        self.page = page
        self._busy = False
        prev = discord.ui.Button(label="‹ Prev", style=discord.ButtonStyle.secondary,
                                 custom_id="keepsake_search_prev")
        prev.callback = self.go_prev
        self.add_item(prev)
        nxt = discord.ui.Button(label="Next ›", style=discord.ButtonStyle.secondary,
                                custom_id="keepsake_search_next")
        nxt.callback = self.go_next
        self.add_item(nxt)

    def embed(self) -> discord.Embed:
        total_pages = max(1, (len(self.results) + PAGE_SIZE - 1) // PAGE_SIZE)
        page = self.page % total_pages
        tags = STORE.tags_by_key()
        lines = [
            records_mod.format_result_line(r, tags.get(r["record"]["dedupe_key"]))
            for r in self.results[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
        ]
        description = "\n\n".join(lines) if lines else "Nothing found."
        if len(description) > 3900:
            description = description[:3897] + "..."
        embed = keepsake_embed(f"Search — {self.query}", description)
        embed.set_footer(text=f"Page {page + 1} of {total_pages} — {len(self.results)} found")
        return embed

    async def _turn(self, interaction, delta: int):
        if interaction.user.id != self.requester_id and not is_authorized(interaction.user.id):
            await _deny_interaction(interaction, "Run your own search to page through it.")
            return
        if self._busy:
            return
        self._busy = True
        try:
            total_pages = max(1, (len(self.results) + PAGE_SIZE - 1) // PAGE_SIZE)
            self.page = (self.page + delta) % total_pages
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
            "Search",
            f"Nothing found for “{query}”. Try fewer words, a month like "
            "2026-12, or a kind like sunset, pets, movie, cooked."), None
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
    await interaction.followup.send(embed=embed, view=view)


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
    await interaction.followup.send(embed=keepsake_embed("Timeline", text[:3900]))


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
    await ctx.send(embed=keepsake_embed("Timeline", text[:3900]))


@bot.tree.command(name="stats", description="How much you have saved, by kind")
async def stats_slash(interaction: discord.Interaction):
    text = await asyncio.to_thread(
        lambda: stats_text_paged(interaction.user.id))
    await interaction.response.send_message(embed=keepsake_embed("Keepsake stats", text[:3900]))


@bot.command(name="stats")
async def stats_prefix(ctx: commands.Context):
    text = await asyncio.to_thread(
        lambda: stats_text_paged(ctx.author.id))
    await ctx.send(embed=keepsake_embed("Keepsake stats", text[:3900]))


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
            embed=message_embed("That tag is already on it, or the database is unavailable. Check ,health."),
            ephemeral=True)
        return
    await interaction.response.send_message(
        embed=keepsake_embed("Tagged", f"Tagged #{clean}. Find it with /search tag:{clean}"))


@tag_group.command(name="list", description="Every tag you have used")
async def tag_list_slash(interaction: discord.Interaction):
    tags = STORE.all_tags()
    text = "\n".join(f"#{tag} — {n}" for tag, n in tags) or "No tags yet. Tag a photo with /tag add."
    await interaction.response.send_message(embed=keepsake_embed("Tags", text[:3900]))


bot.tree.add_command(tag_group)


@bot.command(name="tag")
async def tag_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "list":
        tags = STORE.all_tags()
        text = "\n".join(f"#{tag} — {n}" for tag, n in tags) or "No tags yet. Tag a photo with `,tag add <link> <tag>`."
        await ctx.send(embed=keepsake_embed("Tags", text[:3900]))
        return
    if len(args) >= 3 and args[0].lower() == "add":
        record = _record_for_link(args[1])
        clean = args[2].strip().lower().lstrip("#")[:40]
        if record is None or not STORE.add_tag(record["dedupe_key"], clean, ctx.author.id):
            await ctx.send(embed=message_embed("Could not tag that. Check the photo link, or it is already tagged. Nothing was saved."))
            return
        await ctx.send(embed=keepsake_embed("Tagged", f"Tagged #{clean}. Find it with `,search tag:{clean}`"))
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
            embed=message_embed("Those are already linked, or the database is unavailable. Check /health."),
            ephemeral=True)
        return
    await interaction.response.send_message(
        embed=keepsake_embed("Linked", f"Linked: {first['title'][:60]} ↔ {second['title'][:60]}"))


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
    await ctx.send(embed=keepsake_embed("Linked", f"Linked: {first['title'][:60]} ↔ {second['title'][:60]}"))


anniversary_group = app_commands.Group(name="anniversary", description="Important dates")


@anniversary_group.command(name="add", description="Save an important date")
@app_commands.describe(date="Date like 2026-12-02", label="What the date is")
async def anniversary_add_slash(interaction: discord.Interaction, date: str, label: str):
    ok, text = add_anniversary(date, label, interaction.user)
    await interaction.response.send_message(
        embed=keepsake_embed("Important date", text) if ok else message_embed(text),
        ephemeral=not ok)


@anniversary_group.command(name="list", description="Your important dates")
async def anniversary_list_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=keepsake_embed("Important dates", anniversary_list_text()))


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
    return True, f"Saved {entry['date']} — {entry['label']}."


def anniversary_list_text() -> str:
    dates = sorted(load_anniversaries(), key=lambda d: d.get("date") or "")
    if not dates:
        return "No important dates yet. Add one with /anniversary add."
    today = datetime.now(timezone.utc).date()
    lines = []
    for entry in dates:
        try:
            when = datetime.strptime(entry["date"], "%Y-%m-%d").date()
            years = today.year - when.year - ((today.month, today.day) < (when.month, when.day))
            suffix = f" — {years} year(s)" if years > 0 else ""
        except (ValueError, KeyError):
            suffix = ""
        lines.append(f"{entry.get('date')} — {entry.get('label')}{suffix}")
    return "\n".join(lines)


@bot.command(name="anniversary")
async def anniversary_prefix(ctx: commands.Context, *args: str):
    if args and args[0].lower() == "add" and len(args) >= 3:
        ok, text = add_anniversary(args[1], " ".join(args[2:]), ctx.author)
        await ctx.send(embed=keepsake_embed("Important date", text) if ok else message_embed(text))
        return
    if not args or args[0].lower() == "list":
        await ctx.send(embed=keepsake_embed("Important dates", anniversary_list_text()))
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
            embed=keepsake_embed("Restore", text) if ok else message_embed(text))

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
            "Nothing was changed. The owner can run it, or set "
            "KEEPSAKE_OWNER_IDS on Railway."))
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
                f"{path.name} ({size_kb} KB) — every store plus the database, "
                f"kept on the volume (newest {SETTINGS.backup_keep} kept)."
                + ("\nAttached here too — save it somewhere safe." if files
                   else "\nToo large to attach; it is safe on the volume.")),
            files=files)
        return True
    if action == "list":
        backups = backup_mod.list_backups(DATA_DIR)
        if not backups:
            await send(embed=keepsake_embed("Backups", "No full backups yet. Run /backup full."))
            return True
        lines = [f"{p.name} — {max(1, p.stat().st_size // 1024)} KB" for p in backups[:PAGE_SIZE]]
        await send(embed=keepsake_embed("Backups", "\n".join(lines)))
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
        await send(embed=keepsake_embed("Restore", text) if ok else message_embed(text))
        return True
    await send(embed=message_embed(
        "Use /backup for counts, /backup full, /backup list, or /backup restore. Nothing was changed."))
    return True


# ---------------------------------------------------------------- onboarding

def _onboard_lines(guild) -> tuple[str, str]:
    auth_line = (
        f"Current auth mode: {SETTINGS.auth_mode}. "
        + ("Only the listed people can use Keepsake."
           if AUTH.configured else
           "Anyone in this server can use Keepsake until the owner "
           "sets KEEPSAKE_USER_IDS."))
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
            "Reminders", "No reminders set. Try /remind add."))
        return
    lines = [reminders_mod.format_reminder(r) for r in mine[:PAGE_SIZE]]
    if len(mine) > PAGE_SIZE:
        lines.append(f"\nShowing {PAGE_SIZE} of {len(mine)}.")
    await interaction.response.send_message(
        embed=keepsake_embed("Reminders", "\n".join(lines)))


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
        embed=keepsake_embed("Reminders", "Cancelled."))


bot.tree.add_command(remind_group)


@bot.command(name="remind")
async def remind_prefix(ctx: commands.Context, *args: str):
    """`,remind add in 2h | call mum`, `,remind list`,
    `,remind cancel <id>`, `,remind tz America/Los_Angeles`."""
    if not args or args[0].lower() == "list":
        mine = reminders_mod.list_reminders(load_reminders(), ctx.author.id)
        text = "\n".join(reminders_mod.format_reminder(r) for r in mine[:PAGE_SIZE]) \
            or "No reminders set. Try `,remind add in 2h | call mum`."
        await ctx.send(embed=keepsake_embed("Reminders", text))
        return
    sub = args[0].lower()
    if sub == "cancel" and len(args) > 1:
        state = load_reminders()
        if reminders_mod.cancel_reminder(state, args[1], ctx.author.id):
            save_reminders(state)
            await ctx.send(embed=keepsake_embed("Reminders", "Cancelled."))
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
            "Reminders", f"Your timezone is saved as {label_or_error}."))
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
            "Reminder set", reminders_mod.format_reminder(reminder)))
        return
    await ctx.send(embed=message_embed(
        "Use `,remind add in 2h | call mum`, `,remind list`, "
        "`,remind cancel <id>`, or `,remind tz America/Los_Angeles`."))



# ---------------------------------------------------------------- health / admin / delete

def health_text(guild=None) -> str:
    backups = backup_mod.list_backups(DATA_DIR)
    voice = {"ffmpeg": "yes" if shutil.which("ffmpeg") else "no",
             "opus": "yes" if discord.opus.is_loaded() else "no",
             "nacl": _nacl_status()}
    tasks_status = {
        "adhan": adhan_loop.is_running(),
        "backup": backup_loop.is_running(),
        "daily-memory": daily_memory_loop.is_running(),
        "reading": reading_task is not None and not reading_task.done(),
        "reminders": reminder_loop.is_running(),
        "metrics": metrics_loop.is_running(),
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
                                 ("ready (JSON-only)" if bot.is_ready() else "starting"),
                    "Encryption": (
                        "on (sealed content encrypted at rest)"
                        if CRYPTO.enabled and not STORE.sealed_error else
                        f"PROBLEM — {STORE.sealed_error or CRYPTO.detail}"
                        if (STORE.sealed_error or SETTINGS.encryption_key) else
                        "off (sealed content is access-controlled plaintext; "
                        "set KEEPSAKE_ENCRYPTION_KEY to encrypt)")})
    return text + "\n\n" + METRICS.text()


@bot.tree.command(name="health", description="Check the bot, database and backups")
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
        embed=keepsake_embed("Keepsake health", health_text(interaction.guild)[:3900]),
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
    await ctx.send(embed=keepsake_embed("Keepsake health", health_text(ctx.guild)[:3900]),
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
        embed=keepsake_embed("Deleted", f"Removed {total} entries for that person. "
                             "A backup from before the deletion is on the volume."),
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
        "A backup from before the deletion is on the volume."))


# ---------------------------------------------------------------- background tasks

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
                            embed=keepsake_embed("Daily Keepsake backup", path.name),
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
    channel_id = SETTINGS.daily_memory_channel_id
    if not channel_id:
        return
    try:
        channel = bot.get_channel(channel_id)
        if channel is None:
            return
        today = datetime.now(timezone.utc).date().isoformat()
        found = await asyncio.to_thread(
            lambda: records_mod.on_this_day(all_records_fresh(), today))
        anniversaries = [d for d in load_anniversaries()
                         if (d.get("date") or "")[5:10] == today[5:10]]
        if not found and not anniversaries:
            return
        lines = [f"On this day — {today}"]
        for entry in anniversaries:
            lines.append(f"Important date: {entry.get('label')} ({entry.get('date')})")
        tags = STORE.tags_by_key()
        for record in found[:5]:
            lines.append(records_mod.format_result_line(
                {"record": record, "reasons": ["on this day"]},
                tags.get(record["dedupe_key"])))
        await channel.send(embed=keepsake_embed("Keepsake", "\n\n".join(lines)[:3900]))
    except Exception:
        logger.exception("Daily memory failed")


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

"""Guided onboarding wizard state + step copy.

Progress is persisted per user in the onboarding store, so the
wizard survives restarts: running /onboard again resumes where
that person left off. Dynamic facts (channel status, auth mode)
are injected by bot.py; no user ids are ever shown here.
"""

from __future__ import annotations

STEPS = [
    ("welcome", "Welcome to Keepsake",
     "Keepsake is a private memory keeper for two people. Photos, "
     "sealed letters, love notes, date/movie/cook picks, and deen "
     "features — saved, searchable, and backed up.\n\n"
     "This short tour takes a minute. Tap Next, or Restart any time."),
    ("privacy", "How privacy works",
     "Sealed letters and duas only open for the people they are for. "
     "Search never quotes sealed text to anyone else.\n\n"
     "{auth_line}"),
    ("channels", "Your channels",
     "{channel_line}\n\n"
     "Photos posted in #memories save themselves. #future-home and "
     "#pets have their own boards. If a channel is missing, the "
     "server owner can run /setup — it reuses what already exists."),
    ("second", "Authorizing the second member",
     "Invite the other person to this private server. To lock "
     "Keepsake to exactly the two of you, the owner sets "
     "KEEPSAKE_USER_IDS on Railway (both Discord user ids, comma "
     "separated) and redeploys — no code change needed.\n\n"
     "{auth_line}"),
    ("photo", "Your first photo",
     "Post a photo in #memories with a caption, or run /vault add "
     "and tap the photo option to pick from your camera roll.\n\n"
     "Then try /vault list to see it saved."),
    ("search", "Finding things again",
     "Run /search in plain words: “first sunset”, “pictures from "
     "December”, “the day we cooked”. It searches photos, notes, "
     "letters (metadata only for anyone else), movies, pets, and "
     "more — and says why each result matched."),
    ("backup", "Backups",
     "Keepsake backs itself up daily to the Railway volume. The "
     "owner can run /backup full any time for a zip of everything, "
     "and /backup restore to bring one back (it asks first, and "
     "snapshots current data before replacing anything)."),
    ("done", "You are set",
     "That is the tour. /help lists every command by category, "
     "and /onboard replays this whenever you want.\n\n"
     "Start with a photo in #memories."),
]

STEP_KEYS = [step[0] for step in STEPS]


def new_state() -> dict:
    return {"users": {}}


def progress_for(state: dict, user_id) -> dict:
    users = state.setdefault("users", {})
    entry = users.get(str(user_id))
    if not isinstance(entry, dict):
        entry = {"step": 0, "completed": False}
        users[str(user_id)] = entry
    entry["step"] = max(0, min(int(entry.get("step") or 0), len(STEPS) - 1))
    return entry


def advance(state: dict, user_id, delta: int, now_iso: str) -> dict:
    entry = progress_for(state, user_id)
    entry["step"] = max(0, min(entry["step"] + delta, len(STEPS) - 1))
    if entry["step"] == len(STEPS) - 1:
        entry["completed"] = True
    entry["updated_at"] = now_iso
    return entry


def restart(state: dict, user_id, now_iso: str) -> dict:
    entry = progress_for(state, user_id)
    entry["step"] = 0
    entry["completed"] = False
    entry["updated_at"] = now_iso
    return entry


def render_step(state: dict, user_id, *, auth_line: str,
                channel_line: str) -> tuple[str, str, int, int]:
    """(title, body, step_index, total_steps) for the user's step."""
    entry = progress_for(state, user_id)
    _key, title, body = STEPS[entry["step"]]
    body = body.replace("{auth_line}", auth_line).replace(
        "{channel_line}", channel_line)
    return title, body, entry["step"], len(STEPS)

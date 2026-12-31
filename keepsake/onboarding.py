"""Guided onboarding wizard state + step copy.

Progress is persisted per user in the onboarding store, so the
wizard survives restarts: running /onboard again resumes where
that person left off. Dynamic facts (channel status, auth mode)
are injected by bot.py; no user ids are ever shown here.
"""

from __future__ import annotations

STEPS = [
    ("welcome", "keepsake",
     "for the two of you. photos, letters, notes, deen — saved here."),
    ("privacy", "private",
     "sealed letters and duas only open for who they are for.\n\n"
     "{auth_line}"),
    ("channels", "channels",
     "{channel_line}\n\n"
     "photos in #memories save themselves. deen boards live in #deen, "
     "prayer times in #adhan, an ayah each morning in #quran, "
     "countdowns in #countdowns."),
    ("second", "the other person",
     "the owner runs /lock and picks the other person. "
     "after that, nobody else can use keepsake.\n\n{auth_line}"),
    ("photo", "first photo",
     "post one in #memories, or /vault add and pick from your camera roll. "
     "up to five at once."),
    ("search", "finding things",
     "/search in plain words. photo results show the photo."),
    ("backup", "backup",
     "a full backup is DM'd to the owner each week. "
     "/backup weekly off stops it."),
    ("done", "done",
     "/help lists everything. each evening you get one check-in DM "
     "if something is open — done or not yet, and the boards update."),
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

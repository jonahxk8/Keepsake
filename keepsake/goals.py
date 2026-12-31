"""Deen goals + nikah prep boards (v10.3).

Two separate systems, same board treatment:

* Deen goals — general goals, several at once (/goal add).
* Nikah prep — its own single goal/timeline (/nikahprep), migrated
  in as its own board, never merged into deen goals.

Each goal has a day-by-day log per person (done / not yet /
missed), a live board message in #deen that is edited in place,
and a small chart image. This module is pure logic + chart
rendering; bot.py owns Discord and persistence.
"""

from __future__ import annotations

import hashlib
import io
import uuid
from datetime import date, timedelta

from keepsake.v103 import human_date

DONE, NOTYET, MISSED = "done", "notyet", "missed"


def new_state() -> dict:
    return {"goals": []}


def ensure_state(state: dict | None) -> dict:
    if not isinstance(state, dict) or not isinstance(state.get("goals"), list):
        return new_state()
    return state


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def make_goal(kind: str, title: str, start: date, days: int,
              people: list[dict], created_by=None) -> dict:
    days = max(1, min(int(days), 365))
    return {
        "id": uuid.uuid4().hex[:10],
        "kind": kind,  # "deen" | "nikahprep"
        "title": (title or "").strip()[:120],
        "start": start.isoformat(),
        "end": (start + timedelta(days=days - 1)).isoformat(),
        "people": [{"id": int(p["id"]), "name": p.get("name") or "unknown"}
                   for p in people if p.get("id")],
        "log": {},  # {date: {user_id: done|notyet|missed}}
        "board": {"guild_id": None, "channel_id": None, "message_id": None},
        "status": "active",  # active | complete | ended
        "created_by": int(created_by) if created_by else None,
        "migrated_done_by": [],
    }


def goal_days(goal: dict) -> list[date]:
    start, end = _day(goal.get("start")), _day(goal.get("end"))
    if start is None or end is None or end < start:
        return []
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def active_goals(state: dict, kind: str | None = None) -> list[dict]:
    return [g for g in state.get("goals") or []
            if g.get("status") == "active"
            and (kind is None or g.get("kind") == kind)]


def find_goal(state: dict, goal_id: str) -> dict | None:
    return next((g for g in state.get("goals") or []
                 if g.get("id") == goal_id), None)


def log_day(goal: dict, user_id, day: date, status: str) -> bool:
    """Record one person's day. Exactly one entry per person per
    day; a later done can replace not-yet/missed (they did it),
    but a done is never downgraded by a stray not-yet."""
    if status not in (DONE, NOTYET, MISSED):
        return False
    if day not in goal_days(goal):
        return False
    entries = goal.setdefault("log", {}).setdefault(day.isoformat(), {})
    current = entries.get(str(user_id))
    if current == DONE and status != DONE:
        return False
    if current == status:
        return False
    entries[str(user_id)] = status
    return True


def backfill_missed(goal: dict, today: date) -> int:
    """Past days with no answer become missed — honestly, never
    silently done. Today stays pending. Returns days filled."""
    filled = 0
    for day in goal_days(goal):
        if day >= today:
            continue
        entries = goal.setdefault("log", {}).setdefault(day.isoformat(), {})
        for person in goal.get("people") or []:
            if str(person["id"]) not in entries:
                entries[str(person["id"])] = MISSED
                filled += 1
    return filled


def person_stats(goal: dict, user_id, today: date) -> dict:
    days = goal_days(goal)
    elapsed = [d for d in days if d <= today]
    log = goal.get("log") or {}
    done = sum(1 for d in elapsed
               if (log.get(d.isoformat()) or {}).get(str(user_id)) == DONE)
    # Current streak: consecutive done days ending today/yesterday.
    streak = 0
    cursor = today if today in days else (days[-1] if days else today)
    if (log.get(cursor.isoformat()) or {}).get(str(user_id)) != DONE:
        cursor -= timedelta(days=1)
    while cursor in days and \
            (log.get(cursor.isoformat()) or {}).get(str(user_id)) == DONE:
        streak += 1
        cursor -= timedelta(days=1)
    best, run = 0, 0
    for day in days:
        if (log.get(day.isoformat()) or {}).get(str(user_id)) == DONE:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return {"done": done, "elapsed": len(elapsed), "total_days": len(days),
            "streak": streak, "best_streak": best,
            "pct": round(100 * done / len(elapsed)) if elapsed else 0}


def refresh_status(goal: dict, today: date) -> bool:
    """Mark complete once the timeline has finished. Returns True
    when this call finished it (board becomes the final summary)."""
    if goal.get("status") != "active":
        return False
    end = _day(goal.get("end"))
    if end is not None and today > end:
        backfill_missed(goal, today)
        goal["status"] = "complete"
        return True
    return False


def _cell(goal: dict, user_id, day: date, today: date) -> str:
    status = ((goal.get("log") or {}).get(day.isoformat()) or {}).get(str(user_id))
    if status == DONE:
        return "■"
    if status in (MISSED, NOTYET):
        return "·" if day < today else "□"
    if day < today:
        return "·"
    if day == today:
        return "□"
    return "▢"


def board_text(goal: dict, today: date) -> str:
    """Plain minimal board: grid per person, progress, streaks."""
    days = goal_days(goal)
    label = "nikah prep" if goal.get("kind") == "nikahprep" else "deen goal"
    lines = [f"{label} · {goal.get('title')}",
             f"{human_date(goal.get('start'))} – {human_date(goal.get('end'))}"]
    if goal.get("migrated_done_by"):
        lines.append("marked done before boards: "
                     + ", ".join(goal["migrated_done_by"]))
    lines.append("")
    for person in goal.get("people") or []:
        grid = "".join(_cell(goal, person["id"], d, today) for d in days)
        stats = person_stats(goal, person["id"], today)
        lines.append(f"{person['name']}")
        lines.append(grid)
        lines.append(f"{stats['done']}/{stats['elapsed']} days · "
                     f"{stats['pct']}% · streak {stats['streak']}")
        lines.append("")
    if goal.get("status") == "complete":
        lines.append(final_summary(goal, today))
    elif goal.get("status") == "ended":
        lines.append("ended early")
    else:
        left = max(0, ((_day(goal.get("end")) or today) - today).days)
        total_done = sum(person_stats(goal, p["id"], today)["done"]
                         for p in goal.get("people") or [])
        elapsed = max(1, sum(person_stats(goal, p["id"], today)["elapsed"]
                             for p in goal.get("people") or []))
        bar_len = 14
        filled = round(bar_len * total_done / elapsed)
        lines.append("■" * filled + "□" * (bar_len - filled)
                     + f"  {round(100 * total_done / elapsed)}%")
        lines.append(f"{left} day{'s' if left != 1 else ''} left · "
                     f"check-in each evening, or /goal done")
    return "\n".join(lines).strip()


def final_summary(goal: dict, today: date) -> str:
    days = goal_days(goal)
    lines = ["finished"]
    total_done, total_possible = 0, 0
    for person in goal.get("people") or []:
        stats = person_stats(goal, person["id"], max(today, days[-1] if days else today))
        total_done += stats["done"]
        total_possible += len(days)
        lines.append(f"{person['name']}: {stats['done']}/{len(days)} · "
                     f"best streak {stats['best_streak']}")
    pct = round(100 * total_done / total_possible) if total_possible else 0
    lines.append(f"together: {pct}%")
    return "\n".join(lines)


def nikahprep_goal_id(active: dict) -> str:
    raw = f"{active.get('start_date')}|{active.get('end_date')}|{active.get('goal')}"
    return "nikah-" + hashlib.sha256(raw.encode()).hexdigest()[:10]


def migrate_nikahprep(state: dict, active: dict | None,
                      people: list[dict]) -> dict | None:
    """Bring the live nikah prep goal in as its own board, keeping
    its timeline. Existing done marks are kept as a note, not
    backdated into days we do not know about."""
    if not active:
        return None
    goal_id = nikahprep_goal_id(active)
    existing = find_goal(state, goal_id)
    if existing is not None:
        return existing
    start = _day(active.get("start_date")) or date.today()
    end = _day(active.get("end_date")) or start
    goal = make_goal("nikahprep", active.get("goal") or "nikah prep",
                     start, max(1, (end - start).days + 1), people,
                     created_by=active.get("set_by_id"))
    goal["id"] = goal_id
    goal["end"] = end.isoformat()
    goal["migrated_done_by"] = list(active.get("done_by_names") or [])
    state.setdefault("goals", []).append(goal)
    return goal


def chart_png(goal: dict, today: date) -> bytes:
    """Clean minimal chart: one row per person, a cell per day,
    plus a cumulative completion line. Pillow, no matplotlib."""
    from PIL import Image, ImageDraw

    days = goal_days(goal) or [today]
    people = goal.get("people") or [{"id": 0, "name": ""}]
    cell = max(10, min(26, 560 // max(1, len(days))))
    label_w, top, row_h = 110, 44, cell + 26
    width = label_w + cell * len(days) + 24
    height = top + row_h * len(people) + 90
    img = Image.new("RGB", (width, height), (24, 24, 27))
    draw = ImageDraw.Draw(img)
    ink, dim, accent = (235, 235, 235), (120, 120, 128), (190, 220, 190)
    title = (goal.get("title") or "")[:48]
    draw.text((16, 14), title, fill=ink)
    draw.text((16, 28), f"{human_date(goal.get('start'))} - {human_date(goal.get('end'))}",
              fill=dim)
    log = goal.get("log") or {}
    for row, person in enumerate(people):
        y = top + row * row_h
        draw.text((16, y + 2), str(person["name"])[:14], fill=ink)
        for col, day in enumerate(days):
            x = label_w + col * cell
            status = (log.get(day.isoformat()) or {}).get(str(person["id"]))
            if status == DONE:
                colour = accent
            elif day < today:
                colour = (70, 70, 76)
            elif day == today:
                colour = (150, 150, 158)
            else:
                colour = (44, 44, 50)
            draw.rounded_rectangle(
                [x, y, x + cell - 3, y + cell - 3], radius=3, fill=colour)
    # Cumulative % line across elapsed days (both people together).
    elapsed = [d for d in days if d <= today]
    chart_y = top + row_h * len(people) + 10
    chart_h = 56
    draw.line([label_w, chart_y + chart_h, label_w + cell * len(days),
               chart_y + chart_h], fill=(70, 70, 76))
    if elapsed and people:
        points = []
        done_so_far = 0
        for index, day in enumerate(elapsed):
            done_so_far += sum(
                1 for p in people
                if (log.get(day.isoformat()) or {}).get(str(p["id"])) == DONE)
            pct = done_so_far / ((index + 1) * len(people))
            x = label_w + index * cell + cell // 2
            y = chart_y + chart_h - int(pct * chart_h)
            points.append((x, y))
        if len(points) > 1:
            draw.line(points, fill=accent, width=2)
        for point in points:
            draw.ellipse([point[0] - 2, point[1] - 2,
                          point[0] + 2, point[1] + 2], fill=accent)
        draw.text((16, chart_y + 18), "together %", fill=dim)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()

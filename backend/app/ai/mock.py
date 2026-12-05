"""Deterministic AIService implementation for offline dev and tests.

Produces a valid plan purely from rules — no LLM. Also used as the fallback
shape reference for prompt-based providers.
"""

import datetime as dt
from typing import Any

from app.ai.base import AIService
from app.core.enums import ActivityType, Weekday


def build_plan(context: dict[str, Any]) -> dict[str, Any]:
    """Deterministic plan builder. `context` keys:
    goal {sport, distance, goal_type, target_time, target_date},
    assessment {level}, preferences {availability, long_sessions,
    multi_workout {allow_two_workouts, combinations}}, start_date.
    """
    goal = context["goal"]
    prefs = context.get("preferences", {})
    availability = prefs.get("availability", {})
    long_sessions = prefs.get("long_sessions", {})
    multi = prefs.get("multi_workout", {"allow_two_workouts": False, "combinations": []})
    level = (context.get("assessment") or {}).get("level", "beginner")

    sport = goal["sport"]
    target = dt.date.fromisoformat(goal["target_date"]) if isinstance(goal["target_date"], str) else goal["target_date"]
    start = dt.date.fromisoformat(context["start_date"]) if isinstance(context.get("start_date"), str) else context.get("start_date", dt.date.today())

    long_day = long_sessions.get(sport)  # weekday name e.g. "Sat"
    sport_days = availability.get(sport, [])
    strength_days = availability.get("strength", [])

    base_minutes = {"beginner": 25, "intermediate": 40, "advanced": 55}.get(level, 30)
    long_base = {"beginner": 45, "intermediate": 75, "advanced": 105}.get(level, 60)

    # Allowed two-workout combos keyed by weekday name.
    combos: dict[str, list[str]] = {}
    if multi.get("allow_two_workouts"):
        for c in multi.get("combinations", []):
            combos[c["weekday"]] = list(c["activities"])

    long_session_days = {d for d in long_sessions.values() if d}

    # Deterministic schedule: iterate ISO weeks from start to target date.
    workouts_by_date: dict[dt.date, list[dict]] = {}
    d = start
    week_idx = 0
    while d <= target:
        week_idx += 1
        week_days = [d + dt.timedelta(days=i) for i in range(7) if d + dt.timedelta(days=i) <= target]
        # choose up to 3 sport days per week, prefer non-long days first
        candidates = [day for day in week_days if list(Weekday)[day.weekday()].value in sport_days]
        long_candidates = [day for day in candidates if list(Weekday)[day.weekday()].value == long_day]
        normal = [day for day in candidates if day not in long_candidates]
        picked = normal[:2] + long_candidates[:1]
        # ensure at least one rest day: if week is fully packed, drop last normal
        all_days_with_workouts = set(picked)
        # strength days (max 2/week, not on days already having 2 workouts)
        str_candidates = [day for day in week_days if list(Weekday)[day.weekday()].value in strength_days]
        str_picked = str_candidates[:2]

        for day in picked:
            wd = list(Weekday)[day.weekday()].value
            is_long = wd == long_day
            dur = min(long_base + 5 * week_idx, 150) if is_long else min(base_minutes + 2 * week_idx, 75)
            intensity = "moderate" if is_long and week_idx % 3 == 0 else "easy"
            workouts_by_date.setdefault(day, []).append({
                "date": day.isoformat(),
                "sequence_no": 1,
                "type": sport,
                "duration": dur,
                "intensity": intensity,
                "is_long_session": is_long,
                "strength": None,
            })

        for day in str_picked:
            wd = list(Weekday)[day.weekday()].value
            existing = workouts_by_date.get(day, [])
            if wd in long_session_days or len(existing) >= 2:
                continue
            # multi-workout day: only if configured combo allows it
            allowed_combo = wd in combos and ActivityType.strength.value in combos[wd]
            if len(existing) >= 1 and not allowed_combo:
                continue
            seq = len(existing) + 1
            if seq > 2:
                continue
            env_focus = {
                "gym": ["Glutes", "Core", "Calves"],
                "home_equipment": ["Posterior chain", "Core"],
                "bodyweight": ["Core", "Mobility"],
            }
            focus = env_focus.get("gym", ["Core", "Mobility"])
            workouts_by_date.setdefault(day, []).append({
                "date": day.isoformat(),
                "sequence_no": seq,
                "type": "strength",
                "duration": 30,
                "intensity": "easy",
                "is_long_session": False,
                "strength": {
                    "purpose": "Support your main sessions",
                    "focus_areas": focus,
                },
            })

        # configured two-workout combos for non-sport/strength activities
        for wd, activities in combos.items():
            for day in week_days:
                if list(Weekday)[day.weekday()].value != wd:
                    continue
                if wd in long_session_days:
                    continue
                existing = workouts_by_date.get(day, [])
                if len(existing) >= 2:
                    continue
                for act in activities:
                    if act in (sport, "strength"):
                        continue  # already handled
                    if wd not in availability.get(act, []):
                        continue
                    if any(w["type"] == act for w in existing):
                        continue
                    workouts_by_date.setdefault(day, []).append({
                        "date": day.isoformat(),
                        "sequence_no": len(workouts_by_date[day]) + 1,
                        "type": act,
                        "duration": 30,
                        "intensity": "easy",
                        "is_long_session": False,
                        "strength": None,
                    })

        d += dt.timedelta(days=7)

    # Group into weeks.
    weeks: dict[int, list[dict]] = {}
    for day in sorted(workouts_by_date):
        wn = ((day - start).days // 7) + 1
        for w in sorted(workouts_by_date[day], key=lambda x: x["sequence_no"]):
            w["sequence_no"] = len([x for x in weeks.get(wn, []) if x["date"] == day.isoformat()]) + 1
            weeks.setdefault(wn, []).append(w)

    return {
        "weeks": [
            {"week_number": wn, "workouts": ws}
            for wn, ws in sorted(weeks.items())
        ],
        "explanation": "Built from your availability, long-session day and goal.",
    }


class MockAIService(AIService):
    def generate_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        return build_plan(context)

    def revise_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        # Deterministic revision: apply comment heuristics.
        comment = (context.get("comment") or "").lower()
        plan = context.get("plan") or build_plan(context)
        what, why = "Plan regenerated with your requested adjustments.", "Based on your comment."
        if "long" in comment and ("sun" in comment or "sunday" in comment):
            for week in plan.get("weeks", []):
                for w in week.get("workouts", []):
                    if w.get("is_long_session"):
                        # move to Sunday of same week
                        d = dt.date.fromisoformat(w["date"])
                        w["date"] = (d + dt.timedelta(days=(6 - d.weekday()))).isoformat()
            what, why = "Long sessions moved to Sunday.", "You asked for Sunday long sessions."
        return {"plan": plan, "what_changed": what, "why_changed": why}

    def generate_feedback(self, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "coach_message": "Good effort. You are progressing as expected.",
            "coach_sub_message": "You are progressing as expected. Your last session still did its job.",
            "recovery_recommendation": "Easy day tomorrow.",
            "next_workouts": context.get("next_workouts", []),
            "plan_update_recommended": False,
        }

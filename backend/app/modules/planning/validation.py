"""Deterministic Constraint Validation Engine.

Cannot be bypassed: every AI-generated or revised plan passes through
validate_plan() before persistence. Returns errors (reject) and warnings.
"""

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from app.core.enums import ActivityType, Weekday


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _weekday_name(d: dt.date) -> str:
    return list(Weekday)[d.weekday()].value


def _date_range(start: dt.date, end: dt.date):
    d = start
    while d <= end:
        yield d
        d += dt.timedelta(days=1)


def validate_plan(
    plan_payload: dict[str, Any],
    *,
    availability: dict[str, list[str]],
    long_sessions: dict[str, str | None],
    multi_workout: dict[str, Any],
    start_date: dt.date,
    target_date: dt.date,
) -> ValidationResult:
    result = ValidationResult(valid=True)
    errors = result.errors
    warnings = result.warnings

    combos: dict[str, set[str]] = {}
    if multi_workout.get("allow_two_workouts"):
        for c in multi_workout.get("combinations", []):
            combos[c["weekday"]] = set(c["activities"])

    long_days = {d for d in long_sessions.values() if d}

    workouts: list[dict] = []
    for week in plan_payload.get("weeks", []):
        for w in week.get("workouts", []):
            workouts.append(w)

    by_date: dict[str, list[dict]] = {}
    for w in workouts:
        try:
            d = dt.date.fromisoformat(str(w["date"]))
        except (KeyError, ValueError):
            errors.append(f"Workout has invalid date: {w.get('date')}")
            continue
        if not (start_date <= d <= target_date):
            errors.append(f"Workout on {d} is outside plan range {start_date}..{target_date}")
        wd = _weekday_name(d)
        wtype = w.get("type")

        # Availability: the activity must be allowed on that weekday.
        if wtype in (a.value for a in ActivityType):
            if wd not in availability.get(wtype, []):
                errors.append(f"{wtype} workout on {wd} {d} but {wtype} is not available on {wd}")
        else:
            errors.append(f"Unknown workout type: {wtype}")

        # Strength sessions: purpose/duration/focus only — never exercises/sets/reps.
        if wtype == ActivityType.strength.value:
            details = w.get("strength") or {}
            if not details.get("purpose") or not details.get("focus_areas"):
                errors.append(f"Strength workout on {d} missing purpose/focus_areas")
            for banned in ("exercises", "sets", "reps", "weights"):
                if banned in w or banned in details:
                    errors.append(f"Strength workout on {d} contains forbidden field '{banned}'")

        by_date.setdefault(d.isoformat(), []).append(w)

    for date_str, day_workouts in by_date.items():
        d = dt.date.fromisoformat(date_str)
        wd = _weekday_name(d)
        if len(day_workouts) > 2:
            errors.append(f"{len(day_workouts)} workouts on {date_str} — max is 2")
        if len(day_workouts) == 2:
            if wd in long_days:
                errors.append(f"Two workouts on {date_str} but {wd} is a long-session day")
            allowed = combos.get(wd)
            types = {w.get("type") for w in day_workouts}
            if allowed is None or not types.issubset(allowed):
                errors.append(
                    f"Two workouts on {date_str} ({sorted(types)}) not allowed by multi-workout config for {wd}"
                )
            if any(w.get("intensity") != "easy" for w in day_workouts):
                errors.append(f"Two workouts on {date_str} must both be easy intensity")

    # Recovery: every complete ISO week in range must have >=1 full rest day.
    # Partial weeks (plan start/end edges) are exempt.
    all_dates = {d.isoformat() for d in _date_range(start_date, target_date)}
    week_days: dict[tuple, set[str]] = {}
    for iso in all_dates:
        d = dt.date.fromisoformat(iso)
        week_days.setdefault(d.isocalendar()[:2], set()).add(iso)
    for key, days in week_days.items():
        if len(days) < 7:
            continue  # partial week
        busy = {ds for ds in by_date if dt.date.fromisoformat(ds).isocalendar()[:2] == key}
        if busy and len(busy) >= len(days):
            errors.append(f"Week {key[1]} has no recovery day")

    # Long-session preference: soft warning if ignored.
    for w in workouts:
        if w.get("is_long_session"):
            d = dt.date.fromisoformat(str(w["date"]))
            sport = w.get("type")
            pref = long_sessions.get(sport)
            if pref and _weekday_name(d) != pref:
                warnings.append(
                    f"Long {sport} session on {_weekday_name(d)} but preference is {pref}"
                )

    result.valid = not errors
    return result

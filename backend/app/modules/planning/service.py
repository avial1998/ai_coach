"""Planning Engine — orchestrates assess -> generate -> validate -> persist.

All AI-generated plans pass deterministic validation before persistence.
No plan becomes active without approval; no silent modifications.
"""

import datetime as dt
import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core import models
from app.core.enums import PlanStatus, Weekday
from app.core.repositories import (
    AvailabilityRepository,
    CoachFeedbackRepository,
    FeedbackRepository,
    GoalRepository,
    LongSessionRepository,
    MultiWorkoutConfigRepository,
    PlanRepository,
    StrengthConfigRepository,
)
from app.integrations.fitness import FitnessProvider
from app.integrations.provider import get_ai_service, get_fitness_provider
from app.modules.assessment import service as assessment_service
from app.modules.preferences import schemas as pref_schemas
from app.modules.preferences import service as prefs_service
from app.modules.preferences.schemas import WEEKDAY_NAMES
from app.modules.planning import schemas, validation

log = logging.getLogger(__name__)


def _preferences_context(db: Session) -> dict[str, Any]:
    return {
        "availability": prefs_service.get_availability(db),
        "long_sessions": prefs_service.get_long_sessions(db),
        "strength": {"environments": prefs_service.get_strength(db)},
        "multi_workout": prefs_service.get_multi_workout_config(db),
    }


def _apply_preference_updates(db: Session, updates: Any) -> dict[str, Any]:
    """Apply AI-proposed availability/long-session changes from a plan
    comment. Returns refreshed preferences context. Invalid entries are
    ignored rather than failing the revision."""
    prefs = _preferences_context(db)
    if not isinstance(updates, dict):
        return prefs

    avail_update = updates.get("availability")
    if isinstance(avail_update, dict) and avail_update:
        merged = dict(prefs["availability"])
        changed = False
        for activity, days in avail_update.items():
            if activity not in merged or not isinstance(days, list):
                continue
            clean = [d for d in days if d in WEEKDAY_NAMES]
            if clean != merged[activity]:
                merged[activity] = clean
                changed = True
        if changed:
            prefs_service.set_availability(
                db, pref_schemas.AvailabilityIn(availability=merged)
            )

    longs_update = updates.get("long_sessions")
    if isinstance(longs_update, dict) and longs_update:
        current = prefs_service.get_long_sessions(db)
        changed = False
        for activity, day in longs_update.items():
            if activity not in current:
                continue
            if day is not None and day not in WEEKDAY_NAMES:
                continue
            avail_days = prefs_service.get_availability(db).get(activity, [])
            if day is not None and day not in avail_days:
                continue
            if current.get(activity) != day:
                current[activity] = day
                changed = True
        if changed:
            prefs_service.set_long_sessions(
                db, pref_schemas.LongSessionsIn(long_sessions=current)
            )

    return _preferences_context(db)


def _workout_signature(payload: dict[str, Any]) -> list[tuple]:
    """Comparable signature of a plan payload's workouts — used to detect
    when constraint repair undid every AI-proposed change."""
    sig = []
    for week in payload.get("weeks", []):
        for w in week.get("workouts", []):
            sig.append((
                w.get("date"), w.get("type"), w.get("duration"),
                w.get("intensity"), bool(w.get("is_long_session")),
            ))
    return sorted(sig)


def _plan_to_payload(plan: models.Plan) -> dict[str, Any]:
    return {
        "weeks": [
            {
                "week_number": week.week_number,
                "workouts": [
                    {
                        "date": w.date.isoformat(),
                        "sequence_no": w.sequence_no,
                        "type": w.type,
                        "duration": w.duration,
                        "intensity": w.intensity,
                        "is_long_session": w.is_long_session,
                        "strength": (
                            {
                                "purpose": w.strength_details.purpose,
                                "focus_areas": list(w.strength_details.focus_areas or []),
                            }
                            if w.strength_details
                            else None
                        ),
                    }
                    for w in week.workouts
                ],
            }
            for week in plan.weeks
        ]
    }


def _persist_plan(
    db: Session,
    *,
    goal: models.Goal,
    payload: dict[str, Any],
    status: str,
    what_changed: str | None = None,
    why_changed: str | None = None,
) -> models.Plan:
    repo = PlanRepository(db)
    plan = models.Plan(
        goal_id=goal.id,
        version=repo.next_version_for_goal(goal.id),
        status=status,
    )
    db.add(plan)
    db.flush()

    for week_data in payload.get("weeks", []):
        week = models.PlanWeek(plan_id=plan.id, week_number=week_data["week_number"])
        db.add(week)
        db.flush()
        for w in sorted(week_data.get("workouts", []), key=lambda x: (x["date"], x.get("sequence_no", 1))):
            workout = models.Workout(
                plan_week_id=week.id,
                date=dt.date.fromisoformat(str(w["date"])),
                sequence_no=w.get("sequence_no", 1),
                type=w["type"],
                duration=int(w["duration"]),
                intensity=w.get("intensity", "easy"),
                is_long_session=bool(w.get("is_long_session", False)),
            )
            db.add(workout)
            db.flush()
            strength = w.get("strength")
            if workout.type == "strength" and strength:
                db.add(
                    models.StrengthWorkoutDetails(
                        workout_id=workout.id,
                        purpose=strength.get("purpose", ""),
                        focus_areas=list(strength.get("focus_areas", [])),
                    )
                )
    db.flush()

    if what_changed:
        repo.add_change(plan.id, what_changed, why_changed or "")
    else:
        repo.add_change(plan.id, "Initial plan generated.", "Based on your goal and preferences.")

    db.commit()
    db.refresh(plan)
    return plan


def _validate_payload(
    payload: dict[str, Any],
    prefs: dict[str, Any],
    start_date: dt.date,
    target_date: dt.date,
) -> validation.ValidationResult:
    return validation.validate_plan(
        payload,
        availability=prefs["availability"],
        long_sessions=prefs["long_sessions"],
        multi_workout=prefs["multi_workout"],
        start_date=start_date,
        target_date=target_date,
    )


def _repair_payload(
    payload: dict[str, Any],
    prefs: dict[str, Any],
    start_date: dt.date,
    target_date: dt.date,
) -> dict[str, Any]:
    """Enforce availability deterministically: workouts on weekdays where
    the activity is unavailable are remapped to the closest available
    weekday in the same ISO week (respecting the two-workout rules), or
    dropped when no slot exists. Small local models routinely ignore
    availability rules; the athlete still sees the final plan in Review
    before approving it."""
    availability = prefs["availability"]
    multi = prefs["multi_workout"]
    long_days = {d for d in prefs["long_sessions"].values() if d}
    combos: dict[str, set[str]] = {}
    if multi.get("allow_two_workouts"):
        for c in multi.get("combinations", []):
            combos[c["weekday"]] = set(c["activities"])

    def _weekday(d: dt.date) -> str:
        return list(Weekday)[d.weekday()].value

    def _parse(w: dict) -> dt.date | None:
        try:
            return dt.date.fromisoformat(str(w.get("date")))
        except (TypeError, ValueError):
            return None

    kept: list[tuple[dict, dict, dt.date]] = []
    invalid: list[tuple[dict, dict, dt.date]] = []
    for week in payload.get("weeks", []):
        for w in week.get("workouts", []):
            d = _parse(w)
            allowed = availability.get(w.get("type"))
            in_range = d is not None and start_date <= d <= target_date
            if in_range and allowed is not None and _weekday(d) in allowed:
                kept.append((week, w, d))
            else:
                invalid.append((week, w, d))  # type: ignore[arg-type]

    occ: dict[dt.date, list[dict]] = {}
    for _, w, d in kept:
        occ.setdefault(d, []).append(w)

    def _can_place(d: dt.date, wtype: str, intensity: str) -> bool:
        wd = _weekday(d)
        if wd not in availability.get(wtype, []):
            return False
        day = occ.get(d, [])
        if len(day) >= 2:
            return False
        if len(day) == 1:
            if wd in long_days:
                return False
            allowed = combos.get(wd)
            types = {x.get("type") for x in day} | {wtype}
            if allowed is None or not types.issubset(allowed):
                return False
            if intensity != "easy" or any(
                x.get("intensity") != "easy" for x in day
            ):
                return False
        return True

    for week, w, d in sorted(invalid, key=lambda t: (t[2] is None, t[2])):
        wtype = w.get("type")
        if not isinstance(wtype, str) or d is None:
            continue  # unparseable — drop; validation would reject anyway
        monday = d - dt.timedelta(days=d.weekday())
        candidates = sorted(
            (
                monday + dt.timedelta(days=i)
                for i in range(7)
                if start_date <= monday + dt.timedelta(days=i) <= target_date
            ),
            key=lambda c: abs((c - d).days),
        )
        for cand in candidates:
            if cand != d and _can_place(cand, wtype, w.get("intensity", "easy")):
                w["date"] = cand.isoformat()
                occ.setdefault(cand, []).append(w)
                kept.append((week, w, cand))
                break
        # else: no legal slot — dropped silently (rest day absorbs it)

    weeks_out = []
    for week in payload.get("weeks", []):
        weeks_out.append({**week, "workouts": [
            w for wk, w, _ in kept if wk is week
        ]})
    return {**payload, "weeks": weeks_out}


def _validate_or_raise(
    payload: dict[str, Any],
    prefs: dict[str, Any],
    start_date: dt.date,
    target_date: dt.date,
) -> None:
    result = _validate_payload(payload, prefs, start_date, target_date)
    if not result.valid:
        raise HTTPException(
            status_code=422,
            detail={"message": "Generated plan failed constraint validation", "errors": result.errors},
        )


def generate_plan(db: Session, goal_id: int) -> models.Plan:
    goal = GoalRepository(db).get(goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    if not goal.active:
        raise HTTPException(status_code=409, detail="Cannot generate a plan for an inactive goal")

    provider = get_fitness_provider()
    ai = get_ai_service()
    prefs = _preferences_context(db)

    target = goal.target_date
    start = dt.date.today()
    if target <= start:
        raise HTTPException(status_code=422, detail="Goal target date must be in the future")

    assessment = assessment_service.assess(db, provider, goal.sport)

    context = {
        "goal": {
            "sport": goal.sport,
            "distance": goal.distance,
            "goal_type": goal.goal_type,
            "target_time": goal.target_time,
            "target_date": goal.target_date.isoformat(),
        },
        "assessment": assessment,
        "preferences": prefs,
        "start_date": start.isoformat(),
    }

    # Real LLMs sometimes violate hard constraints; give the model one
    # retry with the validation errors before rejecting (422 per §12).
    payload = None
    last_errors: list[str] = []
    for attempt in range(2):
        try:
            payload = _repair_payload(ai.generate_plan(context), prefs, start, target)
        except Exception as exc:
            # AI failure -> error, no plan state change (INTEGRATION.md §12).
            raise HTTPException(status_code=502, detail=f"AI plan generation failed: {exc}")

        result = _validate_payload(payload, prefs, start, target)
        if result.valid:
            last_errors = []
            break
        last_errors = result.errors
        context = {**context, "previous_errors": last_errors}
    else:
        payload = None

    if payload is None:
        raise HTTPException(
            status_code=422,
            detail={"message": "Generated plan failed constraint validation", "errors": last_errors},
        )
    return _persist_plan(db, goal=goal, payload=payload, status=PlanStatus.review.value)


def get_plan(db: Session, plan_id: int) -> models.Plan:
    plan = PlanRepository(db).get(plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan


def plan_payload(plan: models.Plan) -> dict[str, Any]:
    return _plan_to_payload(plan)


def serialize_plan(db: Session, plan: models.Plan) -> dict[str, Any]:
    from sqlalchemy import select

    changes = list(
        db.scalars(
            select(models.PlanChange)
            .where(models.PlanChange.plan_id == plan.id)
            .order_by(models.PlanChange.created_at)
        )
    )
    weeks = []
    for week in sorted(plan.weeks, key=lambda w: w.week_number):
        workouts = []
        for w in sorted(week.workouts, key=lambda x: (x.date, x.sequence_no)):
            workouts.append(
                {
                    "id": w.id,
                    "date": w.date,
                    "sequence_no": w.sequence_no,
                    "type": w.type,
                    "duration": w.duration,
                    "intensity": w.intensity,
                    "is_long_session": w.is_long_session,
                    "strength": (
                        {
                            "purpose": w.strength_details.purpose,
                            "focus_areas": list(w.strength_details.focus_areas or []),
                        }
                        if w.strength_details
                        else None
                    ),
                }
            )
        weeks.append({"id": week.id, "week_number": week.week_number, "workouts": workouts})
    return {
        "id": plan.id,
        "goal_id": plan.goal_id,
        "version": plan.version,
        "status": plan.status,
        "provider_plan_id": plan.provider_plan_id,
        "synced_until": plan.synced_until,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
        "weeks": weeks,
        "changes": [
            {
                "id": c.id,
                "what_changed": c.what_changed,
                "why_changed": c.why_changed,
                "created_at": c.created_at,
            }
            for c in changes
        ],
    }


def add_comment(db: Session, plan: models.Plan, comment: str) -> models.Plan:
    # Revising an Active/Approved plan produces a NEW version in Review;
    # the existing plan is untouched until the new version is approved+synced.
    goal = GoalRepository(db).get(plan.goal_id)
    FeedbackRepository(db).add(plan.id, comment)

    ai = get_ai_service()
    prefs = _preferences_context(db)
    context = {
        "goal": {
            "sport": goal.sport,
            "distance": goal.distance,
            "goal_type": goal.goal_type,
            "target_time": goal.target_time,
            "target_date": goal.target_date.isoformat(),
        },
        "preferences": prefs,
        "plan": _plan_to_payload(plan),
        "comment": comment,
    }
    try:
        result = ai.revise_plan(context)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI plan revision failed: {exc}")

    # A comment like "move long rides to Saturday" may require preference
    # changes — apply them first so repair/validation see the new rules.
    prefs = _apply_preference_updates(db, result.get("preference_updates"))

    new_payload = _repair_payload(
        result.get("plan", _plan_to_payload(plan)),
        prefs,
        dt.date.today(),
        goal.target_date,
    )
    _validate_or_raise(new_payload, prefs, dt.date.today(), goal.target_date)

    what_changed = result.get("what_changed", "Plan revised per your comment.")
    why_changed = result.get("why_changed", "Based on your feedback.")
    if _workout_signature(new_payload) == _workout_signature(_plan_to_payload(plan)):
        # Repair snapped every AI change back to a legal slot — the schedule
        # is identical, so don't claim a change that didn't happen.
        what_changed = "Schedule unchanged."
        why_changed = (
            "Your requested change conflicts with your availability or "
            "long-session day settings, so the plan stayed the same. "
            "Update Setup to allow it."
        )

    return _persist_plan(
        db,
        goal=goal,
        payload=new_payload,
        status=PlanStatus.review.value,
        what_changed=what_changed,
        why_changed=why_changed,
    )


def approve_plan(db: Session, plan: models.Plan) -> models.Plan:
    if plan.status != PlanStatus.review.value:
        raise HTTPException(status_code=409, detail=f"Plan in status {plan.status} cannot be approved")
    plan.status = PlanStatus.approved.value
    db.commit()
    db.refresh(plan)
    return plan


# Workout types expressible as Coros training-plan courses
# (createTrainingPlan sportTypes: 1=run, 2=cycle, 4=rest, 5=trail).
_TRAINING_PLAN_SPORTS = {"run", "cycle"}


def _all_workouts(plan: models.Plan) -> list[models.Workout]:
    return sorted(
        (w for week in plan.weeks for w in week.workouts),
        key=lambda w: (w.date, w.sequence_no),
    )


def _fits_single_training_plan(plan: models.Plan, today: dt.date) -> bool:
    """True when the whole plan can be pushed as ONE Coros training plan:
    every workout is run/cycle, the span is 4-16 natural weeks, and the
    start date is inside Coros's today..+14d window. Otherwise the plan
    syncs as individual scheduled workouts (rolling 90-day window)."""
    workouts = _all_workouts(plan)
    if not workouts:
        return False
    if any(w.type not in _TRAINING_PLAN_SPORTS for w in workouts):
        return False
    start, last = workouts[0].date, workouts[-1].date
    if start < today or start > today + dt.timedelta(days=14):
        return False
    end_sunday = last + dt.timedelta(days=(6 - last.weekday()))
    total_weeks = (end_sunday - start).days // 7 + 1
    return 4 <= total_weeks <= 16


def _scheduled_pushes(
    plan: models.Plan, window_start: dt.date, horizon: dt.date
) -> list:
    from app.integrations.fitness import ScheduledWorkoutPush

    pushes = []
    for w in _all_workouts(plan):
        if w.date <= window_start or w.date > horizon:
            continue
        if w.type == "strength" and w.strength_details:
            label = f"Strength: {w.strength_details.purpose}"
            purpose = w.strength_details.purpose
            focus = list(w.strength_details.focus_areas or [])
        else:
            label = None
            purpose = f"{w.intensity} {w.type} session"
            focus = []
        pushes.append(
            ScheduledWorkoutPush(
                date=w.date,
                sport=w.type,
                duration_minutes=w.duration,
                label=label,
                purpose=purpose,
                focus_areas=focus,
                payload={"intensity": w.intensity},
            )
        )
    return pushes


def sync_plan(db: Session, plan: models.Plan) -> models.Plan:
    """Approved -> push to Coros -> Active. Active plans may re-sync to
    extend the rolling 90-day scheduled-workout window. Failure keeps the
    plan in its current status so retry is always allowed."""
    if plan.status not in (PlanStatus.approved.value, PlanStatus.active.value):
        raise HTTPException(
            status_code=409, detail=f"Plan in status {plan.status} cannot be synced"
        )

    goal = GoalRepository(db).get(plan.goal_id)
    provider = get_fitness_provider()
    today = dt.date.today()
    horizon = today + dt.timedelta(days=90)  # Coros scheduled window

    try:
        if plan.status == PlanStatus.approved.value and _fits_single_training_plan(
            plan, today
        ):
            # Whole plan expressible as one Coros training plan (run/cycle,
            # 4-16 weeks). Covers all dates, including beyond +90d.
            payload = {
                "goal": goal.sport,
                "version": plan.version,
                "weeks": _plan_to_payload(plan)["weeks"],
            }
            plan.provider_plan_id = provider.push_plan(payload)
            last = _all_workouts(plan)[-1].date
            plan.synced_until = last
        else:
            # Rolling scheduled-workout sync, pushed day by day: commit
            # synced_until after each date so a mid-sync failure never
            # re-pushes days already on the Coros calendar.
            window_start = plan.synced_until or (today - dt.timedelta(days=1))
            pushes = _scheduled_pushes(plan, window_start, horizon)
            by_date: dict[dt.date, list] = {}
            for p in pushes:
                by_date.setdefault(p.date, []).append(p)
            warnings: list[str] = []
            for d in sorted(by_date):
                provider.schedule_workouts(by_date[d])
                warnings.extend(getattr(provider, "warnings", None) or [])
                plan.synced_until = d
                db.commit()
            for warning in warnings:
                log.warning("Coros sync warning (plan %s): %s", plan.id, warning)
            plan.synced_until = horizon
    except Exception as exc:
        # Coros sync failure -> plan stays Approved/Active, retry allowed.
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Coros sync failed: {exc}")

    plan.status = PlanStatus.active.value
    db.commit()
    db.refresh(plan)
    return plan

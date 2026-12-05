"""Planning Engine — orchestrates assess -> generate -> validate -> persist.

All AI-generated plans pass deterministic validation before persistence.
No plan becomes active without approval; no silent modifications.
"""

import datetime as dt
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core import models
from app.core.enums import PlanStatus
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
from app.modules.preferences import service as prefs_service
from app.modules.planning import schemas, validation


def _preferences_context(db: Session) -> dict[str, Any]:
    return {
        "availability": prefs_service.get_availability(db),
        "long_sessions": prefs_service.get_long_sessions(db),
        "strength": {"environments": prefs_service.get_strength(db)},
        "multi_workout": prefs_service.get_multi_workout_config(db),
    }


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


def _validate_or_raise(
    payload: dict[str, Any],
    prefs: dict[str, Any],
    start_date: dt.date,
    target_date: dt.date,
) -> None:
    result = validation.validate_plan(
        payload,
        availability=prefs["availability"],
        long_sessions=prefs["long_sessions"],
        multi_workout=prefs["multi_workout"],
        start_date=start_date,
        target_date=target_date,
    )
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

    try:
        payload = ai.generate_plan(context)
    except Exception as exc:
        # AI failure -> error, no plan state change (INTEGRATION.md §12).
        raise HTTPException(status_code=502, detail=f"AI plan generation failed: {exc}")

    _validate_or_raise(payload, prefs, start, target)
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

    new_payload = result.get("plan", _plan_to_payload(plan))
    _validate_or_raise(new_payload, prefs, dt.date.today(), goal.target_date)

    return _persist_plan(
        db,
        goal=goal,
        payload=new_payload,
        status=PlanStatus.review.value,
        what_changed=result.get("what_changed", "Plan revised per your comment."),
        why_changed=result.get("why_changed", "Based on your feedback."),
    )


def approve_plan(db: Session, plan: models.Plan) -> models.Plan:
    if plan.status != PlanStatus.review.value:
        raise HTTPException(status_code=409, detail=f"Plan in status {plan.status} cannot be approved")
    plan.status = PlanStatus.approved.value
    db.commit()
    db.refresh(plan)
    return plan


def sync_plan(db: Session, plan: models.Plan) -> models.Plan:
    """Approved -> push to Coros -> Synced -> Active. Failure keeps Approved."""
    if plan.status != PlanStatus.approved.value:
        raise HTTPException(status_code=409, detail=f"Plan in status {plan.status} cannot be synced")

    goal = GoalRepository(db).get(plan.goal_id)
    provider = get_fitness_provider()
    payload = {
        "goal": goal.sport,
        "version": plan.version,
        "weeks": _plan_to_payload(plan)["weeks"],
    }
    try:
        provider_plan_id = provider.push_plan(payload)
        plan.provider_plan_id = provider_plan_id

        from app.integrations.fitness import ScheduledWorkoutPush

        today = dt.date.today()
        horizon = today + dt.timedelta(days=90)  # Coros scheduled window
        pushes = []
        for week in plan.weeks:
            for w in week.workouts:
                if w.date < today or w.date > horizon:
                    continue
                pushes.append(
                    ScheduledWorkoutPush(
                        date=w.date,
                        sport=w.type,
                        duration_minutes=w.duration,
                        label=(
                            f"Strength: {w.strength_details.purpose}"
                            if w.type == "strength" and w.strength_details
                            else None
                        ),
                    )
                )
        # Two workouts on one date are pushed as separate entries (handled
        # naturally since each Workout row becomes its own push).
        provider.schedule_workouts(pushes)
    except Exception as exc:
        # Coros sync failure -> plan stays Approved, retry allowed.
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Coros sync failed: {exc}")

    plan.status = PlanStatus.active.value
    db.commit()
    db.refresh(plan)
    return plan

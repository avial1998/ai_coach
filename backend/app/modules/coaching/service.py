"""Coaching Engine — workout analysis, recovery recommendations,
adaptive coaching, plan adjustment detection.

Deterministic trigger evaluation + AI-generated coach communication.
"""

import datetime as dt
from typing import Any

from sqlalchemy.orm import Session

from app.core import models
from app.core.enums import GoalStatus, PlanStatus
from app.core.repositories import (
    CoachFeedbackRepository,
    GoalRepository,
    PlanRepository,
)
from app.integrations.fitness import FitnessProvider
from app.integrations.provider import get_ai_service, get_fitness_provider
from app.modules.planning import service as planning_service


def _detect_triggers(db: Session, provider: FitnessProvider, plan: models.Plan | None) -> list[str]:
    """Deterministic adaptive-planning triggers (thresholds configurable later)."""
    triggers: list[str] = []
    today = dt.date.today()

    activities = []
    try:
        activities = provider.get_activities(days=45)
    except Exception:
        pass

    # Extended break: no activities in the last 7 days.
    recent = [a for a in activities if (today - a.date).days <= 7]
    if activities and not recent:
        triggers.append("extended_break")

    if plan and plan.status == PlanStatus.active.value:
        # Missed workouts: planned sessions in the last 14 days with no matching activity.
        done = {(a.date, a.sport) for a in activities}
        missed = 0
        for week in plan.weeks:
            for w in week.workouts:
                if w.date < today and (today - w.date).days <= 14:
                    if (w.date, w.type) not in done:
                        missed += 1
        if missed >= 3:
            triggers.append("missed_workouts")
        elif missed >= 1 and missed <= 2 and (today - plan.updated_at.date()).days > 14:
            triggers.append("plan_misalignment")

        # Undertraining: far fewer sessions done than planned recently.
        planned_recent = sum(
            1
            for week in plan.weeks
            for w in week.workouts
            if 0 <= (today - w.date).days <= 14
        )
        done_recent = len(recent)
        if planned_recent >= 4 and done_recent <= planned_recent // 2:
            triggers.append("undertraining")

    return triggers


def analyze(db: Session, sport: str | None = None) -> dict[str, Any]:
    provider = get_fitness_provider()
    ai = get_ai_service()

    # Latest Coros data (cached locally per INTEGRATION sync rules).
    from app.core.repositories import ActivityCacheRepository

    cache = ActivityCacheRepository(db)
    try:
        activities = provider.get_activities(sport=sport, days=14)
        for a in activities:
            cache.upsert(a.activity_id, provider=type(provider).__name__, payload=a.model_dump(mode="json"))
    except Exception as exc:
        from fastapi import HTTPException

        # Coros read failure -> return error, preserve local data, allow retry.
        raise HTTPException(status_code=502, detail=f"Coros read failed: {exc}")

    active_goals = GoalRepository(db).list(active_only=True)
    if sport:
        active_goals = [g for g in active_goals if g.sport == sport]
    target_sport = sport or (active_goals[0].sport if active_goals else None)

    active_plan = PlanRepository(db).get_active()
    triggers = _detect_triggers(db, provider, active_plan)

    latest = activities[0] if activities else None
    context = {
        "sport": target_sport,
        "latest_activity": latest.model_dump() if latest else None,
        "recent_activities": [a.model_dump(mode="json") for a in activities[:5]],
        "triggers": triggers,
        "goal": (
            {
                "sport": active_goals[0].sport,
                "distance": active_goals[0].distance,
                "target_date": active_goals[0].target_date.isoformat(),
            }
            if active_goals
            else None
        ),
    }

    try:
        feedback = ai.generate_feedback(context)
    except Exception as exc:
        from fastapi import HTTPException

        raise HTTPException(status_code=502, detail=f"AI feedback failed: {exc}")

    plan_update_recommended = bool(triggers) and active_plan is not None

    # Adjustment proposed -> new plan version in Review; never auto-activates.
    proposed_plan_id = None
    if plan_update_recommended:
        goal = GoalRepository(db).get(active_plan.goal_id)
        # Reuse revise path with a synthetic comment describing triggers.
        comment = "Adaptive update recommended: " + ", ".join(triggers)
        try:
            new_plan = planning_service.add_comment(db, active_plan, comment)
            proposed_plan_id = new_plan.id
        except Exception:
            plan_update_recommended = False  # keep approved/active plan untouched

    fb = CoachFeedbackRepository(db).create(
        sport=target_sport or "run",
        coach_message=feedback.get("coach_message", ""),
        coach_sub_message=feedback.get("coach_sub_message", ""),
        recovery_recommendation=feedback.get("recovery_recommendation", ""),
        next_workouts=feedback.get("next_workouts", []),
        plan_update_recommended=plan_update_recommended,
    )

    # Reflect status on affected goal.
    if plan_update_recommended and active_goals:
        for g in active_goals:
            if g.sport == target_sport:
                g.status = GoalStatus.plan_update_recommended.value
        db.commit()

    return {
        "coach_feedback_id": fb.id,
        "coach_message": fb.coach_message,
        "recovery_recommendation": fb.recovery_recommendation,
        "next_workouts": fb.next_workouts,
        "triggers": triggers,
        "plan_update_recommended": plan_update_recommended,
        "proposed_plan_id": proposed_plan_id,
    }

import datetime as dt

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import models
from app.core.db import get_db
from app.core.repositories import CoachFeedbackRepository, GoalRepository, PlanRepository
from app.modules.planning import schemas

router = APIRouter(tags=["home"])


@router.get("/home", response_model=schemas.HomeOut)
def home(db: Session = Depends(get_db)):
    goals = GoalRepository(db).list(active_only=True)
    goal_status = "OnTrack"
    selected_sport = goals[0].sport if goals else None
    for g in goals:
        if g.status == "PlanUpdateRecommended":
            goal_status = g.status
            selected_sport = g.sport
            break
        if g.status == "NeedsAttention":
            goal_status = g.status

    coach_message = ""
    recovery = ""
    next_workouts: list[dict] = []
    plan_update_recommended = False
    proposed_plan_id = None

    if selected_sport:
        fb = CoachFeedbackRepository(db).latest_for_sport(selected_sport)
        if fb:
            coach_message = fb.coach_message
            recovery = fb.recovery_recommendation
            next_workouts = fb.next_workouts or []
            plan_update_recommended = fb.plan_update_recommended

    if not next_workouts:
        # Fall back to next scheduled workouts from the active plan.
        active = PlanRepository(db).get_active()
        if active:
            today = dt.date.today()
            upcoming = []
            for week in active.weeks:
                for w in week.workouts:
                    if w.date >= today:
                        upcoming.append(w)
            upcoming.sort(key=lambda w: (w.date, w.sequence_no))
            for w in upcoming[:2]:
                next_workouts.append(
                    {
                        "date": w.date,
                        "type": w.type,
                        "duration": w.duration,
                        "intensity": w.intensity,
                        "is_long_session": w.is_long_session,
                    }
                )

    if plan_update_recommended:
        # Latest Review-status plan for the affected sport's goal is the proposal.
        active = PlanRepository(db).get_active()
        if active:
            proposal = db.scalar(
                select(models.Plan)
                .where(models.Plan.goal_id == active.goal_id)
                .where(models.Plan.status == "Review")
                .order_by(models.Plan.version.desc())
                .limit(1)
            )
            if proposal:
                proposed_plan_id = proposal.id

    last_workout = None
    cached = db.scalars(
        select(models.ActivityCache).order_by(models.ActivityCache.last_synced.desc()).limit(1)
    ).first()
    if cached:
        p = cached.payload or {}
        last_workout = {
            "date": p.get("date"),
            "type": p.get("sport"),
            "duration": p.get("duration_minutes"),
        }

    return schemas.HomeOut(
        goals=[
            {
                "id": g.id,
                "sport": g.sport,
                "distance": g.distance,
                "goal_type": g.goal_type,
                "target_time": g.target_time,
                "target_date": g.target_date,
                "status": g.status,
                "active": g.active,
            }
            for g in goals
        ],
        selected_sport=selected_sport,
        coach_message=coach_message,
        recovery_recommendation=recovery,
        next_workouts=next_workouts,
        goal_status=goal_status,
        plan_update_recommended=plan_update_recommended,
        proposed_plan_id=proposed_plan_id,
        last_workout=last_workout,
    )

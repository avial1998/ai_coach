"""Repository layer over the database.

Business logic depends only on these interfaces. Swapping SQLite for
PostgreSQL means changing DB_URL plus this layer's internals — no service
or API changes.
"""

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import models
from app.core.enums import ActivityType, StrengthEnvironment


class AthleteRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self) -> models.Athlete:
        athlete = self.db.scalar(select(models.Athlete).limit(1))
        if athlete is None:
            athlete = models.Athlete()
            self.db.add(athlete)
            self.db.commit()
            self.db.refresh(athlete)
        return athlete


class GoalRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(self, active_only: bool = False) -> list[models.Goal]:
        stmt = select(models.Goal).order_by(models.Goal.target_date)
        if active_only:
            stmt = stmt.where(models.Goal.active.is_(True))
        return list(self.db.scalars(stmt))

    def get(self, goal_id: int) -> models.Goal | None:
        return self.db.get(models.Goal, goal_id)

    def get_active_for_sport(self, sport: str) -> models.Goal | None:
        return self.db.scalar(
            select(models.Goal).where(
                models.Goal.sport == sport,
                models.Goal.active.is_(True),
            )
        )

    def create(self, goal: models.Goal) -> models.Goal:
        self.db.add(goal)
        self.db.commit()
        self.db.refresh(goal)
        return goal

    def update(self, goal: models.Goal, **fields) -> models.Goal:
        for key, value in fields.items():
            setattr(goal, key, value)
        self.db.commit()
        self.db.refresh(goal)
        return goal

    def deactivate(self, goal: models.Goal) -> models.Goal:
        goal.active = False
        self.db.commit()
        self.db.refresh(goal)
        return goal


class AvailabilityRepository:
    """One row per activity type; absent row means no days configured."""

    def __init__(self, db: Session):
        self.db = db

    def get_all(self) -> dict[str, list[str]]:
        rows = self.db.scalars(select(models.Availability)).all()
        return {row.activity_type: list(row.weekdays or []) for row in rows}

    def set(self, activity_type: str, weekdays: list[str]) -> models.Availability:
        row = self.db.scalar(
            select(models.Availability).where(models.Availability.activity_type == activity_type)
        )
        if row is None:
            row = models.Availability(activity_type=activity_type, weekdays=[])
            self.db.add(row)
        row.weekdays = list(weekdays)
        self.db.commit()
        self.db.refresh(row)
        return row

    def set_all(self, mapping: dict[str, list[str]]) -> dict[str, list[str]]:
        for activity_type, weekdays in mapping.items():
            self.set(activity_type, weekdays)
        return self.get_all()


class LongSessionRepository:
    LONG_SESSION_ACTIVITIES = [ActivityType.run.value, ActivityType.cycle.value, ActivityType.swim.value]

    def __init__(self, db: Session):
        self.db = db

    def get_all(self) -> dict[str, str | None]:
        rows = self.db.scalars(select(models.LongSessionPreference)).all()
        return {row.activity: row.weekday for row in rows}

    def set(self, activity: str, weekday: str | None) -> models.LongSessionPreference:
        row = self.db.scalar(
            select(models.LongSessionPreference).where(models.LongSessionPreference.activity == activity)
        )
        if row is None:
            row = models.LongSessionPreference(activity=activity)
            self.db.add(row)
        row.weekday = weekday
        self.db.commit()
        self.db.refresh(row)
        return row

    def set_all(self, mapping: dict[str, str | None]) -> dict[str, str | None]:
        for activity, weekday in mapping.items():
            self.set(activity, weekday)
        return self.get_all()


class StrengthConfigRepository:
    def __init__(self, db: Session):
        self.db = db

    def _get_row(self) -> models.StrengthConfiguration:
        row = self.db.scalar(select(models.StrengthConfiguration).limit(1))
        if row is None:
            row = models.StrengthConfiguration(environments=[])
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
        return row

    def get_environments(self) -> list[str]:
        return list(self._get_row().environments or [])

    def set_environments(self, environments: list[str]) -> list[str]:
        row = self._get_row()
        row.environments = list(environments)
        self.db.commit()
        self.db.refresh(row)
        return list(row.environments)


class MultiWorkoutConfigRepository:
    """Singleton configuration row plus per-weekday allowed combinations."""

    def __init__(self, db: Session):
        self.db = db

    def _get_row(self) -> models.MultipleWorkoutConfiguration:
        row = self.db.scalar(select(models.MultipleWorkoutConfiguration).limit(1))
        if row is None:
            row = models.MultipleWorkoutConfiguration(allow_two_workouts=False)
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
        return row

    def get(self) -> models.MultipleWorkoutConfiguration:
        return self._get_row()

    def get_config(self) -> dict:
        row = self._get_row()
        combos = sorted(row.combinations, key=lambda c: c.weekday)
        return {
            "allow_two_workouts": row.allow_two_workouts,
            "combinations": [
                {"weekday": c.weekday, "activities": list(c.activities or [])} for c in combos
            ],
        }

    def set(self, allow_two_workouts: bool, combinations: list[dict]) -> dict:
        row = self._get_row()
        row.allow_two_workouts = allow_two_workouts
        row.combinations.clear()
        self.db.flush()
        for combo in combinations:
            row.combinations.append(
                models.WorkoutCombination(
                    weekday=combo["weekday"],
                    activities=list(combo["activities"]),
                )
            )
        self.db.commit()
        return self.get_config()


class PlanRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(self) -> list[models.Plan]:
        return list(self.db.scalars(select(models.Plan).order_by(models.Plan.created_at.desc())))

    def get(self, plan_id: int) -> models.Plan | None:
        return self.db.get(models.Plan, plan_id)

    def get_active(self) -> models.Plan | None:
        return self.db.scalar(
            select(models.Plan).where(models.Plan.status == "Active").order_by(models.Plan.updated_at.desc())
        )

    def latest_for_goal(self, goal_id: int) -> models.Plan | None:
        return self.db.scalar(
            select(models.Plan)
            .where(models.Plan.goal_id == goal_id)
            .order_by(models.Plan.version.desc())
            .limit(1)
        )

    def next_version_for_goal(self, goal_id: int) -> int:
        latest = self.db.scalar(
            select(models.Plan)
            .where(models.Plan.goal_id == goal_id)
            .order_by(models.Plan.version.desc())
            .limit(1)
        )
        return (latest.version + 1) if latest else 1

    def create(self, plan: models.Plan) -> models.Plan:
        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)
        return plan

    def add_change(self, plan_id: int, what_changed: str, why_changed: str) -> models.PlanChange:
        change = models.PlanChange(plan_id=plan_id, what_changed=what_changed, why_changed=why_changed)
        self.db.add(change)
        self.db.commit()
        self.db.refresh(change)
        return change


class FeedbackRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, plan_id: int, comment: str) -> models.Feedback:
        fb = models.Feedback(plan_id=plan_id, comment=comment)
        self.db.add(fb)
        self.db.commit()
        self.db.refresh(fb)
        return fb

    def list_for_plan(self, plan_id: int) -> list[models.Feedback]:
        return list(
            self.db.scalars(
                select(models.Feedback).where(models.Feedback.plan_id == plan_id).order_by(models.Feedback.created_at)
            )
        )


class CoachFeedbackRepository:
    def __init__(self, db: Session):
        self.db = db

    def latest_for_sport(self, sport: str) -> models.CoachFeedback | None:
        return self.db.scalar(
            select(models.CoachFeedback)
            .where(models.CoachFeedback.sport == sport)
            .order_by(models.CoachFeedback.created_at.desc())
            .limit(1)
        )

    def create(self, **fields) -> models.CoachFeedback:
        fb = models.CoachFeedback(**fields)
        self.db.add(fb)
        self.db.commit()
        self.db.refresh(fb)
        return fb


class ActivityCacheRepository:
    def __init__(self, db: Session):
        self.db = db

    def upsert(self, activity_id: str, provider: str, payload: dict) -> models.ActivityCache:
        row = self.db.get(models.ActivityCache, {"activity_id": activity_id, "provider": provider})
        if row is None:
            row = models.ActivityCache(activity_id=activity_id, provider=provider, payload=payload)
            self.db.add(row)
        else:
            row.payload = payload
            row.last_synced = dt.datetime.now(dt.timezone.utc)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get(self, activity_id: str, provider: str) -> models.ActivityCache | None:
        return self.db.get(models.ActivityCache, {"activity_id": activity_id, "provider": provider})

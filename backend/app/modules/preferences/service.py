from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.enums import ActivityType, Weekday
from app.core.repositories import (
    AvailabilityRepository,
    LongSessionRepository,
    MultiWorkoutConfigRepository,
    StrengthConfigRepository,
)
from app.modules.preferences import schemas

ALL_ACTIVITIES = [a.value for a in ActivityType]


def _long_session_days(db: Session) -> set[str]:
    prefs = LongSessionRepository(db).get_all()
    return {day for day in prefs.values() if day}


def get_availability(db: Session) -> dict[str, list[str]]:
    stored = AvailabilityRepository(db).get_all()
    return {a: stored.get(a, []) for a in ALL_ACTIVITIES}


def set_availability(db: Session, data: schemas.AvailabilityIn) -> dict[str, list[str]]:
    repo = AvailabilityRepository(db)
    stored = get_availability(db)
    stored.update({k: v for k, v in data.availability.items()})
    repo.set_all(stored)

    # Drop long-session preferences that are no longer valid for the new availability.
    long_repo = LongSessionRepository(db)
    for activity, prefs in long_repo.get_all().items():
        days = stored.get(activity, [])
        if prefs and prefs not in days:
            long_repo.set(activity, None)
    return get_availability(db)


def get_long_sessions(db: Session) -> dict[str, str | None]:
    stored = LongSessionRepository(db).get_all()
    return {a: stored.get(a) for a in LongSessionRepository.LONG_SESSION_ACTIVITIES}


def set_long_sessions(db: Session, data: schemas.LongSessionsIn) -> dict[str, str | None]:
    availability = get_availability(db)
    for activity, weekday in data.long_sessions.items():
        if weekday is not None and weekday not in availability.get(activity, []):
            raise HTTPException(
                status_code=422,
                detail=f"{weekday} is not an available {activity} day",
            )
    LongSessionRepository(db).set_all(data.long_sessions)
    return get_long_sessions(db)


def get_strength(db: Session) -> list[str]:
    return StrengthConfigRepository(db).get_environments()


def set_strength(db: Session, data: schemas.StrengthIn) -> list[str]:
    envs = [e.value for e in data.environments]
    # "multiple" is a summary flag; concrete environments take precedence.
    if "multiple" in envs and len(envs) > 1:
        envs = [e for e in envs if e != "multiple"]
    return StrengthConfigRepository(db).set_environments(envs)


def get_multi_workout_config(db: Session) -> dict:
    return MultiWorkoutConfigRepository(db).get_config()


def _validate_combinations(db: Session, combinations: list[schemas.WorkoutCombinationIn]) -> None:
    availability = get_availability(db)
    long_days = _long_session_days(db)

    for combo in combinations:
        if combo.weekday in long_days:
            raise HTTPException(
                status_code=422,
                detail=f"{combo.weekday} is a long-session day and cannot hold two workouts",
            )
        # Every activity in the combo must be available on that weekday.
        for activity in combo.activities:
            if combo.weekday not in availability.get(activity, []):
                raise HTTPException(
                    status_code=422,
                    detail=f"{activity} is not available on {combo.weekday}",
                )
        if len(set(combo.activities)) != len(combo.activities):
            raise HTTPException(status_code=422, detail="Duplicate activities in combination")


def set_multi_workout_config(db: Session, data: schemas.MultiWorkoutConfigIn) -> dict:
    combos = [c.model_dump() for c in data.combinations]
    if not data.allow_two_workouts:
        combos = []
    _validate_combinations(db, data.combinations)
    return MultiWorkoutConfigRepository(db).set(data.allow_two_workouts, combos)

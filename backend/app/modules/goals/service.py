from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core import models
from app.core.repositories import GoalRepository
from app.modules.goals import schemas


def _validate(goal_type: str, target_time: str | None) -> None:
    if goal_type == "time" and not target_time:
        raise HTTPException(status_code=422, detail="target_time is required for time goals")


def create_goal(db: Session, data: schemas.GoalCreate) -> models.Goal:
    _validate(data.goal_type, data.target_time)
    repo = GoalRepository(db)
    if repo.get_active_for_sport(data.sport):
        raise HTTPException(
            status_code=409,
            detail=f"An active {data.sport} goal already exists",
        )
    goal = models.Goal(
        sport=data.sport,
        distance=data.distance,
        goal_type=data.goal_type,
        target_time=data.target_time,
        target_date=data.target_date,
    )
    return repo.create(goal)


def update_goal(db: Session, goal: models.Goal, data: schemas.GoalUpdate) -> models.Goal:
    repo = GoalRepository(db)
    updates = data.model_dump(exclude_unset=True)

    new_type = updates.get("goal_type", goal.goal_type)
    new_time = updates.get("target_time", goal.target_time)
    _validate(new_type, new_time)

    if updates.get("active") is True and not goal.active:
        existing = repo.get_active_for_sport(goal.sport)
        if existing and existing.id != goal.id:
            raise HTTPException(
                status_code=409,
                detail=f"An active {goal.sport} goal already exists",
            )

    return repo.update(goal, **updates)

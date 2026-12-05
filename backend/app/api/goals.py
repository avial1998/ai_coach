from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.repositories import GoalRepository
from app.modules.goals import schemas, service

router = APIRouter(prefix="/goals", tags=["goals"])


@router.post("", response_model=schemas.GoalOut, status_code=201)
def create_goal(data: schemas.GoalCreate, db: Session = Depends(get_db)):
    return service.create_goal(db, data)


@router.get("", response_model=list[schemas.GoalOut])
def list_goals(active_only: bool = False, db: Session = Depends(get_db)):
    return GoalRepository(db).list(active_only=active_only)


@router.get("/{goal_id}", response_model=schemas.GoalOut)
def get_goal(goal_id: int, db: Session = Depends(get_db)):
    goal = GoalRepository(db).get(goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return goal


@router.put("/{goal_id}", response_model=schemas.GoalOut)
def update_goal(goal_id: int, data: schemas.GoalUpdate, db: Session = Depends(get_db)):
    goal = GoalRepository(db).get(goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return service.update_goal(db, goal, data)

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.planning import schemas, service

router = APIRouter(prefix="/plans", tags=["plans"])


@router.post("/generate", response_model=schemas.PlanOut, status_code=201)
def generate_plan(data: schemas.PlanGenerateIn, db: Session = Depends(get_db)):
    plan = service.generate_plan(db, data.goal_id)
    return service.serialize_plan(db, plan)


@router.get("/latest", response_model=schemas.PlanOut)
def latest_plan(goal_id: int, db: Session = Depends(get_db)):
    from app.core.repositories import PlanRepository

    plan = PlanRepository(db).latest_for_goal(goal_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="No plan for this goal")
    return service.serialize_plan(db, plan)


@router.get("/{plan_id}", response_model=schemas.PlanOut)
def get_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = service.get_plan(db, plan_id)
    return service.serialize_plan(db, plan)


@router.post("/{plan_id}/comments", response_model=schemas.PlanOut, status_code=201)
def add_comment(plan_id: int, data: schemas.CommentIn, db: Session = Depends(get_db)):
    plan = service.get_plan(db, plan_id)
    new_plan = service.add_comment(db, plan, data.comment)
    return service.serialize_plan(db, new_plan)


@router.post("/{plan_id}/approve", response_model=schemas.PlanOut)
def approve_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = service.get_plan(db, plan_id)
    plan = service.approve_plan(db, plan)
    return service.serialize_plan(db, plan)


@router.post("/{plan_id}/sync", response_model=schemas.PlanOut)
def sync_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = service.get_plan(db, plan_id)
    plan = service.sync_plan(db, plan)
    return service.serialize_plan(db, plan)

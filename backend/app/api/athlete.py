from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.preferences import schemas, service

router = APIRouter(prefix="/athlete", tags=["athlete"])


@router.get("/availability", response_model=schemas.AvailabilityOut)
def get_availability(db: Session = Depends(get_db)):
    return schemas.AvailabilityOut(availability=service.get_availability(db))


@router.put("/availability", response_model=schemas.AvailabilityOut)
def set_availability(data: schemas.AvailabilityIn, db: Session = Depends(get_db)):
    return schemas.AvailabilityOut(availability=service.set_availability(db, data))


@router.get("/long-sessions", response_model=schemas.LongSessionsOut)
def get_long_sessions(db: Session = Depends(get_db)):
    return schemas.LongSessionsOut(long_sessions=service.get_long_sessions(db))


@router.put("/long-sessions", response_model=schemas.LongSessionsOut)
def set_long_sessions(data: schemas.LongSessionsIn, db: Session = Depends(get_db)):
    return schemas.LongSessionsOut(long_sessions=service.set_long_sessions(db, data))


@router.get("/strength", response_model=schemas.StrengthOut)
def get_strength(db: Session = Depends(get_db)):
    return schemas.StrengthOut(environments=service.get_strength(db))


@router.put("/strength", response_model=schemas.StrengthOut)
def set_strength(data: schemas.StrengthIn, db: Session = Depends(get_db)):
    return schemas.StrengthOut(environments=service.set_strength(db, data))


@router.get("/multi-workout-config", response_model=schemas.MultiWorkoutConfigOut)
def get_multi_workout_config(db: Session = Depends(get_db)):
    return schemas.MultiWorkoutConfigOut(**service.get_multi_workout_config(db))


@router.put("/multi-workout-config", response_model=schemas.MultiWorkoutConfigOut)
def set_multi_workout_config(data: schemas.MultiWorkoutConfigIn, db: Session = Depends(get_db)):
    return schemas.MultiWorkoutConfigOut(**service.set_multi_workout_config(db, data))

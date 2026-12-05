from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.coaching import service

router = APIRouter(tags=["analysis"])


class AnalysisIn(BaseModel):
    sport: Literal["run", "cycle", "swim"] | None = None


@router.post("/analysis")
def analyze(data: AnalysisIn | None = None, db: Session = Depends(get_db)):
    return service.analyze(db, sport=data.sport if data else None)

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

Sport = Literal["run", "cycle", "swim"]


class GoalCreate(BaseModel):
    sport: Sport
    distance: str = Field(min_length=1, max_length=64)
    goal_type: Literal["finish", "time"] = "finish"
    target_time: str | None = None
    target_date: dt.date


class GoalUpdate(BaseModel):
    distance: str | None = Field(default=None, min_length=1, max_length=64)
    goal_type: Literal["finish", "time"] | None = None
    target_time: str | None = None
    target_date: dt.date | None = None
    status: Literal["OnTrack", "NeedsAttention", "PlanUpdateRecommended"] | None = None
    active: bool | None = None


class GoalOut(BaseModel):
    id: int
    sport: str
    distance: str
    goal_type: str
    target_time: str | None
    target_date: dt.date
    status: str
    active: bool

    model_config = {"from_attributes": True}

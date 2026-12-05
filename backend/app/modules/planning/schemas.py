import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field


class PlanGenerateIn(BaseModel):
    goal_id: int


class CommentIn(BaseModel):
    comment: str = Field(min_length=1)


class StrengthDetailsOut(BaseModel):
    purpose: str
    focus_areas: list[str]


class WorkoutOut(BaseModel):
    id: int
    date: dt.date
    sequence_no: int
    type: str
    duration: int
    intensity: str
    is_long_session: bool
    strength: StrengthDetailsOut | None = None


class PlanWeekOut(BaseModel):
    id: int
    week_number: int
    workouts: list[WorkoutOut]


class PlanChangeOut(BaseModel):
    id: int
    what_changed: str
    why_changed: str
    created_at: dt.datetime


class PlanOut(BaseModel):
    id: int
    goal_id: int
    version: int
    status: str
    provider_plan_id: str | None = None
    synced_until: dt.date | None = None
    created_at: dt.datetime
    updated_at: dt.datetime
    weeks: list[PlanWeekOut]
    changes: list[PlanChangeOut] = []


class HomeWorkoutOut(BaseModel):
    date: dt.date
    type: str
    duration: int
    intensity: str
    is_long_session: bool


class HomeOut(BaseModel):
    goals: list[dict]
    selected_sport: str | None = None
    coach_message: str = ""
    coach_sub_message: str = ""
    recovery_recommendation: str = ""
    next_workouts: list[HomeWorkoutOut] = []
    goal_status: str = "OnTrack"
    plan_update_recommended: bool = False
    proposed_plan_id: int | None = None
    last_workout: dict | None = None
    active_plan_id: int | None = None
    active_plan_version: int | None = None
    active_plan_status: str | None = None

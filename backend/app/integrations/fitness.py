"""FitnessProvider port — the only interface planning/coaching/assessment may use.

Coros remains the system of record. Business logic never calls Coros APIs
directly; it goes through this port (Adapter Pattern).
"""

import datetime as dt
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel


class ActivityRecord(BaseModel):
    activity_id: str
    sport: str  # run | cycle | swim | strength | other
    date: dt.date
    duration_minutes: int | None = None
    distance_km: float | None = None
    # Provider-native identifiers (Coros: LabelId + numeric SportType).
    label_id: str | None = None
    sport_type_code: int | None = None
    payload: dict[str, Any] = {}


class FitnessAssessment(BaseModel):
    sport: str
    score: float | None = None
    metrics: dict[str, Any] = {}
    payload: dict[str, Any] = {}


class AthleteFeedbackItem(BaseModel):
    activity_id: str
    notes: str | None = None
    perceived_effort: str | None = None
    payload: dict[str, Any] = {}


class ScheduledWorkoutPush(BaseModel):
    date: dt.date
    sport: str
    duration_minutes: int
    label: str | None = None
    # Hints used to match user-created library workouts (swim/strength).
    purpose: str | None = None
    focus_areas: list[str] = []
    payload: dict[str, Any] = {}


class FitnessProvider(ABC):
    @abstractmethod
    def get_activities(self, sport: str | None = None, days: int = 30) -> list[ActivityRecord]:
        """Recent activities, newest first."""

    @abstractmethod
    def get_fitness_assessment(self, sport: str) -> FitnessAssessment | None:
        """Provider fitness assessment for a sport, if available."""

    @abstractmethod
    def get_athlete_feedback(self, activity: ActivityRecord) -> AthleteFeedbackItem | None:
        """Notes / perceived effort for a synced activity."""

    @abstractmethod
    def push_plan(self, plan_payload: dict[str, Any]) -> str:
        """Push an approved plan. Returns provider plan id."""

    @abstractmethod
    def update_plan(self, provider_plan_id: str, plan_payload: dict[str, Any]) -> None:
        """Update a previously pushed plan."""

    @abstractmethod
    def schedule_workouts(self, workouts: list[ScheduledWorkoutPush]) -> list[str]:
        """Schedule individual workouts. Two workouts on one date are pushed
        as two separate entries."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.enums import ActivityType, StrengthEnvironment, Weekday

Activity = Literal["run", "cycle", "swim", "strength"]
LongSessionActivity = Literal["run", "cycle", "swim"]

WEEKDAY_NAMES = {w.value for w in Weekday}


class AvailabilityIn(BaseModel):
    # activity -> list of weekday names
    availability: dict[Activity, list[str]] = Field(default_factory=dict)

    @field_validator("availability")
    @classmethod
    def _check_weekdays(cls, v: dict[str, list[str]]) -> dict[str, list[str]]:
        order = {w.value: i for i, w in enumerate(Weekday)}
        for days in v.values():
            bad = set(days) - WEEKDAY_NAMES
            if bad:
                raise ValueError(f"Invalid weekdays: {sorted(bad)}")
        return {k: sorted(set(days), key=lambda d: order[d]) for k, days in v.items()}


class AvailabilityOut(BaseModel):
    availability: dict[str, list[str]]


class LongSessionsIn(BaseModel):
    # activity -> weekday name or null
    long_sessions: dict[LongSessionActivity, str | None] = Field(default_factory=dict)

    @field_validator("long_sessions")
    @classmethod
    def _check_weekdays(cls, v: dict[str, str | None]) -> dict[str, str | None]:
        for day in v.values():
            if day is not None and day not in WEEKDAY_NAMES:
                raise ValueError(f"Invalid weekday: {day}")
        return v


class LongSessionsOut(BaseModel):
    long_sessions: dict[str, str | None]


class StrengthIn(BaseModel):
    environments: list[StrengthEnvironment] = Field(default_factory=list)


class StrengthOut(BaseModel):
    environments: list[str]


class WorkoutCombinationIn(BaseModel):
    weekday: str
    activities: list[Activity] = Field(min_length=2)

    @field_validator("weekday")
    @classmethod
    def _check_weekday(cls, v: str) -> str:
        if v not in WEEKDAY_NAMES:
            raise ValueError(f"Invalid weekday: {v}")
        return v


class MultiWorkoutConfigIn(BaseModel):
    allow_two_workouts: bool = False
    combinations: list[WorkoutCombinationIn] = Field(default_factory=list)


class MultiWorkoutConfigOut(BaseModel):
    allow_two_workouts: bool
    combinations: list[dict]

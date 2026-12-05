import datetime as dt

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.enums import ActivityType, GoalStatus, GoalType, PlanStatus, StrengthEnvironment


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Athlete(Base):
    __tablename__ = "athletes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[str] = mapped_column(String(32), default="beginner")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sport: Mapped[str] = mapped_column(String(16))  # run | cycle | swim
    distance: Mapped[str] = mapped_column(String(64))
    goal_type: Mapped[str] = mapped_column(String(16), default=GoalType.finish.value)
    target_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    target_date: Mapped[dt.date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32), default=GoalStatus.on_track.value)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Availability(Base):
    __tablename__ = "availability"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    activity_type: Mapped[str] = mapped_column(String(16), unique=True)
    # JSON list of weekday names: ["Mon", "Wed", ...]
    weekdays: Mapped[list[str]] = mapped_column(JSON, default=list)


class LongSessionPreference(Base):
    __tablename__ = "long_session_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    activity: Mapped[str] = mapped_column(String(16), unique=True)  # run | cycle | swim
    weekday: Mapped[str | None] = mapped_column(String(3), nullable=True)  # "Mon".."Sun"


class StrengthConfiguration(Base):
    __tablename__ = "strength_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # JSON list of StrengthEnvironment values
    environments: Mapped[list[str]] = mapped_column(JSON, default=list)


class MultipleWorkoutConfiguration(Base):
    __tablename__ = "multiple_workout_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    allow_two_workouts: Mapped[bool] = mapped_column(Boolean, default=False)

    combinations: Mapped[list["WorkoutCombination"]] = relationship(
        back_populates="configuration", cascade="all, delete-orphan"
    )


class WorkoutCombination(Base):
    __tablename__ = "workout_combinations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    configuration_id: Mapped[int] = mapped_column(
        ForeignKey("multiple_workout_configurations.id"), nullable=False
    )
    weekday: Mapped[str] = mapped_column(String(3))  # "Mon".."Sun"
    # JSON list of activity types, e.g. ["swim", "strength"]
    activities: Mapped[list[str]] = mapped_column(JSON, default=list)

    configuration: Mapped[MultipleWorkoutConfiguration] = relationship(back_populates="combinations")


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default=PlanStatus.draft.value)
    provider_plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Rolling-sync watermark: workouts with date <= synced_until are already
    # pushed to Coros. Coros scheduled workouts are limited to today..+90d,
    # so long plans sync in rolling windows.
    synced_until: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    weeks: Mapped[list["PlanWeek"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="PlanWeek.week_number"
    )


class PlanWeek(Base):
    __tablename__ = "plan_weeks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), nullable=False)
    week_number: Mapped[int] = mapped_column(Integer)

    plan: Mapped[Plan] = relationship(back_populates="weeks")
    workouts: Mapped[list["Workout"]] = relationship(
        back_populates="week", cascade="all, delete-orphan", order_by="Workout.date, Workout.sequence_no"
    )


class Workout(Base):
    __tablename__ = "workouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_week_id: Mapped[int] = mapped_column(ForeignKey("plan_weeks.id"), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date)
    sequence_no: Mapped[int] = mapped_column(Integer, default=1)
    type: Mapped[str] = mapped_column(String(16))  # ActivityType
    duration: Mapped[int] = mapped_column(Integer)  # minutes
    intensity: Mapped[str] = mapped_column(String(32), default="easy")
    is_long_session: Mapped[bool] = mapped_column(Boolean, default=False)

    week: Mapped[PlanWeek] = relationship(back_populates="workouts")
    strength_details: Mapped["StrengthWorkoutDetails | None"] = relationship(
        back_populates="workout", uselist=False, cascade="all, delete-orphan"
    )


class StrengthWorkoutDetails(Base):
    __tablename__ = "strength_workout_details"

    workout_id: Mapped[int] = mapped_column(ForeignKey("workouts.id"), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(128))
    # JSON list of focus areas
    focus_areas: Mapped[list[str]] = mapped_column(JSON, default=list)

    workout: Mapped[Workout] = relationship(back_populates="strength_details")


class PlanChange(Base):
    __tablename__ = "plan_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), nullable=False)
    what_changed: Mapped[str] = mapped_column(Text)
    why_changed: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), nullable=False)
    comment: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CoachFeedback(Base):
    __tablename__ = "coach_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sport: Mapped[str] = mapped_column(String(16))
    coach_message: Mapped[str] = mapped_column(Text)
    coach_sub_message: Mapped[str] = mapped_column(Text, default="")
    recovery_recommendation: Mapped[str] = mapped_column(Text, default="")
    # JSON list of next workout summaries
    next_workouts: Mapped[list] = mapped_column(JSON, default=list)
    plan_update_recommended: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ActivityCache(Base):
    __tablename__ = "activity_cache"

    activity_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)
    last_synced: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

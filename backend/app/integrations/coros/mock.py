"""Deterministic mock fitness provider for offline development and tests."""

import datetime as dt

from app.integrations.fitness import (
    ActivityRecord,
    AthleteFeedbackItem,
    FitnessAssessment,
    FitnessProvider,
    ScheduledWorkoutPush,
)


class MockFitnessProvider(FitnessProvider):
    def __init__(self, seed_activities: int = 6):
        self._pushed: list[dict] = []
        self._scheduled: list[ScheduledWorkoutPush] = []
        self._seed_activities = seed_activities

    def get_activities(self, sport: str | None = None, days: int = 30) -> list[ActivityRecord]:
        today = dt.date.today()
        records = []
        for i in range(self._seed_activities):
            d = today - dt.timedelta(days=i * 3 + 1)
            s = sport or (["run", "cycle", "swim"][i % 3])
            records.append(
                ActivityRecord(
                    activity_id=f"mock-{s}-{d.isoformat()}",
                    sport=s,
                    date=d,
                    duration_minutes=30 + (i * 7) % 60,
                    distance_km=round(3 + i * 1.5, 1),
                    payload={"source": "mock"},
                )
            )
        return records

    def get_fitness_assessment(self, sport: str) -> FitnessAssessment | None:
        # Mock returns assessments only for running (mirrors Coros reality:
        # fitness assessment appears running-focused).
        if sport != "run":
            return None
        return FitnessAssessment(
            sport=sport,
            score=72.0,
            metrics={"vo2max_estimate": 48.0, "weekly_volume_km": 24.0},
            payload={"source": "mock"},
        )

    def get_athlete_feedback(self, activity: ActivityRecord) -> AthleteFeedbackItem | None:
        return AthleteFeedbackItem(
            activity_id=activity.activity_id, notes="Felt good", perceived_effort="moderate"
        )

    def push_plan(self, plan_payload: dict) -> str:
        self._pushed.append(plan_payload)
        return f"mock-plan-{len(self._pushed)}"

    def update_plan(self, provider_plan_id: str, plan_payload: dict) -> None:
        self._pushed.append({"provider_plan_id": provider_plan_id, **plan_payload})

    def schedule_workouts(self, workouts: list[ScheduledWorkoutPush]) -> list[str]:
        self._scheduled.extend(workouts)
        self.warnings: list[str] = []
        return [f"mock-sw-{i}" for i in range(len(workouts))]

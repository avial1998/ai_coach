"""AIService abstraction — business logic depends only on this interface."""

from abc import ABC, abstractmethod
from typing import Any


class AIService(ABC):
    @abstractmethod
    def generate_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        """Return a plan payload:
        {"weeks": [{"week_number": int, "workouts": [{date, sequence_no, type,
        duration, intensity, is_long_session, strength: {purpose, focus_areas}}]}]}
        plus optional "explanation".
        """

    @abstractmethod
    def revise_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        """Return {"plan": <plan payload>, "what_changed": str, "why_changed": str}."""

    @abstractmethod
    def generate_feedback(self, context: dict[str, Any]) -> dict[str, Any]:
        """Return {"coach_message", "recovery_recommendation", "next_workouts",
        "plan_update_recommended"?}."""

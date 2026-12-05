"""Phase 3 stubs — Claude/OpenAI providers are configured but not yet
implemented. Business logic swaps providers via config only."""

from typing import Any

from app.ai.base import AIService


class UnimplementedAIService(AIService):
    def __init__(self, provider: str):
        self._provider = provider

    def _fail(self) -> None:
        raise NotImplementedError(
            f"AI provider '{self._provider}' is not implemented yet (Phase 3). "
            "Use AI_PROVIDER=ollama or mock."
        )

    def generate_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        self._fail()

    def revise_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        self._fail()

    def generate_feedback(self, context: dict[str, Any]) -> dict[str, Any]:
        self._fail()

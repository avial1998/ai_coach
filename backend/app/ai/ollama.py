import httpx

from app.ai.base import AIService


class OllamaAIService(AIService):
    """Phase 1 provider. Requires a local Ollama server (AI_PROVIDER=ollama).

    Guardrails enforced via system prompt: coach tone, honest, encouraging,
    non-technical; never expose VO2/HRV/Training Load/Recovery metrics;
    strength sessions prescribe purpose/duration/focus only.
    """

    SYSTEM_PROMPT = (
        "You are an AI running coach inside the AI Coach for Coros app. "
        "Be honest, encouraging, practical and non-technical. "
        "Never mention or explain VO2, HRV, training load, or recovery scores. "
        "For strength sessions prescribe only purpose, duration and focus areas — "
        "never exercises, sets, reps or weights. "
        "Return ONLY valid JSON matching the requested schema."
    )

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.1"):
        from app.core.config import get_settings

        settings = get_settings()
        self._base_url = getattr(settings, "ollama_base_url", base_url)
        self._model = getattr(settings, "ollama_model", model)

    def _chat(self, prompt: str) -> str:
        resp = httpx.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self._model,
                "messages": [
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "format": "json",
            },
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]

    def generate_plan(self, context: dict) -> dict:
        import json

        return json.loads(self._chat(
            "Generate a training plan as JSON: "
            '{"weeks":[{"week_number":1,"workouts":[{"date":"YYYY-MM-DD",'
            '"sequence_no":1,"type":"run|cycle|swim|strength","duration":45,'
            '"intensity":"easy|moderate","is_long_session":false,'
            '"strength":{"purpose":"...","focus_areas":["..."]}}]}]}. '
            f"Context: {context}"
        ))

    def revise_plan(self, context: dict) -> dict:
        import json

        return json.loads(self._chat(
            "Revise this training plan per the athlete comment. Return JSON: "
            '{"plan":{...same schema...},"what_changed":"...","why_changed":"..."}. '
            f"Context: {context}"
        ))

    def generate_feedback(self, context: dict) -> dict:
        import json

        return json.loads(self._chat(
            "Write coach feedback as JSON: "
            '{"coach_message":"...","recovery_recommendation":"...",'
            '"next_workouts":[...],"plan_update_recommended":false}. '
            f"Context: {context}"
        ))


class UnimplementedAIService(AIService):
    """Phase 3 stub for claude/openai providers."""

    def __init__(self, provider: str):
        self._provider = provider

    def _fail(self):
        raise NotImplementedError(f"AI provider '{self._provider}' is planned for Phase 3")

    def generate_plan(self, context):
        self._fail()

    def revise_plan(self, context):
        self._fail()

    def generate_feedback(self, context):
        self._fail()

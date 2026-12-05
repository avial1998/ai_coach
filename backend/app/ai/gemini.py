import httpx

from app.ai.base import AIService


class GeminiAIService(AIService):
    """Google AI Studio (Gemini API) provider — free tier.

    Set AI_PROVIDER=gemini and GEMINI_API_KEY (from
    https://aistudio.google.com/apikey). Optional GEMINI_MODEL overrides
    the default model.
    """

    SYSTEM_PROMPT = (
        "You are an AI running coach inside the AI Coach for Coros app. "
        "Be honest, encouraging, practical and non-technical. "
        "Never mention or explain VO2, HRV, training load, or recovery scores. "
        "For strength sessions prescribe only purpose, duration and focus areas — "
        "never exercises, sets, reps or weights. "
        "Return ONLY valid JSON matching the requested schema."
    )

    DEFAULT_MODEL = "gemini-2.5-flash"

    def __init__(self):
        from app.core.config import get_settings

        settings = get_settings()
        self._api_key = getattr(settings, "gemini_api_key", "")
        self._model = getattr(settings, "gemini_model", self.DEFAULT_MODEL)
        if not self._api_key:
            raise RuntimeError(
                "AI_PROVIDER=gemini requires GEMINI_API_KEY "
                "(get a free key at https://aistudio.google.com/apikey)"
            )

    def _chat(self, prompt: str) -> str:
        resp = httpx.post(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent",
            params={"key": self._api_key},
            json={
                "system_instruction": {
                    "parts": [{"text": self.SYSTEM_PROMPT}]
                },
                "contents": [
                    {"role": "user", "parts": [{"text": prompt}]}
                ],
                "generationConfig": {"responseMimeType": "application/json"},
            },
            timeout=900,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    def generate_plan(self, context: dict) -> dict:
        import json

        return json.loads(self._chat(
            "Generate a training plan as JSON: "
            '{"weeks":[{"week_number":1,"workouts":[{"date":"YYYY-MM-DD",'
            '"sequence_no":1,"type":"run|cycle|swim|strength","duration":45,'
            '"intensity":"easy|moderate","is_long_session":false,'
            '"strength":{"purpose":"...","focus_areas":["..."]}}]}]}. '
            "Rules: schedule ONLY the goal sport plus activities explicitly "
            "listed in preferences.multi_workout.combinations. Every workout "
            "must fall on a weekday in preferences.availability for its type. "
            "Place the long session on the preferences.long_sessions day. "
            "Keep at least one full rest day per week. Two workouts on one "
            "date only when configured and both intensity=easy. For strength "
            "workouts set type=strength with strength.purpose and "
            "strength.focus_areas only — never exercises, sets or weights. "
            "Leave at least one full rest day per week and never schedule "
            "a workout on a weekday where its type is unavailable. "
            "Include a week entry for EVERY week from the week containing "
            "start_date through the week containing the goal target_date. "
            f"Context: {context}"
        ))

    def revise_plan(self, context: dict) -> dict:
        import json

        return json.loads(self._chat(
            "Revise this training plan per the athlete comment. Return JSON: "
            '{"plan":{...same schema...},"what_changed":"...","why_changed":"...",'
            '"preference_updates":{"availability":{"run":["Mon"],"cycle":["Sun"],'
            '"swim":["Wed"],"strength":["Mon"]},"long_sessions":{"run":"Sat",'
            '"cycle":"Sun","swim":null}}}. '
            "preference_updates is OPTIONAL — include it ONLY when the comment "
            "explicitly asks to train on different weekdays or to move the "
            "long session to a different day. availability lists EVERY weekday "
            "name (Mon..Sun) each activity may use after the change; "
            "long_sessions maps each sport to its long-session weekday or null. "
            "Omit preference_updates entirely for comments that don't change "
            "which days activities happen on. "
            "preferences.availability and preferences.long_sessions are HARD "
            "constraints for the plan itself — never schedule a workout on a "
            "weekday where its type is unavailable, and keep the long session "
            "on its configured day. If the comment conflicts with those "
            "constraints and no preference_updates apply, keep the schedule "
            "unchanged and explain the conflict in why_changed. "
            f"Context: {context}"
        ))

    def generate_feedback(self, context: dict) -> dict:
        import json

        return json.loads(self._chat(
            "Write coach feedback as JSON: "
            '{"coach_message":"short headline","coach_sub_message":"one '
            'or two sentence explanation","recovery_recommendation":"...",'
            '"next_workouts":[...],"plan_update_recommended":false}. '
            f"Context: {context}"
        ))

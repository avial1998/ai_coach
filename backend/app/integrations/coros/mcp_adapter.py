"""CorosAdapter — real implementation over the Coros MCP endpoint.

Endpoint: https://mcpus.coros.com/mcp (JSON-RPC over HTTP).

Auth note: OAuth is normally brokered by the MCP client (`devin mcp login
coros`). For standalone backend use, set COROS_MCP_TOKEN to a bearer token.
If absent, calls fail fast with a clear error — never silently.

Tool mapping (per tasks.md / INTEGRATION.md):
  get_activities          -> querySportRecords + getActivityDetail
  get_fitness_assessment  -> queryFitnessAssessmentOverview (running-focused;
                             swim/cycle coverage unverified)
  get_athlete_feedback    -> getActivityDetail (notes / perceived effort)
  push_plan / update_plan -> createTrainingPlan / updateTrainingPlan
                             (4-16 weeks, start within today..+14d, ends Sunday)
  schedule_workouts       -> createScheduledWorkout / scheduleWorkout
"""

import datetime as dt
from typing import Any

import httpx

from app.core.config import get_settings
from app.integrations.fitness import (
    ActivityRecord,
    AthleteFeedbackItem,
    FitnessAssessment,
    FitnessProvider,
    ScheduledWorkoutPush,
)


class CorosMcpError(Exception):
    pass


class CorosMcpAdapter(FitnessProvider):
    def __init__(self, token: str | None = None, timeout: float = 30.0):
        settings = get_settings()
        self._url = settings.coros_mcp_url
        self._token = token
        self._client = httpx.Client(timeout=timeout)
        self._session_id: str | None = None
        self._next_id = 0

    # -- MCP plumbing -----------------------------------------------------

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._token:
            raise CorosMcpError(
                "COROS_MCP_TOKEN is not set. Authenticate via `devin mcp login coros` "
                "or provide a bearer token."
            )
        self._next_id += 1
        payload = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            payload["params"] = params
        resp = self._client.post(self._url, json=payload, headers=self._headers())
        sid = resp.headers.get("mcp-session-id")
        if sid:
            self._session_id = sid
        if resp.status_code >= 400:
            raise CorosMcpError(f"Coros MCP HTTP {resp.status_code}: {resp.text[:300]}")
        # MCP may stream SSE; parse the last data: line if needed.
        text = resp.text
        if "data:" in text:
            for line in reversed(text.splitlines()):
                if line.startswith("data:"):
                    import json

                    return json.loads(line[5:].strip())
        import json

        return resp.json()

    def _call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        result = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in result:
            raise CorosMcpError(f"Coros tool {name} failed: {result['error']}")
        return result.get("result", result)

    def _ensure_initialized(self) -> None:
        if self._session_id is None:
            self._rpc("initialize", {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "ai-coach-backend", "version": "0.1.0"},
            })
            self._rpc("notifications/initialized")

    # -- FitnessProvider ---------------------------------------------------

    def get_activities(self, sport: str | None = None, days: int = 30) -> list[ActivityRecord]:
        self._ensure_initialized()
        since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
        raw = self._call_tool("querySportRecords", {"startDate": since, "sportType": sport})
        # Normalize: raw shape depends on Coros payload; keep payload verbatim.
        records = raw if isinstance(raw, list) else raw.get("records", raw.get("activities", []))
        out = []
        for r in records:
            out.append(
                ActivityRecord(
                    activity_id=str(r.get("activityId") or r.get("id") or r.get("recordId")),
                    sport=str(r.get("sportType") or r.get("sport") or sport or "run"),
                    date=dt.date.fromisoformat(str(r.get("date") or r.get("startTime", ""))[:10]),
                    duration_minutes=r.get("durationMinutes") or r.get("duration"),
                    distance_km=r.get("distanceKm") or r.get("distance"),
                    payload=r,
                )
            )
        return out

    def get_fitness_assessment(self, sport: str) -> FitnessAssessment | None:
        self._ensure_initialized()
        try:
            raw = self._call_tool("queryFitnessAssessmentOverview", {"sport": sport})
        except CorosMcpError:
            return None
        if not raw:
            return None
        return FitnessAssessment(
            sport=sport,
            score=raw.get("score") or raw.get("fitnessScore"),
            metrics=raw.get("metrics", {}),
            payload=raw,
        )

    def get_athlete_feedback(self, activity_id: str) -> AthleteFeedbackItem | None:
        self._ensure_initialized()
        raw = self._call_tool("getActivityDetail", {"activityId": activity_id})
        if not raw:
            return None
        return AthleteFeedbackItem(
            activity_id=activity_id,
            notes=raw.get("notes") or raw.get("comment"),
            perceived_effort=raw.get("perceivedEffort") or raw.get("rpe"),
            payload=raw,
        )

    def push_plan(self, plan_payload: dict[str, Any]) -> str:
        self._ensure_initialized()
        raw = self._call_tool("createTrainingPlan", plan_payload)
        return str(raw.get("planId") or raw.get("id") or raw)

    def update_plan(self, provider_plan_id: str, plan_payload: dict[str, Any]) -> None:
        self._ensure_initialized()
        self._call_tool("updateTrainingPlan", {"planId": provider_plan_id, **plan_payload})

    def schedule_workouts(self, workouts: list[ScheduledWorkoutPush]) -> list[str]:
        self._ensure_initialized()
        ids = []
        for w in workouts:
            raw = self._call_tool(
                "createScheduledWorkout",
                {
                    "date": w.date.isoformat(),
                    "sportType": w.sport,
                    "durationMinutes": w.duration_minutes,
                    "label": w.label,
                    **w.payload,
                },
            )
            ids.append(str(raw.get("id") or raw.get("workoutId") or raw))
        return ids

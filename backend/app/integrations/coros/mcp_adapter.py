"""CorosAdapter — real implementation over the Coros MCP endpoint.

Endpoint: https://mcpus.coros.com/mcp (JSON-RPC over HTTP, Streamable HTTP).

Auth note: OAuth is normally brokered by the MCP client (`devin mcp login
coros`). For standalone backend use, set COROS_MCP_TOKEN to a bearer token.
If absent, calls fail fast with a clear error — never silently.

Tool results come back as formatted plain text; this adapter parses the
stable "LabelId: ... | SportType: ..." / "Key: value" shapes.

Tool mapping (verified against live tool schemas):
  get_activities          -> querySportRecords (sportTypeCodes, yyyyMMdd)
  get_fitness_assessment  -> queryFitnessAssessmentOverview (running-focused;
                             returns None for non-run sports)
  get_athlete_feedback    -> getActivityDetail (labelId + sportType)
  push_plan / update_plan -> createTrainingPlan / updateTrainingPlan
                             (4-16 natural weeks, Monday-Sunday, start
                             within today..+14d; sportTypes 1/2/4/5 only —
                             no swim or strength courses)
  schedule_workouts       -> createScheduledWorkout (run=1, bike=2, trail=5)
                             for run/cycle; scheduleWorkout +
                             queryWorkoutLibrary for swim/strength
                             (user-created library workouts)

Coros MCP constraints designed around (tasks.md Phase 3):
  - Scheduled workouts: today..+90 days only -> rolling sync window
    (Plan.synced_until tracks how far the calendar has been pushed).
  - createTrainingPlan: 4-16 weeks -> used only when the whole plan is
    run/cycle and fits one chunk; otherwise scheduled-workout sync.
  - No delete/move for scheduled workouts -> plan revisions produce a new
    plan version; already-pushed dates are not re-pushed (synced_until).
"""

import datetime as dt
import json
import logging
import re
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

log = logging.getLogger(__name__)

# App activity type -> COROS numeric sport codes.
RECORD_SPORT_CODES: dict[str, list[int]] = {
    "run": [100, 101, 102, 103, 104, 105, 106],
    "cycle": [200, 201, 202, 203, 204, 205, 299],
    "swim": [300, 301],
    "strength": [400, 401, 402],
}
# queryWorkoutLibrary / scheduleWorkout sport codes.
LIBRARY_SPORT_CODES = {"swim": 3, "strength": 4, "run": 1, "cycle": 2}
# createScheduledWorkout / createTrainingPlan course sportTypes.
COURSE_SPORT_TYPES = {"run": 1, "cycle": 2}

ZONE_BY_INTENSITY = {
    "recovery": 1,
    "easy": 2,
    "moderate": 3,
    "hard": 4,
    "threshold": 5,
    "race": 5,
}


class CorosMcpError(Exception):
    pass


def _parse_hms(value: str) -> float | None:
    """'1:10:53' / '41:29' / '20:00' -> total minutes (float)."""
    parts = value.strip().split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    if len(nums) == 2:
        return nums[0] + nums[1] / 60
    if len(nums) == 3:
        return nums[0] * 60 + nums[1] + nums[2] / 60
    return None


def _parse_kv(text: str) -> dict[str, str]:
    """Parse 'Key: value | Key2: value2' lines into a flat dict (first wins)."""
    out: dict[str, str] = {}
    for m in re.finditer(r"([A-Za-z][A-Za-z /]*?):\s*([^|\n]+)", text):
        key = m.group(1).strip().lower().replace(" ", "_")
        out.setdefault(key, m.group(2).strip())
    return out


def _yyyymmdd(d: dt.date) -> str:
    return d.strftime("%Y%m%d")


def _int_yyyymmdd(d: dt.date) -> int:
    return int(d.strftime("%Y%m%d"))


class CorosMcpAdapter(FitnessProvider):
    def __init__(self, token: str | None = None, timeout: float = 30.0):
        settings = get_settings()
        self._url = settings.coros_mcp_url
        self._token = token
        self._client = httpx.Client(timeout=timeout)
        self._session_id: str | None = None
        self._next_id = 0
        # Non-fatal issues from the last schedule_workouts call.
        self.warnings: list[str] = []
        # Experiment flags (set after first empirical attempt).
        self._swim_direct_supported: bool | None = None
        self._library_cache: dict[int, list[dict[str, Any]]] = {}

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

    def _post(self, payload: dict[str, Any]) -> httpx.Response:
        resp = self._client.post(self._url, json=payload, headers=self._headers())
        sid = resp.headers.get("mcp-session-id")
        if sid:
            self._session_id = sid
        if resp.status_code >= 400:
            raise CorosMcpError(f"Coros MCP HTTP {resp.status_code}: {resp.text[:300]}")
        return resp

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
        resp = self._post(payload)
        # MCP may stream SSE; parse the last data: line if needed.
        text = resp.text
        if "data:" in text:
            for line in reversed(text.splitlines()):
                if line.startswith("data:"):
                    return json.loads(line[5:].strip())
        return resp.json()

    def _call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        result = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in result:
            raise CorosMcpError(f"Coros tool {name} failed: {result['error']}")
        content = result.get("result", result)
        # Unwrap MCP content blocks -> plain text.
        if isinstance(content, dict) and isinstance(content.get("content"), list):
            if content.get("isError"):
                raise CorosMcpError(
                    f"Coros tool {name} error: "
                    + " ".join(c.get("text", "") for c in content["content"])[:300]
                )
            texts = [c.get("text", "") for c in content["content"] if c.get("type") == "text"]
            if texts:
                return "\n".join(texts)
            return content
        return content

    def _ensure_initialized(self) -> None:
        if self._session_id is None:
            self._rpc(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "ai-coach-backend", "version": "0.1.0"},
                },
            )
            # Notification: no id member.
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    # -- parsing helpers --------------------------------------------------

    @staticmethod
    def _sport_from_code(code: int) -> str:
        if 100 <= code < 200:
            return "run"
        if 200 <= code < 300:
            return "cycle"
        if 300 <= code < 400:
            return "swim"
        if 400 <= code < 500:
            return "strength"
        return "other"

    def _parse_sport_records(self, text: str) -> list[ActivityRecord]:
        records: list[ActivityRecord] = []
        # Each record starts with "N. Name — YYYY-MM-DD".
        chunks = re.split(r"(?m)^(?=\d+\.\s)", text)
        for chunk in chunks:
            head = re.match(r"\d+\.\s+(.*?)\s+—\s+(\d{4}-\d{2}-\d{2})", chunk)
            if not head:
                continue
            name, date_s = head.group(1), head.group(2)
            label = re.search(r"LabelId:\s*(\d+)", chunk)
            stype = re.search(r"SportType:\s*(\d+)", chunk)
            dur = re.search(r"Duration:\s*([0-9:]+)", chunk)
            dist = re.search(r"Distance:\s*([\d.]+)\s*km", chunk)
            code = int(stype.group(1)) if stype else 0
            minutes = _parse_hms(dur.group(1)) if dur else None
            records.append(
                ActivityRecord(
                    activity_id=label.group(1) if label else f"{name}-{date_s}",
                    sport=self._sport_from_code(code),
                    date=dt.date.fromisoformat(date_s),
                    duration_minutes=int(round(minutes)) if minutes else None,
                    distance_km=float(dist.group(1)) if dist else None,
                    label_id=label.group(1) if label else None,
                    sport_type_code=code or None,
                    payload={"name": name, "raw": chunk.strip()[:2000]},
                )
            )
        return records

    def _parse_library(self, text: str) -> list[dict[str, Any]]:
        """Parse queryWorkoutLibrary output into {id, name, sport, minutes,
        overview} entries."""
        entries: list[dict[str, Any]] = []
        for chunk in re.split(r"(?m)^(?=\d+\.\s)", text):
            head = re.match(r"\d+\.\s+(.*?)\s*\[(.*?)\]\s*\[(.*?)\]", chunk)
            if not head:
                continue
            wid = re.search(r"Workout ID:\s*(\d+)", chunk)
            est = re.search(r"Estimated Time:\s*([0-9:]+)", chunk)
            overview = re.search(r"Overview:\s*(.+)", chunk)
            minutes = _parse_hms(est.group(1)) if est else None
            entries.append(
                {
                    "workout_id": wid.group(1) if wid else None,
                    "name": head.group(1).strip(),
                    "sport": head.group(2).strip(),
                    "course_type": head.group(3).strip(),
                    "minutes": minutes,
                    "overview": overview.group(1).strip() if overview else "",
                }
            )
        return [e for e in entries if e["workout_id"]]

    # -- course builders --------------------------------------------------

    @staticmethod
    def _zone_for(intensity: str | None) -> int:
        return ZONE_BY_INTENSITY.get((intensity or "easy").lower(), 2)

    @staticmethod
    def _sport_label(sport: str) -> str:
        return {"run": "Run", "cycle": "Ride"}.get(sport, sport.title())

    def _course_sections(self, duration_minutes: int, intensity: str | None) -> list[dict[str, Any]]:
        total = max(3, duration_minutes) * 60
        warm = min(max(5 * 60, total // 7), total // 3)
        cool = warm
        main = total - warm - cool
        zone = self._zone_for(intensity)

        def sec(section_type: int, seconds: int) -> dict[str, Any]:
            return {
                "sectionType": section_type,
                "targetType": 2,  # time, seconds
                "targetValue": max(60, int(seconds)),
                "intensityType": 1,  # heart rate
                "sectionIntensity": zone,
            }

        return [sec(1, warm), sec(2, main), sec(3, cool)]

    def _course_for_scheduled(self, w: ScheduledWorkoutPush) -> dict[str, Any]:
        sport_type = COURSE_SPORT_TYPES[w.sport]
        label = w.label or f"{self._sport_label(w.sport)} — {w.duration_minutes} min"
        intensity = (w.payload.get("intensity") or "easy").lower()
        desc = w.payload.get("description") or (
            f"{label}. {intensity.title()} aerobic session, about "
            f"{w.duration_minutes} minutes."
        )
        return {
            "sportType": sport_type,
            "courseName": label[:100],
            "courseDescription": desc[:500],
            "sections": self._course_sections(w.duration_minutes, intensity),
        }

    # -- FitnessProvider --------------------------------------------------

    def get_activities(self, sport: str | None = None, days: int = 30) -> list[ActivityRecord]:
        self._ensure_initialized()
        today = dt.date.today()
        params: dict[str, Any] = {
            "startDate": _yyyymmdd(today - dt.timedelta(days=days)),
            "endDate": _yyyymmdd(today),
            "limit": 50,
        }
        codes = RECORD_SPORT_CODES.get(sport or "")
        if codes:
            params["sportTypeCodes"] = codes
        text = self._call_tool("querySportRecords", params)
        if not isinstance(text, str):
            return []
        return self._parse_sport_records(text)

    def get_fitness_assessment(self, sport: str) -> FitnessAssessment | None:
        self._ensure_initialized()
        # Verified: queryFitnessAssessmentOverview is running-focused
        # (VO2max, running level, threshold pace, race predictions).
        if sport != "run":
            return None
        text = self._call_tool("queryFitnessAssessmentOverview", {})
        if not isinstance(text, str) or "VO2max" not in text:
            return None
        kv = _parse_kv(text)
        level = None
        m = re.search(r"Running Level:\s*([\d.]+)", text)
        if m:
            level = float(m.group(1))
        metrics = dict(kv)
        m = re.search(r"VO2max:\s*([\d.]+)", text)
        if m:
            metrics["vo2max"] = float(m.group(1))
        return FitnessAssessment(
            sport=sport,
            score=level,
            metrics=metrics,
            payload={"raw": text[:2000]},
        )

    def get_athlete_feedback(self, activity: ActivityRecord) -> AthleteFeedbackItem | None:
        self._ensure_initialized()
        if not activity.label_id or not activity.sport_type_code:
            return None
        text = self._call_tool(
            "getActivityDetail",
            {"labelId": activity.label_id, "sportType": activity.sport_type_code},
        )
        if not isinstance(text, str) or "Activity Details" not in text:
            return None
        kv = _parse_kv(text)
        return AthleteFeedbackItem(
            activity_id=activity.activity_id,
            notes=kv.get("notes") or kv.get("comment"),
            perceived_effort=kv.get("perceived_effort") or kv.get("rpe"),
            payload=kv,
        )

    # -- plan push ---------------------------------------------------------

    def _build_training_plan_payload(self, plan_payload: dict[str, Any]) -> dict[str, Any]:
        """Convert our plan payload into a createTrainingPlan request body.

        Only run/cycle workouts become courses; every other date gets a rest
        course so the calendar is complete. Caller guarantees the plan fits
        Coros limits (4-16 weeks, supported sports only).
        """
        weeks = plan_payload.get("weeks", [])
        workouts = [
            w
            for week in weeks
            for w in week.get("workouts", [])
        ]
        dates = sorted(dt.date.fromisoformat(str(w["date"])) for w in workouts)
        start = dates[0]
        last = dates[-1]
        end_sunday = last + dt.timedelta(days=(6 - last.weekday()))
        total_weeks = (end_sunday - start).days // 7 + 1

        by_date: dict[dt.date, list[dict[str, Any]]] = {}
        for w in sorted(workouts, key=lambda x: (x["date"], x.get("sequence_no", 1))):
            by_date.setdefault(dt.date.fromisoformat(str(w["date"])), []).append(w)

        course_list: list[dict[str, Any]] = []
        d = start
        while d <= last:
            day_workouts = by_date.get(d, [])
            if not day_workouts:
                course_list.append(
                    {
                        "dayNo": (d - start).days,
                        "sportType": 4,  # rest
                        "courseName": "Rest",
                        "courseDescription": "Recovery day",
                        "sections": [],
                    }
                )
            else:
                for w in day_workouts:
                    st = COURSE_SPORT_TYPES.get(w["type"])
                    if st is None:
                        raise CorosMcpError(
                            f"Workout type {w['type']!r} cannot be a training-plan course"
                        )
                    duration = int(w.get("duration") or 30)
                    intensity = w.get("intensity")
                    push = ScheduledWorkoutPush(
                        date=d,
                        sport=w["type"],
                        duration_minutes=duration,
                        payload={"intensity": intensity or "easy"},
                    )
                    course = self._course_for_scheduled(push)
                    course["sportType"] = st
                    course_list.append({"dayNo": (d - start).days, **course})
            d += dt.timedelta(days=1)

        sport = plan_payload.get("goal", "training")
        return {
            "planInfo": {
                "planName": f"{sport.title()} plan v{plan_payload.get('version', 1)}"[:90],
                "planOverview": (
                    f"AI Coach plan for {sport}. Workouts are easy aerobic sessions "
                    "with steady progression toward your goal."
                )[:800],
                "planStartDate": _int_yyyymmdd(start),
                "totalWeeks": total_weeks,
            },
            "courseList": course_list,
            "phaseInfo": {
                "periodization": [
                    {
                        "phaseType": 2,  # base
                        "startDate": _int_yyyymmdd(start),
                        "endDate": _int_yyyymmdd(end_sunday),
                        "durationWeeks": total_weeks,
                    }
                ]
            },
        }

    def push_plan(self, plan_payload: dict[str, Any]) -> str:
        self._ensure_initialized()
        body = self._build_training_plan_payload(plan_payload)
        if body["planInfo"]["totalWeeks"] > 16:
            raise CorosMcpError("Plan exceeds Coros 16-week training-plan limit")
        text = self._call_tool("createTrainingPlan", body)
        if isinstance(text, str):
            m = re.search(r"(?:plan\s*id|id)\D{0,10}(\d{6,})", text, re.IGNORECASE)
            if m:
                return m.group(1)
            log.warning("createTrainingPlan returned unparseable id: %s", text[:200])
            return "coros-plan"
        return str(text)

    def update_plan(self, provider_plan_id: str, plan_payload: dict[str, Any]) -> None:
        self._ensure_initialized()
        body = self._build_training_plan_payload(plan_payload)
        body["planInfo"]["planId"] = provider_plan_id
        # updateTrainingPlan replaces only listed days; we submit every day.
        self._call_tool("updateTrainingPlan", body)

    # -- scheduled workouts -------------------------------------------------

    def _library_workouts(self, sport_type: int) -> list[dict[str, Any]]:
        if sport_type not in self._library_cache:
            text = self._call_tool("queryWorkoutLibrary", {"sportType": sport_type})
            self._library_cache[sport_type] = (
                self._parse_library(text) if isinstance(text, str) else []
            )
        return self._library_cache[sport_type]

    def _match_library_workout(
        self, w: ScheduledWorkoutPush, sport_type: int
    ) -> str | None:
        candidates = self._library_workouts(sport_type)
        if not candidates:
            return None
        haystack = " ".join(
            filter(
                None,
                [w.label, w.purpose, " ".join(w.focus_areas), w.sport],
            )
        ).lower()
        tokens = {t for t in re.findall(r"[a-z]{3,}", haystack)}

        def score(e: dict[str, Any]) -> tuple[int, float]:
            text = f"{e['name']} {e['overview']} {e['sport']}".lower()
            hits = sum(1 for t in tokens if t in text)
            dur_diff = abs((e["minutes"] or w.duration_minutes) - w.duration_minutes)
            return (-hits, dur_diff)

        ranked = sorted(candidates, key=score)
        best = ranked[0]
        best_text = f"{best['name']} {best['overview']}".lower()
        hits = sum(1 for t in tokens if t in best_text)
        # Require at least one keyword hit, or an unambiguous single candidate.
        if hits > 0 or len(candidates) == 1:
            return best["workout_id"]
        return None

    def _schedule_via_library(self, w: ScheduledWorkoutPush, sport_type: int) -> str | None:
        wid = self._match_library_workout(w, sport_type)
        if not wid:
            return None
        text = self._call_tool("scheduleWorkout", {"workoutId": wid, "date": _yyyymmdd(w.date)})
        return f"lib:{wid}:{_yyyymmdd(w.date)}" if text is not None else None

    def _schedule_direct(self, w: ScheduledWorkoutPush) -> str | None:
        """createScheduledWorkout — supports sportTypes 1/2/5 only."""
        course = self._course_for_scheduled(w)
        text = self._call_tool(
            "createScheduledWorkout",
            {"date": _yyyymmdd(w.date), "course": course},
        )
        if isinstance(text, str):
            m = re.search(r"idInPlan\D{0,10}(\d{6,})", text)
            return m.group(1) if m else "scheduled"
        return "scheduled"

    def schedule_workouts(self, workouts: list[ScheduledWorkoutPush]) -> list[str]:
        self._ensure_initialized()
        self.warnings = []
        ids: list[str] = []
        today = dt.date.today()
        horizon = today + dt.timedelta(days=90)

        for w in workouts:
            if w.date < today or w.date > horizon:
                self.warnings.append(
                    f"{w.date} {w.sport}: outside Coros scheduling window (today..+90d)"
                )
                continue

            if w.sport in COURSE_SPORT_TYPES:
                # Experiment note: try library first? No — run/cycle have
                # native course support, which is richer than a library copy.
                ids.append(self._schedule_direct(w))
                continue

            if w.sport == "swim":
                # PRIMARY: user-created library swim workout.
                scheduled = self._schedule_via_library(w, LIBRARY_SPORT_CODES["swim"])
                if scheduled:
                    ids.append(scheduled)
                    continue
                # EXPERIMENT: attempt direct creation (sportType 3). Verify
                # empirically; if rejected, library scheduling is the fallback.
                if self._swim_direct_supported is not False:
                    try:
                        course = self._course_for_scheduled(w)
                        course["sportType"] = 3  # swim — may be rejected
                        self._call_tool(
                            "createScheduledWorkout",
                            {"date": _yyyymmdd(w.date), "course": course},
                        )
                        self._swim_direct_supported = True
                        ids.append(f"direct-swim:{_yyyymmdd(w.date)}")
                        continue
                    except CorosMcpError as exc:
                        self._swim_direct_supported = False
                        log.info("Direct swim scheduling rejected by Coros: %s", exc)
                self.warnings.append(
                    f"{w.date} swim: no matching workout in Coros library "
                    "(create swim workouts in the Coros app to enable scheduling)"
                )
                continue

            if w.sport == "strength":
                # PRIMARY: user-created library strength workout.
                scheduled = self._schedule_via_library(w, LIBRARY_SPORT_CODES["strength"])
                if scheduled:
                    ids.append(scheduled)
                    continue
                self.warnings.append(
                    f"{w.date} strength: no matching workout in Coros library "
                    "(create strength workouts in the Coros app to enable scheduling)"
                )
                continue

            self.warnings.append(f"{w.date} {w.sport}: unsupported sport for Coros sync")

        return ids

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DB_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("COROS_PROVIDER", "mock")
    get_settings.cache_clear()

    from app.main import app

    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture()
def seeded(client):
    client.put("/athlete/availability", json={"availability": {
        "run": ["Tue", "Thu", "Sat"],
        "cycle": ["Sun"],
        "swim": ["Wed", "Fri"],
        "strength": ["Mon", "Wed"],
    }})
    client.put("/athlete/long-sessions", json={
        "long_sessions": {"run": "Sat", "cycle": "Sun", "swim": None}
    })
    client.put("/athlete/strength", json={"environments": ["gym"]})
    client.put("/athlete/multi-workout-config", json={
        "allow_two_workouts": True,
        "combinations": [{"weekday": "Wed", "activities": ["swim", "strength"]}],
    })
    r = client.post("/goals", json={
        "sport": "run", "distance": "Half Marathon", "goal_type": "time",
        "target_time": "02:00:00", "target_date": "2027-03-15",
    })
    assert r.status_code == 201
    return r.json()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_goal_validation(client):
    r = client.post("/goals", json={
        "sport": "swim", "distance": "5 km", "goal_type": "time",
        "target_date": "2027-09-12",
    })
    assert r.status_code == 422  # time goal without target_time

    r = client.post("/goals", json={
        "sport": "run", "distance": "10K", "goal_type": "finish",
        "target_date": "2027-01-01",
    })
    assert r.status_code == 201
    r = client.post("/goals", json={
        "sport": "run", "distance": "Half", "goal_type": "finish",
        "target_date": "2027-06-01",
    })
    assert r.status_code == 409  # one active goal per sport
    # cycling goal can coexist
    r = client.post("/goals", json={
        "sport": "cycle", "distance": "100 km", "goal_type": "finish",
        "target_date": "2027-06-20",
    })
    assert r.status_code == 201


def test_long_session_must_be_available(client, seeded):
    r = client.put("/athlete/long-sessions", json={
        "long_sessions": {"swim": "Tue"}
    })
    assert r.status_code == 422


def test_multi_workout_excludes_long_session_day(client, seeded):
    # Sat is run long-session day; run not available Wed anyway.
    r = client.put("/athlete/long-sessions", json={
        "long_sessions": {"run": "Sat", "cycle": "Sun", "swim": "Wed"}
    })
    assert r.status_code == 200
    r = client.put("/athlete/multi-workout-config", json={
        "allow_two_workouts": True,
        "combinations": [{"weekday": "Wed", "activities": ["swim", "strength"]}],
    })
    assert r.status_code == 422  # Wed now a long-session day


def test_plan_lifecycle(client, seeded):
    r = client.post("/plans/generate", json={"goal_id": seeded["id"]})
    assert r.status_code == 201, r.json()
    plan = r.json()
    assert plan["status"] == "Review"
    assert plan["weeks"]

    # every workout respects availability
    for week in plan["weeks"]:
        for w in week["workouts"]:
            wd = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][
                __import__("datetime").date.fromisoformat(w["date"]).weekday()
            ]
            avail = client.get("/athlete/availability").json()["availability"]
            assert wd in avail[w["type"]], (w, avail)

    r = client.post(f"/plans/{plan['id']}/comments", json={"comment": "hello"})
    assert r.status_code == 201
    assert r.json()["version"] == 2

    # Approve auto-syncs to the provider; with the mock provider the plan
    # goes straight to Active. /sync remains for Active-plan re-syncs.
    r = client.post(f"/plans/{plan['id']}/approve")
    assert r.status_code == 200
    assert r.json()["status"] == "Active"

    r = client.post(f"/plans/{plan['id']}/sync")
    assert r.status_code == 200
    assert r.json()["status"] == "Active"


def test_analysis_and_home(client, seeded):
    client.post("/plans/generate", json={"goal_id": seeded["id"]})
    r = client.post("/analysis", json={})
    assert r.status_code == 200
    assert "coach_message" in r.json()

    home = client.get("/home").json()
    assert home["selected_sport"] == "run"
    assert home["goals"]

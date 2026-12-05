"""Assessment Engine — deterministic capability classification.

Priority 1: Coros Fitness Assessment per sport.
Priority 2: latest 3 workouts within the previous month.
Priority 3: beginner fallback.
"""

import datetime as dt
from typing import Any

from app.integrations.fitness import FitnessProvider

LEVELS = ["beginner", "intermediate", "advanced"]


def _estimate_level_from_workouts(activities) -> tuple[str, dict[str, Any]]:
    """Derive capability/consistency/volume/level from recent activities."""
    if not activities:
        return "beginner", {"workouts_analyzed": 0}

    total_minutes = sum(a.duration_minutes or 0 for a in activities)
    weeks_span = 4.0
    weekly_minutes = total_minutes / weeks_span
    consistency = len(activities) / 3.0  # up to 3 expected in the window

    if weekly_minutes >= 300 and consistency >= 0.9:
        level = "advanced"
    elif weekly_minutes >= 150 or consistency >= 0.9:
        level = "intermediate"
    else:
        level = "beginner"

    return level, {
        "workouts_analyzed": len(activities),
        "weekly_minutes_estimate": round(weekly_minutes),
        "consistency": round(consistency, 2),
    }


def assess(db, provider: FitnessProvider, sport: str) -> dict[str, Any]:
    """Returns {sport, level, source, detail}.

    `db` is accepted for future persistence of assessment history
    (dynamic reassessment on subsequent performance).
    """
    # Priority 1 — provider fitness assessment.
    try:
        assessment = provider.get_fitness_assessment(sport)
    except Exception:
        assessment = None  # Coros read failure -> fall through, never crash planning
    if assessment and assessment.score is not None:
        score = assessment.score
        level = "advanced" if score >= 80 else "intermediate" if score >= 55 else "beginner"
        return {
            "sport": sport,
            "level": level,
            "source": "fitness_assessment",
            "detail": {"score": score, "metrics": assessment.metrics},
        }

    # Priority 2 — latest 3 workouts within the previous month.
    try:
        activities = provider.get_activities(sport=sport, days=30)
    except Exception:
        activities = []
    recent = sorted(activities, key=lambda a: a.date, reverse=True)[:3]
    level, detail = _estimate_level_from_workouts(recent)
    if recent:
        return {
            "sport": sport,
            "level": level,
            "source": "recent_workouts",
            "detail": detail,
        }

    # Priority 3 — beginner fallback.
    return {
        "sport": sport,
        "level": "beginner",
        "source": "beginner_fallback",
        "detail": {},
    }

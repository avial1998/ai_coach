import enum


class StrEnum(str, enum.Enum):
    pass


class ActivityType(StrEnum):
    run = "run"
    cycle = "cycle"
    swim = "swim"
    strength = "strength"


class GoalType(StrEnum):
    finish = "finish"
    time = "time"


class GoalStatus(StrEnum):
    on_track = "OnTrack"
    needs_attention = "NeedsAttention"
    plan_update_recommended = "PlanUpdateRecommended"


class PlanStatus(StrEnum):
    draft = "Draft"
    review = "Review"
    approved = "Approved"
    synced = "Synced"
    active = "Active"


class StrengthEnvironment(StrEnum):
    gym = "gym"
    home_equipment = "home_equipment"
    bodyweight = "bodyweight"
    multiple = "multiple"


class Weekday(StrEnum):
    mon = "Mon"
    tue = "Tue"
    wed = "Wed"
    thu = "Thu"
    fri = "Fri"
    sat = "Sat"
    sun = "Sun"

    @property
    def index(self) -> int:
        return list(Weekday).index(self)


ALL_WEEKDAYS = list(Weekday)

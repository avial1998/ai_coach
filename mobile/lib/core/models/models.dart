/// Lightweight DTOs mirroring backend responses.
library;

class Goal {
  Goal({
    required this.id,
    required this.sport,
    required this.distance,
    required this.goalType,
    this.targetTime,
    required this.targetDate,
    required this.status,
    required this.active,
  });

  final int id;
  final String sport; // run | cycle | swim
  final String distance;
  final String goalType; // finish | time
  final String? targetTime;
  final String targetDate;
  final String status; // OnTrack | NeedsAttention | PlanUpdateRecommended
  final bool active;

  factory Goal.fromJson(Map<String, dynamic> j) => Goal(
        id: j['id'] as int,
        sport: j['sport'] as String,
        distance: j['distance'] as String,
        goalType: j['goal_type'] as String,
        targetTime: j['target_time'] as String?,
        targetDate: j['target_date'] as String,
        status: j['status'] as String,
        active: j['active'] as bool,
      );

  String get label => targetTime == null
      ? '$distance goal'
      : '$distance · sub $targetTime';
}

class StrengthDetails {
  StrengthDetails({required this.purpose, required this.focusAreas});
  final String purpose;
  final List<String> focusAreas;

  factory StrengthDetails.fromJson(Map<String, dynamic> j) => StrengthDetails(
        purpose: j['purpose'] as String,
        focusAreas: (j['focus_areas'] as List).cast<String>(),
      );
}

class Workout {
  Workout({
    required this.id,
    required this.date,
    required this.sequenceNo,
    required this.type,
    required this.duration,
    required this.intensity,
    required this.isLongSession,
    this.strength,
  });

  final int id;
  final String date;
  final int sequenceNo;
  final String type; // run | cycle | swim | strength
  final int duration;
  final String intensity;
  final bool isLongSession;
  final StrengthDetails? strength;

  factory Workout.fromJson(Map<String, dynamic> j) => Workout(
        id: j['id'] as int,
        date: j['date'] as String,
        sequenceNo: j['sequence_no'] as int,
        type: j['type'] as String,
        duration: j['duration'] as int,
        intensity: j['intensity'] as String,
        isLongSession: j['is_long_session'] as bool,
        strength: j['strength'] == null
            ? null
            : StrengthDetails.fromJson(j['strength'] as Map<String, dynamic>),
      );
}

class PlanWeek {
  PlanWeek({required this.weekNumber, required this.workouts});
  final int weekNumber;
  final List<Workout> workouts;

  factory PlanWeek.fromJson(Map<String, dynamic> j) => PlanWeek(
        weekNumber: j['week_number'] as int,
        workouts: (j['workouts'] as List)
            .map((w) => Workout.fromJson(w as Map<String, dynamic>))
            .toList(),
      );
}

class PlanChange {
  PlanChange({required this.whatChanged, required this.whyChanged});
  final String whatChanged;
  final String whyChanged;

  factory PlanChange.fromJson(Map<String, dynamic> j) => PlanChange(
        whatChanged: j['what_changed'] as String,
        whyChanged: j['why_changed'] as String,
      );
}

class Plan {
  Plan({
    required this.id,
    required this.goalId,
    required this.version,
    required this.status,
    required this.weeks,
    required this.changes,
  });

  final int id;
  final int goalId;
  final int version;
  final String status;
  final List<PlanWeek> weeks;
  final List<PlanChange> changes;

  factory Plan.fromJson(Map<String, dynamic> j) => Plan(
        id: j['id'] as int,
        goalId: j['goal_id'] as int,
        version: j['version'] as int,
        status: j['status'] as String,
        weeks: (j['weeks'] as List)
            .map((w) => PlanWeek.fromJson(w as Map<String, dynamic>))
            .toList(),
        changes: (j['changes'] as List? ?? [])
            .map((c) => PlanChange.fromJson(c as Map<String, dynamic>))
            .toList(),
      );
}

class HomeData {
  HomeData({
    required this.goals,
    this.selectedSport,
    required this.coachMessage,
    this.coachSubMessage = '',
    required this.recoveryRecommendation,
    required this.nextWorkouts,
    required this.goalStatus,
    required this.planUpdateRecommended,
    this.proposedPlanId,
    this.lastWorkout,
    this.activePlanId,
    this.activePlanVersion,
    this.activePlanStatus,
  });

  final List<Goal> goals;
  final String? selectedSport;
  final String coachMessage;
  final String coachSubMessage;
  final String recoveryRecommendation;
  final List<Workout> nextWorkouts;
  final String goalStatus;
  final bool planUpdateRecommended;
  final int? proposedPlanId;
  final Map<String, dynamic>? lastWorkout;
  final int? activePlanId;
  final int? activePlanVersion;
  final String? activePlanStatus;

  factory HomeData.fromJson(Map<String, dynamic> j) => HomeData(
        goals: (j['goals'] as List)
            .map((g) => Goal.fromJson(g as Map<String, dynamic>))
            .toList(),
        selectedSport: j['selected_sport'] as String?,
        coachMessage: j['coach_message'] as String? ?? '',
        coachSubMessage: j['coach_sub_message'] as String? ?? '',
        recoveryRecommendation: j['recovery_recommendation'] as String? ?? '',
        nextWorkouts: (j['next_workouts'] as List? ?? [])
            .map((w) => Workout.fromJson({
                  'id': 0,
                  'date': w['date'],
                  'sequence_no': (w['sequence_no'] as int?) ?? 1,
                  'type': w['type'],
                  'duration': w['duration'],
                  'intensity': w['intensity'],
                  'is_long_session': w['is_long_session'],
                  'strength': w['strength'],
                }))
            .toList(),
        goalStatus: j['goal_status'] as String? ?? 'OnTrack',
        planUpdateRecommended: j['plan_update_recommended'] as bool? ?? false,
        proposedPlanId: j['proposed_plan_id'] as int?,
        lastWorkout: j['last_workout'] as Map<String, dynamic>?,
        activePlanId: j['active_plan_id'] as int?,
        activePlanVersion: j['active_plan_version'] as int?,
        activePlanStatus: j['active_plan_status'] as String?,
      );
}

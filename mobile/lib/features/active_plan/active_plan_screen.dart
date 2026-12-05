import 'package:flutter/material.dart';

import '../../core/models/models.dart';
import '../../core/theme.dart';

class ActivePlanScreen extends StatelessWidget {
  const ActivePlanScreen({
    super.key,
    required this.home,
    required this.loading,
    required this.error,
    required this.selectedSport,
    required this.onSelectSport,
    required this.onAnalyze,
    required this.onSync,
    required this.onSetup,
    required this.onReviewPlan,
    required this.onReviewProposedPlan,
    required this.onGeneratePlan,
    required this.onRetry,
  });

  final HomeData? home;
  final bool loading;
  final String? error;
  final String? selectedSport;
  final ValueChanged<String> onSelectSport;
  final VoidCallback onAnalyze;
  final VoidCallback onSync;
  final VoidCallback onSetup;
  final ValueChanged<Plan> onReviewPlan;
  final VoidCallback onReviewProposedPlan;
  final ValueChanged<int> onGeneratePlan;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    if (loading && home == null) {
      return const Center(child: CircularProgressIndicator());
    }
    if (error != null && home == null) {
      return _ErrorCard(message: error!, onRetry: onRetry);
    }
    final h = home;
    if (h == null || h.goals.isEmpty) {
      return _EmptyState(onSetup: onSetup);
    }

    final accent = AppColors.sportAccent(selectedSport ?? h.selectedSport ?? 'run');

    return RefreshIndicator(
      onRefresh: () async => onRetry(),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Header
          Row(
            children: [
              const Text('AI ',
                  style: TextStyle(
                      fontWeight: FontWeight.w800,
                      letterSpacing: 2,
                      fontSize: 14)),
              Text('COACH',
                  style: TextStyle(
                      fontWeight: FontWeight.w800,
                      letterSpacing: 2,
                      fontSize: 14,
                      color: accent)),
              const Spacer(),
              TextButton.icon(
                onPressed: onSetup,
                icon: const Icon(Icons.settings_outlined, size: 18),
                label: const Text('Setup'),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // Goals strip — always visible, one card per sport
          _GoalStrip(
            goals: h.goals,
            selectedSport: selectedSport ?? h.selectedSport,
            accentFor: AppColors.sportAccent,
            onSelect: onSelectSport,
          ),
          const SizedBox(height: 14),

          // Plan adjustment banner
          if (h.planUpdateRecommended)
            Container(
              margin: const EdgeInsets.only(bottom: 14),
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: BoxDecoration(
                color: AppColors.surface1,
                border: Border.all(color: AppColors.cycle, width: 1.5),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Row(
                children: [
                  const Expanded(
                    child: Text(
                      'Your recent training differs from the active plan. '
                      'I recommend updating the upcoming weeks.',
                      style: TextStyle(fontSize: 14),
                    ),
                  ),
                  const SizedBox(width: 12),
                  FilledButton(
                    onPressed: h.proposedPlanId == null
                        ? null
                        : onReviewProposedPlan,
                    child: const Text('Review Updated Plan'),
                  ),
                ],
              ),
            ),

          // Coach message — largest card
          Card(
            child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('YOUR COACH',
                      style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 1.4,
                          color: AppColors.muted)),
                  const SizedBox(height: 10),
                  Text(
                    h.coachMessage.isEmpty
                        ? 'No coach message yet — tap Analyze My Workout.'
                        : h.coachMessage,
                    style: const TextStyle(fontSize: 26, height: 1.25),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),

          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: _InfoCard(
                  label: 'RECOVERY',
                  child: Text(
                    h.recoveryRecommendation.isEmpty
                        ? '—'
                        : h.recoveryRecommendation,
                    style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: accent),
                  ),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: _InfoCard(
                  label: 'NEXT WORKOUT',
                  child: _NextWorkout(workouts: h.nextWorkouts),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),

          // Last workout summary
          if (h.lastWorkout != null)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('LAST WORKOUT',
                        style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w800,
                            letterSpacing: 1.4,
                            color: AppColors.muted)),
                    const SizedBox(height: 8),
                    Text(
                      '${AppColors.sportLabel(h.lastWorkout!['type'] as String? ?? '')} · '
                      '${h.lastWorkout!['duration'] ?? '—'} min',
                      style: const TextStyle(
                          fontSize: 16, fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'You completed the planned workout. '
                      'The workout achieved its intended purpose.',
                      style: TextStyle(
                          fontSize: 13, color: AppColors.muted),
                    ),
                  ],
                ),
              ),
            ),
          if (h.lastWorkout != null) const SizedBox(height: 20),

          // Actions
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              FilledButton.icon(
                onPressed: loading ? null : onAnalyze,
                icon: loading
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.bolt, size: 18),
                label: const Text('Analyze My Workout'),
                style: FilledButton.styleFrom(
                  backgroundColor: accent.withValues(alpha: 0.18),
                  foregroundColor: accent,
                ),
              ),
              OutlinedButton.icon(
                onPressed: onSync,
                icon: const Icon(Icons.sync, size: 18),
                label: const Text('Sync with Coros App'),
              ),
              if (h.goals.isNotEmpty)
                TextButton(
                  onPressed: () => onGeneratePlan(h.goals.first.id),
                  child: const Text('Generate / Review Plan'),
                ),
            ],
          ),
          if (error != null) ...[
            const SizedBox(height: 12),
            _ErrorCard(message: error!, onRetry: onRetry, compact: true),
          ],
        ],
      ),
    );
  }

}

class _GoalStrip extends StatelessWidget {
  const _GoalStrip({
    required this.goals,
    required this.selectedSport,
    required this.accentFor,
    required this.onSelect,
  });

  final List<Goal> goals;
  final String? selectedSport;
  final Color Function(String) accentFor;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 96,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: goals.length,
        separatorBuilder: (_, _) => const SizedBox(width: 12),
        itemBuilder: (context, i) {
          final g = goals[i];
          final selected = g.sport == selectedSport;
          final accent = accentFor(g.sport);
          return InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: () => onSelect(g.sport),
            child: Container(
              width: 170,
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
              decoration: BoxDecoration(
                color: AppColors.surface1,
                borderRadius: BorderRadius.circular(14),
                border: Border.all(
                  color: selected ? accent : AppColors.border,
                  width: selected ? 2 : 1.5,
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(AppColors.sportLabel(g.sport).toUpperCase(),
                      style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 1.2,
                          color: accent)),
                  const SizedBox(height: 4),
                  Text(g.label,
                      style: const TextStyle(
                          fontSize: 15, fontWeight: FontWeight.w700),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis),
                  const SizedBox(height: 2),
                  Text(g.targetDate,
                      style: const TextStyle(
                          fontSize: 12, color: AppColors.muted)),
                  const Spacer(),
                  Text(g.status,
                      style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: accent)),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

class _InfoCard extends StatelessWidget {
  const _InfoCard({required this.label, required this.child});
  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label,
                style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1.4,
                    color: AppColors.muted)),
            const SizedBox(height: 8),
            child,
          ],
        ),
      ),
    );
  }
}

class _NextWorkout extends StatelessWidget {
  const _NextWorkout({required this.workouts});
  final List<Workout> workouts;

  @override
  Widget build(BuildContext context) {
    if (workouts.isEmpty) {
      return const Text('No workouts scheduled',
          style: TextStyle(fontSize: 15, color: AppColors.muted));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final w in workouts)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Text(
              '${AppColors.sportLabel(w.type)} · ${w.duration} min · '
              '${w.intensity[0].toUpperCase()}${w.intensity.substring(1)}'
              '${w.isLongSession ? ' · Long' : ''}',
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
            ),
          ),
      ],
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState({required this.onSetup});
  final VoidCallback onSetup;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('No goals yet',
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            const Text('Create Your First Goal',
                style: TextStyle(color: AppColors.muted)),
            const SizedBox(height: 20),
            FilledButton(onPressed: onSetup, child: const Text('Open Setup')),
          ],
        ),
      ),
    );
  }
}

class _ErrorCard extends StatelessWidget {
  const _ErrorCard({required this.message, required this.onRetry, this.compact = false});
  final String message;
  final VoidCallback onRetry;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    return Card(
      color: AppColors.surface2,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Something went wrong',
                style: TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Text(message,
                style: const TextStyle(fontSize: 13, color: AppColors.muted),
                maxLines: compact ? 2 : 4,
                overflow: TextOverflow.ellipsis),
            const SizedBox(height: 10),
            OutlinedButton(onPressed: onRetry, child: const Text('Retry')),
          ],
        ),
      ),
    );
  }
}

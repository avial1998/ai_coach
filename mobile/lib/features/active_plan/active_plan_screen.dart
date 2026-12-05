import 'package:flutter/material.dart';

import '../../core/models/models.dart';
import '../../core/theme.dart';
import '../../core/ui.dart';

/// Home — faithful port of the prototype's `#home` view:
/// header (logo + Setup + plan chip), goal strip, update banner,
/// coach hero + Recovery/Next-workout cards, action buttons.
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
    required this.onReviewProposedPlan,
    required this.onReviewLatestPlan,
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
  final VoidCallback onReviewProposedPlan;
  final ValueChanged<String> onReviewLatestPlan;
  final VoidCallback onRetry;

  static const _months = [
    'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
  ];

  static String _fmtDate(String iso) {
    final d = DateTime.tryParse(iso);
    if (d == null) return iso;
    return '${d.day} ${_months[d.month - 1]} ${d.year}';
  }

  static String _weekdayOf(String iso) {
    const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    final d = DateTime.tryParse(iso);
    return d == null ? '' : days[d.weekday - 1];
  }

  @override
  Widget build(BuildContext context) {
    final h = home;
    if (h == null) {
      if (loading) {
        return const Center(child: CircularProgressIndicator());
      }
      return Center(
        child: ProtoCard(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text('Something went wrong',
                  style: TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              Text(error ?? 'Unknown error',
                  style: const TextStyle(
                      fontSize: 13, color: AppColors.muted)),
              const SizedBox(height: 10),
              ProtoButton(label: 'Retry', onPressed: onRetry),
            ],
          ),
        ),
      );
    }
    if (h.goals.isEmpty) {
      return Center(
        child: ProtoCard(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text('No goals yet',
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              const Text('Create your first goal in Setup.',
                  style: TextStyle(color: AppColors.muted)),
              const SizedBox(height: 20),
              ProtoButton(label: 'Open Setup', primary: true, onPressed: onSetup),
            ],
          ),
        ),
      );
    }

    final sport = selectedSport ?? h.selectedSport ?? h.goals.first.sport;
    final accent = AppColors.sportAccent(sport);

    final chipText = h.activePlanVersion != null
        ? 'Plan V${h.activePlanVersion} · ${h.activePlanStatus ?? 'Active'}'
        : 'No active plan';

    return ProtoWrap(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final content = Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // .top — logo + Setup + chip
              Row(
                children: [
                  const Text.rich(
                    TextSpan(
                      children: [
                        TextSpan(text: 'AI '),
                        TextSpan(
                          text: 'COACH',
                          style: TextStyle(color: AppColors.run),
                        ),
                      ],
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        letterSpacing: 2.5,
                        fontSize: 14,
                        color: AppColors.text,
                      ),
                    ),
                  ),
                  const Spacer(),
                  ProtoButton(
                    label: 'Setup',
                    onPressed: onSetup,
                    accent: accent,
                  ),
                  const SizedBox(width: 12),
                  ProtoChip(chipText, accent: accent),
                ],
              ),
              const SizedBox(height: 14),

              // .strip — goal cards, one per sport
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (var i = 0; i < h.goals.length; i++) ...[
                    if (i > 0) const SizedBox(width: 14),
                    Expanded(child: _goalCard(h.goals[i], sport, accent)),
                  ],
                ],
              ),
              const SizedBox(height: 12),

              // .banner — plan update recommendation
              if (h.planUpdateRecommended) ...[
                ProtoBanner(
                  message:
                      'Your recent training differs from the active plan. '
                      'I recommend updating the upcoming weeks.',
                  buttonLabel: 'Review Updated Plan',
                  accent: AppColors.notice,
                  onAction: h.proposedPlanId == null
                      ? () {}
                      : onReviewProposedPlan,
                ),
                const SizedBox(height: 12),
              ],

              // .body — hero + recovery/next cards
              ProtoCard(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const ProtoLabel('Your coach'),
                    const SizedBox(height: 8),
                    Text(
                      h.coachMessage.isEmpty
                          ? 'Tap "Analyze My Workout" to get coaching.'
                          : h.coachMessage,
                      style: const TextStyle(
                        fontSize: 26,
                        height: 1.15,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    if (h.coachSubMessage.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text(
                        h.coachSubMessage,
                        style: const TextStyle(
                          fontSize: 15,
                          height: 1.4,
                          color: AppColors.muted,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(height: 10),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: ProtoCard(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const ProtoLabel('Recovery'),
                          const SizedBox(height: 8),
                          Text(
                            h.recoveryRecommendation.isEmpty
                                ? '—'
                                : h.recoveryRecommendation,
                            style: TextStyle(
                              fontSize: 22,
                              fontWeight: FontWeight.w800,
                              color: accent,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: ProtoCard(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const ProtoLabel('Next workout'),
                          const SizedBox(height: 8),
                          _nextWorkout(h, accent),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),

              // .btns
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: [
                  ProtoButton(
                    label: 'Analyze My Workout',
                    primary: true,
                    accent: accent,
                    busy: loading,
                    onPressed: loading ? null : onAnalyze,
                  ),
                  ProtoButton(
                    label: 'Sync with Coros App',
                    accent: accent,
                    onPressed: onSync,
                  ),
                  if (h.goals.any((g) => g.sport == sport))
                    ProtoButton(
                      label: 'Review Plan',
                      accent: accent,
                      onPressed: () => onReviewLatestPlan(sport),
                    ),
                ],
              ),
              if (error != null) ...[
                const SizedBox(height: 12),
                Text(error!,
                    style: const TextStyle(
                        color: Colors.redAccent, fontSize: 13)),
              ],
            ],
          );

          // No page scroll on normal screens; scroll only as a safety
          // net when the viewport is shorter than the content.
          if (constraints.maxHeight < 700) {
            return SingleChildScrollView(child: content);
          }
          return content;
        },
      ),
    );
  }

  Widget _goalCard(Goal g, String selectedSport, Color selectedAccent) {
    final selected = g.sport == selectedSport;
    final accent = AppColors.sportAccent(g.sport);
    final needsReview = g.status == 'PlanUpdateRecommended';
    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: () => onSelectSport(g.sport),
      child: Container(
        constraints: const BoxConstraints(minHeight: 44),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: selected
              ? accent.withValues(alpha: 0.10)
              : AppColors.surface1,
          border: Border.all(
            color: selected ? accent : AppColors.border,
            width: 1.5,
          ),
          borderRadius: BorderRadius.circular(14),
        ),
        child: Stack(
          children: [
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  AppColors.sportLabel(g.sport).toUpperCase(),
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1.3,
                    color: accent,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  g.label,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                    color: AppColors.text,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 1),
                Text(
                  _fmtDate(g.targetDate),
                  style: const TextStyle(
                    fontSize: 12,
                    color: AppColors.muted,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  g.status,
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: accent,
                  ),
                ),
              ],
            ),
            if (needsReview)
              Positioned(
                top: 0,
                right: 0,
                child: Container(
                  width: 10,
                  height: 10,
                  decoration: BoxDecoration(
                    color: AppColors.cycle,
                    shape: BoxShape.circle,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _nextWorkout(HomeData h, Color accent) {
    if (h.nextWorkouts.isEmpty) {
      return const Text(
        'Rest day',
        style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800),
      );
    }
    final w = h.nextWorkouts.first;
    final typeLabel = w.type == 'strength'
        ? 'Strength'
        : AppColors.sportLabel(w.type);
    final weekday = _weekdayOf(w.date);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '${w.duration} min ${typeLabel[0].toUpperCase()}${typeLabel.substring(1)}',
          style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 2),
        Text(
          '${w.intensity[0].toUpperCase()}${w.intensity.substring(1)} effort'
          '${weekday.isEmpty ? '' : ' · $weekday'}',
          style: const TextStyle(fontSize: 13, color: AppColors.muted),
        ),
      ],
    );
  }
}

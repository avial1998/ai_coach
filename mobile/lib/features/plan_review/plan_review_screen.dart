import 'package:flutter/material.dart';

import '../../core/api/api_client.dart';
import '../../core/models/models.dart';
import '../../core/theme.dart';

class PlanReviewScreen extends StatefulWidget {
  const PlanReviewScreen({
    super.key,
    required this.api,
    required this.plan,
    required this.onExit,
    required this.onPlanUpdated,
  });

  final ApiClient api;
  final Plan plan;
  final VoidCallback onExit;
  final ValueChanged<Plan> onPlanUpdated;

  @override
  State<PlanReviewScreen> createState() => _PlanReviewScreenState();
}

class _PlanReviewScreenState extends State<PlanReviewScreen> {
  late Plan _plan = widget.plan;
  final _commentCtrl = TextEditingController();
  bool _busy = false;
  String? _error;
  bool _showSyncPrompt = false;
  List<Goal> _goals = [];
  bool _loadingGoalPlan = false;

  static const _weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  @override
  void initState() {
    super.initState();
    _loadGoals();
  }

  Future<void> _loadGoals() async {
    try {
      final list = await widget.api.listGoals();
      if (!mounted) return;
      setState(() {
        _goals = list
            .map((g) => Goal.fromJson(g as Map<String, dynamic>))
            .toList();
      });
    } catch (_) {
      // Goal strip is best-effort; review still works without it.
    }
  }

  Future<void> _openGoalPlan(Goal goal) async {
    if (goal.id == _plan.goalId || _loadingGoalPlan) return;
    setState(() => _loadingGoalPlan = true);
    try {
      final plan = Plan.fromJson(
          await widget.api.getLatestPlan(goal.id) as Map<String, dynamic>);
      setState(() {
        _plan = plan;
        _showSyncPrompt = false;
        _error = null;
      });
      widget.onPlanUpdated(plan);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('No plan yet for ${AppColors.sportLabel(goal.sport)}'),
        ));
      }
    } finally {
      if (mounted) setState(() => _loadingGoalPlan = false);
    }
  }

  String _weekdayOf(String isoDate) {
    final d = DateTime.parse(isoDate);
    return _weekdays[d.weekday - 1];
  }

  String _sportOfPlan() {
    for (final w in _plan.weeks) {
      for (final wo in w.workouts) {
        if (wo.type != 'strength') return wo.type;
      }
    }
    return 'run';
  }

  Future<void> _sendComment() async {
    final text = _commentCtrl.text.trim();
    if (text.isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = Plan.fromJson(
          await widget.api.commentOnPlan(_plan.id, text) as Map<String, dynamic>);
      _commentCtrl.clear();
      setState(() {
        _plan = updated;
        _busy = false;
      });
    } catch (e) {
      setState(() {
        _error = e.toString();
        _busy = false;
      });
    }
  }

  Future<void> _approve() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = Plan.fromJson(
          await widget.api.approvePlan(_plan.id) as Map<String, dynamic>);
      setState(() {
        _plan = updated;
        _showSyncPrompt = true;
        _busy = false;
      });
      widget.onPlanUpdated(updated);
    } catch (e) {
      setState(() {
        _error = e.toString();
        _busy = false;
      });
    }
  }

  Future<void> _sync() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = Plan.fromJson(
          await widget.api.syncPlan(_plan.id) as Map<String, dynamic>);
      setState(() {
        _plan = updated;
        _busy = false;
        _showSyncPrompt = false;
      });
      widget.onPlanUpdated(updated);
      widget.onExit();
    } catch (e) {
      setState(() {
        _error = e.toString();
        _busy = false;
        _showSyncPrompt = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final accent = AppColors.sportAccent(_sportOfPlan());
    final wide = MediaQuery.of(context).size.width >= 900;

    final scroll = ListView(
          padding: const EdgeInsets.all(16),
          children: [
            TextButton.icon(
              onPressed: widget.onExit,
              icon: const Icon(Icons.arrow_back, size: 18),
              label: const Text('Back to home'),
            ),
            const SizedBox(height: 8),

            // Header
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${AppColors.sportLabel(_sportOfPlan())} · Plan V${_plan.version}',
                        style: const TextStyle(
                            fontSize: 24, fontWeight: FontWeight.w800),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Status: ${_plan.status}',
                        style: const TextStyle(
                            fontSize: 14, color: AppColors.muted),
                      ),
                    ],
                  ),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                  decoration: BoxDecoration(
                    border: Border.all(color: accent, width: 1.5),
                    borderRadius: BorderRadius.circular(99),
                  ),
                  child: Text(_plan.status,
                      style: TextStyle(
                          fontWeight: FontWeight.w700,
                          color: accent,
                          fontSize: 13)),
                ),
              ],
            ),
            const SizedBox(height: 16),

            // Plan + change summary (side-by-side on wide screens)
            wide
                ? Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(flex: 7, child: _planTimeline(accent)),
                      const SizedBox(width: 16),
                      Expanded(flex: 3, child: _sidePanel(accent)),
                    ],
                  )
                : Column(
                    children: [
                      _planTimeline(accent),
                      const SizedBox(height: 14),
                      _sidePanel(accent),
                    ],
                  ),
          ],
        );

    return Stack(
      children: [
        // Persistent goal strip on wide layouts — always visible, one card
        // per sport; tap to switch the plan under review.
        wide && _goals.isNotEmpty
            ? Column(
                children: [
                  _goalStrip(),
                  Expanded(child: scroll),
                ],
              )
            : scroll,

        // Sync prompt modal
        if (_showSyncPrompt)
          Container(
            color: Colors.black.withValues(alpha: 0.7),
            child: Center(
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Text('Plan approved',
                          style: TextStyle(
                              fontSize: 20, fontWeight: FontWeight.w700)),
                      const SizedBox(height: 8),
                      const Text('Sync with Coros now?',
                          style: TextStyle(fontSize: 15)),
                      const SizedBox(height: 18),
                      Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          FilledButton(
                            onPressed: _busy ? null : _sync,
                            child: const Text('Sync'),
                          ),
                          const SizedBox(width: 12),
                          OutlinedButton(
                            onPressed: () =>
                                setState(() => _showSyncPrompt = false),
                            child: const Text('Later'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }

  Widget _goalStrip() {
    return Container(
      width: double.infinity,
      color: AppColors.surface1,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Row(
        children: [
          const Padding(
            padding: EdgeInsets.only(right: 12),
            child: Text('GOALS',
                style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1.1,
                    color: AppColors.muted)),
          ),
          Expanded(
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (final g in _goals) _goalCard(g),
                ],
              ),
            ),
          ),
          if (_loadingGoalPlan)
            const Padding(
              padding: EdgeInsets.only(left: 8),
              child: SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(strokeWidth: 2)),
            ),
        ],
      ),
    );
  }

  Widget _goalCard(Goal g) {
    final selected = g.id == _plan.goalId;
    final accent = AppColors.sportAccent(g.sport);
    return Padding(
      padding: const EdgeInsets.only(right: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => _openGoalPlan(g),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            color: selected ? accent.withValues(alpha: 0.12) : AppColors.surface2,
            border: Border.all(
                color: selected ? accent : AppColors.border,
                width: selected ? 1.5 : 1),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(AppColors.sportLabel(g.sport),
                  style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w800,
                      color: accent)),
              const SizedBox(height: 2),
              Text(g.label,
                  style: const TextStyle(fontSize: 12, color: AppColors.text)),
              Text('by ${g.targetDate}',
                  style: const TextStyle(fontSize: 11, color: AppColors.muted)),
            ],
          ),
        ),
      ),
    );
  }

  Widget _planTimeline(Color accent) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('FULL PLAN · WEEK 1 TO GOAL DATE',
                style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1.2,
                    color: AppColors.muted)),
            const SizedBox(height: 8),
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 460),
              child: ListView(
                shrinkWrap: true,
                children: [
                  for (final week in _plan.weeks) ...[
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      child: Text('Week ${week.weekNumber}',
                          style: TextStyle(
                              fontWeight: FontWeight.w800,
                              color: accent,
                              fontSize: 15)),
                    ),
                    for (final w in week.workouts) _workoutRow(w, accent),
                    const Divider(color: AppColors.border),
                  ],
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 10),
                    child: Text('Goal date',
                        style: TextStyle(
                            fontWeight: FontWeight.w800, color: AppColors.muted)),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _workoutRow(Workout w, Color accent) {
    final title = w.type == 'strength'
        ? 'Strength'
        : AppColors.sportLabel(w.type);
    final subtitle = w.type == 'strength' && w.strength != null
        ? '${w.strength!.purpose} · ${w.strength!.focusAreas.join(', ')}'
        : null;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          SizedBox(
            width: 44,
            child: Text(_weekdayOf(w.date),
                style: const TextStyle(color: AppColors.muted, fontSize: 13)),
          ),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title,
                    style: const TextStyle(
                        fontWeight: FontWeight.w700, fontSize: 15)),
                if (subtitle != null)
                  Text(subtitle,
                      style: const TextStyle(
                          fontSize: 12, color: AppColors.muted)),
              ],
            ),
          ),
          Text('${w.duration} min',
              style: const TextStyle(color: AppColors.muted, fontSize: 13)),
          const SizedBox(width: 8),
          Text(w.intensity,
              style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                  color: w.isLongSession ? AppColors.cycle : AppColors.muted)),
          if (w.isLongSession)
            const Padding(
              padding: EdgeInsets.only(left: 6),
              child: Text('long',
                  style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w800,
                      color: AppColors.cycle)),
            ),
        ],
      ),
    );
  }

  Widget _sidePanel(Color accent) {
    return Column(
      children: [
        // Change summary
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('WHAT CHANGED AND WHY',
                    style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 1.2,
                        color: AppColors.muted)),
                const SizedBox(height: 10),
                if (_plan.changes.isEmpty)
                  const Text('No changes recorded.',
                      style: TextStyle(color: AppColors.muted)),
                for (final c in _plan.changes)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(c.whatChanged,
                            style: const TextStyle(
                                fontWeight: FontWeight.w700, fontSize: 14)),
                        Text(c.whyChanged,
                            style: const TextStyle(
                                fontSize: 13, color: AppColors.muted)),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),

        // Comments + actions
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('YOUR COMMENTS',
                    style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 1.2,
                        color: AppColors.muted)),
                const SizedBox(height: 8),
                const Text(
                  'Ask for a change, for example "Move long runs to Sunday"',
                  style: TextStyle(fontSize: 12, color: AppColors.muted),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _commentCtrl,
                  maxLines: 4,
                  decoration: const InputDecoration(
                    hintText: 'e.g. Move long runs to Sunday',
                  ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 12,
                  runSpacing: 8,
                  children: [
                    OutlinedButton.icon(
                      onPressed: _busy ? null : _sendComment,
                      icon: _busy
                          ? const SizedBox(
                              width: 14,
                              height: 14,
                              child:
                                  CircularProgressIndicator(strokeWidth: 2))
                          : const Icon(Icons.send, size: 16),
                      label: const Text('Send Comment'),
                    ),
                    FilledButton(
                      onPressed: (_busy || _plan.status != 'Review')
                          ? null
                          : _approve,
                      style: FilledButton.styleFrom(
                        backgroundColor: accent.withValues(alpha: 0.18),
                        foregroundColor: accent,
                      ),
                      child: const Text('Approve'),
                    ),
                  ],
                ),
                if (_error != null) ...[
                  const SizedBox(height: 10),
                  Text(_error!,
                      style: const TextStyle(
                          color: Colors.redAccent, fontSize: 13)),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

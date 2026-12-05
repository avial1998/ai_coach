import 'package:flutter/material.dart';

import '../../core/api/api_client.dart';
import '../../core/models/models.dart';
import '../../core/theme.dart';
import '../../core/ui.dart';

/// Plan Review — faithful port of the prototype's `#review` view:
/// back link, goal header + status chip, plan timeline (internal scroll,
/// Approve unlocks at the end), change summary, comments, sync modal.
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
  final _planScroll = ScrollController();
  bool _busy = false;
  bool _scrolledToEnd = false;
  String? _error;
  bool _showSyncPrompt = false;
  List<Goal> _goals = [];
  bool _loadingGoalPlan = false;

  static const _weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  static const _months = [
    'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
  ];

  @override
  void initState() {
    super.initState();
    _loadGoals();
    _planScroll.addListener(_onPlanScroll);
    // If the plan fits without scrolling, Approve is unlocked immediately.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_planScroll.hasClients &&
          _planScroll.position.maxScrollExtent <= 0 &&
          !_scrolledToEnd) {
        setState(() => _scrolledToEnd = true);
      }
    });
  }

  @override
  void dispose() {
    _planScroll.dispose();
    _commentCtrl.dispose();
    super.dispose();
  }

  void _onPlanScroll() {
    if (!_planScroll.hasClients) return;
    final pos = _planScroll.position;
    if (pos.pixels >= pos.maxScrollExtent - 4 && !_scrolledToEnd) {
      setState(() => _scrolledToEnd = true);
    }
  }

  void _planReplaced(Plan p) {
    setState(() {
      _plan = p;
      _scrolledToEnd = false;
      _busy = false;
      _error = null;
    });
    widget.onPlanUpdated(p);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_planScroll.hasClients &&
          _planScroll.position.maxScrollExtent <= 0) {
        setState(() => _scrolledToEnd = true);
      }
    });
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
      _planReplaced(plan);
      _showSyncPrompt = false;
    } catch (e) {
      if (mounted) {
        showProtoToast(
            context, 'No plan yet for ${AppColors.sportLabel(goal.sport)}');
      }
    } finally {
      if (mounted) setState(() => _loadingGoalPlan = false);
    }
  }

  Goal? get _goal {
    for (final g in _goals) {
      if (g.id == _plan.goalId) return g;
    }
    return null;
  }

  String _weekdayOf(String isoDate) {
    final d = DateTime.tryParse(isoDate);
    return d == null ? '' : _weekdays[d.weekday - 1];
  }

  String _sportOfPlan() {
    for (final w in _plan.weeks) {
      for (final wo in w.workouts) {
        if (wo.type != 'strength') return wo.type;
      }
    }
    return 'run';
  }

  String _fmtDate(String iso) {
    final d = DateTime.tryParse(iso);
    if (d == null) return iso;
    return '${d.day} ${_months[d.month - 1]} ${d.year}';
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
      _planReplaced(updated);
      if (mounted) showProtoToast(context, 'Plan revised. Review the changes.');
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
      _planReplaced(updated);
      setState(() => _busy = false);
      if (updated.status == 'Active') {
        if (mounted) {
          showProtoToast(context, 'Synced with Coros. Plan is active.');
        }
        widget.onExit();
      } else {
        setState(() => _showSyncPrompt = true);
      }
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
      _planReplaced(updated);
      setState(() {
        _busy = false;
        _showSyncPrompt = false;
      });
      if (mounted) showProtoToast(context, 'Synced with Coros. Plan is active.');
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
    final wide = MediaQuery.of(context).size.width >= 820;
    final goal = _goal;
    final title = goal == null
        ? AppColors.sportLabel(_sportOfPlan())
        : '${AppColors.sportLabel(goal.sport)} · ${goal.label}';
    final subtitle = goal == null
        ? 'Plan V${_plan.version} (${_plan.status})'
        : 'Target: ${_fmtDate(goal.targetDate)} · Plan V${_plan.version} (${_plan.status})';

    // Persistent goal strip on wide layouts — tap a sport to switch the
    // plan under review.
    final strip = wide && _goals.isNotEmpty ? _goalStrip() : null;

    final header = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        InkWell(
          onTap: widget.onExit,
          child: const Padding(
            padding: EdgeInsets.symmetric(vertical: 10),
            child: Text('← Back to home',
                style: TextStyle(color: AppColors.muted, fontSize: 14)),
          ),
        ),
        const SizedBox(height: 6),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title,
                      style: const TextStyle(
                          fontSize: 26,
                          fontWeight: FontWeight.w800,
                          height: 1.15)),
                  const SizedBox(height: 4),
                  Text(subtitle,
                      style: const TextStyle(
                          fontSize: 13, color: AppColors.muted)),
                ],
              ),
            ),
            const SizedBox(width: 12),
            ProtoChip(_plan.status, accent: accent),
          ],
        ),
      ],
    );

    final body = wide
        ? Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(flex: 17, child: _planCard(accent)),
              const SizedBox(width: 16),
              Expanded(
                flex: 10,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Expanded(
                      child: SingleChildScrollView(
                          child: _sideContent(accent)),
                    ),
                    _actionBar(accent),
                  ],
                ),
              ),
            ],
          )
        : Column(
            children: [
              SizedBox(height: 380, child: _planCard(accent)),
              const SizedBox(height: 14),
              _sideContent(accent),
              _actionBar(accent),
            ],
          );

    return Stack(
      children: [
        ProtoWrap(
          child: LayoutBuilder(
            builder: (context, constraints) {
              if (wide) {
                // Desktop: everything fits — plan scrolls inside its card.
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    header,
                    if (strip != null) ...[const SizedBox(height: 10), strip],
                    const SizedBox(height: 14),
                    Expanded(child: body),
                  ],
                );
              }
              if (constraints.maxHeight < 700) {
                // Very short viewport: fall back to page scrolling.
                return SingleChildScrollView(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      header,
                      if (strip != null) ...[const SizedBox(height: 10), strip],
                      const SizedBox(height: 14),
                      body,
                    ],
                  ),
                );
              }
              // Narrow: fit the viewport — the plan scrolls inside its
              // card and the side panel (comments + Approve) stays visible.
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  header,
                  if (strip != null) ...[const SizedBox(height: 10), strip],
                  const SizedBox(height: 14),
                  Expanded(child: _planCard(accent)),
                  const SizedBox(height: 14),
                  SizedBox(
                    height: (constraints.maxHeight * 0.42)
                        .clamp(260.0, 480.0),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Expanded(
                          child: SingleChildScrollView(
                              child: _sideContent(accent)),
                        ),
                        _actionBar(accent),
                      ],
                    ),
                  ),
                ],
              );
            },
          ),
        ),

        // Sync prompt modal (.mod)
        if (_showSyncPrompt)
          Container(
            color: Colors.black.withValues(alpha: 0.7),
            child: Center(
              child: ProtoCard(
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
                        ProtoButton(
                          label: 'Sync',
                          primary: true,
                          accent: accent,
                          busy: _busy,
                          onPressed: _busy ? null : _sync,
                        ),
                        const SizedBox(width: 12),
                        ProtoButton(
                          label: 'Later',
                          accent: accent,
                          onPressed: () {
                            setState(() => _showSyncPrompt = false);
                            showProtoToast(context,
                                'Approved. Sync whenever you are ready.');
                            widget.onExit();
                          },
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }

  Widget _goalStrip() {
    if (_goals.isEmpty) return const SizedBox.shrink();
    return Container(
      width: double.infinity,
      color: AppColors.bg,
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        children: [
          for (var i = 0; i < _goals.length; i++) ...[
            if (i > 0) const SizedBox(width: 10),
            Expanded(child: _goalChip(_goals[i])),
          ],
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

  Widget _goalChip(Goal g) {
    final selected = g.id == _plan.goalId;
    final accent = AppColors.sportAccent(g.sport);
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () => _openGoalPlan(g),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          color: selected ? accent.withValues(alpha: 0.10) : AppColors.surface1,
          border: Border.all(
              color: selected ? accent : AppColors.border, width: 1.5),
          borderRadius: BorderRadius.circular(10),
        ),
        child: Row(
          children: [
            Expanded(
              child: Text(
                '${AppColors.sportLabel(g.sport)} · ${g.label}',
                style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: selected ? accent : AppColors.text),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            Text(_fmtDate(g.targetDate),
                style: const TextStyle(
                    fontSize: 11, color: AppColors.muted)),
          ],
        ),
      ),
    );
  }

  Widget _planCard(Color accent) {
    final goal = _goal;
    return ProtoCard(
      padding: const EdgeInsets.fromLTRB(22, 16, 22, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const ProtoLabel('Full plan: Week 1 to Goal Date'),
          const SizedBox(height: 8),
          Expanded(
            child: ListView(
              controller: _planScroll,
              padding: EdgeInsets.zero,
              children: [
                for (final week in _plan.weeks) ...[
                  _weekBlock(week, accent),
                ],
                // Goal footer row
                Container(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  decoration: const BoxDecoration(
                    border:
                        Border(top: BorderSide(color: AppColors.border)),
                  ),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: 60,
                        child: Text('Goal',
                            style: TextStyle(
                                fontWeight: FontWeight.w800,
                                color: accent,
                                fontSize: 13)),
                      ),
                      Expanded(
                        child: Text(
                          goal == null
                              ? ''
                              : '${_fmtDate(goal.targetDate)} · ${goal.label}',
                          style: const TextStyle(fontSize: 13),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _weekBlock(PlanWeek week, Color accent) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 8),
      decoration: const BoxDecoration(
        border: Border(bottom: BorderSide(color: AppColors.border)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 60,
            child: Text('Wk ${week.weekNumber}',
                style: TextStyle(
                    fontWeight: FontWeight.w800,
                    color: accent,
                    fontSize: 13)),
          ),
          Expanded(
            child: Column(
              children: [
                for (final w in week.workouts) _workoutLine(w, accent),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _workoutLine(Workout w, Color accent) {
    final typeLabel = w.type == 'strength'
        ? 'Strength'
        : AppColors.sportLabel(w.type);
    final displayType =
        w.isLongSession ? 'Long $typeLabel' : typeLabel;
    final detail = w.type == 'strength' && w.strength != null
        ? w.strength!.focusAreas.join(', ')
        : '${w.intensity[0].toUpperCase()}${w.intensity.substring(1)}';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        children: [
          SizedBox(
            width: 44,
            child: Text(_weekdayOf(w.date),
                style: const TextStyle(
                    fontSize: 13, color: AppColors.muted)),
          ),
          SizedBox(
            width: 100,
            child: Text(displayType,
                style: const TextStyle(
                    fontSize: 13, color: AppColors.text)),
          ),
          SizedBox(
            width: 60,
            child: Text('${w.duration} min',
                style: const TextStyle(
                    fontSize: 13, color: AppColors.muted)),
          ),
          Expanded(
            child: Row(
              children: [
                Flexible(
                  child: Text(detail,
                      style: const TextStyle(
                          fontSize: 13, color: AppColors.muted),
                      overflow: TextOverflow.ellipsis),
                ),
                if (w.isLongSession) ...[
                  const SizedBox(width: 6),
                  _tag('long'),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _tag(String text) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 1),
      decoration: BoxDecoration(
        border: Border.all(color: AppColors.cycle),
        borderRadius: BorderRadius.circular(99),
      ),
      child: Text(text,
          style: const TextStyle(
              fontSize: 10,
              fontWeight: FontWeight.w800,
              color: AppColors.cycle)),
    );
  }

  Widget _sideContent(Color accent) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // What changed and why
        ProtoCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const ProtoLabel('What changed and why'),
              const SizedBox(height: 8),
              if (_plan.changes.isEmpty)
                const Text('No changes recorded.',
                    style:
                        TextStyle(fontSize: 13, color: AppColors.muted)),
              for (final c in _plan.changes)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(c.whatChanged,
                          style: const TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w700,
                              height: 1.4)),
                      const SizedBox(height: 2),
                      Text(c.whyChanged,
                          style: const TextStyle(
                              fontSize: 12,
                              color: AppColors.muted,
                              height: 1.4)),
                    ],
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 14),

        // Comments + actions
        ProtoCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const ProtoLabel('Your comments'),
              const SizedBox(height: 8),
              const Text(
                'Ask for a change, for example "Move long runs to Sunday"',
                style: TextStyle(fontSize: 13, color: AppColors.muted),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: _commentCtrl,
                maxLines: 4,
                minLines: 3,
                style: const TextStyle(fontSize: 14),
                decoration: const InputDecoration(
                  hintText: 'e.g. Move long runs to Sunday',
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  // Pinned footer — Send Comment / Approve / Sync always visible.
  Widget _actionBar(Color accent) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 14),
        Wrap(
          spacing: 12,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            ProtoButton(
              label: 'Send Comment',
              accent: accent,
              busy: _busy && _commentCtrl.text.trim().isNotEmpty,
              onPressed: _busy ? null : _sendComment,
            ),
            if (_plan.status == 'Review')
              ProtoButton(
                label: 'Approve',
                primary: true,
                accent: accent,
                busy: _busy,
                onPressed: _busy ? null : _approve,
              )
            else if (_plan.status == 'Approved')
              ProtoButton(
                label: 'Sync with Coros',
                primary: true,
                accent: accent,
                busy: _busy,
                onPressed: _busy ? null : _sync,
              )
            else
              ProtoChip('${_plan.status} ✓', accent: accent),
          ],
        ),
        if (_error != null) ...[
          const SizedBox(height: 10),
          Text(_error!,
              style: const TextStyle(
                  color: Colors.redAccent, fontSize: 13)),
        ],
      ],
    );
  }
}

import 'package:flutter/material.dart';

import 'core/api/api_client.dart';
import 'core/models/models.dart';
import 'core/theme.dart';
import 'core/ui.dart';
import 'features/active_plan/active_plan_screen.dart';
import 'features/plan_review/plan_review_screen.dart';
import 'features/setup/setup_screen.dart';

void main() {
  runApp(const AiCoachApp());
}

class AiCoachApp extends StatelessWidget {
  const AiCoachApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AI Coach',
      theme: buildTheme(),
      home: const AppShell(),
    );
  }
}

enum AppMode { activePlan, setup, planReview }

class AppShell extends StatefulWidget {
  const AppShell({super.key});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  late final ApiClient _api = ApiClient(
    baseUrl: const String.fromEnvironment(
      'API_BASE_URL',
      defaultValue: 'http://localhost:8000',
    ),
  );

  AppMode _mode = AppMode.activePlan;
  HomeData? _home;
  Plan? _reviewPlan;
  String? _selectedSport;
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh([String? sport]) async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final home = HomeData.fromJson(
          await _api.getHome(sport: sport ?? _selectedSport)
              as Map<String, dynamic>);
      setState(() {
        _home = home;
        _selectedSport = home.selectedSport;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  void _selectSport(String sport) {
    setState(() => _selectedSport = sport);
    _refresh(sport);
  }

  Future<void> _analyze() async {
    setState(() => _loading = true);
    try {
      await _api.analyze(sport: _selectedSport);
      await _refresh();
      if (mounted) {
        showProtoToast(context, 'Workout analyzed.');
      }
    } catch (e) {
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  Future<void> _syncActivePlan() async {
    final id = _home?.activePlanId;
    if (id == null) {
      if (mounted) showProtoToast(context, 'No active plan to sync.');
      return;
    }
    setState(() => _loading = true);
    try {
      await _api.syncPlan(id);
      await _refresh();
      if (mounted) {
        showProtoToast(context, 'Coros calendar is up to date.');
      }
    } catch (e) {
      setState(() {
        _error = e.toString();
        _loading = false;
      });
      if (mounted) showProtoToast(context, 'Sync failed — plan stays active, retry anytime.');
    }
  }

  Future<void> _openReview(Plan plan) async {
    setState(() {
      _reviewPlan = plan;
      _mode = AppMode.planReview;
    });
  }

  Future<void> _reviewLatestForSport(String sport) async {
    final goal = _home?.goals.firstWhere(
      (g) => g.sport == sport,
      orElse: () => _home!.goals.first,
    );
    if (goal == null) return;
    setState(() => _loading = true);
    try {
      final plan = Plan.fromJson(
          await _api.getLatestPlan(goal.id) as Map<String, dynamic>);
      setState(() {
        _reviewPlan = plan;
        _mode = AppMode.planReview;
        _loading = false;
      });
    } catch (_) {
      // No plan yet for this goal — generate one.
      try {
        final plan = Plan.fromJson(
            await _api.generatePlan(goal.id) as Map<String, dynamic>);
        setState(() {
          _reviewPlan = plan;
          _mode = AppMode.planReview;
          _loading = false;
        });
      } catch (e) {
        setState(() {
          _error = e.toString();
          _loading = false;
        });
      }
    }
  }

  Future<void> _openProposedPlan() async {
    final id = _home?.proposedPlanId;
    if (id == null) return;
    try {
      final plan = Plan.fromJson(await _api.getPlan(id) as Map<String, dynamic>);
      _openReview(plan);
    } catch (e) {
      setState(() => _error = e.toString());
    }
  }

  void _exitReview() {
    setState(() {
      _mode = AppMode.activePlan;
      _reviewPlan = null;
    });
    _refresh();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: switch (_mode) {
          AppMode.setup => SetupScreen(
              api: _api,
              onDone: () {
                setState(() => _mode = AppMode.activePlan);
                _refresh();
              },
            ),
          AppMode.planReview => _reviewPlan == null
              ? const SizedBox.shrink()
              : PlanReviewScreen(
                  api: _api,
                  plan: _reviewPlan!,
                  onExit: _exitReview,
                  onPlanUpdated: (p) => setState(() => _reviewPlan = p),
                ),
          AppMode.activePlan => ActivePlanScreen(
              home: _home,
              loading: _loading,
              error: _error,
              selectedSport: _selectedSport,
              onSelectSport: _selectSport,
              onAnalyze: _analyze,
              onSync: _syncActivePlan,
              onSetup: () => setState(() => _mode = AppMode.setup),
              onReviewProposedPlan: _openProposedPlan,
              onReviewLatestPlan: _reviewLatestForSport,
              onRetry: _refresh,
            ),
        },
      ),
    );
  }
}

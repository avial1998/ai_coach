import 'package:flutter/material.dart';

import '../../core/api/api_client.dart';
import '../../core/theme.dart';

/// Setup Mode — single page: Goals, Availability, Long Sessions,
/// Strength Environment, Multiple Workout Configuration.
class SetupScreen extends StatefulWidget {
  const SetupScreen({super.key, required this.api, required this.onDone});

  final ApiClient api;
  final VoidCallback onDone;

  @override
  State<SetupScreen> createState() => _SetupScreenState();
}

class _SetupScreenState extends State<SetupScreen> {
  static const _weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  static const _activities = [
    ('run', 'Run'),
    ('cycle', 'Cycle'),
    ('swim', 'Swim'),
    ('strength', 'Strength'),
  ];
  static const _sports = [
    ('run', 'Running'),
    ('cycle', 'Cycling'),
    ('swim', 'Swimming'),
  ];
  static const _envOptions = [
    ('gym', 'Gym Access'),
    ('home_equipment', 'Home Equipment'),
    ('bodyweight', 'Bodyweight Only'),
    ('multiple', 'Multiple'),
  ];

  bool _loading = true;
  String? _error;
  bool _saving = false;

  // Availability: activity -> set of weekdays
  final Map<String, Set<String>> _availability = {
    for (final a in _activities) a.$1: <String>{},
  };

  // Long sessions: sport -> weekday (nullable)
  final Map<String, String?> _longSessions = {
    for (final s in _sports) s.$1: null,
  };

  Set<String> _environments = {};
  bool _allowTwo = false;
  final Set<String> _comboDays = {};
  final Map<String, Set<String>> _combos = {}; // weekday -> activities

  // Goals: sport -> existing goal id
  final Map<String, int> _goalIds = {};
  final Map<String, Map<String, TextEditingController>> _goalCtrls = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final results = await Future.wait([
        widget.api.getAvailability(),
        widget.api.getLongSessions(),
        widget.api.getStrength(),
        widget.api.getMultiWorkoutConfig(),
        widget.api.listGoals(),
      ]);
      final avail = results[0]['availability'] as Map<String, dynamic>;
      final longs = results[1]['long_sessions'] as Map<String, dynamic>;
      final strength = results[2]['environments'] as List;
      final multi = results[3] as Map<String, dynamic>;
      final goals = results[4] as List;

      setState(() {
        avail.forEach((k, v) {
          _availability[k] = (v as List).cast<String>().toSet();
        });
        longs.forEach((k, v) => _longSessions[k] = v as String?);
        _environments = strength.cast<String>().toSet();
        _allowTwo = multi['allow_two_workouts'] as bool? ?? false;
        for (final c in (multi['combinations'] as List? ?? [])) {
          final day = c['weekday'] as String;
          _comboDays.add(day);
          _combos[day] = (c['activities'] as List).cast<String>().toSet();
        }
        for (final g in goals) {
          final sport = g['sport'] as String;
          _goalIds[sport] = g['id'] as int;
          _goalCtrls[sport] = {
            'distance': TextEditingController(text: g['distance'] as String),
            'target_time': TextEditingController(text: g['target_time'] as String? ?? ''),
            'target_date': TextEditingController(text: g['target_date'] as String),
          };
        }
        _ensureGoalCtrls();
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  void _ensureGoalCtrls() {
    for (final s in _sports) {
      _goalCtrls.putIfAbsent(
          s.$1,
          () => {
                'distance': TextEditingController(),
                'target_time': TextEditingController(),
                'target_date': TextEditingController(),
              });
    }
  }

  Set<String> get _longDays =>
      _longSessions.values.whereType<String>().toSet();

  Future<void> _savePreferences() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await widget.api.putAvailability({
        for (final e in _availability.entries)
          e.key: e.value.toList()..sort(
              (a, b) => _weekdays.indexOf(a).compareTo(_weekdays.indexOf(b))),
      });
      await widget.api.putLongSessions({
        for (final e in _longSessions.entries) e.key: e.value,
      });
      await widget.api
          .putStrength(_environments.toList());
      final combos = _comboDays
          .map((d) => {
                'weekday': d,
                'activities': (_combos[d] ?? {}).toList()..sort(),
              })
          .where((c) => (c['activities'] as List).length >= 2)
          .toList();
      await widget.api.putMultiWorkoutConfig(_allowTwo, combos);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Saved. Your plan will be regenerated for review.')));
        widget.onDone();
      }
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _saveGoal(String sport) async {
    final ctrls = _goalCtrls[sport]!;
    final distance = ctrls['distance']!.text.trim();
    final targetDate = ctrls['target_date']!.text.trim();
    if (distance.isEmpty || targetDate.isEmpty) {
      setState(() => _error = 'Distance and target date are required for $sport');
      return;
    }
    final targetTime = ctrls['target_time']!.text.trim();
    final body = {
      'sport': sport,
      'distance': distance,
      'goal_type': targetTime.isEmpty ? 'finish' : 'time',
      'target_time': targetTime.isEmpty ? null : targetTime,
      'target_date': targetDate,
    };
    try {
      final existing = _goalIds[sport];
      if (existing != null) {
        await widget.api.updateGoal(existing, body);
      } else {
        final created = await widget.api.createGoal(body);
        _goalIds[sport] = created['id'] as int;
      }
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('$sport goal saved')));
      }
    } catch (e) {
      setState(() => _error = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    _ensureGoalCtrls();

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text('Setup',
            style: TextStyle(fontSize: 26, fontWeight: FontWeight.w800)),
        const SizedBox(height: 16),

        // Goals
        _section('GOALS', [
          for (final s in _sports) _goalEditor(s.$1, s.$2),
        ]),

        // Availability
        _section('AVAILABILITY', [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                children: [
                  for (final a in _activities)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 4),
                      child: Row(
                        children: [
                          SizedBox(
                              width: 80,
                              child: Text(a.$2,
                                  style: const TextStyle(fontSize: 14))),
                          Expanded(
                            child: Wrap(
                              spacing: 6,
                              children: [
                                for (final d in _weekdays)
                                  FilterChip(
                                    label: Text(d),
                                    selected:
                                        _availability[a.$1]!.contains(d),
                                    onSelected: (sel) => setState(() {
                                      if (sel) {
                                        _availability[a.$1]!.add(d);
                                      } else {
                                        _availability[a.$1]!.remove(d);
                                        // Deselect from combos too
                                        for (final set in _combos.values) {
                                          set.remove(a.$1);
                                        }
                                      }
                                      _fixLongSessions();
                                    }),
                                    selectedColor: AppColors.run
                                        .withValues(alpha: 0.2),
                                    checkmarkColor: AppColors.run,
                                  ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ),
        ]),

        // Long sessions
        _section('LONG SESSIONS', [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                children: [
                  for (final s in _sports)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 4),
                      child: Row(
                        children: [
                          SizedBox(
                              width: 110,
                              child: Text('Long ${s.$2}',
                                  style: const TextStyle(fontSize: 14))),
                          Expanded(
                            child: DropdownButton<String>(
                              value: _longSessions[s.$1],
                              isExpanded: true,
                              hint: const Text('None'),
                              items: [
                                const DropdownMenuItem(
                                    value: null, child: Text('None')),
                                for (final d in _weekdays)
                                  if (_availability[s.$1]!.contains(d))
                                    DropdownMenuItem(
                                        value: d, child: Text(d)),
                              ],
                              onChanged: (v) => setState(() {
                                _longSessions[s.$1] = v;
                                _fixCombos();
                              }),
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ),
        ]),

        // Strength environment
        _section('STRENGTH ENVIRONMENT', [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Wrap(
                spacing: 8,
                children: [
                  for (final e in _envOptions)
                    FilterChip(
                      label: Text(e.$2),
                      selected: _environments.contains(e.$1),
                      onSelected: (sel) => setState(() {
                        if (sel) {
                          _environments.add(e.$1);
                        } else {
                          _environments.remove(e.$1);
                        }
                      }),
                      selectedColor: AppColors.swim.withValues(alpha: 0.2),
                      checkmarkColor: AppColors.swim,
                    ),
                ],
              ),
            ),
          ),
        ]),

        // Multi-workout config
        _section('TWO WORKOUTS IN A DAY', [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  CheckboxListTile(
                    value: _allowTwo,
                    onChanged: (v) =>
                        setState(() => _allowTwo = v ?? false),
                    title: const Text('Allow 2 workouts on easy days'),
                    controlAffinity: ListTileControlAffinity.leading,
                    contentPadding: EdgeInsets.zero,
                  ),
                  if (_allowTwo) ...[
                    const Text(
                      'Pick the days that may hold two workouts, then tick what '
                      'can be combined. Long-session days stay single.',
                      style: TextStyle(fontSize: 12, color: AppColors.muted),
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 6,
                      children: [
                        for (final d in _weekdays)
                          FilterChip(
                            label: Text(d),
                            selected: _comboDays.contains(d),
                            onSelected: _longDays.contains(d)
                                ? null
                                : (sel) => setState(() {
                                      if (sel) {
                                        _comboDays.add(d);
                                        _combos.putIfAbsent(d, () => {});
                                      } else {
                                        _comboDays.remove(d);
                                        _combos.remove(d);
                                      }
                                    }),
                          ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    for (final d in _comboDays)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 4),
                        child: Row(
                          children: [
                            SizedBox(
                                width: 36,
                                child: Text(d,
                                    style:
                                        const TextStyle(fontSize: 13))),
                            for (final a in _activities)
                              if (_availability[a.$1]!.contains(d))
                                Padding(
                                  padding:
                                      const EdgeInsets.only(right: 8),
                                  child: FilterChip(
                                    label: Text(a.$2,
                                        style: const TextStyle(
                                            fontSize: 12)),
                                    selected: _combos[d]
                                            ?.contains(a.$1) ??
                                        false,
                                    onSelected: (sel) => setState(() {
                                      if (sel) {
                                        _combos[d]!.add(a.$1);
                                      } else {
                                        _combos[d]!.remove(a.$1);
                                      }
                                    }),
                                    visualDensity: VisualDensity.compact,
                                  ),
                                ),
                            if ((_combos[d]?.length ?? 0) < 2)
                              const Text('Tick at least 2',
                                  style: TextStyle(
                                      fontSize: 11,
                                      color: AppColors.cycle)),
                          ],
                        ),
                      ),
                  ],
                ],
              ),
            ),
          ),
        ]),

        if (_error != null)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 12),
            child: Text(_error!,
                style: const TextStyle(color: Colors.redAccent)),
          ),

        const SizedBox(height: 8),
        FilledButton(
          onPressed: _saving ? null : _savePreferences,
          style: FilledButton.styleFrom(
            backgroundColor: AppColors.run.withValues(alpha: 0.18),
            foregroundColor: AppColors.run,
            minimumSize: const Size.fromHeight(48),
          ),
          child: _saving
              ? const SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Save and regenerate plan',
                  style: TextStyle(fontWeight: FontWeight.w700)),
        ),
        const SizedBox(height: 32),
      ],
    );
  }

  void _fixLongSessions() {
    _longSessions.forEach((sport, day) {
      if (day != null && !_availability[sport]!.contains(day)) {
        _longSessions[sport] = null;
      }
    });
    _fixCombos();
  }

  void _fixCombos() {
    _comboDays.removeWhere((d) => _longDays.contains(d));
    for (final entry in _combos.entries.toList()) {
      if (!_comboDays.contains(entry.key)) {
        _combos.remove(entry.key);
        continue;
      }
      entry.value.removeWhere(
          (a) => !_availability[a]!.contains(entry.key));
    }
  }

  Widget _section(String title, List<Widget> children) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title,
              style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1.4,
                  color: AppColors.muted)),
          const SizedBox(height: 8),
          ...children,
        ],
      ),
    );
  }

  Widget _goalEditor(String sport, String label) {
    final ctrls = _goalCtrls[sport]!;
    final accent = AppColors.sportAccent(sport);
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label.toUpperCase(),
                style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1.2,
                    color: accent)),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: ctrls['distance'],
                    decoration: const InputDecoration(
                        labelText: 'Distance / event',
                        hintText: 'Half Marathon'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: TextField(
                    controller: ctrls['target_time'],
                    decoration: const InputDecoration(
                        labelText: 'Target time (opt.)',
                        hintText: '02:00:00'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: ctrls['target_date'],
                    decoration: const InputDecoration(
                        labelText: 'Target date',
                        hintText: 'YYYY-MM-DD'),
                  ),
                ),
                const SizedBox(width: 10),
                FilledButton.tonal(
                  onPressed: () => _saveGoal(sport),
                  child: Text(_goalIds.containsKey(sport)
                      ? 'Update'
                      : 'Create'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

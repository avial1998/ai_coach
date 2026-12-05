import 'package:flutter/material.dart';

import '../../core/api/api_client.dart';
import '../../core/theme.dart';
import '../../core/ui.dart';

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

    final wide = MediaQuery.of(context).size.width >= 900;

    // Prototype layout (.sg grid): Availability | Long sessions +
    // Strength environment, then full-width rows. Content is sized to
    // fit the viewport — no page scrolling.
    final grid = wide
        ? Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: _availabilityCard()),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  children: [
                    _longSessionsCard(),
                    const SizedBox(height: 14),
                    _strengthCard(),
                  ],
                ),
              ),
            ],
          )
        : Column(
            children: [
              _availabilityCard(),
              const SizedBox(height: 14),
              _longSessionsCard(),
              const SizedBox(height: 14),
              _strengthCard(),
            ],
          );

    return ProtoWrap(
      child: LayoutBuilder(
        builder: (context, constraints) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  InkWell(
                    onTap: widget.onDone,
                    child: const Padding(
                      padding: EdgeInsets.symmetric(vertical: 10),
                      child: Text('← Back to home',
                          style: TextStyle(
                              color: AppColors.muted, fontSize: 14)),
                    ),
                  ),
                  const SizedBox(width: 8),
                  const Text('Setup',
                      style: TextStyle(
                          fontSize: 26, fontWeight: FontWeight.w800)),
                ],
              ),
              const SizedBox(height: 14),

              // Goals — one compact card per sport, side by side
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (var i = 0; i < _sports.length; i++) ...[
                    if (i > 0) const SizedBox(width: 14),
                    Expanded(
                        child: _goalEditor(_sports[i].$1, _sports[i].$2)),
                  ],
                ],
              ),
              const SizedBox(height: 14),

              // .sg grid — fits remaining height; scrolls only if cramped
              Expanded(child: SingleChildScrollView(child: grid)),
              const SizedBox(height: 14),

              _twoWorkoutsCard(),
              const SizedBox(height: 14),

              if (_error != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(_error!,
                      style: const TextStyle(color: Colors.redAccent)),
                ),
              ProtoButton(
                label: 'Save and regenerate plan',
                primary: true,
                accent: AppColors.run,
                busy: _saving,
                expand: true,
                onPressed: _saving ? null : _savePreferences,
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _card(String label, List<Widget> children) {
    return ProtoCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ProtoLabel(label),
          const SizedBox(height: 10),
          ...children,
        ],
      ),
    );
  }

  Widget _availabilityCard() {
    return _card('AVAILABILITY', [
      for (final a in _activities)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 3),
          child: Row(
            children: [
              SizedBox(
                  width: 76,
                  child: Text(a.$2,
                      style: const TextStyle(fontSize: 14))),
              Expanded(
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    for (final d in _weekdays)
                      _dayToggle(
                        label: d,
                        selected: _availability[a.$1]!.contains(d),
                        accent: AppColors.run,
                        onTap: () => setState(() {
                          if (_availability[a.$1]!.contains(d)) {
                            _availability[a.$1]!.remove(d);
                            for (final set in _combos.values) {
                              set.remove(a.$1);
                            }
                          } else {
                            _availability[a.$1]!.add(d);
                          }
                          _fixLongSessions();
                        }),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
    ]);
  }

  Widget _longSessionsCard() {
    return _card('LONG SESSIONS', [
      for (final s in _sports)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 3),
          child: Row(
            children: [
              SizedBox(
                  width: 90,
                  child: Text('Long ${s.$2}',
                      style: const TextStyle(fontSize: 14))),
              Expanded(
                child: DropdownButton<String>(
                  value: _longSessions[s.$1],
                  isExpanded: true,
                  isDense: true,
                  hint: const Text('None',
                      style: TextStyle(color: AppColors.muted)),
                  items: [
                    const DropdownMenuItem(
                        value: null, child: Text('None')),
                    for (final d in _weekdays)
                      if (_availability[s.$1]!.contains(d))
                        DropdownMenuItem(value: d, child: Text(d)),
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
    ]);
  }

  Widget _strengthCard() {
    return _card('STRENGTH ENVIRONMENT', [
      Wrap(
        spacing: 8,
        runSpacing: 4,
        children: [
          for (final e in _envOptions)
            _dayToggle(
              label: e.$2,
              selected: _environments.contains(e.$1),
              accent: AppColors.swim,
              onTap: () => setState(() {
                if (_environments.contains(e.$1)) {
                  _environments.remove(e.$1);
                } else {
                  _environments.add(e.$1);
                }
              }),
            ),
        ],
      ),
    ]);
  }

  Widget _twoWorkoutsCard() {
    return _card('TWO WORKOUTS IN A DAY', [
      InkWell(
        onTap: () => setState(() => _allowTwo = !_allowTwo),
        child: Row(
          children: [
            SizedBox(
              width: 20,
              height: 20,
              child: Checkbox(
                value: _allowTwo,
                onChanged: (v) =>
                    setState(() => _allowTwo = v ?? false),
                visualDensity: VisualDensity.compact,
              ),
            ),
            const SizedBox(width: 8),
            const Text('Allow 2 workouts on easy days',
                style: TextStyle(fontSize: 14)),
          ],
        ),
      ),
      if (_allowTwo) ...[
        const SizedBox(height: 8),
        const Text(
          'Pick the days that may hold two workouts, then tick what can be '
          'combined. Long-session days stay single.',
          style: TextStyle(fontSize: 12, color: AppColors.muted),
        ),
        const SizedBox(height: 8),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            for (final d in _weekdays)
              _dayToggle(
                label: d,
                selected: _comboDays.contains(d),
                accent: AppColors.cycle,
                enabled: !_longDays.contains(d),
                onTap: () => setState(() {
                  if (_comboDays.contains(d)) {
                    _comboDays.remove(d);
                    _combos.remove(d);
                  } else {
                    _comboDays.add(d);
                    _combos.putIfAbsent(d, () => {});
                  }
                }),
              ),
          ],
        ),
        const SizedBox(height: 8),
        for (final d in _comboDays)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(
              children: [
                SizedBox(
                    width: 30,
                    child: Text(d,
                        style: const TextStyle(fontSize: 13))),
                for (final a in _activities)
                  if (_availability[a.$1]!.contains(d))
                    Padding(
                      padding: const EdgeInsets.only(right: 10),
                      child: InkWell(
                        onTap: () => setState(() {
                          final set = _combos[d]!;
                          if (set.contains(a.$1)) {
                            set.remove(a.$1);
                          } else {
                            set.add(a.$1);
                          }
                        }),
                        child: Row(
                          children: [
                            SizedBox(
                              width: 16,
                              height: 16,
                              child: Checkbox(
                                value: _combos[d]!.contains(a.$1),
                                onChanged: (_) => setState(() {
                                  final set = _combos[d]!;
                                  if (set.contains(a.$1)) {
                                    set.remove(a.$1);
                                  } else {
                                    set.add(a.$1);
                                  }
                                }),
                                visualDensity: VisualDensity.compact,
                              ),
                            ),
                            const SizedBox(width: 4),
                            Text(a.$2,
                                style: const TextStyle(fontSize: 13)),
                          ],
                        ),
                      ),
                    ),
                if ((_combos[d]?.length ?? 0) < 2)
                  const Text('Tick at least 2',
                      style: TextStyle(
                          fontSize: 11, color: AppColors.cycle)),
              ],
            ),
          ),
      ],
    ]);
  }

  Widget _dayToggle({
    required String label,
    required bool selected,
    required Color accent,
    required VoidCallback onTap,
    bool enabled = true,
  }) {
    return ProtoToggle(
      label: label,
      selected: selected,
      accent: accent,
      enabled: enabled,
      onTap: onTap,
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

  Widget _goalEditor(String sport, String label) {
    final ctrls = _goalCtrls[sport]!;
    final accent = AppColors.sportAccent(sport);
    return ProtoCard(
      padding: const EdgeInsets.all(16),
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
    );
  }
}

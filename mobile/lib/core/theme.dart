import 'package:flutter/material.dart';

/// Design tokens lifted from the prototype (AI Coach for Coros_ Prototype.html).
class AppColors {
  static const bg = Color(0xFF101316);
  static const surface1 = Color(0xFF171B1F);
  static const surface2 = Color(0xFF1E2328);
  static const border = Color(0xFF2A3036);
  static const text = Color(0xFFE8ECEF);
  static const muted = Color(0xFF9AA5AE);

  // Sport accents — prototype: run sage, ride tan, swim blue.
  static const run = Color(0xFFA9C47F);
  static const cycle = Color(0xFFD6A074);
  static const swim = Color(0xFF82B4CC);
  static const strength = Color(0xFF9AA5AE);

  /// Banner / "changed" accent (prototype uses --ride for notices).
  static const notice = cycle;

  static Color sportAccent(String sport) => switch (sport) {
        'run' => run,
        'cycle' => cycle,
        'swim' => swim,
        _ => strength,
      };

  static String sportLabel(String sport) => switch (sport) {
        'run' => 'Running',
        'cycle' => 'Cycling',
        'swim' => 'Swimming',
        'strength' => 'Strength',
        _ => sport,
      };
}

ThemeData buildTheme() {
  return ThemeData(
    brightness: Brightness.dark,
    scaffoldBackgroundColor: AppColors.bg,
    colorScheme: const ColorScheme.dark(
      surface: AppColors.bg,
      primary: AppColors.run,
      onPrimary: AppColors.bg,
    ),
    cardTheme: CardThemeData(
      color: AppColors.surface1,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: AppColors.border, width: 1.5),
      ),
      margin: EdgeInsets.zero,
    ),
    textTheme: const TextTheme(
      bodyLarge: TextStyle(color: AppColors.text, fontSize: 16),
      bodyMedium: TextStyle(color: AppColors.text, fontSize: 14),
      bodySmall: TextStyle(color: AppColors.muted, fontSize: 13),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.bg,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: AppColors.border, width: 1.5),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: AppColors.border, width: 1.5),
      ),
    ),
    useMaterial3: true,
  );
}

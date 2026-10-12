import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

/// Design tokens for the TrustCircle dark "guardian" theme.
class TC {
  TC._();

  // Risk palette (spec Section II)
  static const danger = Color(0xFFFF1744);
  static const warning = Color(0xFFFFC400);
  static const safe = Color(0xFF00E676);

  // Surfaces
  static const bg = Color(0xFF060A14);
  static const bgAlt = Color(0xFF0B1224);
  static const surface = Color(0xFF111A30);
  static const surfaceHi = Color(0xFF18233F);
  static const outline = Color(0x26FFFFFF);

  // Brand
  static const indigo = Color(0xFF6C63FF);
  static const cyan = Color(0xFF22D3EE);
  static const brandGradient = LinearGradient(
    colors: [indigo, cyan],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const textHi = Color(0xFFF1F5FF);
  static const textMid = Color(0xFFA7B4D4);
  static const textLow = Color(0xFF6B7899);

  static Color riskColor(double score) =>
      score >= 60 ? danger : (score >= 30 ? warning : safe);
}

class AppTheme {
  AppTheme._();

  static const _cjkFallback = [
    'Noto Sans TC',
    'Microsoft JhengHei',
    'PingFang TC',
    'Noto Sans CJK TC',
  ];

  static ThemeData dark({bool useGoogleFonts = true}) {
    final base = ThemeData(
      brightness: Brightness.dark,
      useMaterial3: true,
      scaffoldBackgroundColor: TC.bg,
      colorScheme: const ColorScheme.dark(
        primary: TC.cyan,
        secondary: TC.indigo,
        surface: TC.surface,
        error: TC.danger,
      ),
    );
    var text = base.textTheme.apply(
      bodyColor: TC.textHi,
      displayColor: TC.textHi,
      fontFamilyFallback: _cjkFallback,
    );
    if (useGoogleFonts) {
      text = GoogleFonts.outfitTextTheme(text).apply(
        bodyColor: TC.textHi,
        displayColor: TC.textHi,
        fontFamilyFallback: [
          GoogleFonts.notoSansTc().fontFamily ?? 'Noto Sans TC',
          ..._cjkFallback,
        ],
      );
    }
    return base.copyWith(
      textTheme: text,
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: TC.bgAlt.withValues(alpha: 0.96),
        indicatorColor: TC.indigo.withValues(alpha: 0.28),
        labelTextStyle: WidgetStateProperty.resolveWith((s) => TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w600,
              color: s.contains(WidgetState.selected) ? TC.textHi : TC.textLow,
            )),
        iconTheme: WidgetStateProperty.resolveWith((s) => IconThemeData(
              color: s.contains(WidgetState.selected) ? TC.cyan : TC.textLow,
            )),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith(
            (s) => s.contains(WidgetState.selected) ? Colors.white : TC.textMid),
        trackColor: WidgetStateProperty.resolveWith(
            (s) => s.contains(WidgetState.selected) ? TC.indigo : TC.surfaceHi),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: TC.surfaceHi,
        contentTextStyle: const TextStyle(color: TC.textHi),
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      ),
    );
  }
}

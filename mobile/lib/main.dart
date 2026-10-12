import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/localization/app_strings.dart';
import 'core/notifications/notification_service.dart';
import 'core/theme/app_theme.dart';
import 'core/widgets/glass.dart';
import 'features/call_screening/presentation/pre_call_screening_widget.dart';
import 'features/hub/presentation/hub_screen.dart';
import 'features/live_shield/presentation/live_shield_screen.dart';
import 'features/live_shield/providers/live_shield_controller.dart';
import 'features/overlay_hud/presentation/floating_shield_overlay_widget.dart';
import 'features/settings/presentation/settings_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const ProviderScope(child: TrustCircleApp()));
}

/// Entry point of the Android system-overlay isolate (flutter_overlay_window).
@pragma('vm:entry-point')
void overlayMain() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const FloatingShieldOverlayWidget());
}

class TrustCircleApp extends ConsumerWidget {
  const TrustCircleApp({super.key, this.useGoogleFonts = true});
  final bool useGoogleFonts;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final locale = ref.watch(localeProvider);
    return MaterialApp(
      title: 'TrustCircle',
      debugShowCheckedModeBanner: false,
      scaffoldMessengerKey: scaffoldMessengerKey,
      theme: AppTheme.dark(useGoogleFonts: useGoogleFonts),
      locale: Locale(locale.isZh ? 'zh' : 'en', locale.isZh ? 'TW' : 'US'),
      supportedLocales: const [Locale('zh', 'TW'), Locale('en', 'US')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      home: const AppShell(),
    );
  }
}

class AppShell extends ConsumerStatefulWidget {
  const AppShell({super.key});
  @override
  ConsumerState<AppShell> createState() => _AppShellState();
}

class _AppShellState extends ConsumerState<AppShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(stringsProvider);
    final live = ref.watch(liveShieldProvider);
    final tint = live.hudVisible ? TC.danger : null;
    return Scaffold(
      extendBody: false,
      body: AuroraBackground(
        tint: tint,
        child: SafeArea(
          bottom: false,
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 720),
              child: IndexedStack(
                index: _index,
                children: const [
                  HubScreen(),
                  LiveShieldScreen(),
                  PreCallScreeningWidget(),
                  SettingsScreen(),
                ],
              ),
            ),
          ),
        ),
      ),
      bottomNavigationBar: NavigationBar(
        key: const Key('main_nav'),
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          NavigationDestination(
              icon: const Icon(Icons.dashboard_outlined), selectedIcon: const Icon(Icons.dashboard_rounded), label: s.t('nav.hub')),
          NavigationDestination(
              icon: Badge(
                isLabelVisible: live.hudVisible,
                backgroundColor: TC.danger,
                child: const Icon(Icons.shield_outlined),
              ),
              selectedIcon: const Icon(Icons.shield_rounded),
              label: s.t('nav.shield')),
          NavigationDestination(
              icon: const Icon(Icons.phone_callback_outlined), selectedIcon: const Icon(Icons.phone_callback_rounded), label: s.t('nav.screening')),
          NavigationDestination(
              icon: const Icon(Icons.tune_outlined), selectedIcon: const Icon(Icons.tune_rounded), label: s.t('nav.settings')),
        ],
      ),
    );
  }
}

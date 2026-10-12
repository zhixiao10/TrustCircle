import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trustcircle/core/localization/app_strings.dart';
import 'package:trustcircle/main.dart';

Future<void> _pumpApp(WidgetTester tester) async {
  SharedPreferences.setMockInitialValues({'useBackend': false});
  tester.view.physicalSize = const Size(1000, 2200);
  tester.view.devicePixelRatio = 2.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(const ProviderScope(child: TrustCircleApp(useGoogleFonts: false)));
  await tester.pump(const Duration(milliseconds: 500));
  await tester.pump(const Duration(milliseconds: 1500));
  await tester.pump(const Duration(milliseconds: 1500));
}

void main() {
  testWidgets('Hub shows metrics, family shield and switches language', (tester) async {
    await _pumpApp(tester);
    expect(find.text('TrustCircle'), findsWidgets);
    expect(find.text(kStrings['hub.privacy']![0]), findsOneWidget);
    expect(tester.widget<Text>(find.byKey(const Key('metric_total'))).data, '3'); // offline demo metric
    expect(find.textContaining(kStrings['family.danger']![0]), findsOneWidget);
    expect(find.byKey(const Key('call_FATHER')), findsOneWidget);

    await tester.tap(find.byKey(const Key('lang_en-US')));
    await tester.pump(const Duration(milliseconds: 600));
    expect(find.text("Mom's phone"), findsOneWidget);
    expect(find.text(kStrings['hub.privacy']![1]), findsOneWidget);
  });

  testWidgets('Live Shield: prosecutor scenario escalates to HUD at >= 60', (tester) async {
    await _pumpApp(tester);
    await tester.tap(find.text(kStrings['nav.shield']![0]));
    await tester.pump(const Duration(milliseconds: 500));
    await tester.tap(find.byKey(const Key('shield_start_button')));
    await tester.pump(const Duration(milliseconds: 300));
    // 7 scripted lines * 2.6s; HUD should appear around the 4th caller line.
    for (var i = 0; i < 8; i++) {
      await tester.pump(const Duration(milliseconds: 2700));
    }
    expect(find.byKey(const Key('hud_hangup_button')), findsOneWidget);
    expect(find.text(kStrings['overlay.title']![0]), findsOneWidget);

    await tester.tap(find.byKey(const Key('hud_hangup_button')));
    await tester.pump(const Duration(milliseconds: 600));
    expect(find.byKey(const Key('hud_hangup_button')), findsNothing);
    expect(find.text(kStrings['shield.blocked']![0]), findsOneWidget);
  });

  testWidgets('Call screening: AI answer collects scammer intel', (tester) async {
    await _pumpApp(tester);
    await tester.tap(find.text(kStrings['nav.screening']![0]));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text('88/100'), findsOneWidget);
    await tester.tap(find.byKey(const Key('screen_ai_answer')));
    await tester.pump(const Duration(milliseconds: 300));
    for (var i = 0; i < 7; i++) {
      await tester.pump(const Duration(milliseconds: 3300));
    }
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.byKey(const Key('screen_report_165')), findsOneWidget);
    expect(find.textContaining('9920-1123-4567'), findsWidgets);
    await tester.pump(const Duration(seconds: 1));
  });

  testWidgets('Settings: locale segmented control works', (tester) async {
    await _pumpApp(tester);
    await tester.tap(find.text(kStrings['nav.settings']![0]));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text(kStrings['settings.title']![0]), findsOneWidget);
    await tester.tap(find.text('English (US)'));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text(kStrings['settings.title']![1]), findsOneWidget);
  });
}

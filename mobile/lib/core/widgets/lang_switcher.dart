import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../localization/app_strings.dart';
import '../theme/app_theme.dart';

/// Quick language switcher `🌐 EN | 繁中` (Dashboard header, spec Section I).
class LangSwitcher extends ConsumerWidget {
  const LangSwitcher({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final locale = ref.watch(localeProvider);
    final ctl = ref.read(localeProvider.notifier);

    Widget seg(AppLocale l, String label) {
      final sel = l == locale;
      return GestureDetector(
        key: Key('lang_${l.code}'),
        onTap: () => ctl.set(l),
        behavior: HitTestBehavior.opaque,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 220),
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          decoration: BoxDecoration(
            gradient: sel ? TC.brandGradient : null,
            borderRadius: BorderRadius.circular(99),
          ),
          child: Text(label,
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: sel ? Colors.white : TC.textMid)),
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.fromLTRB(10, 3, 3, 3),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.07),
        borderRadius: BorderRadius.circular(99),
        border: Border.all(color: TC.outline),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        const Text('🌐', style: TextStyle(fontSize: 13)),
        const SizedBox(width: 4),
        seg(AppLocale.enUS, 'EN'),
        seg(AppLocale.zhTW, '繁中'),
      ]),
    );
  }
}

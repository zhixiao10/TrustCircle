import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/glass.dart';
import '../providers/screening_controller.dart';

/// Screen 3: Smart Call Screening & Scambaiting Center.
class PreCallScreeningWidget extends ConsumerWidget {
  const PreCallScreeningWidget({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(stringsProvider);
    final st = ref.watch(screeningProvider);
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
      children: [
        Text(s.t('screen.title'), style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
        const SizedBox(height: 4),
        Text(s.t('screen.subtitle'), style: const TextStyle(color: TC.textMid, fontSize: 13)),
        const SizedBox(height: 16),
        AnimatedSwitcher(
          duration: const Duration(milliseconds: 350),
          child: switch (st.phase) {
            ScreeningPhase.incoming => _Incoming(key: const ValueKey('in'), st: st, s: s),
            ScreeningPhase.blocked => _Blocked(key: const ValueKey('bl'), s: s),
            ScreeningPhase.baiting => _Baiting(key: const ValueKey('ba'), st: st, s: s),
            ScreeningPhase.summary => _Summary(key: const ValueKey('su'), st: st, s: s),
          },
        ),
      ],
    );
  }
}

class _Incoming extends ConsumerWidget {
  const _Incoming({super.key, required this.st, required this.s});
  final ScreeningState st;
  final S s;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ctl = ref.read(screeningProvider.notifier);
    final c = TC.riskColor(st.callerRisk.toDouble());
    return GlassCard(
      borderColor: c.withValues(alpha: 0.6),
      glow: c,
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 20),
      child: Column(children: [
        StatusPill(label: s.t('screen.incoming'), color: TC.safe),
        const SizedBox(height: 18),
        Container(
          width: 96,
          height: 96,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            gradient: RadialGradient(colors: [c.withValues(alpha: 0.35), c.withValues(alpha: 0.05)]),
            border: Border.all(color: c, width: 2),
          ),
          child: const Icon(Icons.phone_callback_rounded, size: 42),
        ),
        const SizedBox(height: 16),
        Text(st.number,
            key: const Key('caller_number'), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, letterSpacing: 0.4)),
        const SizedBox(height: 4),
        Text(s.t('screen.unknown'), style: const TextStyle(color: TC.textMid)),
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
          decoration: BoxDecoration(color: c.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(16), border: Border.all(color: c.withValues(alpha: 0.5))),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            Text('${s.t('screen.callerRisk')}  ', style: const TextStyle(color: TC.textMid, fontWeight: FontWeight.w600)),
            Text('${st.callerRisk}/100',
                key: const Key('caller_risk'), style: TextStyle(color: c, fontSize: 24, fontWeight: FontWeight.w800)),
          ]),
        ),
        const SizedBox(height: 22),
        SizedBox(
          width: double.infinity,
          child: FilledButton(
            key: const Key('screen_hangup'),
            onPressed: ctl.hangUpAndBlock,
            style: FilledButton.styleFrom(
              backgroundColor: TC.danger,
              padding: const EdgeInsets.symmetric(vertical: 17),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
            ),
            child: Text(s.t('screen.hangup'), style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
          ),
        ),
        const SizedBox(height: 10),
        SizedBox(
          width: double.infinity,
          child: FilledButton(
            key: const Key('screen_ai_answer'),
            onPressed: ctl.letAiAnswer,
            style: FilledButton.styleFrom(
              backgroundColor: TC.indigo,
              padding: const EdgeInsets.symmetric(vertical: 17),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
            ),
            child: Text(s.t('screen.ai'), style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
          ),
        ),
      ]),
    );
  }
}

class _Blocked extends ConsumerWidget {
  const _Blocked({super.key, required this.s});
  final S s;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return GlassCard(
      borderColor: TC.safe.withValues(alpha: 0.5),
      padding: const EdgeInsets.all(28),
      child: Column(children: [
        const Icon(Icons.verified_user_rounded, color: TC.safe, size: 56),
        const SizedBox(height: 14),
        Text(s.t('screen.blocked'), key: const Key('screen_blocked_text'), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
        const SizedBox(height: 18),
        OutlinedButton(
          key: const Key('screen_next_call'),
          onPressed: ref.read(screeningProvider.notifier).nextCall,
          style: OutlinedButton.styleFrom(
            foregroundColor: Colors.white,
            side: const BorderSide(color: TC.outline),
            padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 14),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          ),
          child: Text(s.t('screen.new')),
        ),
      ]),
    );
  }
}

class _IntelGrid extends StatelessWidget {
  const _IntelGrid({required this.st, required this.s});
  final ScreeningState st;
  final S s;

  String _mmss(int sec) => '${(sec ~/ 60).toString().padLeft(2, '0')}:${(sec % 60).toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final i = st.intel;
    Widget tile(String label, String value, {Color? color, bool mono = false, String? key}) => Container(
          width: double.infinity,
          margin: const EdgeInsets.only(top: 8),
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.22), borderRadius: BorderRadius.circular(14)),
          child: Row(children: [
            SizedBox(width: 92, child: Text(label, style: const TextStyle(color: TC.textLow, fontSize: 12.5, fontWeight: FontWeight.w600))),
            Expanded(
              child: Text(value,
                  key: key == null ? null : Key(key),
                  style: TextStyle(fontWeight: FontWeight.w700, color: color, fontFamily: mono ? 'monospace' : null, fontSize: 14)),
            ),
          ]),
        );

    String orNone(String? v) => (v == null || v.isEmpty) ? s.t('screen.notFound') : v;
    return Column(children: [
      Row(children: [
        Expanded(
          child: Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(color: TC.cyan.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(16), border: Border.all(color: TC.cyan.withValues(alpha: 0.35))),
            child: Column(children: [
              Text(_mmss(i.stalledSeconds), key: const Key('stalled_time'), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: TC.cyan)),
              Text(s.t('screen.stalled'), textAlign: TextAlign.center, style: const TextStyle(color: TC.textMid, fontSize: 11.5)),
            ]),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(color: TC.indigo.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(16), border: Border.all(color: TC.indigo.withValues(alpha: 0.4))),
            child: Column(children: [
              Text('${i.turns}', key: const Key('turn_count'), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800)),
              Text(s.t('screen.turns'), style: const TextStyle(color: TC.textMid, fontSize: 11.5)),
            ]),
          ),
        ),
      ]),
      tile('🏦 ${s.t('screen.bank')}', orNone(i.bank), key: 'intel_bank'),
      tile('💳 ${s.t('screen.account')}', orNone(i.account), color: TC.warning, mono: true, key: 'intel_account'),
      tile('🔗 ${s.t('screen.url')}', orNone(i.url), color: TC.danger, mono: true, key: 'intel_url'),
    ]);
  }
}

class _Baiting extends ConsumerWidget {
  const _Baiting({super.key, required this.st, required this.s});
  final ScreeningState st;
  final S s;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = ref.watch(localeProvider);
    return Column(children: [
      GlassCard(
        borderColor: TC.indigo.withValues(alpha: 0.6),
        glow: TC.indigo,
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const PulseDot(color: TC.indigo, size: 9),
            const SizedBox(width: 2),
            Text(s.t('screen.baiting'), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
            const Spacer(),
            Text(st.number, style: const TextStyle(color: TC.textMid, fontSize: 12.5)),
          ]),
          const SizedBox(height: 12),
          for (final t in st.turns)
            Align(
              alignment: t.fromScammer ? Alignment.centerLeft : Alignment.centerRight,
              child: Container(
                constraints: const BoxConstraints(maxWidth: 330),
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                decoration: BoxDecoration(
                  color: t.fromScammer ? TC.danger.withValues(alpha: 0.14) : TC.indigo.withValues(alpha: 0.3),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: (t.fromScammer ? TC.danger : TC.indigo).withValues(alpha: 0.4)),
                ),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(t.fromScammer ? '🕵️ ${s.t('screen.scammer')}' : '🤖 ${s.t('screen.ai.label')}',
                      style: const TextStyle(fontSize: 11, color: TC.textLow, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 3),
                  Text(t.text.zh, style: const TextStyle(fontSize: 14, height: 1.35)),
                  if (!l.isZh) ...[
                    const SizedBox(height: 3),
                    Text(t.text.en, style: const TextStyle(fontSize: 12, color: TC.textMid, height: 1.3)),
                  ],
                ]),
              ),
            ),
          if (st.busy) const Padding(padding: EdgeInsets.all(6), child: LinearProgressIndicator(minHeight: 3)),
        ]),
      ),
      const SizedBox(height: 12),
      GlassCard(child: _IntelGrid(st: st, s: s)),
      const SizedBox(height: 12),
      SizedBox(
        width: double.infinity,
        child: FilledButton(
          key: const Key('screen_end_call'),
          onPressed: ref.read(screeningProvider.notifier).endCall,
          style: FilledButton.styleFrom(
            backgroundColor: TC.surfaceHi,
            padding: const EdgeInsets.symmetric(vertical: 16),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          ),
          child: Text(s.t('screen.end'), style: const TextStyle(fontWeight: FontWeight.w800)),
        ),
      ),
    ]);
  }
}

class _Summary extends ConsumerWidget {
  const _Summary({super.key, required this.st, required this.s});
  final ScreeningState st;
  final S s;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ctl = ref.read(screeningProvider.notifier);
    return Column(children: [
      GlassCard(
        borderColor: TC.cyan.withValues(alpha: 0.5),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const Icon(Icons.insights_rounded, color: TC.cyan),
            const SizedBox(width: 8),
            Text('${s.t('screen.postcall')}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 17)),
          ]),
          const SizedBox(height: 8),
          Text(s.t('screen.push.body', {'sec': '${st.intel.stalledSeconds}'}),
              style: const TextStyle(color: TC.textMid, height: 1.4)),
          const SizedBox(height: 6),
          _IntelGrid(st: st, s: s),
          const SizedBox(height: 14),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              key: const Key('screen_report_165'),
              onPressed: st.intel.reported ? null : ctl.reportTo165,
              icon: Icon(st.intel.reported ? Icons.check_circle_rounded : Icons.report_rounded),
              label: Text(st.intel.reported ? s.t('screen.reported') : s.t('screen.report165'),
                  style: const TextStyle(fontWeight: FontWeight.w800)),
              style: FilledButton.styleFrom(
                backgroundColor: TC.danger,
                disabledBackgroundColor: TC.safe.withValues(alpha: 0.3),
                padding: const EdgeInsets.symmetric(vertical: 16),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
              ),
            ),
          ),
        ]),
      ),
      const SizedBox(height: 12),
      OutlinedButton(
        key: const Key('screen_next_call'),
        onPressed: ctl.nextCall,
        style: OutlinedButton.styleFrom(
          foregroundColor: Colors.white,
          side: const BorderSide(color: TC.outline),
          padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 14),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        ),
        child: Text(s.t('screen.new')),
      ),
    ]);
  }
}

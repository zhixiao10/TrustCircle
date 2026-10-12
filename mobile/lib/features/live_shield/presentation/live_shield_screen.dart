import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/glass.dart';
import '../../../core/widgets/risk_gauge.dart';
import '../../on_device_ai/models/detection_result.dart';
import '../../overlay_hud/presentation/floating_shield_overlay_widget.dart';
import '../../xai_drawer/presentation/multi_agent_xai_bottom_sheet.dart';
import '../data/scenarios.dart';
import '../providers/live_shield_controller.dart';

/// Screen 1 experience: a simulated native dialer with the real-time floating shield HUD.
class LiveShieldScreen extends ConsumerWidget {
  const LiveShieldScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(stringsProvider);
    final st = ref.watch(liveShieldProvider);
    final ctl = ref.read(liveShieldProvider.notifier);
    final locale = ref.watch(localeProvider);
    final score = st.result.score;
    final color = TC.riskColor(score);
    final started = st.running || st.finished || st.shown.isNotEmpty;

    return Stack(
      children: [
        ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 120),
          children: [
            Row(children: [
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(s.t('shield.title'), style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
                  const SizedBox(height: 4),
                  Text(s.t('shield.subtitle'), style: const TextStyle(color: TC.textMid, fontSize: 13)),
                ]),
              ),
            ]),
            const SizedBox(height: 14),
            SizedBox(
              height: 44,
              child: ListView(
                scrollDirection: Axis.horizontal,
                children: [
                  for (final sc in kScenarios)
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(
                        key: Key('scenario_${sc.id}'),
                        selected: st.scenario.id == sc.id,
                        onSelected: st.running ? null : (_) => ctl.selectScenario(sc),
                        label: Text('${sc.emoji}  ${s.t(sc.nameKey)}'),
                        labelStyle: TextStyle(
                            fontWeight: FontWeight.w700, color: st.scenario.id == sc.id ? Colors.white : TC.textMid),
                        selectedColor: TC.indigo.withValues(alpha: 0.5),
                        backgroundColor: Colors.white.withValues(alpha: 0.06),
                        side: BorderSide(color: st.scenario.id == sc.id ? TC.indigo : TC.outline),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 14),
            _DialerCard(st: st, s: s),
            const SizedBox(height: 14),
            GlassCard(
              borderColor: color.withValues(alpha: started ? 0.5 : 0.2),
              glow: st.result.isDanger ? color : null,
              child: Column(children: [
                Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                  Text(s.t('risk.score'), style: const TextStyle(color: TC.textMid, fontWeight: FontWeight.w700)),
                  StatusPill(label: s.riskLabel(score), color: color),
                ]),
                const SizedBox(height: 6),
                RiskGauge(score: score, label: '/ 100'),
                const SizedBox(height: 10),
                _MatrixRow(score: score, s: s),
                if (st.history.isNotEmpty) ...[
                  const SizedBox(height: 14),
                  RiskSparkline(values: st.history),
                ],
                const SizedBox(height: 12),
                Wrap(spacing: 8, runSpacing: 8, alignment: WrapAlignment.center, children: [
                  StatusPill(
                    label: '${s.t('shield.engine')}: ${st.result.engine == 'heuristic' ? 'TrustNet V55' : st.result.engine}',
                    color: TC.indigo,
                    dot: false,
                  ),
                  StatusPill(
                    label: '${s.t('shield.latency')} ${st.result.latencyMs.toStringAsFixed(2)} ms',
                    color: TC.cyan,
                    dot: false,
                  ),
                  StatusPill(
                    label: st.cloudConnected ? s.t('shield.backend.live') : s.t('shield.backend.local'),
                    color: st.cloudConnected ? TC.safe : TC.textMid,
                  ),
                ]),
              ]),
            ),
            const SizedBox(height: 14),
            _Captions(st: st, s: s, locale: locale),
          ],
        ),
        // Toast for the 30-59 band
        Positioned(
          top: 8,
          left: 16,
          right: 16,
          child: IgnorePointer(
            child: AnimatedSlide(
              duration: const Duration(milliseconds: 350),
              curve: Curves.easeOutBack,
              offset: st.suspiciousToast ? Offset.zero : const Offset(0, -2),
              child: AnimatedOpacity(
                duration: const Duration(milliseconds: 250),
                opacity: st.suspiciousToast ? 1 : 0,
                child: Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: const Color(0xFF3A2D06),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: TC.warning),
                    boxShadow: [BoxShadow(color: TC.warning.withValues(alpha: 0.3), blurRadius: 20)],
                  ),
                  child: Text(s.t('shield.toast.suspicious'),
                      style: const TextStyle(color: TC.warning, fontWeight: FontWeight.w700)),
                ),
              ),
            ),
          ),
        ),
        // Bottom control bar
        Positioned(
          left: 16,
          right: 16,
          bottom: 14,
          child: _Controls(st: st, s: s),
        ),
        // Floating Shield HUD (score >= 60)
        if (st.hudVisible) ...[
          Positioned.fill(
            child: Container(color: Colors.black.withValues(alpha: 0.55)),
          ),
          Positioned(
            left: 12,
            right: 12,
            bottom: 8,
            top: 24,
            child: Center(
              child: SingleChildScrollView(
                child: TweenAnimationBuilder<double>(
                  tween: Tween(begin: 0.0, end: 1.0),
                  duration: const Duration(milliseconds: 450),
                  curve: Curves.easeOutBack,
                  builder: (_, v, child) => Transform.translate(
                    offset: Offset(0, (1 - v) * 80),
                    child: Opacity(opacity: v.clamp(0, 1), child: child),
                  ),
                  child: FloatingShieldHud(
                    score: st.result.score,
                    reasonZh: st.result.reasonZh,
                    reasonEn: st.result.reasonEn,
                    locale: locale,
                    onHangUp: ctl.hangUpAndBlock,
                    onCall165: launch165,
                    onEvidence: () => showXaiDrawer(context, report: ctl.evidence()),
                  ),
                ),
              ),
            ),
          ),
        ],
      ],
    );
  }
}

class _DialerCard extends StatelessWidget {
  const _DialerCard({required this.st, required this.s});
  final LiveShieldState st;
  final S s;

  String _clock(int sec) => '${(sec ~/ 60).toString().padLeft(2, '0')}:${(sec % 60).toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final sc = st.scenario;
    final danger = st.result.isDanger;
    return GlassCard(
      glow: danger ? TC.danger : null,
      borderColor: danger ? TC.danger : null,
      child: Row(children: [
        Container(
          width: 64,
          height: 64,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            gradient: LinearGradient(colors: [Colors.white.withValues(alpha: 0.14), Colors.white.withValues(alpha: 0.04)]),
            border: Border.all(color: TC.outline),
          ),
          child: Text(sc.emoji, style: const TextStyle(fontSize: 30)),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(sc.caller, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
            const SizedBox(height: 2),
            Text(sc.number, style: const TextStyle(color: TC.textMid)),
            const SizedBox(height: 6),
            Row(children: [
              if (st.running) const PulseDot(color: TC.safe, size: 8),
              if (st.running) const SizedBox(width: 2),
              Text(
                st.blocked
                    ? s.t('shield.blocked')
                    : st.running
                        ? '${s.t('shield.live')} · ${_clock(st.elapsed)}'
                        : s.t('shield.idle'),
                style: TextStyle(
                    color: st.blocked ? TC.danger : (st.running ? TC.safe : TC.textLow),
                    fontWeight: FontWeight.w600,
                    fontSize: 13),
              ),
            ]),
          ]),
        ),
        Icon(st.blocked ? Icons.call_end_rounded : Icons.phone_in_talk_rounded,
            color: st.blocked ? TC.danger : TC.textMid, size: 28),
      ]),
    );
  }
}

class _MatrixRow extends StatelessWidget {
  const _MatrixRow({required this.score, required this.s});
  final double score;
  final S s;

  @override
  Widget build(BuildContext context) {
    final level = RiskThresholds.levelFor(score);
    Widget cell(RiskLevel l, String label, String action, Color c) {
      final sel = l == level;
      return Expanded(
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 300),
          margin: const EdgeInsets.symmetric(horizontal: 3),
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: c.withValues(alpha: sel ? 0.18 : 0.04),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: c.withValues(alpha: sel ? 0.8 : 0.15)),
          ),
          child: Column(children: [
            Text(label, style: TextStyle(color: sel ? c : TC.textLow, fontWeight: FontWeight.w800, fontSize: 12.5)),
            const SizedBox(height: 4),
            Text(action,
                textAlign: TextAlign.center,
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(color: sel ? TC.textHi : TC.textLow, fontSize: 10.5, height: 1.25)),
          ]),
        ),
      );
    }

    return Row(children: [
      cell(RiskLevel.safe, s.t('risk.safe'), s.t('risk.action.safe'), TC.safe),
      cell(RiskLevel.suspicious, s.t('risk.suspicious'), s.t('risk.action.suspicious'), TC.warning),
      cell(RiskLevel.danger, s.t('risk.danger'), s.t('risk.action.danger'), TC.danger),
    ]);
  }
}

class _Captions extends StatelessWidget {
  const _Captions({required this.st, required this.s, required this.locale});
  final LiveShieldState st;
  final S s;
  final AppLocale locale;

  @override
  Widget build(BuildContext context) {
    return GlassCard(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          const Icon(Icons.closed_caption_rounded, color: TC.cyan, size: 20),
          const SizedBox(width: 8),
          Text(s.t('shield.transcript'), style: const TextStyle(fontWeight: FontWeight.w800)),
        ]),
        const SizedBox(height: 12),
        if (st.shown.isEmpty)
          Text(s.t('shield.waiting'), style: const TextStyle(color: TC.textLow, height: 1.4))
        else
          for (final line in st.shown) _Bubble(line: line, locale: locale),
      ]),
    );
  }
}

class _Bubble extends StatelessWidget {
  const _Bubble({required this.line, required this.locale});
  final ScriptLine line;
  final AppLocale locale;

  @override
  Widget build(BuildContext context) {
    final user = line.fromUser;
    return Align(
      alignment: user ? Alignment.centerRight : Alignment.centerLeft,
      child: TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1),
        duration: const Duration(milliseconds: 350),
        builder: (_, v, child) => Opacity(
          opacity: v,
          child: Transform.translate(offset: Offset(0, (1 - v) * 10), child: child),
        ),
        child: Container(
          constraints: const BoxConstraints(maxWidth: 320),
          margin: const EdgeInsets.only(bottom: 8),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            color: user ? TC.indigo.withValues(alpha: 0.3) : Colors.white.withValues(alpha: 0.07),
            borderRadius: BorderRadius.only(
              topLeft: const Radius.circular(16),
              topRight: const Radius.circular(16),
              bottomLeft: Radius.circular(user ? 16 : 4),
              bottomRight: Radius.circular(user ? 4 : 16),
            ),
          ),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(line.zh, style: const TextStyle(fontSize: 14.5, height: 1.35)),
            const SizedBox(height: 3),
            Text(line.en, style: const TextStyle(fontSize: 11.5, color: TC.textLow, height: 1.3)),
          ]),
        ),
      ),
    );
  }
}

class _Controls extends ConsumerWidget {
  const _Controls({required this.st, required this.s});
  final LiveShieldState st;
  final S s;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ctl = ref.read(liveShieldProvider.notifier);
    final hasRun = st.finished || st.shown.isNotEmpty;
    return Row(children: [
      Expanded(
        child: FilledButton.icon(
          key: const Key('shield_start_button'),
          onPressed: st.running
              ? ctl.stop
              : (hasRun ? ctl.reset : ctl.start),
          icon: Icon(st.running ? Icons.stop_rounded : (hasRun ? Icons.restart_alt_rounded : Icons.play_arrow_rounded)),
          label: Text(
            st.running ? s.t('shield.stop') : (hasRun ? s.t('shield.restart') : s.t('shield.start')),
            style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16),
          ),
          style: FilledButton.styleFrom(
            backgroundColor: st.running ? TC.surfaceHi : TC.indigo,
            padding: const EdgeInsets.symmetric(vertical: 16),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
          ),
        ),
      ),
      if (hasRun && !st.running) ...[
        const SizedBox(width: 10),
        FilledButton.icon(
          key: const Key('shield_start_again_button'),
          onPressed: ctl.start,
          icon: const Icon(Icons.play_arrow_rounded),
          label: Text(s.t('shield.start'), style: const TextStyle(fontWeight: FontWeight.w800)),
          style: FilledButton.styleFrom(
            backgroundColor: TC.cyan.withValues(alpha: 0.9),
            foregroundColor: Colors.black,
            padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 18),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
          ),
        ),
      ],
    ]);
  }
}

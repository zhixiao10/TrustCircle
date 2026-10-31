import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/glass.dart';
import '../../overlay_hud/presentation/floating_shield_overlay_widget.dart' show launch165;
import '../models/xai_report_model.dart';

/// Opens the pull-up forensic evidence drawer (Screen 4).
Future<void> showXaiDrawer(BuildContext context, {required Future<XaiReport> report}) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: Colors.transparent,
    barrierColor: Colors.black.withValues(alpha: 0.6),
    builder: (_) => MultiAgentXaiBottomSheet(report: report),
  );
}

class MultiAgentXaiBottomSheet extends ConsumerStatefulWidget {
  const MultiAgentXaiBottomSheet({super.key, required this.report});
  final Future<XaiReport> report;

  @override
  ConsumerState<MultiAgentXaiBottomSheet> createState() => _MultiAgentXaiBottomSheetState();
}

class _MultiAgentXaiBottomSheetState extends ConsumerState<MultiAgentXaiBottomSheet> {
  /// The drawer has its own emergency language switch, independent of the app locale.
  late AppLocale _locale = ref.read(localeProvider);

  @override
  Widget build(BuildContext context) {
    final s = S(_locale);
    return DraggableScrollableSheet(
      initialChildSize: 0.88,
      minChildSize: 0.45,
      maxChildSize: 0.97,
      expand: false,
      builder: (context, controller) {
        return ClipRRect(
          borderRadius: const BorderRadius.vertical(top: Radius.circular(30)),
          child: AuroraBackground(
            tint: TC.danger,
            child: Column(children: [
              _header(s),
              Expanded(
                child: FutureBuilder<XaiReport>(
                  future: widget.report,
                  builder: (context, snap) {
                    if (snap.connectionState != ConnectionState.done) {
                      return _loading(s);
                    }
                    if (snap.hasError || snap.data == null) {
                      return Center(child: Text(s.t('xai.empty'), style: const TextStyle(color: TC.textMid)));
                    }
                    return _body(controller, snap.data!, s);
                  },
                ),
              ),
            ]),
          ),
        );
      },
    );
  }

  Widget _header(S s) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 10, 16, 8),
        child: Column(children: [
          Container(
              width: 44,
              height: 5,
              decoration: BoxDecoration(color: Colors.white24, borderRadius: BorderRadius.circular(9))),
          const SizedBox(height: 14),
          Row(children: [
            const Text('🛡️', style: TextStyle(fontSize: 26)),
            const SizedBox(width: 10),
            Expanded(
              child: Text(s.t('xai.title'), style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
            ),
            _LangPill(locale: _locale, onChanged: (l) => setState(() => _locale = l)),
          ]),
        ]),
      );

  Widget _loading(S s) => Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const SizedBox(width: 34, height: 34, child: CircularProgressIndicator(strokeWidth: 3, color: TC.cyan)),
          const SizedBox(height: 16),
          Text(s.t('xai.loading'), style: const TextStyle(color: TC.textMid)),
        ]),
      );

  Color _statusColor(String st) => switch (st) {
        'CRITICAL' => TC.danger,
        'HIGH_RISK' => const Color(0xFFFF9100),
        _ => TC.safe,
      };

  Widget _body(ScrollController c, XaiReport r, S s) {
    final l = _locale;
    String none() => s.t('xai.none');
    final tilaColor =
        r.tilaUrgency >= 0.8 ? TC.danger : (r.tilaUrgency >= 0.5 ? const Color(0xFFFF9100) : TC.safe);
    return ListView(
      controller: c,
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
      children: [
        Align(
          alignment: Alignment.centerLeft,
          child: Wrap(spacing: 8, runSpacing: 8, children: [
            StatusPill(
              label: r.isLlm ? s.t('xai.engine.llm') : s.t('xai.engine.local'),
              color: r.isLlm ? TC.indigo : TC.cyan,
            ),
            if (r.sessionCode != null) StatusPill(label: r.sessionCode!, color: TC.textMid, dot: false),
            if (r.score != null)
              StatusPill(label: '${s.t('risk.score')} ${r.score!.round()}', color: TC.riskColor(r.score!), dot: false),
          ]),
        ),
        const SizedBox(height: 14),
        _AgentCard(
          emoji: '🏛️',
          title: s.t('xai.clca'),
          desc: s.t('xai.clca.desc'),
          status: r.clcaStatus,
          statusLabel: s.t('xai.status.${r.clcaStatus}'),
          color: _statusColor(r.clcaStatus),
          rows: [
            _kv(s.t('xai.target'), r.clcaTarget.of(l)),
            _chips(s.t('xai.terms'), r.clcaTerms, _statusColor(r.clcaStatus), none()),
          ],
        ),
        _AgentCard(
          emoji: '💰',
          title: s.t('xai.ffla'),
          desc: s.t('xai.ffla.desc'),
          status: r.fflaStatus,
          statusLabel: s.t('xai.status.${r.fflaStatus}'),
          color: _statusColor(r.fflaStatus),
          rows: [
            _chips(s.t('xai.actions'), r.fflaActions.of(l), _statusColor(r.fflaStatus), none()),
            if (r.fflaAccount.isNotEmpty) _kv(s.t('xai.account'), r.fflaAccount, mono: true),
          ],
        ),
        _AgentCard(
          emoji: '🎭',
          title: s.t('xai.seba'),
          desc: s.t('xai.seba.desc'),
          status: r.sebaStatus,
          statusLabel: s.t('xai.status.${r.sebaStatus}'),
          color: _statusColor(r.sebaStatus),
          rows: [_chips(s.t('xai.tactics'), r.sebaTactics.of(l), _statusColor(r.sebaStatus), none())],
        ),
        _AgentCard(
          emoji: '🧠',
          title: s.t('xai.tila'),
          desc: s.t('xai.tila.desc'),
          status: r.tilaUrgency >= 0.8 ? 'CRITICAL' : (r.tilaUrgency >= 0.5 ? 'HIGH_RISK' : 'SAFE'),
          statusLabel: '${(r.tilaUrgency * 100).round()}%',
          color: tilaColor,
          rows: [
            _kv(s.t('xai.tone'), r.tilaTone.of(l)),
            _Meter(label: s.t('xai.urgency'), value: r.tilaUrgency),
            _kv(
              s.t('xai.tila.acoustic'),
              '${r.tilaAcoustic.speakingRateCps.toStringAsFixed(1)} char/s  ·  '
              'F0 ${r.tilaAcoustic.pitchTensionHz.toStringAsFixed(0)} Hz  ·  '
              '${r.tilaAcoustic.energySpikeDb.toStringAsFixed(1)} dB',
              mono: true,
            ),
            _Meter(label: s.t('xai.tila.imperative'), value: r.tilaCoercion.imperativeCoercion),
            _Meter(label: s.t('xai.tila.pace'), value: r.tilaCoercion.speechPacePressure),
            _Meter(label: s.t('xai.tila.escalation'), value: r.tilaCoercion.threatEscalationSlope),
            _Meter(label: s.t('xai.tila.arousal'), value: r.tilaCoercion.vocalArousal),
            if (r.tilaMarkers.isNotEmpty)
              _chips(s.t('xai.tila.markers'), r.tilaMarkers, tilaColor, none()),
          ],
        ),
        const SizedBox(height: 6),
        if (r.timeline.isNotEmpty) ...[
          _sectionTitle('🚩  ${s.t('xai.timeline')}'),
          for (final e in r.timeline) _TimelineTile(entry: e, locale: l, originalLabel: s.t('xai.original')),
        ],
        _sectionTitle('🧭  ${s.t('xai.mitigation')}'),
        GlassCard(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            for (var i = 0; i < r.mitigation.of(l).length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Container(
                    width: 22,
                    height: 22,
                    alignment: Alignment.center,
                    margin: const EdgeInsets.only(right: 10, top: 1),
                    decoration: const BoxDecoration(gradient: TC.brandGradient, shape: BoxShape.circle),
                    child: Text('${i + 1}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                  ),
                  Expanded(child: Text(r.mitigation.of(l)[i], style: const TextStyle(height: 1.4))),
                ]),
              ),
          ]),
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: launch165,
          icon: const Icon(Icons.call_rounded),
          label: Text(s.t('xai.call165'), style: const TextStyle(fontWeight: FontWeight.w800)),
          style: FilledButton.styleFrom(
            backgroundColor: TC.danger,
            padding: const EdgeInsets.symmetric(vertical: 16),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          ),
        ),
        _sectionTitle('⚖️  ${s.t('xai.glossary')}'),
        GlassCard(
          padding: const EdgeInsets.all(14),
          child: Column(children: [
            for (final g in _glossary)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 5),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  SizedBox(width: 92, child: Text(g.$1, style: const TextStyle(fontWeight: FontWeight.w700, color: TC.cyan))),
                  Expanded(child: Text(g.$2, style: const TextStyle(color: TC.textMid, fontSize: 13, height: 1.35))),
                ]),
              ),
          ]),
        ),
      ],
    );
  }

  static const _glossary = <(String, String)>[
    ('地檢署', 'Taiwan District Prosecutors Office (never 公安局)'),
    ('監管帳戶', 'Asset Custody Account'),
    ('偵查不公開', 'Principle of Confidential Criminal Investigation (CCP Art. 245)'),
    ('拘提', 'Judicial Arrest / Coercive Summons'),
  ];

  Widget _sectionTitle(String t) => Padding(
        padding: const EdgeInsets.fromLTRB(4, 16, 4, 10),
        child: Text(t, style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w800)),
      );

  Widget _kv(String k, String v, {bool mono = false}) => Padding(
        padding: const EdgeInsets.only(top: 10),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(k, style: const TextStyle(color: TC.textLow, fontSize: 11.5, fontWeight: FontWeight.w600, letterSpacing: 0.4)),
          const SizedBox(height: 3),
          Text(v, style: TextStyle(fontSize: 14.5, height: 1.3, fontFamily: mono ? 'monospace' : null)),
        ]),
      );

  Widget _chips(String k, List<String> items, Color color, String none) => Padding(
        padding: const EdgeInsets.only(top: 10),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(k, style: const TextStyle(color: TC.textLow, fontSize: 11.5, fontWeight: FontWeight.w600, letterSpacing: 0.4)),
          const SizedBox(height: 6),
          if (items.isEmpty)
            Text(none, style: const TextStyle(color: TC.textMid))
          else
            Wrap(spacing: 6, runSpacing: 6, children: [
              for (final i in items)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: color.withValues(alpha: 0.4)),
                  ),
                  child: Text(i, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                ),
            ]),
        ]),
      );
}

class _LangPill extends StatelessWidget {
  const _LangPill({required this.locale, required this.onChanged});
  final AppLocale locale;
  final ValueChanged<AppLocale> onChanged;

  @override
  Widget build(BuildContext context) {
    Widget seg(AppLocale l, String label) {
      final sel = l == locale;
      return GestureDetector(
        onTap: () => onChanged(l),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 220),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
          decoration: BoxDecoration(
            gradient: sel ? TC.brandGradient : null,
            borderRadius: BorderRadius.circular(99),
          ),
          child: Text(label,
              style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800, color: sel ? Colors.white : TC.textMid)),
        ),
      );
    }

    return Container(
      key: const Key('xai_lang_pill'),
      padding: const EdgeInsets.all(3),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.07),
        borderRadius: BorderRadius.circular(99),
        border: Border.all(color: TC.outline),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        seg(AppLocale.zhTW, '繁中'),
        seg(AppLocale.enUS, 'EN'),
      ]),
    );
  }
}

class _AgentCard extends StatelessWidget {
  const _AgentCard({
    required this.emoji,
    required this.title,
    required this.desc,
    required this.status,
    required this.statusLabel,
    required this.color,
    required this.rows,
  });
  final String emoji;
  final String title;
  final String desc;
  final String status;
  final String statusLabel;
  final Color color;
  final List<Widget> rows;

  @override
  Widget build(BuildContext context) {
    return GlassCard(
      margin: const EdgeInsets.only(bottom: 12),
      borderColor: color.withValues(alpha: status == 'SAFE' ? 0.2 : 0.55),
      glow: status == 'CRITICAL' ? color : null,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Container(
            width: 42,
            height: 42,
            alignment: Alignment.center,
            decoration: BoxDecoration(color: color.withValues(alpha: 0.16), borderRadius: BorderRadius.circular(13)),
            child: Text(emoji, style: const TextStyle(fontSize: 21)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
              Text(desc, style: const TextStyle(color: TC.textLow, fontSize: 12)),
            ]),
          ),
          StatusPill(label: statusLabel, color: color),
        ]),
        ...rows,
      ]),
    );
  }
}

class _Meter extends StatelessWidget {
  const _Meter({required this.label, required this.value});
  final String label;
  final double value;
  @override
  Widget build(BuildContext context) {
    final c = value >= 0.8 ? TC.danger : (value >= 0.5 ? const Color(0xFFFF9100) : TC.safe);
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(label, style: const TextStyle(color: TC.textLow, fontSize: 11.5, fontWeight: FontWeight.w600, letterSpacing: 0.4)),
            Text('${(value * 100).round()}%', style: TextStyle(color: c, fontSize: 11.5, fontWeight: FontWeight.w800)),
          ],
        ),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(99),
          child: TweenAnimationBuilder<double>(
            tween: Tween(begin: 0, end: value.clamp(0, 1)),
            duration: const Duration(milliseconds: 900),
            curve: Curves.easeOutCubic,
            builder: (_, v, _) => LinearProgressIndicator(
              value: v,
              minHeight: 8,
              backgroundColor: Colors.white12,
              valueColor: AlwaysStoppedAnimation(c),
            ),
          ),
        ),
      ]),
    );
  }
}

class _TimelineTile extends StatelessWidget {
  const _TimelineTile({required this.entry, required this.locale, required this.originalLabel});
  final TimelineEntry entry;
  final AppLocale locale;
  final String originalLabel;

  Color get _color => switch (entry.category) {
        'CLCA_IMPERSONATION' => const Color(0xFFB388FF),
        'FFLA_FINANCIAL' => TC.warning,
        _ => const Color(0xFFFF6E91),
      };

  String get _tag => switch (entry.category) {
        'CLCA_IMPERSONATION' => 'CLCA',
        'FFLA_FINANCIAL' => 'FFLA',
        _ => 'SEBA',
      };

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(
          width: 56,
          child: Column(children: [
            Text(entry.time, style: TextStyle(color: _color, fontWeight: FontWeight.w800, fontFeatures: const [FontFeature.tabularFigures()])),
            Container(width: 2, height: 52, margin: const EdgeInsets.only(top: 4), color: _color.withValues(alpha: 0.35)),
          ]),
        ),
        Expanded(
          child: GlassCard(
            padding: const EdgeInsets.all(14),
            borderColor: _color.withValues(alpha: 0.45),
            radius: 18,
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                StatusPill(label: _tag, color: _color, dot: false),
                const SizedBox(width: 8),
                Text(entry.speaker, style: const TextStyle(color: TC.textLow, fontSize: 12)),
              ]),
              const SizedBox(height: 8),
              Text(originalLabel, style: const TextStyle(color: TC.textLow, fontSize: 10.5, letterSpacing: 0.4)),
              const SizedBox(height: 3),
              Text(entry.originalZh, style: const TextStyle(fontSize: 14.5, height: 1.4)),
              if (entry.quote.isNotEmpty && !locale.isZh) ...[
                const SizedBox(height: 8),
                Text(entry.quote, style: const TextStyle(fontSize: 13, color: TC.textMid, fontStyle: FontStyle.italic, height: 1.35)),
              ],
            ]),
          ),
        ),
      ]),
    );
  }
}

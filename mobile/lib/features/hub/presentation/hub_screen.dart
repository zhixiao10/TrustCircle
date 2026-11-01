import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/demo_data.dart';
import '../../../core/data/trustcircle_repository.dart';
import '../../../core/localization/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/glass.dart';
import '../../../core/widgets/lang_switcher.dart';
import '../../../core/widgets/risk_gauge.dart';
import '../../family_shield/models/family_models.dart';
import '../../family_shield/presentation/family_shield_dashboard_view.dart';
import '../../family_shield/providers/family_shield_provider.dart';
import '../../on_device_ai/models/detection_result.dart';
import '../../xai_drawer/models/xai_report_model.dart';
import '../../xai_drawer/presentation/multi_agent_xai_bottom_sheet.dart';

/// Screen 2: Omnichannel Defense Hub & Family Shield.
class HubScreen extends ConsumerWidget {
  const HubScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return RefreshIndicator(
      color: TC.cyan,
      backgroundColor: TC.surface,
      onRefresh: () async {
        refreshHub(ref);
        await ref.read(recentSessionsProvider.future);
      },
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
        children: const [
          _Header(),
          SizedBox(height: 16),
          FamilyShieldDashboardView(),
          SizedBox(height: 8),
          _ScanCard(),
          SizedBox(height: 20),
          _RecentHeader(),
          _RecentList(),
        ],
      ),
    );
  }
}

class _RecentHeader extends ConsumerWidget {
  const _RecentHeader();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(stringsProvider);
    final sessions = ref.watch(recentSessionsProvider);
    final hasItems = sessions.value?.isNotEmpty ?? false;
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 0, 4, 10),
      child: Row(
        children: [
          Expanded(
            child: Text(
              '🕘  ${s.t('recent.title')}',
              style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
            ),
          ),
          if (hasItems)
            TextButton.icon(
              key: const Key('clear_all_sessions_button'),
              onPressed: () => ref.read(recentSessionsProvider.notifier).clearAll(),
              icon: const Icon(Icons.delete_sweep_rounded, size: 17, color: TC.textMid),
              label: Text(
                s.t('recent.clearAll'),
                style: const TextStyle(color: TC.textMid, fontSize: 12.5, fontWeight: FontWeight.w700),
              ),
              style: TextButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                minimumSize: Size.zero,
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
            ),
        ],
      ),
    );
  }
}

class _Header extends ConsumerWidget {
  const _Header();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(stringsProvider);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [
        Container(
          width: 42,
          height: 42,
          decoration: BoxDecoration(
            gradient: TC.brandGradient,
            borderRadius: BorderRadius.circular(14),
            boxShadow: [BoxShadow(color: TC.indigo.withValues(alpha: 0.5), blurRadius: 16)],
          ),
          child: const Icon(Icons.shield_rounded, color: Colors.white),
        ),
        const SizedBox(width: 12),
        const Expanded(
          child: Text('TrustCircle', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800, letterSpacing: -0.3)),
        ),
        const LangSwitcher(),
      ]),
      const SizedBox(height: 12),
      Row(children: [
        const PulseDot(color: TC.safe, size: 8),
        const SizedBox(width: 2),
        Flexible(
          child: Text(s.t('hub.privacy'),
              style: const TextStyle(color: TC.safe, fontWeight: FontWeight.w700, fontSize: 13)),
        ),
      ]),
    ]);
  }
}

class _ScanCard extends ConsumerStatefulWidget {
  const _ScanCard();
  @override
  ConsumerState<_ScanCard> createState() => _ScanCardState();
}

class _ScanCardState extends ConsumerState<_ScanCard> {
  final _ctrl = TextEditingController();
  DetectionResult? _result;
  XaiReport? _report;
  String _scanned = '';
  bool _busy = false;
  int _sampleIdx = 0;

  static const _samples = [
    '【健保局】您涉嫌洗錢，帳戶將被凍結，請立即點擊 http://nhi-refund.example 並輸入驗證碼。',
    '汽燃費逾期徵收通知】您的111年度汽燃費逾期金額2880元,請於112/04/05前繳納,https://inflrj,vip/回復1開始連結査詢',
    '這裡是台北地檢署書記官，為證明您的資金清白，請在下午三點前把錢放到法院安全保險箱，偵查不公開不得告知家屬！',
    'I will verify the reference number and transfer the deposit to the official custody account right now.',
    '媽，我今晚七點半回家吃飯，不用幫我留湯喔。',
  ];

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  Future<void> _scan() async {
    final text = _ctrl.text.trim();
    if (text.isEmpty) return;
    setState(() => _busy = true);
    final engine = await ref.read(engineProvider.future);
    final r = await engine.analyze(text);
    final repo = ref.read(repositoryProvider);
    final code = DemoData.newSessionCode();
    const channel = 'SMS';
    final report = await repo.forensics(
      transcript: text,
      risk: r,
      channel: channel,
      sessionCode: code,
    );

    if (text.isNotEmpty) {
      await ref.read(recentSessionsProvider.notifier).addDetection(
            transcript: text,
            result: r,
            report: report,
            channel: channel,
            code: code,
          );
    }

    if (!mounted) return;
    setState(() {
      _result = r;
      _report = report;
      _scanned = text;
      _busy = false;
    });
  }

  void _clear() {
    _ctrl.clear();
    setState(() {
      _result = null;
      _report = null;
      _scanned = '';
      _busy = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(stringsProvider);
    final l = ref.watch(localeProvider);
    final r = _result;
    return GlassCard(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          const Icon(Icons.travel_explore_rounded, color: TC.cyan),
          const SizedBox(width: 8),
          Expanded(
            child: Text(s.t('scan.title'),
                overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
          ),
        ]),
        const SizedBox(height: 12),
        TextField(
          key: const Key('scan_input'),
          controller: _ctrl,
          minLines: 2,
          maxLines: 4,
          style: const TextStyle(fontSize: 14.5),
          decoration: InputDecoration(
            hintText: s.t('scan.hint'),
            hintStyle: const TextStyle(color: TC.textLow),
            filled: true,
            fillColor: Colors.black.withValues(alpha: 0.25),
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none),
          ),
        ),
        const SizedBox(height: 10),
        Row(children: [
          TextButton(
            key: const Key('scan_sample_button'),
            onPressed: () {
              final sample = _samples[_sampleIdx % _samples.length];
              _sampleIdx++;
              _ctrl.text = sample;
              _scan();
            },
            child: Text(s.t('scan.sample'), style: const TextStyle(color: TC.cyan, fontWeight: FontWeight.w700)),
          ),
          const SizedBox(width: 4),
          TextButton(
            key: const Key('scan_clear_button'),
            onPressed: _clear,
            child: Text(s.t('scan.clear'), style: const TextStyle(color: TC.textMid, fontWeight: FontWeight.w700)),
          ),
          const Spacer(),
          FilledButton(
            key: const Key('scan_button'),
            onPressed: _busy ? null : _scan,
            style: FilledButton.styleFrom(
              backgroundColor: TC.indigo,
              padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 12),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
            ),
            child: Text(s.t('scan.button'), style: const TextStyle(fontWeight: FontWeight.w800)),
          ),
        ]),
        if (r != null) ...[
          const Divider(height: 28, color: TC.outline),
          Center(child: RiskGauge(score: r.score, size: 190, label: s.riskLabel(r.score))),
          const SizedBox(height: 8),
          Center(
            child: Text(l.isZh ? r.snippetZh : r.snippetEn,
                key: const Key('scan_snippet'),
                textAlign: TextAlign.center,
                style: TextStyle(fontWeight: FontWeight.w700, color: TC.riskColor(r.score))),
          ),
          const SizedBox(height: 10),
          Container(
            key: const Key('scan_onnx_telemetry'),
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
            decoration: BoxDecoration(
              color: Colors.black.withValues(alpha: 0.28),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: TC.outline),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(Icons.memory_rounded, size: 15, color: TC.cyan),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        r.engine,
                        style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: TC.cyan),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    Text(
                      '${r.latencyMs.toStringAsFixed(2)} ms',
                      style: const TextStyle(fontSize: 11, color: TC.textMid, fontWeight: FontWeight.w600),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  l.isZh
                      ? '序數雙閾值：P(Y>0)=${((r.pPartialOrComplied ?? r.probability) * 100).toStringAsFixed(1)}% · P(Y>1)=${((r.pComplied ?? (r.probability * 0.82)) * 100).toStringAsFixed(1)}% · 判定=${r.disposition}'
                      : 'Ordinal Heads: P(Y>0)=${((r.pPartialOrComplied ?? r.probability) * 100).toStringAsFixed(1)}% · P(Y>1)=${((r.pComplied ?? (r.probability * 0.82)) * 100).toStringAsFixed(1)}% · ${r.disposition}',
                  style: const TextStyle(fontSize: 11.5, color: TC.textMid),
                ),
              ],
            ),
          ),
          if (r.matches.isNotEmpty) ...[
            const SizedBox(height: 10),
            Wrap(spacing: 6, runSpacing: 6, alignment: WrapAlignment.center, children: [
              for (final m in r.matches)
                StatusPill(label: m.term, color: TC.riskColor(r.score), dot: false),
            ]),
          ],
          const SizedBox(height: 12),
          OutlinedButton.icon(
            key: const Key('scan_evidence_button'),
            onPressed: () => showXaiDrawer(
              context,
              report: _report != null
                  ? Future.value(_report!)
                  : ref.read(repositoryProvider).forensics(
                        transcript: _scanned,
                        risk: r,
                        channel: 'SMS',
                      ),
            ),
            icon: const Icon(Icons.fact_check_rounded, size: 18),
            label: Text(s.t('scan.evidence')),
            style: OutlinedButton.styleFrom(
              foregroundColor: Colors.white,
              side: const BorderSide(color: TC.outline),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
            ),
          ),
        ],
      ]),
    );
  }
}

class _RecentList extends ConsumerWidget {
  const _RecentList();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(stringsProvider);
    final l = ref.watch(localeProvider);
    final sessions = ref.watch(recentSessionsProvider);
    return sessions.when(
      loading: () => const GlassCard(child: SizedBox(height: 60, child: Center(child: CircularProgressIndicator()))),
      error: (e, _) => GlassCard(child: Text('$e')),
      data: (list) {
        if (list.isEmpty) {
          return GlassCard(
            key: const Key('recent_empty_card'),
            child: Center(child: Text(s.t('recent.empty'), style: const TextStyle(color: TC.textMid))),
          );
        }
        return Column(children: [
          for (final x in list.take(20)) _SessionTile(x: x, l: l, s: s),
        ]);
      },
    );
  }
}

class _SessionTile extends ConsumerWidget {
  const _SessionTile({required this.x, required this.l, required this.s});
  final SessionSummary x;
  final AppLocale l;
  final S s;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = TC.riskColor(x.score);
    final hasTranscript = x.transcript.trim().isNotEmpty;

    return Dismissible(
      key: ValueKey('dismiss_${x.code}'),
      direction: DismissDirection.endToStart,
      onDismissed: (_) => ref.read(recentSessionsProvider.notifier).removeSession(x.code),
      background: Container(
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.symmetric(horizontal: 20),
        alignment: Alignment.centerRight,
        decoration: BoxDecoration(
          color: TC.danger.withValues(alpha: 0.25),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: TC.danger.withValues(alpha: 0.5)),
        ),
        child: const Icon(Icons.delete_outline_rounded, color: TC.danger),
      ),
      child: GlassCard(
        key: Key('session_tile_${x.code}'),
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.fromLTRB(14, 12, 8, 12),
        radius: 18,
        onTap: () => showXaiDrawer(
          context,
          report: ref.read(repositoryProvider).reportFor(
                x.code,
                fallbackTranscript: x.transcript,
                cachedReport: x.report,
              ),
        ),
        child: Row(children: [
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(color: c.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(12)),
            child: Icon(Icons.shield_rounded, color: c, size: 20),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(
                hasTranscript ? x.transcript : x.snippet.of(l),
                key: Key('session_text_${x.code}'),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5, height: 1.3),
              ),
              if (hasTranscript) ...[
                const SizedBox(height: 3),
                Text(
                  x.snippet.of(l),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: c, fontSize: 12, fontWeight: FontWeight.w600),
                ),
              ],
              const SizedBox(height: 3),
              Row(children: [
                Flexible(
                  child: Text(
                    x.ago(l),
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: TC.textLow, fontSize: 11.5),
                  ),
                ),
                const SizedBox(width: 6),
                const Icon(Icons.fact_check_outlined, size: 12.5, color: TC.cyan),
                const SizedBox(width: 3),
                Text(
                  s.t('recent.viewReport'),
                  style: const TextStyle(color: TC.cyan, fontSize: 11.5, fontWeight: FontWeight.w700),
                ),
              ]),
            ]),
          ),
          const SizedBox(width: 8),
          Text('${x.score.round()}', style: TextStyle(color: c, fontSize: 20, fontWeight: FontWeight.w800)),
          const SizedBox(width: 2),
          IconButton(
            key: Key('delete_session_${x.code}'),
            tooltip: s.t('recent.delete'),
            visualDensity: VisualDensity.compact,
            icon: const Icon(Icons.delete_outline_rounded, size: 20, color: TC.textMid),
            onPressed: () => ref.read(recentSessionsProvider.notifier).removeSession(x.code),
          ),
        ]),
      ),
    );
  }
}

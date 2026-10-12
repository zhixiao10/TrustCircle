import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/data/demo_data.dart';
import '../../../core/data/trustcircle_repository.dart';
import '../../../core/localization/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/glass.dart';
import '../../xai_drawer/presentation/multi_agent_xai_bottom_sheet.dart';
import '../models/family_models.dart';
import '../providers/family_shield_provider.dart';

/// Family Shield widget of the Defense Hub (Screen 2).
class FamilyShieldDashboardView extends ConsumerWidget {
  const FamilyShieldDashboardView({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(stringsProvider);
    final l = ref.watch(localeProvider);
    final fam = ref.watch(familyProvider);

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(4, 0, 4, 10),
        child: Row(children: [
          const Text('👨‍👩‍👧', style: TextStyle(fontSize: 20)),
          const SizedBox(width: 8),
          Expanded(
            child: Text(s.t('family.title'),
                overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
          ),
          if (fam.value?.demo == true)
            Flexible(child: StatusPill(label: s.t('family.offlineNote'), color: TC.textMid, dot: false)),
        ]),
      ),
      fam.when(
        loading: () => const GlassCard(child: SizedBox(height: 90, child: Center(child: CircularProgressIndicator()))),
        error: (e, _) => GlassCard(child: Text('$e')),
        data: (d) => Column(children: [
          for (final m in d.members) _MemberCard(member: m, locale: l, s: s),
        ]),
      ),
    ]);
  }
}

class _MemberCard extends ConsumerWidget {
  const _MemberCard({required this.member, required this.locale, required this.s});
  final FamilyMember member;
  final AppLocale locale;
  final S s;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final danger = member.isDanger;
    final color = danger ? TC.danger : TC.safe;
    return GlassCard(
      key: Key('member_${member.relationship}'),
      margin: const EdgeInsets.only(bottom: 12),
      borderColor: color.withValues(alpha: danger ? 0.7 : 0.25),
      glow: danger ? TC.danger : null,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Container(
            width: 50,
            height: 50,
            alignment: Alignment.center,
            decoration: BoxDecoration(color: color.withValues(alpha: 0.14), shape: BoxShape.circle),
            child: Text(member.emoji, style: const TextStyle(fontSize: 26)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(member.displayName.of(locale), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
              const SizedBox(height: 4),
              Row(children: [
                PulseDot(color: color, size: 7),
                Flexible(
                  child: Text(
                    danger ? '🔴 ${s.t('family.danger')}' : '🟢 ${s.t('family.safe')}',
                    style: TextStyle(color: color, fontWeight: FontWeight.w700, fontSize: 13),
                  ),
                ),
              ]),
            ]),
          ),
        ]),
        if (danger && member.lastEventSnippet != null) ...[
          const SizedBox(height: 10),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: TC.danger.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(12)),
            child: Text(member.lastEventSnippet!.of(locale), style: const TextStyle(color: Color(0xFFFF8A9E), fontSize: 13)),
          ),
        ],
        if (danger) ...[
          const SizedBox(height: 12),
          Row(children: [
            Expanded(
              child: FilledButton.icon(
                key: Key('call_${member.relationship}'),
                onPressed: () async {
                  try {
                    await launchUrl(Uri(scheme: 'tel', path: member.phone));
                  } catch (_) {}
                },
                icon: const Icon(Icons.call_rounded, size: 18),
                label: Text('📞 ${s.t('family.call', {'name': member.shortName.of(locale)})}',
                    overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                style: FilledButton.styleFrom(
                  backgroundColor: TC.danger,
                  padding: const EdgeInsets.symmetric(vertical: 13),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: OutlinedButton(
                key: Key('report_${member.relationship}'),
                onPressed: () => showXaiDrawer(
                  context,
                  report: ref.read(repositoryProvider).reportFor(
                        member.lastEventCode ?? DemoData.dadSessionCode,
                        fallbackTranscript: DemoData.dadScamTranscript,
                      ),
                ),
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white,
                  side: const BorderSide(color: TC.outline),
                  padding: const EdgeInsets.symmetric(vertical: 13),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                ),
                child: Text('📢 ${s.t('family.report')}',
                    overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
              ),
            ),
          ]),
        ],
      ]),
    );
  }
}

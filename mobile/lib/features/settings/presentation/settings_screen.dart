import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/app_constants.dart';
import '../../../core/data/trustcircle_repository.dart';
import '../../../core/localization/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/glass.dart';
import '../../overlay_hud/service/overlay_controller.dart';
import '../providers/settings_provider.dart';

/// Screen 5: Settings & On-Device Privacy.
class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});
  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  late final TextEditingController _url = TextEditingController(text: ref.read(settingsProvider).backendUrl);
  String _modelMsg = '';
  bool _checking = false;
  bool? _serverOk;
  bool _overlayGranted = false;

  @override
  void initState() {
    super.initState();
    OverlayController.isPermissionGranted().then((v) {
      if (mounted) setState(() => _overlayGranted = v);
    });
  }

  @override
  void dispose() {
    _url.dispose();
    super.dispose();
  }

  Future<void> _checkModel(S s) async {
    setState(() {
      _checking = true;
      _modelMsg = s.t('settings.model.checking');
    });
    await Future<void>.delayed(const Duration(milliseconds: 1200));
    if (mounted) {
      setState(() {
        _checking = false;
        _modelMsg = s.t('settings.model.upToDate');
      });
    }
  }

  Future<void> _testServer() async {
    final url = _url.text.trim();
    ref.read(settingsProvider.notifier).update((st) => st.copyWith(backendUrl: url));
    setState(() => _serverOk = null);
    await Future<void>.delayed(const Duration(milliseconds: 50));
    final ok = await ref.read(repositoryProvider).isOnline();
    if (mounted) setState(() => _serverOk = ok);
    ref.invalidate(backendOnlineProvider);
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(stringsProvider);
    final locale = ref.watch(localeProvider);
    final st = ref.watch(settingsProvider);
    final ctl = ref.read(settingsProvider.notifier);
    final engine = ref.watch(engineProvider);

    Widget section(String title, List<Widget> children) => Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: GlassCard(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15.5, color: TC.cyan)),
              const SizedBox(height: 6),
              ...children,
            ]),
          ),
        );

    Widget toggle(String label, bool value, ValueChanged<bool> onChanged, {String? sub, String? key}) => SwitchListTile.adaptive(
          key: key == null ? null : Key(key),
          contentPadding: EdgeInsets.zero,
          value: value,
          onChanged: onChanged,
          title: Text(label, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14.5)),
          subtitle: sub == null ? null : Text(sub, style: const TextStyle(color: TC.textLow, fontSize: 12)),
        );

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
      children: [
        Text(s.t('settings.title'), style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
        const SizedBox(height: 14),
        section(s.t('settings.language'), [
          Text(s.t('settings.language.sub'), style: const TextStyle(color: TC.textLow, fontSize: 12.5)),
          const SizedBox(height: 10),
          SizedBox(
            width: double.infinity,
            child: SegmentedButton<AppLocale>(
              key: const Key('settings_locale'),
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: AppLocale.zhTW, label: Text('繁體中文 (臺灣)')),
                ButtonSegment(value: AppLocale.enUS, label: Text('English (US)')),
              ],
              selected: {locale},
              onSelectionChanged: (v) {
                ref.read(localeProvider.notifier).set(v.first);
                unawaited(ref.read(repositoryProvider).syncLanguage(v.first.code));
              },
              style: SegmentedButton.styleFrom(
                selectedBackgroundColor: TC.indigo,
                selectedForegroundColor: Colors.white,
                foregroundColor: TC.textMid,
                side: const BorderSide(color: TC.outline),
              ),
            ),
          ),
          const SizedBox(height: 10),
        ]),
        section(s.t('settings.model'), [
          Row(children: [
            const Icon(Icons.memory_rounded, color: TC.indigo),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(s.t('settings.model.version'), style: const TextStyle(fontWeight: FontWeight.w700)),
                Text(
                  engine.when(
                    data: (e) => e.name,
                    loading: () => s.t('common.loading'),
                    error: (e, _) => '$e',
                  ),
                  style: const TextStyle(color: TC.textLow, fontSize: 12),
                ),
              ]),
            ),
            TextButton(
              key: const Key('check_model_update'),
              onPressed: _checking ? null : () => _checkModel(s),
              child: Text(s.t('settings.model.check'), style: const TextStyle(color: TC.cyan, fontWeight: FontWeight.w700)),
            ),
          ]),
          if (_modelMsg.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(_modelMsg, key: const Key('model_msg'), style: const TextStyle(color: TC.safe, fontSize: 12.5)),
            ),
          toggle(s.t('settings.model.autoUpdate'), st.autoUpdateModel, (v) => ctl.update((x) => x.copyWith(autoUpdateModel: v))),
        ]),
        section(s.t('settings.sensors'), [
          toggle(s.t('settings.sensor.call'), st.callDetection, (v) => ctl.update((x) => x.copyWith(callDetection: v))),
          toggle(s.t('settings.sensor.mic'), st.speechToText, (v) => ctl.update((x) => x.copyWith(speechToText: v))),
          toggle(s.t('settings.sensor.sms'), st.smsScan, (v) => ctl.update((x) => x.copyWith(smsScan: v))),
          toggle(s.t('settings.sensor.link'), st.linkCheck, (v) => ctl.update((x) => x.copyWith(linkCheck: v))),
        ]),
        section(s.t('settings.privacy'), [
          toggle(s.t('settings.federated'), st.federated, (v) => ctl.update((x) => x.copyWith(federated: v)),
              sub: s.t('settings.federated.sub'), key: 'toggle_federated'),
          toggle(s.t('settings.telemetry'), st.telemetry, (v) => ctl.update((x) => x.copyWith(telemetry: v))),
        ]),
        section(s.t('settings.permissions'), [
          Row(children: [
            const Icon(Icons.layers_rounded, color: TC.warning),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(s.t('settings.overlay'), style: const TextStyle(fontWeight: FontWeight.w700)),
                Text(OverlayController.supported ? s.t('settings.overlay.sub') : s.t('settings.overlay.na'),
                    style: const TextStyle(color: TC.textLow, fontSize: 12)),
              ]),
            ),
            if (OverlayController.supported)
              _overlayGranted
                  ? StatusPill(label: s.t('settings.overlay.granted'), color: TC.safe)
                  : TextButton(
                      onPressed: () async {
                        await OverlayController.requestOverlayPermission();
                        final g = await OverlayController.isPermissionGranted();
                        if (mounted) setState(() => _overlayGranted = g);
                      },
                      child: Text(s.t('settings.overlay.request'), style: const TextStyle(color: TC.cyan)),
                    ),
          ]),
          toggle(s.t('settings.notifications'), st.notifications,
              (v) => ctl.update((x) => x.copyWith(notifications: v))),
        ]),
        section(s.t('settings.server'), [
          toggle(s.t('settings.server.use'), st.useBackend, (v) => ctl.update((x) => x.copyWith(useBackend: v)),
              key: 'toggle_backend'),
          TextField(
            key: const Key('server_url'),
            controller: _url,
            enabled: st.useBackend,
            style: const TextStyle(fontFamily: 'monospace', fontSize: 13.5),
            decoration: InputDecoration(
              labelText: s.t('settings.server.url'),
              filled: true,
              fillColor: Colors.black.withValues(alpha: 0.25),
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none),
            ),
          ),
          const SizedBox(height: 10),
          Row(children: [
            FilledButton(
              key: const Key('test_server'),
              onPressed: st.useBackend ? _testServer : null,
              style: FilledButton.styleFrom(backgroundColor: TC.indigo, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12))),
              child: Text(s.t('settings.server.test')),
            ),
            const SizedBox(width: 12),
            if (_serverOk != null)
              Expanded(
                child: Text(_serverOk! ? '✅ ${s.t('settings.server.ok')}' : '⚠️ ${s.t('settings.server.fail')}',
                    key: const Key('server_status'),
                    style: TextStyle(color: _serverOk! ? TC.safe : TC.warning, fontSize: 13, fontWeight: FontWeight.w600)),
              ),
          ]),
          const SizedBox(height: 10),
        ]),
        section(s.t('settings.about'), [
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Text(
              'TrustCircle v${AppConstants.version}\nUnified Multi-Agent AI System for Real-Time Omnichannel Scam Detection',
              style: const TextStyle(color: TC.textMid, fontSize: 13, height: 1.4),
            ),
          ),
        ]),
      ],
    );
  }
}

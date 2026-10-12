import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/constants/app_constants.dart';

class SettingsState {
  const SettingsState({
    required this.backendUrl,
    this.useBackend = true,
    this.autoUpdateModel = true,
    this.callDetection = true,
    this.speechToText = true,
    this.smsScan = true,
    this.linkCheck = true,
    this.federated = true,
    this.telemetry = false,
    this.notifications = true,
  });

  final String backendUrl;
  final bool useBackend;
  final bool autoUpdateModel;
  final bool callDetection;
  final bool speechToText;
  final bool smsScan;
  final bool linkCheck;
  final bool federated;
  final bool telemetry;
  final bool notifications;

  SettingsState copyWith({
    String? backendUrl,
    bool? useBackend,
    bool? autoUpdateModel,
    bool? callDetection,
    bool? speechToText,
    bool? smsScan,
    bool? linkCheck,
    bool? federated,
    bool? telemetry,
    bool? notifications,
  }) =>
      SettingsState(
        backendUrl: backendUrl ?? this.backendUrl,
        useBackend: useBackend ?? this.useBackend,
        autoUpdateModel: autoUpdateModel ?? this.autoUpdateModel,
        callDetection: callDetection ?? this.callDetection,
        speechToText: speechToText ?? this.speechToText,
        smsScan: smsScan ?? this.smsScan,
        linkCheck: linkCheck ?? this.linkCheck,
        federated: federated ?? this.federated,
        telemetry: telemetry ?? this.telemetry,
        notifications: notifications ?? this.notifications,
      );
}

class SettingsNotifier extends Notifier<SettingsState> {
  @override
  SettingsState build() {
    _load();
    return SettingsState(backendUrl: AppConstants.defaultBackendUrl);
  }

  Future<void> _load() async {
    try {
      final p = await SharedPreferences.getInstance();
      state = SettingsState(
        backendUrl: p.getString('backendUrl') ?? AppConstants.defaultBackendUrl,
        useBackend: p.getBool('useBackend') ?? true,
        autoUpdateModel: p.getBool('autoUpdateModel') ?? true,
        callDetection: p.getBool('callDetection') ?? true,
        speechToText: p.getBool('speechToText') ?? true,
        smsScan: p.getBool('smsScan') ?? true,
        linkCheck: p.getBool('linkCheck') ?? true,
        federated: p.getBool('federated') ?? true,
        telemetry: p.getBool('telemetry') ?? false,
        notifications: p.getBool('notifications') ?? true,
      );
    } catch (e) {
      debugPrint('settings load failed: $e');
    }
  }

  Future<void> _save() async {
    try {
      final p = await SharedPreferences.getInstance();
      final s = state;
      await p.setString('backendUrl', s.backendUrl);
      await p.setBool('useBackend', s.useBackend);
      await p.setBool('autoUpdateModel', s.autoUpdateModel);
      await p.setBool('callDetection', s.callDetection);
      await p.setBool('speechToText', s.speechToText);
      await p.setBool('smsScan', s.smsScan);
      await p.setBool('linkCheck', s.linkCheck);
      await p.setBool('federated', s.federated);
      await p.setBool('telemetry', s.telemetry);
      await p.setBool('notifications', s.notifications);
    } catch (e) {
      debugPrint('settings save failed: $e');
    }
  }

  void update(SettingsState Function(SettingsState) f) {
    state = f(state);
    _save();
  }
}

final settingsProvider = NotifierProvider<SettingsNotifier, SettingsState>(SettingsNotifier.new);

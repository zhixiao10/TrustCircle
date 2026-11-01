import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/app_constants.dart';
import '../../../core/data/trustcircle_repository.dart';
import '../../../core/localization/app_strings.dart';
import '../../../core/network/web_socket_manager.dart';
import '../../../core/notifications/notification_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../call_screening/service/call_detection_service.dart';
import '../../family_shield/providers/family_shield_provider.dart';
import '../../on_device_ai/models/detection_result.dart';
import '../../overlay_hud/service/overlay_controller.dart';
import '../../settings/providers/settings_provider.dart';
import '../../xai_drawer/models/xai_report_model.dart';
import '../data/scenarios.dart';

class LiveShieldState {
  const LiveShieldState({
    required this.scenario,
    this.running = false,
    this.finished = false,
    this.shown = const [],
    this.result = DetectionResult.empty,
    this.hudVisible = false,
    this.blocked = false,
    this.reportFuture,
    this.cloudConnected = false,
    this.elapsed = 0,
    this.history = const [],
    this.bufferRecording = false,
    this.suspiciousToast = false,
  });

  final CallScenario scenario;
  final bool running;
  final bool finished;
  final List<ScriptLine> shown;
  final DetectionResult result;
  final bool hudVisible;
  final bool blocked;
  final Future<XaiReport>? reportFuture;
  final bool cloudConnected;
  final int elapsed;
  final List<double> history;
  final bool bufferRecording;
  final bool suspiciousToast;

  LiveShieldState copyWith({
    CallScenario? scenario,
    bool? running,
    bool? finished,
    List<ScriptLine>? shown,
    DetectionResult? result,
    bool? hudVisible,
    bool? blocked,
    Future<XaiReport>? reportFuture,
    bool clearReport = false,
    bool? cloudConnected,
    int? elapsed,
    List<double>? history,
    bool? bufferRecording,
    bool? suspiciousToast,
  }) =>
      LiveShieldState(
        scenario: scenario ?? this.scenario,
        running: running ?? this.running,
        finished: finished ?? this.finished,
        shown: shown ?? this.shown,
        result: result ?? this.result,
        hudVisible: hudVisible ?? this.hudVisible,
        blocked: blocked ?? this.blocked,
        reportFuture: clearReport ? null : (reportFuture ?? this.reportFuture),
        cloudConnected: cloudConnected ?? this.cloudConnected,
        elapsed: elapsed ?? this.elapsed,
        history: history ?? this.history,
        bufferRecording: bufferRecording ?? this.bufferRecording,
        suspiciousToast: suspiciousToast ?? this.suspiciousToast,
      );
}

/// Drives the simulated call: streams captions, scores the cumulative caller transcript
/// on-device after every line and triggers the risk-matrix actions (spec Section II).
class LiveShieldController extends Notifier<LiveShieldState> {
  Timer? _timer;
  Timer? _clock;
  WebSocketManager? _ws;
  StreamSubscription? _wsSub;
  Completer<XaiReport>? _wsReport;
  String _sessionCode = DemoDataCode.next();
  int _cursor = 0;

  @override
  LiveShieldState build() {
    ref.onDispose(_cleanup);
    return LiveShieldState(scenario: kScenarios.first);
  }

  void _cleanup() {
    _timer?.cancel();
    _clock?.cancel();
    _closeCloud();
  }

  void selectScenario(CallScenario sc) {
    _stopTimers();
    _closeCloud();
    OverlayController.closeOverlay();
    state = LiveShieldState(scenario: sc);
    _cursor = 0;
  }

  Future<void> start() async {
    if (state.running) return;
    _stopTimers();
    _closeCloud();
    final sc = state.scenario;
    _cursor = 0;
    _sessionCode = DemoDataCode.next();
    state = LiveShieldState(scenario: sc, running: true);

    // Optional cloud channel (never blocks the on-device fast path).
    unawaited(_connectCloud());

    _clock = Timer.periodic(const Duration(seconds: 1), (_) {
      state = state.copyWith(elapsed: state.elapsed + 1);
    });
    await _tick();
    _timer = Timer.periodic(const Duration(milliseconds: 2600), (_) => _tick());
  }

  Future<void> _connectCloud() async {
    final settings = ref.read(settingsProvider);
    if (!settings.useBackend) return;
    final ws = WebSocketManager(settings.backendUrl);
    final ok = await ws.connect();
    if (!state.running && !state.hudVisible) {
      await ws.dispose();
      return;
    }
    _ws = ws;
    if (!ok) return;
    _wsSub = ws.messages.listen((m) {
      if (m['type'] == 'XAI_REPORT' && m['data'] is Map) {
        final data = (m['data'] as Map).cast<String, dynamic>();
        final c = _wsReport;
        if (c != null && !c.isCompleted) c.complete(XaiReport.fromJson(data));
      }
    });
    state = state.copyWith(cloudConnected: true);
  }

  Future<void> _tick() async {
    final lines = state.scenario.lines;
    if (_cursor >= lines.length) {
      _stopTimers();
      state = state.copyWith(running: false, finished: true);
      return;
    }
    final line = lines[_cursor++];
    final shown = [...state.shown, line];
    final callerText = shown.where((l) => !l.fromUser).map((l) => l.zh).join(' ');
    final engine = await ref.read(engineProvider.future);
    final prev = state.result;
    final result = line.fromUser ? prev : await engine.analyze(callerText);

    if (!line.fromUser) {
      _ws?.send({
        'transcript': line.zh,
        'user_id': AppConstants.guardianId,
        'channel': 'VOICE_CALL',
        'session_code': _sessionCode,
      });
    }

    var next = state.copyWith(
      shown: shown,
      result: result,
      history: line.fromUser ? state.history : [...state.history, result.score],
    );

    // ---- risk matrix actions
    if (result.isSuspicious && !next.bufferRecording && !result.isDanger) {
      next = next.copyWith(bufferRecording: true, suspiciousToast: true);
      Future.delayed(const Duration(seconds: 4), () {
        if (ref.mounted) state = state.copyWith(suspiciousToast: false);
      });
    }
    if (result.isDanger && !prev.isDanger) {
      next = next.copyWith(hudVisible: true, bufferRecording: true, suspiciousToast: false);
      state = next;
      _onDanger(result, callerText);
      return;
    }
    state = next;
  }

  void _onDanger(DetectionResult result, String callerText) {
    HapticFeedback.heavyImpact();
    final locale = ref.read(localeProvider);
    OverlayController.showThreatOverlay(
      riskScore: result.score,
      reasonZh: result.reasonZh,
      reasonEn: result.reasonEn,
      localeCode: locale.code,
    );
    ref.read(notificationServiceProvider).show(
          locale.isZh ? '🔴 偵測到高風險詐騙來電' : '🔴 High-risk scam call detected',
          locale.isZh ? result.snippetZh : result.snippetEn,
          color: TC.danger,
        );
    state = state.copyWith(reportFuture: _buildReport(result, callerText));
  }

  Future<XaiReport> _buildReport(DetectionResult result, String callerText) async {
    final repo = ref.read(repositoryProvider);
    XaiReport? report;
    if (_ws != null && _ws!.isConnected) {
      _wsReport = Completer<XaiReport>();
      try {
        report = await _wsReport!.future.timeout(const Duration(seconds: 7));
      } catch (_) {
        // fall through to REST / local
      }
    }
    report ??= await repo.forensics(transcript: callerText, risk: result, sessionCode: _sessionCode);
    if (callerText.trim().isNotEmpty && ref.mounted) {
      await ref.read(recentSessionsProvider.notifier).addDetection(
            transcript: callerText,
            result: result,
            report: report,
            channel: 'VOICE_CALL',
            code: _sessionCode,
          );
    }
    return report;
  }

  /// Opens the evidence drawer's report (computing it on demand if needed).
  Future<XaiReport> evidence() {
    return state.reportFuture ??
        ref.read(repositoryProvider).forensics(
              transcript: state.shown.where((l) => !l.fromUser).map((l) => l.zh).join(' '),
              risk: state.result,
              sessionCode: _sessionCode,
            );
  }

  Future<void> hangUpAndBlock() async {
    _stopTimers();
    state = state.copyWith(running: false, finished: true, hudVisible: false, blocked: true);
    await CallDetectionService.endCall();
    await CallDetectionService.blockNumber(state.scenario.number);
    await OverlayController.closeOverlay();
  }

  void stop() {
    _stopTimers();
    OverlayController.closeOverlay();
    state = state.copyWith(running: false, finished: true, hudVisible: false);
  }

  void reset() {
    _stopTimers();
    _closeCloud();
    OverlayController.closeOverlay();
    _cursor = 0;
    state = LiveShieldState(scenario: state.scenario);
  }

  void _stopTimers() {
    _timer?.cancel();
    _timer = null;
    _clock?.cancel();
    _clock = null;
  }

  void _closeCloud() {
    _wsSub?.cancel();
    _wsSub = null;
    _ws?.dispose();
    _ws = null;
    _wsReport = null;
  }
}

class DemoDataCode {
  static String next() {
    final n = DateTime.now();
    return 'TC-${n.year}${n.month.toString().padLeft(2, '0')}${n.day.toString().padLeft(2, '0')}-${1000 + n.millisecond % 9000}';
  }
}

final liveShieldProvider = NotifierProvider<LiveShieldController, LiveShieldState>(LiveShieldController.new);

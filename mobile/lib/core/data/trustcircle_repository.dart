import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/family_shield/models/family_models.dart';
import '../../features/on_device_ai/engine/trustnet_engine.dart';
import '../../features/on_device_ai/models/detection_result.dart';
import '../../features/settings/providers/settings_provider.dart';
import '../../features/xai_drawer/models/local_forensics.dart';
import '../../features/xai_drawer/models/xai_report_model.dart';
import '../constants/app_constants.dart';
import '../network/api_client.dart';
import 'demo_data.dart';

/// Gateway to cloud services with graceful offline fallbacks:
/// every method first tries the FastAPI backend and falls back to on-device/demo data.
class TrustCircleRepository {
  TrustCircleRepository(this._api);
  final ApiClient? _api; // null => backend disabled in settings

  bool get backendEnabled => _api != null;
  String? get baseUrl => _api?.baseUrl;

  Future<T> _try<T>(Future<T> Function(ApiClient) call, T Function() fallback) async {
    final api = _api;
    if (api == null) return fallback();
    try {
      return await call(api);
    } catch (e) {
      debugPrint('[Repo] backend call failed: $e');
      return fallback();
    }
  }

  Future<bool> isOnline() async => await _api?.health() ?? false;

  Future<({List<FamilyMember> members, bool demo})> family() async {
    final api = _api;
    if (api != null) {
      try {
        final raw = await api.family(AppConstants.guardianId);
        return (members: raw.map((e) => FamilyMember.fromJson((e as Map).cast<String, dynamic>())).toList(), demo: false);
      } catch (e) {
        debugPrint('[Repo] family fallback: $e');
      }
    }
    return (members: DemoData.family(), demo: true);
  }

  Future<Metrics24h> metrics() => _try(
        (a) async => Metrics24h.fromJson(await a.metrics(AppConstants.guardianId)),
        () => DemoData.metrics,
      );

  Future<List<SessionSummary>> sessions() => _try(
        (a) async => (await a.sessions(AppConstants.guardianId))
            .map((e) => SessionSummary.fromJson((e as Map).cast<String, dynamic>()))
            .toList(),
        DemoData.sessions,
      );

  Future<void> deleteSession(String code) => _try((a) => a.deleteSession(code), () {});

  Future<void> clearSessions() => _try((a) => a.clearSessions(AppConstants.guardianId), () {});

  /// Builds a local multi-agent forensic report synchronously from [transcript] and [risk].
  XaiReport buildLocalReport(String transcript, DetectionResult risk, {String? sessionCode}) {
    final heuristic = HeuristicTrustNetEngine();
    final r = LocalForensics.build(transcript, risk, analyzeSentence: heuristic.explain);
    if (sessionCode == null) return r;
    return XaiReport(
      engine: r.engine,
      clcaStatus: r.clcaStatus,
      clcaTarget: r.clcaTarget,
      clcaTerms: r.clcaTerms,
      fflaStatus: r.fflaStatus,
      fflaActions: r.fflaActions,
      fflaAccount: r.fflaAccount,
      sebaStatus: r.sebaStatus,
      sebaTactics: r.sebaTactics,
      tilaUrgency: r.tilaUrgency,
      tilaTone: r.tilaTone,
      tilaAcoustic: r.tilaAcoustic,
      tilaCoercion: r.tilaCoercion,
      tilaMarkers: r.tilaMarkers,
      timeline: r.timeline,
      mitigation: r.mitigation,
      sessionCode: sessionCode,
      score: r.score,
    );
  }

  /// Loads the stored forensic report for a session, or builds one locally.
  Future<XaiReport> reportFor(
    String code, {
    String? fallbackTranscript,
    DetectionResult? fallbackRisk,
    XaiReport? cachedReport,
  }) async {
    if (cachedReport != null) return cachedReport;
    XaiReport local() {
      final transcript = (fallbackTranscript != null && fallbackTranscript.isNotEmpty)
          ? fallbackTranscript
          : DemoData.dadScamTranscript;
      final heuristic = HeuristicTrustNetEngine();
      return buildLocalReport(
        transcript,
        fallbackRisk ?? heuristic.explain(transcript),
        sessionCode: code,
      );
    }

    return _try((a) async => XaiReport.fromJson(await a.report(code)), local);
  }

  /// Persists a detection and runs the multi-agent XAI pass (Llama-3-Taiwan-70B / rule-based).
  Future<XaiReport> forensics({
    required String transcript,
    required DetectionResult risk,
    String channel = 'VOICE_CALL',
    String? sessionCode,
  }) async {
    XaiReport local() => buildLocalReport(transcript, risk, sessionCode: sessionCode);
    return _try((a) async {
      final saved = await a.analyze(
        transcript: transcript,
        channel: channel,
        userId: AppConstants.guardianId,
        sessionCode: sessionCode,
      );
      final code = saved['session_code'] as String;
      return XaiReport.fromJson(await a.forensics(code, transcript));
    }, local);
  }

  // ---- Scambaiting -------------------------------------------------------------------
  Future<({String code, Bi opening})> scambaitStart({String? caller}) async {
    final fallback = (code: DemoData.newSessionCode(), opening: DemoData.adaptiveStallReply(0));
    return _try((a) async {
      final r = await a.scambaitStart(AppConstants.guardianId, caller: caller);
      return (code: r['session_code'] as String, opening: Bi.fromJson(r['opening']));
    }, () => fallback);
  }

  Future<({Bi reply, ScambaitIntel intel})> scambaitTurn(
      String code, String text, int elapsed, ScambaitIntel current) async {
    ({Bi reply, ScambaitIntel intel}) local() {
      final bank = RegExp(
              r'(臺灣|台灣|第一|華南|彰化|兆豐|合作金庫|土地|玉山|台新|富邦|國泰世華|中國信託|永豐|聯邦|元大)(商業)?(銀行)?|中華郵政|郵局|Bank of [A-Za-z]+')
          .firstMatch(text)
          ?.group(0);
      final acct = RegExp(r'(?:\(\d{3}\)\s*)?\d{4}(?:-\d{3,5}){1,4}').firstMatch(text)?.group(0);
      final url = RegExp(r'https?://[^\s，。]+').firstMatch(text)?.group(0);
      final turns = current.turns + 1;
      final mergedBank = bank ?? current.bank;
      final mergedAcct = acct ?? current.account;
      final mergedUrl = url ?? current.url;
      return (
        reply: DemoData.adaptiveStallReply(
          turns,
          scammerText: text,
          bank: mergedBank,
          account: mergedAcct,
          url: mergedUrl,
        ),
        intel: current.copyWith(
          turns: turns,
          stalledSeconds: current.stalledSeconds + elapsed,
          bank: mergedBank,
          account: mergedAcct,
          url: mergedUrl,
        ),
      );
    }

    return _try((a) async {
      final r = await a.scambaitTurn(code, text, elapsed);
      return (reply: Bi.fromJson(r['ai_reply']), intel: ScambaitIntel.fromJson((r['intel'] as Map).cast<String, dynamic>()));
    }, local);
  }

  Future<void> report165(String code) => _try((a) async {
        await a.report165(code);
      }, () {});

  Future<void> syncLanguage(String code) => _try((a) => a.setLanguage(AppConstants.guardianId, code), () {});
}

final apiClientProvider = Provider<ApiClient?>((ref) {
  final s = ref.watch(settingsProvider);
  return s.useBackend ? ApiClient(s.backendUrl) : null;
});

final repositoryProvider = Provider<TrustCircleRepository>(
    (ref) => TrustCircleRepository(ref.watch(apiClientProvider)));

/// Loads the best on-device engine once.
final engineProvider = FutureProvider<TrustNetEngine>((ref) async {
  final engine = await createTrustNetEngine();
  ref.onDispose(engine.dispose);
  return engine;
});

final backendOnlineProvider =
    FutureProvider<bool>((ref) => ref.watch(repositoryProvider).isOnline());

import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/data/demo_data.dart';
import '../../../core/data/trustcircle_repository.dart';
import '../../on_device_ai/engine/trustnet_engine.dart';
import '../../on_device_ai/models/detection_result.dart';
import '../../xai_drawer/models/xai_report_model.dart';
import '../models/family_models.dart';

final familyProvider = FutureProvider<({List<FamilyMember> members, bool demo})>(
    (ref) => ref.watch(repositoryProvider).family());

/// Infers whether a scanned text is more likely a voice call transcript or an SMS.
String inferDetectionChannel(String text) {
  final hasSmsCues = RegExp(
    r'^\s*【|】|https?://|[a-z0-9]{3,}\s*[,，．.]\s*(?:vip|top|xyz|icu|cc|tw|com)|回[覆復]\s*[0-9a-zA-Z]|驗證碼|簡訊',
    caseSensitive: false,
  ).hasMatch(text);
  if (hasSmsCues) return 'SMS';
  final hasVoiceCues = RegExp(
    r'喂|這裡是|我是.*(?:檢察官|書記官|警官|專員|科長|主任)|不要掛|不准掛|聽懂|電話|通話|回家吃飯|\b(?:I will|right now|speaking|call)\b',
    caseSensitive: false,
  ).hasMatch(text);
  return hasVoiceCues ? 'VOICE_CALL' : 'SMS';
}

class RecentSessionsNotifier extends AsyncNotifier<List<SessionSummary>> {
  static const _prefKey = 'recent_detection_sessions_v1';

  @override
  Future<List<SessionSummary>> build() async {
    return _loadSaved();
  }

  Future<List<SessionSummary>> _loadSaved() async {
    final repo = ref.read(repositoryProvider);
    final heuristic = HeuristicTrustNetEngine();
    final loaded = <SessionSummary>[];
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_prefKey);
      if (raw != null && raw.isNotEmpty) {
        final decoded = jsonDecode(raw);
        if (decoded is List) {
          for (final item in decoded) {
            if (item is Map) {
              final s = SessionSummary.fromJson(item.cast<String, dynamic>());
              if (s.transcript.trim().isNotEmpty) {
                final risk = heuristic.explain(s.transcript);
                final rep = repo.buildLocalReport(s.transcript, risk, sessionCode: s.code);
                loaded.add(s.copyWith(report: rep));
              } else {
                loaded.add(s);
              }
            }
          }
        }
      }
    } catch (e) {
      debugPrint('[RecentSessions] load failed: $e');
    }
    return loaded;
  }

  Future<void> _save(List<SessionSummary> list) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final encoded = jsonEncode(list.map((e) => e.toJson()).toList());
      await prefs.setString(_prefKey, encoded);
    } catch (e) {
      debugPrint('[RecentSessions] save failed: $e');
    }
  }

  /// Adds a scanned detection (when both text and forensic report exist) to the top of recent detections.
  Future<SessionSummary?> addDetection({
    required String transcript,
    required DetectionResult result,
    required XaiReport report,
    String? channel,
    String? code,
  }) async {
    final trimmed = transcript.trim();
    if (trimmed.isEmpty) return null;

    final sessionCode = code ?? report.sessionCode ?? DemoData.newSessionCode();
    final resolvedChannel = channel ?? inferDetectionChannel(trimmed);
    final entry = SessionSummary(
      code: sessionCode,
      channel: resolvedChannel,
      score: result.score,
      snippet: Bi(result.snippetZh, result.snippetEn),
      intercepted: result.score >= RiskThresholds.suspicious,
      createdAt: DateTime.now(),
      transcript: trimmed,
      report: report,
    );

    final current = state.value ?? await _loadSaved();
    final updated = <SessionSummary>[
      entry,
      for (final existing in current)
        if (existing.code != sessionCode && existing.transcript != trimmed) existing,
    ];
    state = AsyncData(updated);
    await _save(updated);
    return entry;
  }

  /// Removes a single session by [code].
  Future<void> removeSession(String code) async {
    final current = state.value ?? const <SessionSummary>[];
    final updated = current.where((s) => s.code != code).toList();
    state = AsyncData(updated);
    await _save(updated);
    await ref.read(repositoryProvider).deleteSession(code);
  }

  /// Clears all recent detection sessions.
  Future<void> clearAll() async {
    state = const AsyncData(<SessionSummary>[]);
    await _save(const <SessionSummary>[]);
    await ref.read(repositoryProvider).clearSessions();
  }
}

final recentSessionsProvider =
    AsyncNotifierProvider<RecentSessionsNotifier, List<SessionSummary>>(RecentSessionsNotifier.new);

final metricsProvider = FutureProvider<Metrics24h>((ref) async {
  final sessions = await ref.watch(recentSessionsProvider.future);
  final cutoff = DateTime.now().subtract(const Duration(hours: 24));
  var voice = 0;
  var sms = 0;
  for (final s in sessions) {
    if (s.intercepted && s.createdAt.isAfter(cutoff)) {
      if (s.channel == 'VOICE_CALL') {
        voice++;
      } else {
        sms++;
      }
    }
  }
  return Metrics24h(
    total: voice + sms,
    byChannel: {'VOICE_CALL': voice, 'SMS': sms},
  );
});

/// Re-fetches all Hub data (pull-to-refresh).
void refreshHub(WidgetRef ref) {
  ref.invalidate(familyProvider);
  ref.invalidate(recentSessionsProvider);
  ref.invalidate(metricsProvider);
}

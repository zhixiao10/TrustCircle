import '../../../core/localization/app_strings.dart';

/// Bilingual text value.
class Bi {
  const Bi(this.zh, this.en);
  final String zh;
  final String en;
  String of(AppLocale l) => l.isZh ? (zh.isEmpty ? en : zh) : (en.isEmpty ? zh : en);

  factory Bi.fromJson(Object? j) {
    if (j is Map) return Bi((j['zh_TW'] ?? '').toString(), (j['en_US'] ?? '').toString());
    final s = (j ?? '').toString();
    return Bi(s, s);
  }
}

class BiList {
  const BiList(this.zh, this.en);
  final List<String> zh;
  final List<String> en;
  List<String> of(AppLocale l) => l.isZh ? (zh.isEmpty ? en : zh) : (en.isEmpty ? zh : en);

  factory BiList.fromJson(Object? j) {
    List<String> list(Object? v) => v is List ? v.map((e) => e.toString()).toList() : <String>[];
    if (j is Map) return BiList(list(j['zh_TW']), list(j['en_US']));
    return const BiList([], []);
  }
}

class TimelineEntry {
  const TimelineEntry({
    required this.time,
    required this.speaker,
    required this.originalZh,
    required this.quote,
    required this.category,
  });
  final String time;
  final String speaker;
  final String originalZh;
  final String quote;
  final String category; // CLCA_IMPERSONATION | FFLA_FINANCIAL | SEBA_ISOLATION

  factory TimelineEntry.fromJson(Map j) => TimelineEntry(
        time: (j['time'] ?? '').toString(),
        speaker: (j['speaker'] ?? '').toString(),
        originalZh: (j['original_chinese_transcript'] ?? '').toString(),
        quote: (j['original_quote'] ?? '').toString(),
        category: (j['category'] ?? '').toString(),
      );
}

class TilaAcousticMetrics {
  const TilaAcousticMetrics({
    this.speakingRateCps = 0.0,
    this.pitchTensionHz = 0.0,
    this.energySpikeDb = 0.0,
    this.pauseRatio = 0.0,
    this.hasAudioTelemetry = false,
  });
  final double speakingRateCps;
  final double pitchTensionHz;
  final double energySpikeDb;
  final double pauseRatio;
  final bool hasAudioTelemetry;

  factory TilaAcousticMetrics.fromJson(Object? j, {String? analysisMode}) {
    if (j is! Map) return const TilaAcousticMetrics();
    final hasAudio = analysisMode != null
        ? analysisMode.contains('acoustic_telemetry')
        : (j['has_audio_telemetry'] == true);
    return TilaAcousticMetrics(
      speakingRateCps: ((j['speaking_rate_cps'] ?? 0.0) as num).toDouble(),
      pitchTensionHz: ((j['pitch_tension_hz'] ?? 0.0) as num).toDouble(),
      energySpikeDb: ((j['energy_spike_db'] ?? 0.0) as num).toDouble(),
      pauseRatio: ((j['pause_ratio'] ?? 0.0) as num).toDouble(),
      hasAudioTelemetry: hasAudio,
    );
  }
}

class TilaCoercionMetrics {
  const TilaCoercionMetrics({
    this.imperativeCoercion = 0.0,
    this.speechPacePressure = 0.0,
    this.threatEscalationSlope = 0.0,
    this.vocalArousal = 0.0,
  });
  final double imperativeCoercion;
  final double speechPacePressure;
  final double threatEscalationSlope;
  final double vocalArousal;

  factory TilaCoercionMetrics.fromJson(Object? j) {
    if (j is! Map) return const TilaCoercionMetrics();
    return TilaCoercionMetrics(
      imperativeCoercion: ((j['imperative_coercion'] ?? 0.0) as num).toDouble(),
      speechPacePressure: ((j['speech_pace_pressure'] ?? 0.0) as num).toDouble(),
      threatEscalationSlope: ((j['threat_escalation_slope'] ?? 0.0) as num).toDouble(),
      vocalArousal: ((j['vocal_arousal'] ?? 0.0) as num).toDouble(),
    );
  }
}

class XaiReport {
  const XaiReport({
    required this.engine,
    required this.clcaStatus,
    required this.clcaTarget,
    required this.clcaTerms,
    required this.fflaStatus,
    required this.fflaActions,
    required this.fflaAccount,
    required this.sebaStatus,
    required this.sebaTactics,
    required this.tilaUrgency,
    required this.tilaTone,
    required this.timeline,
    required this.mitigation,
    this.tilaAcoustic = const TilaAcousticMetrics(),
    this.tilaCoercion = const TilaCoercionMetrics(),
    this.tilaMarkers = const [],
    this.sessionCode,
    this.score,
  });

  final String engine;
  final String clcaStatus;
  final Bi clcaTarget;
  final List<String> clcaTerms;
  final String fflaStatus;
  final BiList fflaActions;
  final String fflaAccount;
  final String sebaStatus;
  final BiList sebaTactics;
  final double tilaUrgency;
  final Bi tilaTone;
  final TilaAcousticMetrics tilaAcoustic;
  final TilaCoercionMetrics tilaCoercion;
  final List<String> tilaMarkers;
  final List<TimelineEntry> timeline;
  final BiList mitigation;
  final String? sessionCode;
  final double? score;

  bool get isLlm => engine.contains('llama');

  /// Parses either the raw report (WS `XAI_REPORT`) or the full API payload.
  factory XaiReport.fromJson(Map<String, dynamic> j) {
    final agents = (j['multi_agent_xai_report'] as Map?)?.cast<String, dynamic>() ?? j;
    final clca = (agents['clca_agent'] as Map?) ?? const {};
    final ffla = (agents['ffla_agent'] as Map?) ?? const {};
    final seba = (agents['seba_agent'] as Map?) ?? const {};
    final tila = (agents['tila_agent'] as Map?) ?? const {};
    final timeline = (j['red_flag_timeline'] as List?) ?? const [];
    final session = j['session_payload'] as Map?;
    final fast = j['fast_path_evaluation'] as Map?;
    final mode = tila['analysis_mode']?.toString();
    return XaiReport(
      engine: (j['xai_engine'] ?? j['engine'] ?? 'rule-based-offline').toString(),
      clcaStatus: (clca['status'] ?? 'SAFE').toString(),
      clcaTarget: Bi.fromJson(clca['impersonation_target']),
      clcaTerms: ((clca['detected_terms'] as List?) ?? const []).map((e) => e.toString()).toList(),
      fflaStatus: (ffla['status'] ?? 'SAFE').toString(),
      fflaActions: BiList.fromJson(ffla['requested_actions']),
      fflaAccount: (ffla['detected_bank_account'] ?? '').toString(),
      sebaStatus: (seba['status'] ?? 'SAFE').toString(),
      sebaTactics: BiList.fromJson(seba['tactics_used']),
      tilaUrgency: ((tila['urgency_rating'] ?? 0) as num).toDouble(),
      tilaTone: Bi.fromJson(tila['tone']),
      tilaAcoustic: TilaAcousticMetrics.fromJson(tila['acoustic_metrics'], analysisMode: mode),
      tilaCoercion: TilaCoercionMetrics.fromJson(tila['coercion_metrics']),
      tilaMarkers: ((tila['detected_markers'] as List?) ?? const []).map((e) => e.toString()).toList(),
      timeline: timeline.whereType<Map>().map(TimelineEntry.fromJson).toList(),
      mitigation: BiList.fromJson(j['mitigation_guidance']),
      sessionCode: session?['session_id']?.toString(),
      score: (fast?['overall_risk_score'] as num?)?.toDouble(),
    );
  }
}

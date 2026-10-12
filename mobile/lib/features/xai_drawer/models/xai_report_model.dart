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
        speaker: (j['speaker'] ?? 'Scammer').toString(),
        originalZh: (j['original_chinese_transcript'] ?? '').toString(),
        quote: (j['original_quote'] ?? '').toString(),
        category: (j['category'] ?? '').toString(),
      );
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
      timeline: timeline.whereType<Map>().map(TimelineEntry.fromJson).toList(),
      mitigation: BiList.fromJson(j['mitigation_guidance']),
      sessionCode: session?['session_id']?.toString(),
      score: (fast?['overall_risk_score'] as num?)?.toDouble(),
    );
  }
}

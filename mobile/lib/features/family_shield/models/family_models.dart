import '../../../core/localization/app_strings.dart';
import '../../xai_drawer/models/xai_report_model.dart';

enum MemberStatus { safe, danger }

class FamilyMember {
  const FamilyMember({
    required this.id,
    required this.relationship,
    required this.emoji,
    required this.displayName,
    required this.shortName,
    required this.phone,
    required this.status,
    this.lastEventCode,
    this.lastEventSnippet,
  });

  final String id;
  final String relationship; // MOTHER | FATHER
  final String emoji;
  final Bi displayName;
  final Bi shortName;
  final String phone;
  final MemberStatus status;
  final String? lastEventCode;
  final Bi? lastEventSnippet;

  bool get isDanger => status == MemberStatus.danger;

  factory FamilyMember.fromJson(Map<String, dynamic> j) {
    final last = j['last_event'] as Map?;
    return FamilyMember(
      id: j['ward_id'].toString(),
      relationship: j['relationship'].toString(),
      emoji: (j['emoji'] ?? '👤').toString(),
      displayName: Bi.fromJson(j['display_name']),
      shortName: Bi.fromJson(j['short_name']),
      phone: (j['phone'] ?? '').toString(),
      status: j['status'] == 'DANGER' ? MemberStatus.danger : MemberStatus.safe,
      lastEventCode: last?['session_code']?.toString(),
      lastEventSnippet: last == null ? null : Bi.fromJson(last['quick_snippet']),
    );
  }
}

class Metrics24h {
  const Metrics24h({required this.total, required this.byChannel});
  final int total;
  final Map<String, int> byChannel;

  factory Metrics24h.fromJson(Map<String, dynamic> j) {
    final ch = (j['by_channel'] as Map?) ?? const {};
    return Metrics24h(
      total: (j['total'] as num?)?.toInt() ?? 0,
      byChannel: {for (final e in ch.entries) e.key.toString(): (e.value as num).toInt()},
    );
  }
}

class SessionSummary {
  const SessionSummary({
    required this.code,
    required this.channel,
    required this.score,
    required this.snippet,
    required this.intercepted,
    required this.createdAt,
    this.transcript = '',
    this.report,
  });
  final String code;
  final String channel;
  final double score;
  final Bi snippet;
  final bool intercepted;
  final DateTime createdAt;
  final String transcript;
  final XaiReport? report;

  factory SessionSummary.fromJson(Map<String, dynamic> j) => SessionSummary(
        code: j['session_code'].toString(),
        channel: j['channel'].toString(),
        score: (j['risk_score'] as num).toDouble(),
        snippet: Bi.fromJson(j['quick_snippet']),
        intercepted: j['is_intercepted'] == true,
        createdAt: DateTime.tryParse(j['created_at'].toString())?.toLocal() ?? DateTime.now(),
        transcript: (j['transcript'] ?? '').toString(),
      );

  Map<String, dynamic> toJson() => {
        'session_code': code,
        'channel': channel,
        'risk_score': score,
        'quick_snippet': {'zh_TW': snippet.zh, 'en_US': snippet.en},
        'is_intercepted': intercepted,
        'created_at': createdAt.toUtc().toIso8601String(),
        'transcript': transcript,
      };

  SessionSummary copyWith({
    String? code,
    String? channel,
    double? score,
    Bi? snippet,
    bool? intercepted,
    DateTime? createdAt,
    String? transcript,
    XaiReport? report,
  }) =>
      SessionSummary(
        code: code ?? this.code,
        channel: channel ?? this.channel,
        score: score ?? this.score,
        snippet: snippet ?? this.snippet,
        intercepted: intercepted ?? this.intercepted,
        createdAt: createdAt ?? this.createdAt,
        transcript: transcript ?? this.transcript,
        report: report ?? this.report,
      );

  String ago(AppLocale l) {
    final d = DateTime.now().difference(createdAt);
    if (d.inMinutes < 1) return l.isZh ? '剛剛' : 'just now';
    if (d.inMinutes < 60) return l.isZh ? '${d.inMinutes} 分鐘前' : '${d.inMinutes}m ago';
    if (d.inHours < 24) return l.isZh ? '${d.inHours} 小時前' : '${d.inHours}h ago';
    return l.isZh ? '${d.inDays} 天前' : '${d.inDays}d ago';
  }
}

class ScambaitIntel {
  const ScambaitIntel({
    this.stalledSeconds = 0,
    this.turns = 0,
    this.bank,
    this.account,
    this.url,
    this.reported = false,
  });
  final int stalledSeconds;
  final int turns;
  final String? bank;
  final String? account;
  final String? url;
  final bool reported;

  ScambaitIntel copyWith({int? stalledSeconds, int? turns, String? bank, String? account, String? url, bool? reported}) =>
      ScambaitIntel(
        stalledSeconds: stalledSeconds ?? this.stalledSeconds,
        turns: turns ?? this.turns,
        bank: bank ?? this.bank,
        account: account ?? this.account,
        url: url ?? this.url,
        reported: reported ?? this.reported,
      );

  factory ScambaitIntel.fromJson(Map<String, dynamic> j) => ScambaitIntel(
        stalledSeconds: (j['stalled_duration_seconds'] as num?)?.toInt() ?? 0,
        turns: (j['turns_count'] as num?)?.toInt() ?? 0,
        bank: j['extracted_bank_name'] as String?,
        account: j['extracted_account_number'] as String?,
        url: j['extracted_url'] as String?,
        reported: j['reported_to_165'] == true,
      );
}

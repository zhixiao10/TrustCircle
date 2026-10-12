import '../../on_device_ai/models/detection_result.dart';
import 'xai_report_model.dart';

/// Offline fallback for the multi-agent report, built from on-device evidence.
/// Used when the cloud forensic endpoint (Llama-3-Taiwan-70B) is unreachable.
class LocalForensics {
  LocalForensics._();

  static final _bank = RegExp(
      r'(臺灣|台灣|第一|華南|彰化|兆豐|合作金庫|土地|玉山|台新|富邦|國泰世華|中國信託|永豐|聯邦|元大)(商業)?(銀行)?|中華郵政|郵局');
  static final _acct = RegExp(r'(?:\(?(\d{3})\)?[\s:：-]*)?(\d{4}(?:-\d{3,5}){1,4}|\d{10,16})');

  static const _targets = <(String, String, String)>[
    (r'地檢署|地方檢察署|檢察官|prosecutor', 'District Prosecutors Office', '地方檢察署'),
    (r'刑事局|criminal investigation bureau', 'Criminal Investigation Bureau', '內政部警政署刑事警察局'),
    (r'健保局|健保署', 'National Health Insurance Administration', '衛生福利部中央健康保險署'),
    (r'金管會', 'Financial Supervisory Commission', '金融監督管理委員會'),
    (r'公安', "A 'Public Security Bureau' (mainland term - not a Taiwan agency)", '「公安局」（非臺灣機關，屬境外詐騙用語）'),
  ];

  static String _status(int n) => n == 0 ? 'SAFE' : (n == 1 ? 'HIGH_RISK' : 'CRITICAL');

  static const mitigation = BiList([
    '請立即掛斷電話。檢察官絕不會要求民眾將款項轉入「監管帳戶」。',
    '撥打 165 反詐騙專線查證並通報。',
    '切勿提供 OTP 驗證碼、提款卡資料，或購買遊戲點數。',
    '立即告知家人 — 電話中要求「偵查不公開」保密為詐騙手法。',
  ], [
    "Hang up now. Real prosecutors never ask you to move money to a 'custody account'.",
    'Call the 165 Anti-Fraud Hotline to verify and report.',
    'Do not share OTP codes, ATM card details or buy point cards.',
    'Tell your family immediately - secrecy orders by phone are a scam tactic.',
  ]);

  static XaiReport build(String transcript, DetectionResult risk,
      {required DetectionResult Function(String) analyzeSentence}) {
    final clca = risk.termsOf('CLCA');
    final ffla = risk.matches.where((m) => m.category == 'FFLA').toList();
    final seba = risk.matches.where((m) => m.category == 'SEBA').toList();

    var targetEn = clca.isEmpty ? 'None detected' : 'Unknown authority';
    var targetZh = clca.isEmpty ? '未偵測到' : '未知單位';
    if (clca.isNotEmpty) {
      for (final (pattern, en, zh) in _targets) {
        if (RegExp(pattern, caseSensitive: false).hasMatch(transcript)) {
          targetEn = en;
          targetZh = zh;
          break;
        }
      }
    }

    var account = '';
    final am = _acct.firstMatch(transcript);
    if (am != null) {
      final bank = _bank.firstMatch(transcript)?.group(0) ?? '';
      final code = am.group(1) != null ? ' (${am.group(1)})' : '';
      account = '$bank$code ${am.group(2)}'.trim();
    }

    var urgency = risk.matches.isEmpty
        ? 0.05
        : (risk.score / 100 * 0.85 + 0.04 * seba.length).clamp(0.0, 1.0);
    urgency = double.parse(urgency.toStringAsFixed(2));
    final Bi tone = urgency >= 0.8
        ? const Bi('高度高壓且具威脅性', 'Highly aggressive & coercive')
        : urgency >= 0.5
            ? const Bi('施壓且具催促性', 'Pressuring and insistent')
            : urgency >= 0.25
                ? const Bi('略帶急迫', 'Mildly urgent')
                : const Bi('平穩、一般對話', 'Calm / conversational');

    // Red-flag timeline: one entry per flagged sentence.
    final sentences = transcript
        .split(RegExp(r'(?<=[。！？!?；;\n])'))
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
    final timeline = <TimelineEntry>[];
    for (var i = 0; i < sentences.length; i++) {
      final r = analyzeSentence(sentences[i]);
      if (r.matches.isEmpty) continue;
      final top = r.matches.reduce((a, b) => a.weight >= b.weight ? a : b);
      final secs = 42 + i * 43;
      timeline.add(TimelineEntry(
        time: '${(secs ~/ 60).toString().padLeft(2, '0')}:${(secs % 60).toString().padLeft(2, '0')}',
        speaker: 'Scammer',
        originalZh: sentences[i],
        quote: '${top.glossEn} (flagged term: "${top.term}")',
        category: switch (top.category) {
          'CLCA' => 'CLCA_IMPERSONATION',
          'FFLA' => 'FFLA_FINANCIAL',
          _ => 'SEBA_ISOLATION',
        },
      ));
    }

    return XaiReport(
      engine: 'local-rule-based',
      clcaStatus: _status(clca.length),
      clcaTarget: Bi(targetZh, targetEn),
      clcaTerms: clca,
      fflaStatus: _status(ffla.length),
      fflaActions: BiList(ffla.map((m) => m.glossZh).toList(), ffla.map((m) => m.glossEn).toList()),
      fflaAccount: account,
      sebaStatus: _status(seba.length),
      sebaTactics: BiList(seba.map((m) => m.glossZh).toList(), seba.map((m) => m.glossEn).toList()),
      tilaUrgency: urgency,
      tilaTone: tone,
      timeline: timeline,
      mitigation: mitigation,
      score: risk.score,
    );
  }
}

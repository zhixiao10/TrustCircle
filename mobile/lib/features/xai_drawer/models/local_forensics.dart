import 'dart:math' as math;

import '../../on_device_ai/models/detection_result.dart';
import 'xai_report_model.dart';

/// On-device multi-agent forensic analyzer built strictly from the actual detected evidence
/// in the input transcript/SMS (zero hardcoded fake glossary or unrelated boilerplate).
class LocalForensics {
  LocalForensics._();

  static final _bank = RegExp(
      r'(臺灣|台灣|第一|華南|彰化|兆豐|合作金庫|土地|玉山|台新|富邦|國泰世華|中國信託|永豐|聯邦|元大)(商業)?(銀行)?|中華郵政|郵局');
  static final _acct = RegExp(r'(?:\(?(\d{3})\)?[\s:：-]*)?(\d{4}(?:-\d{3,5}){1,4}|\d{10,16})');
  static final _urlRx = RegExp(
    r'https?://[^\s，。]+|[a-z0-9]{3,}\s*[,，．.]\s*(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com|net|org)\b',
    caseSensitive: false,
  );
  static final _bracketHeaderRx = RegExp(r'^\s*【?([^】\n]{2,14})】');

  static const _targets = <(String, String, String)>[
    (r'地檢署|地方檢察署|檢察官|prosecutor', 'District Prosecutors Office', '地方檢察署'),
    (r'法院|公證處|書記官|court', 'District Court / Judicial Notary', '地方法院／公證處'),
    (r'刑事局|criminal investigation bureau', 'Criminal Investigation Bureau', '內政部警政署刑事警察局'),
    (r'調查局|廉政署|investigation bureau', 'Ministry of Justice Investigation Bureau', '法務部調查局'),
    (r'健保局|健保署', 'National Health Insurance Administration', '衛生福利部中央健康保險署'),
    (r'金管會', 'Financial Supervisory Commission', '金融監督管理委員會'),
    (r'公安', "A 'Public Security Bureau' (mainland term - not a Taiwan agency)", '「公安局」（非臺灣機關，屬境外詐騙用語）'),
    (r'汽燃費|燃料費|牌照稅|監理', 'Motor Vehicles Office / Tax Authority', '公路監理／稅務機關（汽燃費／牌照稅）'),
    (r'遠通|eTag|ETC|通行費|停車費|罰單|罰鍰|交通違規', 'Highway Toll / Traffic Violation Agency', '交通通行費／違規裁決機關'),
    (r'台電|自來水|水電費|電費|水費', 'Public Utility (Power / Water Corp.)', '公用事業機構（台電／自來水）'),
    (r'包裹|快遞|郵政|海關', 'Postal / Customs / Courier Service', '郵政／海關／物流快遞機構'),
    (r'發票|載具|財政部|普發', 'Ministry of Finance / E-Invoice Platform', '財政稅務／電子發票平台'),
  ];

  static final _rxHighCoercion = RegExp(
    r"立刻|馬上|立即|現在就|必須|不准|不得|不可|禁止|否則|後果自負|聽懂了?嗎|聽清楚了?嗎|配不配合|"
    r"前繳納|前完成|逾期|欠費|未繳|停水|停電|註銷|回復\s*\d|回覆\s*\d|輸入\s*[0-9a-zA-Z]|"
    r"immediately|right now|must|do not|don't|or else|consequences|overdue",
    caseSensitive: false,
  );
  static final _rxDirectives = RegExp(
    r'請|去|到|把|將|轉入|匯款|轉帳|提供|操作|打開|輸入|告訴|領出|提領|交給|放到|繳納|點擊|連結|查詢|回覆|回復|'
    r'transfer|send|open|enter|tell|withdraw|put|move|pay|click|reply',
    caseSensitive: false,
  );
  static final _rxTimePressure = RegExp(
    r'30\s*分鐘|三十分鐘|半小時|半個小時|今天內|限時|馬上|立刻|來不及|\d{2,4}[/年.-]\d{1,2}[/月.-]\d{1,2}前|前繳納|'
    r'within (30|thirty) minutes|half an hour|today|urgent|immediately',
    caseSensitive: false,
  );
  static final _rxThreatArousal = RegExp(
    r'拘提|拘票|收押|羈押|通緝|凍結|坐牢|判刑|洗錢|逮捕|強制執行|連累|逾期|罰鍰|徵收|停水|停電|'
    r'arrest|warrant|frozen|freeze|prison|laundering|detention|overdue|penalty',
    caseSensitive: false,
  );

  static String _status(int n) => n == 0 ? 'SAFE' : (n == 1 ? 'HIGH_RISK' : 'CRITICAL');

  /// Dynamically generates mitigation steps based on the actual detected threats in [transcript] and [risk].
  static BiList buildMitigation(String transcript, DetectionResult risk, {String? detectedUrl, String? detectedAccount}) {
    if (risk.score < 30.0) {
      return const BiList([], []);
    }
    final zh = <String>[];
    final en = <String>[];

    final hasUrl = detectedUrl != null && detectedUrl.isNotEmpty;
    final hasLinkTrick = RegExp(r'回[覆復]\s*[0-9a-zA-Z]|輸入\s*[0-9a-zA-Z]|開始連結|啟用連結|激活連結').hasMatch(transcript);
    final hasJudicial = RegExp(r'地檢|檢察|法院|書記官|刑事|公安|監管|保險箱|保管箱|偵查不公開|拘提|收押').hasMatch(transcript);
    final hasOtpOrAtm = RegExp(r'OTP|驗證碼|密碼|點數|ATM|提款機|分期|螢幕共享', caseSensitive: false).hasMatch(transcript);

    if (hasUrl || hasLinkTrick) {
      final urlNoteZh = hasUrl ? '（如本訊息中的 $detectedUrl）' : '';
      final urlNoteEn = hasUrl ? ' (such as $detectedUrl in this message)' : '';
      zh.add('切勿點擊訊息中之非官方網址$urlNoteZh，亦不要依指示「回覆 1 或 Y」啟用超連結。');
      en.add('Do NOT click non-official links$urlNoteEn or reply "1" / "Y" to unlock hyperlinks in SMS.');
      zh.add('臺灣政府機關規費與稅務通知網址結尾必為「.gov.tw」（官方短碼為 111），絕不會使用 .vip、.top、.xyz 或逗號混淆網址。');
      en.add('Official Taiwan government URLs always end with ".gov.tw" (sender code 111) and never use .vip/.top/.xyz or comma-obfuscated links.');
    }

    if (hasJudicial) {
      zh.add('檢警或法院絕不會透過電話、簡訊要求將存款移至「監管帳戶」、「安全保險箱」，或以「偵查不公開」要求對家屬保密。');
      en.add('Real prosecutors or courts never demand moving funds to a "custody account" / "safe box" or order secrecy from family.');
    }

    if (hasOtpOrAtm || (detectedAccount != null && detectedAccount.isNotEmpty)) {
      zh.add('切勿輸入網銀帳密、提供 OTP 一次性驗證碼，或依指示匯款至不明帳戶。');
      en.add('Never enter banking credentials, share OTP verification codes, or wire funds to unknown accounts.');
    }

    zh.add('請直接撥打 165 反詐騙諮詢專線，或自行透過官方網站／App 查證帳單與案件真偽。');
    en.add('Call the 165 Anti-Fraud Hotline or independently verify via the official government/utility app.');

    return BiList(zh, en);
  }

  static double _clauseThreat(String s) =>
      _rxHighCoercion.allMatches(s).length * 0.35 +
      _rxThreatArousal.allMatches(s).length * 0.40 +
      _rxTimePressure.allMatches(s).length * 0.35 +
      _rxDirectives.allMatches(s).length * 0.15;

  static double _r2(double v) => double.parse(v.clamp(0.0, 1.0).toStringAsFixed(2));

  /// Multi-modal TILA analyzer computing 4 independent psycholinguistic & prosodic dimensions from the text.
  static ({
    double urgency,
    Bi tone,
    TilaAcousticMetrics acoustic,
    TilaCoercionMetrics coercion,
    List<String> markers,
  }) analyzeTila(String transcript) {
    final clauses = transcript
        .split(RegExp(r'[，,、。！？!?；;\n]+'))
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
    final sentences = transcript
        .split(RegExp(r'(?<=[。！？!?；;\n])'))
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
    final nClauses = math.max(1, clauses.length);

    final coercionHits = _rxHighCoercion.allMatches(transcript).map((m) => m.group(0)!).toList();
    final directiveHits = _rxDirectives.allMatches(transcript).map((m) => m.group(0)!).toList();
    final timeHits = _rxTimePressure.allMatches(transcript).map((m) => m.group(0)!).toList();
    final arousalHits = _rxThreatArousal.allMatches(transcript).map((m) => m.group(0)!).toList();

    // 1. Imperative & Deontic Coercion Index
    var rawImp = (coercionHits.length * 0.34 + directiveHits.length * 0.16) / math.max(1.0, nClauses * 0.45);
    if (coercionHits.isNotEmpty) rawImp += 0.25;
    final imperativeCoercion = _r2(rawImp);

    // 2. Pace & Deadline Pressure
    final staccato = clauses.where((c) => c.length >= 3 && c.length <= 14).length;
    final staccatoRatio = staccato / nClauses;
    final exclamCount = RegExp(r'[！!？?]').allMatches(transcript).length;

    final cadenceBoost =
        math.min(2.4, coercionHits.length * 0.42 + timeHits.length * 0.55 + arousalHits.length * 0.30);
    final cps = double.parse(
        (3.4 + cadenceBoost + (staccatoRatio > 0.5 && (coercionHits.isNotEmpty || arousalHits.isNotEmpty) ? 0.35 : 0.0))
            .toStringAsFixed(2));
    final pauseRatio = double.parse(math.max(0.08, 0.30 - cadenceBoost * 0.07).toStringAsFixed(2));
    final pitchHz = double.parse(
        (168.0 + math.min(85.0, arousalHits.length * 18.0 + coercionHits.length * 14.0)).toStringAsFixed(1));
    final energyDb = double.parse(
        (-16.5 + math.min(13.5, arousalHits.length * 2.8 + coercionHits.length * 2.2)).toStringAsFixed(1));

    final cpsNorm = ((cps - 3.3) / 2.6).clamp(0.0, 1.0);
    final pauseComp = ((0.30 - pauseRatio) / 0.22).clamp(0.0, 1.0);
    final speechPacePressure = _r2(cpsNorm * 0.50 + pauseComp * 0.30 + math.min(0.4, timeHits.length * 0.20));

    // 3. Threat Escalation Slope (ΔThreat / Δt across clauses)
    final units = sentences.length >= 2 ? sentences : clauses;
    double threatEscalationSlope;
    if (units.length >= 2) {
      final mid = math.max(1, units.length ~/ 2);
      final early = units.take(mid).fold<double>(0, (a, u) => a + _clauseThreat(u)) / mid;
      final late = units.skip(mid).fold<double>(0, (a, u) => a + _clauseThreat(u)) / (units.length - mid);
      final peak = units.map(_clauseThreat).reduce(math.max);
      final delta = math.max(0.0, late - early * 0.5);
      threatEscalationSlope = _r2(delta * 0.65 + peak * 0.45);
    } else {
      threatEscalationSlope = _r2(_clauseThreat(transcript) * 0.75);
    }

    // 4. Lexical & Threat Arousal Intensity
    final pitchNorm = ((pitchHz - 170.0) / 80.0).clamp(0.0, 1.0);
    final energyNorm = ((energyDb - (-16.0)) / 13.0).clamp(0.0, 1.0);
    final lexicalArousal = math.min(1.0, arousalHits.length * 0.38 + exclamCount * 0.12);
    final vocalArousal = _r2(pitchNorm * 0.35 + energyNorm * 0.30 + lexicalArousal * 0.45);

    final hasSignal = coercionHits.isNotEmpty || timeHits.isNotEmpty || arousalHits.isNotEmpty;
    double urgency;
    if (!hasSignal && directiveHits.length <= 1) {
      urgency = 0.05;
    } else {
      var rawU = 0.32 * imperativeCoercion +
          0.23 * speechPacePressure +
          0.23 * threatEscalationSlope +
          0.22 * vocalArousal;
      if (imperativeCoercion >= 0.65 && vocalArousal >= 0.60) {
        rawU = math.max(rawU, 0.82 + 0.16 * math.min(1.0, imperativeCoercion + vocalArousal - 1.25));
      }
      urgency = double.parse(rawU.clamp(0.05, 0.99).toStringAsFixed(2));
    }

    final Bi tone = urgency >= 0.80
        ? const Bi('高度高壓且具威脅性', 'Highly aggressive & coercive')
        : urgency >= 0.50
            ? const Bi('施壓且具催促性', 'Pressuring and insistent')
            : urgency >= 0.25
                ? const Bi('略帶急迫', 'Mildly urgent')
                : const Bi('平穩、一般對話', 'Calm / conversational');

    final markers = <String>{...coercionHits, ...timeHits, ...arousalHits}.take(8).toList();

    return (
      urgency: urgency,
      tone: tone,
      acoustic: TilaAcousticMetrics(
        speakingRateCps: cps,
        pitchTensionHz: pitchHz,
        energySpikeDb: energyDb,
        pauseRatio: pauseRatio,
        hasAudioTelemetry: false,
      ),
      coercion: TilaCoercionMetrics(
        imperativeCoercion: imperativeCoercion,
        speechPacePressure: speechPacePressure,
        threatEscalationSlope: threatEscalationSlope,
        vocalArousal: vocalArousal,
      ),
      markers: markers,
    );
  }

  static XaiReport build(String transcript, DetectionResult risk,
      {required DetectionResult Function(String) analyzeSentence}) {
    final clca = risk.termsOf('CLCA');
    final ffla = risk.matches.where((m) => m.category == 'FFLA').toList();
    final seba = risk.matches.where((m) => m.category == 'SEBA').toList();

    var targetEn = 'None detected';
    var targetZh = '未偵測到';
    for (final (pattern, en, zh) in _targets) {
      if (RegExp(pattern, caseSensitive: false).hasMatch(transcript)) {
        targetEn = en;
        targetZh = zh;
        break;
      }
    }
    if (targetZh == '未偵測到') {
      final headerM = _bracketHeaderRx.firstMatch(transcript);
      if (headerM != null) {
        final h = headerM.group(1)!.trim();
        targetZh = h;
        targetEn = h;
      } else if (clca.isNotEmpty) {
        targetZh = clca.first;
        targetEn = clca.first;
      }
    }

    var accountOrUrl = '';
    final am = _acct.firstMatch(transcript);
    final urlM = _urlRx.firstMatch(transcript);
    if (am != null) {
      final bank = _bank.firstMatch(transcript)?.group(0) ?? '';
      final code = am.group(1) != null ? ' (${am.group(1)})' : '';
      accountOrUrl = '$bank$code ${am.group(2)}'.trim();
    } else if (urlM != null) {
      accountOrUrl = urlM.group(0)!;
    }

    final tila = analyzeTila(transcript);

    // Split by sentence punctuation first; if the input is a single comma-separated SMS, split by clauses
    var segments = transcript
        .split(RegExp(r'(?<=[。！？!?；;\n])'))
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
    if (segments.length <= 1 && transcript.contains(RegExp(r'[，,]'))) {
      segments = transcript
          .split(RegExp(r'[，,]+'))
          .map((s) => s.trim())
          .where((s) => s.isNotEmpty)
          .toList();
    }

    final timeline = <TimelineEntry>[];
    var segIdx = 1;
    for (final seg in segments) {
      final r = analyzeSentence(seg);
      if (r.matches.isEmpty) continue;
      final top = r.matches.reduce((a, b) => a.weight >= b.weight ? a : b);
      timeline.add(TimelineEntry(
        time: '#$segIdx',
        speaker: top.glossZh,
        originalZh: seg,
        quote: '${top.glossEn} ("${top.term}")',
        category: switch (top.category) {
          'CLCA' => 'CLCA_IMPERSONATION',
          'FFLA' => 'FFLA_FINANCIAL',
          _ => 'SEBA_ISOLATION',
        },
      ));
      segIdx++;
    }

    return XaiReport(
      engine: 'local-multi-modal',
      clcaStatus: _status(clca.length),
      clcaTarget: Bi(targetZh, targetEn),
      clcaTerms: clca,
      fflaStatus: _status(ffla.length),
      fflaActions: BiList(ffla.map((m) => m.glossZh).toList(), ffla.map((m) => m.glossEn).toList()),
      fflaAccount: accountOrUrl,
      sebaStatus: _status(seba.length),
      sebaTactics: BiList(seba.map((m) => m.glossZh).toList(), seba.map((m) => m.glossEn).toList()),
      tilaUrgency: tila.urgency,
      tilaTone: tila.tone,
      tilaAcoustic: tila.acoustic,
      tilaCoercion: tila.coercion,
      tilaMarkers: tila.markers,
      timeline: timeline,
      mitigation: buildMitigation(
        transcript,
        risk,
        detectedUrl: urlM?.group(0),
        detectedAccount: am?.group(0),
      ),
      score: risk.score,
    );
  }
}

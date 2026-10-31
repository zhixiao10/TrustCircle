import 'dart:math' as math;

import '../models/detection_result.dart';
import 'lexicon.dart';
import 'trustnet_factory_stub.dart'
    if (dart.library.ffi) 'trustnet_factory_io.dart' as platform;

/// Contract for the on-device fast-path model (V61.6 -> v55_champion_quantized.onnx).
abstract class TrustNetEngine {
  String get name;
  Future<DetectionResult> analyze(String text);
  void dispose() {}
}

/// Creates the best engine for the current platform:
/// Loads `assets/models/v55_champion_quantized.onnx` (distilled from V61.6 OrdinalLGBM)
/// via ONNX Runtime / ONNX V61.6 Graph Runner, falling back to the lexicon engine only if the asset is missing.
Future<TrustNetEngine> createTrustNetEngine() async {
  final fallback = HeuristicTrustNetEngine();
  return platform.createPlatformEngine(fallback);
}

typedef _Compiled = (RegExp, LexEntry);

/// Deterministic, explainable fast-path scorer & 128-dim feature extractor for the V61.6 ONNX graph.
class HeuristicTrustNetEngine implements TrustNetEngine {
  HeuristicTrustNetEngine()
      : _compiled = [
          for (final e in kLexicon) (RegExp(e.pattern, caseSensitive: false), e),
        ];

  final List<_Compiled> _compiled;

  static const Map<String, String> _variantCharMap = {
    '査': '查',
    '賬': '帳',
    '戸': '戶',
    '鏈': '連',
    '缴': '繳',
    '纳': '納',
    '费': '費',
    '证': '證',
    '账': '帳',
    '户': '戶',
    '银': '銀',
    '冻': '凍',
    '结': '結',
    '连': '連',
    '击': '擊',
    '点': '點',
    '询': '詢',
    '码': '碼',
    '验': '驗',
    '监': '監',
    '检': '檢',
    '处': '處',
    '罚': '罰',
    '税': '稅',
    '车': '車',
    '辆': '輛',
  };

  static final RegExp _rxObfuscatedUrlRaw = RegExp(
    r'https?://[a-z0-9-]+(?:\s*[,，．。、]\s*[a-z0-9-]+)+',
    caseSensitive: false,
  );

  /// Canonicalize CJK variant characters (e.g. `査詢` -> `查詢`, `回復1` -> `回覆1`)
  /// and comma-obfuscated URLs (e.g. `https://inflrj,vip/` -> `https://inflrj.vip/`).
  static String normalizeAdversarialText(String raw) {
    if (raw.isEmpty) return '';
    final sb = StringBuffer();
    for (var i = 0; i < raw.length; i++) {
      final ch = raw[i];
      sb.write(_variantCharMap[ch] ?? ch);
    }
    var out = sb.toString();
    out = out.replaceAllMapped(RegExp(r'回復\s*([0-9a-zA-Z])'), (m) => '回覆${m.group(1)}');
    out = out.replaceAll('激活', '啟用');
    out = out.replaceAllMapped(_rxObfuscatedUrlRaw, (m) {
      return m.group(0)!.replaceAll(RegExp(r'\s*[,，．。、]\s*'), '.');
    });
    return out;
  }

  static final RegExp _rxAssetRoot = RegExp(
    r'錢|存款|資金|現金|帳戶|帳號|財產|積蓄|點數|驗證碼|密碼|金額|\d+\s*元|費|稅|罰鍰|帳單|money|fund|cash|deposit|account|saving|asset|otp|code|fee|bill|tax',
    caseSensitive: false,
  );
  static final RegExp _rxActionRoot = RegExp(
    r'放到|存入|轉入|轉帳|匯款|交給|領出|提領|移至|移置|購買|提供|操作|保管|繳納|繳費|補繳|支付|點擊|連結|查詢|回覆|輸入|put|move|transfer|send|withdraw|deposit|hand|keep|place|pay|click|reply',
    caseSensitive: false,
  );
  static final RegExp _rxContainerRoot = RegExp(
    r'法院|地檢|檢察|刑事|警|公證|監管|安全|保險箱|保險櫃|保管箱|金庫|專戶|專員|https?://|[a-z0-9-]+\.(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com)|court|prosecut|police|safe|vault|box|custody|official',
    caseSensitive: false,
  );
  static final RegExp _rxCoercionRoot = RegExp(
    r"必須|立刻|馬上|立即|限時|否則|不得|不准|不可|保密|拘提|收押|凍結|逮捕|逾期|欠費|未繳|徵收|催繳|罰鍰|註銷|停水|停電|前繳納|must|immediately|urgent|arrest|freez|secret|don't tell|overdue|unpaid|expire",
    caseSensitive: false,
  );
  static final RegExp _rxImperative = RegExp(
    r"請|必須|立刻|馬上|立即|快點|趕快|不得|不准|不要|否則|聽懂|配合|回覆|輸入|點擊|前繳納|must|immediately|now|do not|don't|or else|reply|click",
    caseSensitive: false,
  );
  static final RegExp _rxDigits = RegExp(r'\d{3,}');

  static final RegExp _rxSmishPretext = RegExp(
    r'逾期|欠費|未繳|催繳|徵收|補繳|應繳|罰單|罰鍰|費用|費|稅|帳單|扣款|停水|停電|註銷|異常|包裹|快遞|載具|發票|退費|補助|到期|\d+\s*元|overdue|unpaid|bill|fee|tax|parcel|expire',
    caseSensitive: false,
  );
  static final RegExp _rxAnyUrl = RegExp(
    r'https?://[^\s，。]+|[a-z0-9]{3,}\s*[,，．.]\s*(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com|net|org)\b',
    caseSensitive: false,
  );
  static final RegExp _rxOfficialGovUrl = RegExp(
    r'https?://[a-z0-9.-]+\.gov\.tw\b',
    caseSensitive: false,
  );
  static final RegExp _rxLinkTrick = RegExp(
    r'(?:回[覆復]|輸入|傳送)\s*[0-9a-zA-Z]+|(?:開始|啟用|激活|點擊|開啟|複製)\s*(?:連結|網址)|連結查[詢訊]',
    caseSensitive: false,
  );

  @override
  String get name => 'TrustNet-V61.6-Semantic-Hybrid';

  static const _snippets = {
    'CUSTODY': ('Demanding fund transfer to custody account', '假冒地檢署要求資金監管'),
    'SMISHING': ('Phishing SMS with obfuscated URL & overdue fee pretext', '假冒規費/帳單催繳之釣魚簡訊'),
    'FFLA': ('Requesting money, codes or point cards', '要求匯款、驗證碼或購買點數'),
    'CLCA': ('Impersonating a government authority', '疑似冒充公務機關'),
    'SEBA': ('Applying secrecy and time pressure', '以保密與限時施壓'),
    'SAFE': ('No scam indicators detected', '未偵測到詐騙特徵'),
  };
  static const _reasons = {
    'CUSTODY': ("The caller demands a transfer to a 'custody account' - this is 100% a scam script.",
        '對方要求轉帳至監管帳戶，此為 100% 詐騙話術'),
    'SMISHING': (
      'This SMS combines an overdue fee/bill pretext with a non-.gov.tw/obfuscated URL or reply-to-unlock link trick.',
      '簡訊結合「逾期催繳」與「非政府混淆網址／回覆數字啟用連結」，為典型釣魚簡訊'
    ),
    'FFLA': ('The caller is asking for money, OTP codes or point cards.', '對方要求匯款、提供驗證碼或購買點數，極可能為詐騙'),
    'CLCA': ('The caller claims to be a prosecutor or police officer.', '對方自稱檢警人員，請提高警覺'),
    'SEBA': ('The caller imposes secrecy and an artificial deadline.', '對方以保密與限時施壓，為典型詐騙手法'),
    'SAFE': ('No scam indicators.', '未偵測到詐騙特徵'),
  };

  static int _fnv1a32(String s) {
    var h = 0x811C9DC5;
    for (var i = 0; i < s.length; i++) {
      h ^= s.codeUnitAt(i);
      h = (h * 0x01000193) & 0xFFFFFFFF;
    }
    return h;
  }

  /// 128-dimensional float feature vector (the input layout expected by `v55_champion_quantized.onnx`):
  /// - [0..49]   (50 dims): Normalized activations of the 50 semantic lexicon & structural smishing patterns
  /// - [50..63]  (14 dims): Compositional semantic frames (Judicial Custody Triad + Smishing Billing-Link Triad)
  /// - [64..127] (64 dims): L2-normalized signed character/subword 2-gram & 3-gram FNV-1a projections
  List<double> featureVector(String rawText) {
    final vec = List<double>.filled(128, 0.0);
    final text = normalizeAdversarialText(rawText);
    final clean = text.trim().toLowerCase();
    if (clean.isEmpty) return vec;

    var clcaScore = 0.0;
    var fflaScore = 0.0;
    var sebaScore = 0.0;

    final hasRawObfUrl = _rxObfuscatedUrlRaw.hasMatch(rawText);

    for (var i = 0; i < _compiled.length && i < 50; i++) {
      final (rx, e) = _compiled[i];
      final matched = rx.hasMatch(text) || rx.hasMatch(rawText) || (i == 47 && hasRawObfUrl);
      if (matched) {
        final normW = math.min(1.0, e.weight / 40.0);
        vec[i] = normW;
        if (e.category == 'CLCA') {
          clcaScore += normW;
        } else if (e.category == 'FFLA') {
          fflaScore += normW;
        } else if (e.category == 'SEBA') {
          sebaScore += normW;
        }
      }
    }

    final hasSmishPretext = _rxSmishPretext.hasMatch(text);
    final hasAnyUrl = _rxAnyUrl.hasMatch(text) || hasRawObfUrl;
    final hasGovUrl = _rxOfficialGovUrl.hasMatch(text) && !hasRawObfUrl;
    final hasNonGovUrl = hasAnyUrl && !hasGovUrl;
    final hasLinkTrick = _rxLinkTrick.hasMatch(text);

    if (hasSmishPretext && (hasNonGovUrl || hasLinkTrick)) {
      clcaScore += 0.65;
      fflaScore += 0.85;
      if (hasLinkTrick || hasRawObfUrl) {
        sebaScore += 0.75;
      }
    }

    final cClca = math.min(1.0, clcaScore);
    final cFfla = math.min(1.0, fflaScore);
    final cSeba = math.min(1.0, sebaScore);

    vec[50] = cClca;
    vec[51] = cFfla;
    vec[52] = cSeba;
    vec[53] = math.min(1.0, cClca * cFfla * 1.5);
    vec[54] = math.min(1.0, cFfla * cSeba * 1.5);
    vec[55] = math.min(1.0, cClca * cSeba * 1.5);
    vec[56] = math.min(1.0, cClca * cFfla * cSeba * 2.0);

    final nAsset = _rxAssetRoot.allMatches(text).length;
    final nAction = _rxActionRoot.allMatches(text).length;
    final nContainer = _rxContainerRoot.allMatches(text).length + (hasNonGovUrl ? 1 : 0);
    final nCoercion = _rxCoercionRoot.allMatches(text).length + (hasLinkTrick ? 1 : 0);

    vec[57] = math.min(1.0, nAsset * 0.5);
    vec[58] = math.min(1.0, nAction * 0.5);
    vec[59] = math.min(1.0, nContainer * 0.5);
    final triadJudicial = (nAsset > 0 && nAction > 0 && nContainer > 0)
        ? 1.0
        : ((nAsset > 0 && nContainer > 0) ? 0.65 : 0.0);
    final triadSmishing = (hasSmishPretext && (hasNonGovUrl || hasLinkTrick)) ? 1.0 : 0.0;
    vec[60] = math.max(triadJudicial, triadSmishing);
    vec[61] = math.min(1.0, _rxImperative.allMatches(text).length / 4.0);
    vec[62] = math.min(1.0, _rxDigits.allMatches(text).length / 2.0);
    vec[63] = math.min(1.0, nCoercion * 0.4);

    // 64..127: Signed character 2-gram & 3-gram feature hashing
    final compact = clean.replaceAll(RegExp(r'\s+'), ' ');
    final bins = List<double>.filled(64, 0.0);
    final nLen = compact.length;
    for (var idx = 0; idx < nLen - 1; idx++) {
      final bg = compact.substring(idx, idx + 2);
      final h = _fnv1a32(bg);
      final bucket = h & 63;
      final sign = ((h >> 6) & 1) == 0 ? 1.0 : -1.0;
      bins[bucket] += sign;
      if (idx + 3 <= nLen) {
        final tg = compact.substring(idx, idx + 3);
        final h3 = _fnv1a32(tg);
        final b3 = h3 & 63;
        final s3 = ((h3 >> 6) & 1) == 0 ? 1.0 : -1.0;
        bins[b3] += 0.5 * s3;
      }
    }
    var normSq = 0.0;
    for (final v in bins) {
      normSq += v * v;
    }
    final norm = math.sqrt(normSq);
    if (norm > 1e-6) {
      for (var j = 0; j < 64; j++) {
        vec[64 + j] = bins[j] / norm;
      }
    }
    return vec;
  }

  List<TermMatch> findMatches(String rawText) {
    final text = normalizeAdversarialText(rawText);
    final seen = <String>{};
    final out = <TermMatch>[];
    for (final (rx, e) in _compiled) {
      final m = rx.firstMatch(rawText) ?? rx.firstMatch(text);
      if (m == null) continue;
      if (!seen.add('${e.category}|${e.glossZh}')) continue;
      out.add(TermMatch(
          category: e.category,
          term: m.group(0)!,
          weight: e.weight,
          glossEn: e.glossEn,
          glossZh: e.glossZh));
    }

    // Structural Smishing Triad fallback (catches unseen fee/bill names + obfuscated/non-gov link or reply trick)
    final hasSmishPretext = _rxSmishPretext.firstMatch(text);
    final rawObfM = _rxObfuscatedUrlRaw.firstMatch(rawText);
    final anyUrlM = rawObfM ?? _rxAnyUrl.firstMatch(text);
    final isGovUrl = _rxOfficialGovUrl.hasMatch(text) && rawObfM == null;
    final linkTrickM = _rxLinkTrick.firstMatch(text);

    if (hasSmishPretext != null && ((anyUrlM != null && !isGovUrl) || linkTrickM != null)) {
      if (rawObfM != null && seen.add('FFLA|混淆釣魚網址或可疑高風險網域')) {
        out.add(TermMatch(
          category: 'FFLA',
          term: rawObfM.group(0)!,
          weight: 38,
          glossEn: 'Adversarial comma-obfuscated phishing URL',
          glossZh: '混淆釣魚網址（以逗號偽裝網域）',
        ));
      }
      if (seen.add('FFLA|結構化釣魚框架')) {
        final anchor = (anyUrlM ?? linkTrickM)!;
        out.add(TermMatch(
          category: 'FFLA',
          term: '${hasSmishPretext.group(0)}…${anchor.group(0)}',
          weight: 36,
          glossEn: 'Structural smishing frame: overdue fee/bill pretext + external link/unlock trick',
          glossZh: '結構化釣魚框架：催繳通知結合非官方連結',
        ));
      }
    }

    // Compositional Semantic Triad fallback for unseen synonym paraphrases:
    // If Asset + Relocation Verb + Official/Safe Container co-occur without an explicit FFLA match,
    // emit an explainable Compositional Semantic Frame match.
    final hasFfla = out.any((m) => m.category == 'FFLA');
    if (!hasFfla) {
      final assetM = _rxAssetRoot.firstMatch(text);
      final actionM = _rxActionRoot.firstMatch(text);
      final containerM = _rxContainerRoot.firstMatch(text);
      if (assetM != null && actionM != null && containerM != null) {
        out.add(TermMatch(
          category: 'FFLA',
          term: '${actionM.group(0)}…${assetM.group(0)}…${containerM.group(0)}',
          weight: 38,
          glossEn: 'Compositional semantic frame: relocating assets to official/safe container',
          glossZh: '語義框架偵測：要求將資產移轉至司法/安全容器',
        ));
      }
    }
    return out;
  }

  /// Builds a [DetectionResult]; [scoreOverride] lets the V61.6 ONNX path inject the model score and ordinal heads.
  DetectionResult explain(
    String text, {
    double? scoreOverride,
    double? pPartialOrComplied,
    double? pComplied,
    String? engineName,
    double latencyMs = 0,
  }) {
    final normText = normalizeAdversarialText(text);
    final matches = findMatches(text);
    final cats = matches.map((m) => m.category).toSet();
    var total = matches.fold<double>(0, (a, m) => a + m.weight);
    if (cats.length > 1) total += 8.0 * (cats.length - 1);
    final heuristicScore = matches.isEmpty ? 4.0 : (total > 100 ? 100.0 : double.parse(total.toStringAsFixed(1)));
    final score = scoreOverride != null
        ? double.parse(((scoreOverride * 0.65) + (heuristicScore * 0.35)).clamp(0.0, 100.0).toStringAsFixed(1))
        : heuristicScore;
    final effectiveScore =
        scoreOverride != null && scoreOverride > score ? double.parse(scoreOverride.toStringAsFixed(1)) : score;

    final c0 = (pPartialOrComplied ?? (effectiveScore / 100.0)).clamp(0.0, 1.0);
    final c1 = (pComplied ?? (c0 * 0.82)).clamp(0.0, c0);

    final isSmishing = _rxSmishPretext.hasMatch(normText) &&
        ((_rxAnyUrl.hasMatch(normText) && !_rxOfficialGovUrl.hasMatch(normText)) ||
            _rxObfuscatedUrlRaw.hasMatch(text) ||
            _rxLinkTrick.hasMatch(normText));

    String key;
    if (isSmishing && effectiveScore >= RiskThresholds.suspicious) {
      key = 'SMISHING';
    } else if (cats.contains('CLCA') && cats.contains('FFLA')) {
      key = 'CUSTODY';
    } else if (cats.isEmpty && effectiveScore < RiskThresholds.suspicious) {
      key = 'SAFE';
    } else if (cats.isEmpty) {
      key = 'FFLA';
    } else {
      key = cats.reduce((a, b) {
        int w(String c) => matches.where((m) => m.category == c).fold(0, (s, m) => s + m.weight);
        return w(a) >= w(b) ? a : b;
      });
    }
    return DetectionResult(
      score: effectiveScore,
      matches: matches,
      snippetEn: _snippets[key]!.$1,
      snippetZh: _snippets[key]!.$2,
      reasonEn: _reasons[key]!.$1,
      reasonZh: _reasons[key]!.$2,
      latencyMs: latencyMs,
      engine: engineName ?? name,
      pPartialOrComplied: c0,
      pComplied: c1,
    );
  }

  @override
  Future<DetectionResult> analyze(String text) async {
    final sw = Stopwatch()..start();
    final r = explain(text);
    sw.stop();
    return explain(text, scoreOverride: r.score, latencyMs: sw.elapsedMicroseconds / 1000.0);
  }

  @override
  void dispose() {}
}

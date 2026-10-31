import 'dart:math' as math;

import '../models/detection_result.dart';
import 'lexicon.dart';
import 'trustnet_factory_stub.dart'
    if (dart.library.ffi) 'trustnet_factory_io.dart' as platform;

/// Contract for the on-device fast-path model (TrustNet V55).
abstract class TrustNetEngine {
  String get name;
  Future<DetectionResult> analyze(String text);
  void dispose() {}
}

/// Creates the best engine for the current platform:
/// ONNX Runtime (Android/iOS/desktop) when the V55 model asset is bundled,
/// otherwise the deterministic semantic + lexicon engine.
Future<TrustNetEngine> createTrustNetEngine() async {
  final fallback = HeuristicTrustNetEngine();
  return platform.createPlatformEngine(fallback);
}

typedef _Compiled = (RegExp, LexEntry);

/// Deterministic, explainable fast-path scorer & 128-dim feature extractor for the V55 ONNX graph.
class HeuristicTrustNetEngine implements TrustNetEngine {
  HeuristicTrustNetEngine()
      : _compiled = [
          for (final e in kLexicon) (RegExp(e.pattern, caseSensitive: false), e),
        ];

  final List<_Compiled> _compiled;

  static final RegExp _rxAssetRoot = RegExp(
    r'錢|存款|資金|現金|帳戶|帳號|財產|積蓄|點數|驗證碼|密碼|money|fund|cash|deposit|account|saving|asset|otp|code',
    caseSensitive: false,
  );
  static final RegExp _rxActionRoot = RegExp(
    r'放到|存入|轉入|轉帳|匯款|交給|領出|提領|移至|移置|購買|提供|操作|保管|put|move|transfer|send|withdraw|deposit|hand|keep|place',
    caseSensitive: false,
  );
  static final RegExp _rxContainerRoot = RegExp(
    r'法院|地檢|檢察|刑事|警|公證|監管|安全|保險箱|保險櫃|保管箱|金庫|專戶|專員|court|prosecut|police|safe|vault|box|custody|official',
    caseSensitive: false,
  );
  static final RegExp _rxCoercionRoot = RegExp(
    r"必須|立刻|馬上|立即|限時|否則|不得|不准|不可|保密|拘提|收押|凍結|逮捕|must|immediately|urgent|arrest|freez|secret|don't tell",
    caseSensitive: false,
  );
  static final RegExp _rxImperative = RegExp(
    r"請|必須|立刻|馬上|立即|快點|趕快|不得|不准|不要|否則|聽懂|配合|must|immediately|now|do not|don't|or else",
    caseSensitive: false,
  );
  static final RegExp _rxDigits = RegExp(r'\d{3,}');

  @override
  String get name => 'TrustNet-V55-Semantic-Hybrid';

  static const _snippets = {
    'CUSTODY': ('Demanding fund transfer to custody account', '假冒地檢署要求資金監管'),
    'FFLA': ('Requesting money, codes or point cards', '要求匯款、驗證碼或購買點數'),
    'CLCA': ('Impersonating a government authority', '疑似冒充公務機關'),
    'SEBA': ('Applying secrecy and time pressure', '以保密與限時施壓'),
    'SAFE': ('No scam indicators detected', '未偵測到詐騙特徵'),
  };
  static const _reasons = {
    'CUSTODY': ("The caller demands a transfer to a 'custody account' - this is 100% a scam script.",
        '對方要求轉帳至監管帳戶，此為 100% 詐騙話術'),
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

  /// 128-dimensional float feature vector (the input layout expected by the V55 ONNX MLP graph):
  /// - [0..49]   (50 dims): Normalized activations of the 50 semantic lexicon patterns
  /// - [50..63]  (14 dims): Compositional semantic frames & cross-category interaction terms
  /// - [64..127] (64 dims): L2-normalized signed character/subword 2-gram & 3-gram FNV-1a hashes
  List<double> featureVector(String text) {
    final vec = List<double>.filled(128, 0.0);
    final clean = text.trim().toLowerCase();
    if (clean.isEmpty) return vec;

    var clcaScore = 0.0;
    var fflaScore = 0.0;
    var sebaScore = 0.0;

    for (var i = 0; i < _compiled.length && i < 50; i++) {
      final (rx, e) = _compiled[i];
      if (rx.hasMatch(text)) {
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
    final nContainer = _rxContainerRoot.allMatches(text).length;
    final nCoercion = _rxCoercionRoot.allMatches(text).length;

    vec[57] = math.min(1.0, nAsset * 0.5);
    vec[58] = math.min(1.0, nAction * 0.5);
    vec[59] = math.min(1.0, nContainer * 0.5);
    vec[60] = (nAsset > 0 && nAction > 0 && nContainer > 0)
        ? 1.0
        : ((nAsset > 0 && nContainer > 0) ? 0.65 : 0.0);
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

  List<TermMatch> findMatches(String text) {
    final seen = <String>{};
    final out = <TermMatch>[];
    for (final (rx, e) in _compiled) {
      final m = rx.firstMatch(text);
      if (m == null) continue;
      if (!seen.add('${e.category}|${e.glossZh}')) continue;
      out.add(TermMatch(
          category: e.category,
          term: m.group(0)!,
          weight: e.weight,
          glossEn: e.glossEn,
          glossZh: e.glossZh));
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

  /// Builds a [DetectionResult]; [scoreOverride] lets the ONNX path inject the model score.
  DetectionResult explain(String text, {double? scoreOverride, String? engineName, double latencyMs = 0}) {
    final matches = findMatches(text);
    final cats = matches.map((m) => m.category).toSet();
    var total = matches.fold<double>(0, (a, m) => a + m.weight);
    if (cats.length > 1) total += 8.0 * (cats.length - 1);
    final heuristicScore = matches.isEmpty ? 4.0 : (total > 100 ? 100.0 : double.parse(total.toStringAsFixed(1)));
    final score = scoreOverride != null
        ? double.parse(((scoreOverride * 0.65) + (heuristicScore * 0.35)).clamp(0.0, 100.0).toStringAsFixed(1))
        : heuristicScore;
    final effectiveScore = scoreOverride != null && scoreOverride > score ? double.parse(scoreOverride.toStringAsFixed(1)) : score;

    String key;
    if (cats.contains('CLCA') && cats.contains('FFLA')) {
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

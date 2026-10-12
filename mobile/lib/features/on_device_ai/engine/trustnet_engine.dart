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
/// otherwise the deterministic lexicon engine.
Future<TrustNetEngine> createTrustNetEngine() async {
  final fallback = HeuristicTrustNetEngine();
  return platform.createPlatformEngine(fallback);
}

typedef _Compiled = (RegExp, LexEntry);

/// Deterministic, explainable fast-path scorer (also provides explanations for the ONNX path).
class HeuristicTrustNetEngine implements TrustNetEngine {
  HeuristicTrustNetEngine()
      : _compiled = [
          for (final e in kLexicon) (RegExp(e.pattern, caseSensitive: false), e),
        ];

  final List<_Compiled> _compiled;

  @override
  String get name => 'Heuristic-Lexicon (V55 fallback)';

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

  /// Binary lexicon feature vector (the input layout expected by the V55 ONNX graph).
  List<double> featureVector(String text) =>
      [for (final c in _compiled) c.$1.hasMatch(text) ? 1.0 : 0.0];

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
    return out;
  }

  /// Builds a [DetectionResult]; [scoreOverride] lets the ONNX path inject the model score.
  DetectionResult explain(String text, {double? scoreOverride, String? engineName, double latencyMs = 0}) {
    final matches = findMatches(text);
    final cats = matches.map((m) => m.category).toSet();
    var total = matches.fold<double>(0, (a, m) => a + m.weight);
    if (cats.length > 1) total += 8.0 * (cats.length - 1);
    final heuristicScore = matches.isEmpty ? 4.0 : (total > 100 ? 100.0 : double.parse(total.toStringAsFixed(1)));
    final score = scoreOverride ?? heuristicScore;

    String key;
    if (cats.contains('CLCA') && cats.contains('FFLA')) {
      key = 'CUSTODY';
    } else if (cats.isEmpty) {
      key = 'SAFE';
    } else {
      key = cats.reduce((a, b) {
        int w(String c) => matches.where((m) => m.category == c).fold(0, (s, m) => s + m.weight);
        return w(a) >= w(b) ? a : b;
      });
    }
    return DetectionResult(
      score: score,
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

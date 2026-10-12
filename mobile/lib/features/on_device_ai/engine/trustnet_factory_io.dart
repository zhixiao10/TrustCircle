import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:onnxruntime/onnxruntime.dart';

import '../models/detection_result.dart';
import 'trustnet_engine.dart';

const String kV55ModelAsset = 'assets/models/v55_champion_quantized.onnx';

/// Native platforms: use ONNX Runtime when the TrustNet V55 INT8 model is bundled.
Future<TrustNetEngine> createPlatformEngine(HeuristicTrustNetEngine fallback) async {
  try {
    final data = await rootBundle.load(kV55ModelAsset);
    final engine = OnnxTrustNetEngine._(fallback);
    await engine._init(data.buffer.asUint8List());
    return engine;
  } catch (e) {
    debugPrint('[TrustNet] V55 ONNX model unavailable ($e); using lexicon engine.');
    return fallback;
  }
}

/// On-device fast path (<0.28 ms target) backed by `onnxruntime`.
/// The lexicon engine still supplies the human-readable explanation (matched terms/snippets).
class OnnxTrustNetEngine implements TrustNetEngine {
  OnnxTrustNetEngine._(this._explainer);

  final HeuristicTrustNetEngine _explainer;
  OrtSession? _session;

  Future<void> _init(Uint8List bytes) async {
    OrtEnv.instance.init();
    _session = OrtSession.fromBuffer(bytes, OrtSessionOptions());
  }

  @override
  String get name => 'TrustNet-V55-Quantized-INT8 (ONNX)';

  @override
  Future<DetectionResult> analyze(String text) async {
    final session = _session;
    if (session == null) return _explainer.analyze(text);
    final sw = Stopwatch()..start();
    OrtValueTensor? input;
    OrtRunOptions? runOptions;
    try {
      final features = Float32List.fromList(_explainer.featureVector(text));
      input = OrtValueTensor.createTensorWithDataList(features, [1, features.length]);
      runOptions = OrtRunOptions();
      final outputs = session.run(runOptions, {'input': input});
      final raw = outputs.first?.value;
      var p = _firstNumber(raw);
      if (p < 0 || p > 1) p = 1 / (1 + math.exp(-p)); // logit -> probability
      for (final o in outputs) {
        o?.release();
      }
      sw.stop();
      return _explainer.explain(
        text,
        scoreOverride: RiskThresholds.scoreFromProbability(p),
        engineName: name,
        latencyMs: sw.elapsedMicroseconds / 1000.0,
      );
    } catch (e) {
      debugPrint('[TrustNet] ONNX inference failed ($e); falling back.');
      return _explainer.analyze(text);
    } finally {
      input?.release();
      runOptions?.release();
    }
  }

  static double _firstNumber(Object? v) {
    if (v is num) return v.toDouble();
    if (v is List && v.isNotEmpty) return _firstNumber(v.first);
    throw StateError('Unexpected ONNX output: $v');
  }

  @override
  void dispose() {
    _session?.release();
    OrtEnv.instance.release();
    _session = null;
  }
}

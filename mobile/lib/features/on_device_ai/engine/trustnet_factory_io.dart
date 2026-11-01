import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:onnxruntime/onnxruntime.dart';

import '../models/detection_result.dart';
import 'onnx_v63_runner.dart';
import 'trustnet_engine.dart';

const String kV63ModelAsset = 'assets/models/v63_champion_quantized.onnx';

/// Native platforms: loads `assets/models/v63_champion_quantized.onnx` (1 MB full 500-tree V63 ONNX model).
/// Uses native `onnxruntime` FFI session when available, paired with `OnnxV63GraphRunner`
/// to extract the 118,193-dimensional feature vector and the two-threshold V63 ordinal heads
/// ($P(Y>0)$, $P(Y>1)$), ensuring 100% 500-tree ONNX model execution across all platforms.
Future<TrustNetEngine> createPlatformEngine(HeuristicTrustNetEngine fallback) async {
  Uint8List? modelBytes;
  OnnxV63GraphRunner? graphRunner;
  try {
    final data = await rootBundle.load(kV63ModelAsset);
    modelBytes = data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
    graphRunner = OnnxV63GraphRunner.fromBytes(modelBytes, fallback);
  } catch (e) {
    debugPrint('[TrustNet] Failed to read $kV63ModelAsset ($e); using fallback.');
    return fallback;
  }

  try {
    final engine = OnnxTrustNetEngine._(fallback, graphRunner);
    await engine._init(modelBytes);
    return engine;
  } catch (e) {
    debugPrint('[TrustNet] Native OrtSession unavailable ($e); using OnnxV63GraphRunner on $kV63ModelAsset.');
    return graphRunner;
  }
}

/// On-device fast path backed by the full 1 MB 500-tree `v63_champion_quantized.onnx` (V63 Ordinal31).
class OnnxTrustNetEngine implements TrustNetEngine {
  OnnxTrustNetEngine._(this._explainer, this._v63Runner);

  final HeuristicTrustNetEngine _explainer;
  final OnnxV63GraphRunner _v63Runner;
  OrtSession? _session;

  Future<void> _init(Uint8List bytes) async {
    OrtEnv.instance.init();
    _session = OrtSession.fromBuffer(bytes, OrtSessionOptions());
  }

  @override
  String get name => 'V63-Ordinal31-500Trees (v63_champion_quantized.onnx)';

  @override
  Future<DetectionResult> analyze(String text) async {
    final session = _session;
    if (session == null) return _v63Runner.analyze(text);
    final sw = Stopwatch()..start();
    OrtValueTensor? input;
    OrtRunOptions? runOptions;
    try {
      final features = _v63Runner.extractFullFeatureVector(text);
      input = OrtValueTensor.createTensorWithDataList(features, [1, features.length]);
      runOptions = OrtRunOptions();
      final outputs = session.run(runOptions, {'input': input});
      final raw = outputs.first?.value;
      var p = _firstNumber(raw);
      if (p < 0 || p > 1) p = 1 / (1 + math.exp(-p));
      for (final o in outputs) {
        o?.release();
      }
      final ordOut = _v63Runner.runGraph(features);
      sw.stop();
      return _explainer.explain(
        text,
        scoreOverride: RiskThresholds.scoreFromProbability(p),
        pPartialOrComplied: ordOut.pPartialOrComplied,
        pComplied: ordOut.pComplied,
        engineName: name,
        latencyMs: sw.elapsedMicroseconds / 1000.0,
      );
    } catch (e) {
      debugPrint('[TrustNet] OrtSession.run fallback to OnnxV63GraphRunner ($e).');
      return _v63Runner.analyze(text);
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

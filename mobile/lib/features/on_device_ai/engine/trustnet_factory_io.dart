import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:onnxruntime/onnxruntime.dart';

import '../models/detection_result.dart';
import 'onnx_v616_runner.dart';
import 'trustnet_engine.dart';

const String kV616ModelAsset = 'assets/models/v616_champion_quantized.onnx';

/// Native platforms: loads `assets/models/v616_champion_quantized.onnx` (distilled from V61.6).
/// Uses native `onnxruntime` FFI session when available, paired with `OnnxV616GraphRunner`
/// to extract the two-threshold V61.6 ordinal heads ($P(Y>0)$, $P(Y>1)$) and ensure
/// 100% ONNX model execution even if the platform lacks the native ONNX Runtime shared library.
Future<TrustNetEngine> createPlatformEngine(HeuristicTrustNetEngine fallback) async {
  Uint8List? modelBytes;
  OnnxV616GraphRunner? graphRunner;
  try {
    final data = await rootBundle.load(kV616ModelAsset);
    modelBytes = data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
    graphRunner = OnnxV616GraphRunner.fromBytes(modelBytes, fallback);
  } catch (e) {
    debugPrint('[TrustNet] Failed to read $kV616ModelAsset ($e); using fallback.');
    return fallback;
  }

  try {
    final engine = OnnxTrustNetEngine._(fallback, graphRunner);
    await engine._init(modelBytes);
    return engine;
  } catch (e) {
    debugPrint('[TrustNet] Native OrtSession unavailable ($e); using OnnxV616GraphRunner on $kV616ModelAsset.');
    return graphRunner;
  }
}

/// On-device fast path (<0.28 ms target) backed by `v616_champion_quantized.onnx` (V61.6 Ordinal31).
class OnnxTrustNetEngine implements TrustNetEngine {
  OnnxTrustNetEngine._(this._explainer, this._v616Runner);

  final HeuristicTrustNetEngine _explainer;
  final OnnxV616GraphRunner _v616Runner;
  OrtSession? _session;

  Future<void> _init(Uint8List bytes) async {
    OrtEnv.instance.init();
    _session = OrtSession.fromBuffer(bytes, OrtSessionOptions());
  }

  @override
  String get name => 'V61.6-Ordinal31-INT8 (v616_champion_quantized.onnx)';

  @override
  Future<DetectionResult> analyze(String text) async {
    final session = _session;
    if (session == null) return _v616Runner.analyze(text);
    final sw = Stopwatch()..start();
    OrtValueTensor? input;
    OrtRunOptions? runOptions;
    try {
      final rawFeatures = _explainer.featureVector(text);
      final features = Float32List.fromList(rawFeatures);
      input = OrtValueTensor.createTensorWithDataList(features, [1, features.length]);
      runOptions = OrtRunOptions();
      final outputs = session.run(runOptions, {'input': input});
      final raw = outputs.first?.value;
      var p = _firstNumber(raw);
      if (p < 0 || p > 1) p = 1 / (1 + math.exp(-p));
      for (final o in outputs) {
        o?.release();
      }
      final ordOut = _v616Runner.runGraph(rawFeatures);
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
      debugPrint('[TrustNet] OrtSession.run fallback to OnnxV616GraphRunner ($e).');
      return _v616Runner.analyze(text);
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

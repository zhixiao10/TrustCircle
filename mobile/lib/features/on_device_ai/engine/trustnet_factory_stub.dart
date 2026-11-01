import 'package:flutter/foundation.dart';

import 'onnx_v63_runner.dart';
import 'trustnet_engine.dart';

/// Web / platforms without `dart:ffi`: loads and executes `assets/models/v63_champion_quantized.onnx`
/// directly via the pure-Dart ONNX V63 protobuf tensor runner.
Future<TrustNetEngine> createPlatformEngine(HeuristicTrustNetEngine fallback) async {
  try {
    return await OnnxV63GraphRunner.fromAsset(fallback);
  } catch (e) {
    debugPrint('[TrustNet-Web] V63 ONNX asset load failed ($e); falling back to lexicon engine.');
    return fallback;
  }
}

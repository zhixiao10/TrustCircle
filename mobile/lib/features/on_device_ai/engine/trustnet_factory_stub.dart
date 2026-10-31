import 'package:flutter/foundation.dart';

import 'onnx_v616_runner.dart';
import 'trustnet_engine.dart';

/// Web / platforms without `dart:ffi`: loads and executes `assets/models/v616_champion_quantized.onnx`
/// directly via the pure-Dart ONNX V61.6 protobuf tensor runner.
Future<TrustNetEngine> createPlatformEngine(HeuristicTrustNetEngine fallback) async {
  try {
    return await OnnxV616GraphRunner.fromAsset(fallback);
  } catch (e) {
    debugPrint('[TrustNet-Web] V61.6 ONNX asset load failed ($e); falling back to lexicon engine.');
    return fallback;
  }
}

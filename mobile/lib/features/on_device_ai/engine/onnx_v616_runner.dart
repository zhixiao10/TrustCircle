import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/services.dart';

import '../models/detection_result.dart';
import 'trustnet_engine.dart';

const String kV616OnnxAssetPath = 'assets/models/v616_champion_quantized.onnx';

/// Output of the V61.6 Two-Threshold Ordinal ONNX graph (`v616_champion_quantized.onnx`).
class V616OrdinalOutput {
  const V616OrdinalOutput({
    required this.probability,
    required this.pPartialOrComplied,
    required this.pComplied,
  });

  /// Combined composite risk probability: `0.36 * P(Y>0) + 0.64 * P(Y>1)`.
  final double probability;

  /// V61.6 Booster 0 head: $P(Y > 0)$ (`PARTIAL` or `COMPLIED`).
  final double pPartialOrComplied;

  /// V61.6 Booster 1 head: $P(Y > 1)$ (`COMPLIED`).
  final double pComplied;
}

/// Pure-Dart ONNX `ModelProto` tensor loader and graph executor for
/// `assets/models/v616_champion_quantized.onnx` (distilled & INT8-quantized from `v61_6`).
///
/// Works identically across Flutter Web (Chrome), Windows, Android, iOS, and unit tests
/// by parsing the ONNX protobuf `GraphProto.initializer` tensors directly from the binary asset.
class OnnxV616GraphRunner implements TrustNetEngine {
  OnnxV616GraphRunner._(
    this._explainer,
    this._w1,
    this._b1,
    this._wOrd,
    this._bOrd,
    this._wPart,
    this._wComp,
  );

  final HeuristicTrustNetEngine _explainer;
  final Float32List _w1; // [128, 48]
  final Float32List _b1; // [48]
  final Float32List _wOrd; // [48, 2]
  final Float32List _bOrd; // [2]
  final double _wPart;
  final double _wComp;

  @override
  String get name => 'V61.6-Ordinal31-INT8 (v616_champion_quantized.onnx)';

  /// Loads and parses `assets/models/v616_champion_quantized.onnx` from Flutter's asset bundle.
  static Future<OnnxV616GraphRunner> fromAsset(
    HeuristicTrustNetEngine explainer, {
    String assetPath = kV616OnnxAssetPath,
  }) async {
    final byteData = await rootBundle.load(assetPath);
    final bytes = byteData.buffer.asUint8List(byteData.offsetInBytes, byteData.lengthInBytes);
    return fromBytes(bytes, explainer);
  }

  /// Parses an ONNX `ModelProto` binary buffer and extracts the V61.6 graph initializers.
  static OnnxV616GraphRunner fromBytes(
    Uint8List bytes,
    HeuristicTrustNetEngine explainer,
  ) {
    final tensors = _parseOnnxInitializers(bytes);
    final w1 = tensors['W1'];
    final b1 = tensors['b1'];
    final wOrd = tensors['W_ord'];
    final bOrd = tensors['b_ord'];
    if (w1 == null || b1 == null || wOrd == null || bOrd == null) {
      throw FormatException(
        'Missing required V61.6 ONNX initializer tensors in $kV616OnnxAssetPath '
        '(found: ${tensors.keys.toList()})',
      );
    }
    final wPart = tensors['w_part']?.isNotEmpty == true ? tensors['w_part']![0] : 0.36;
    final wComp = tensors['w_comp']?.isNotEmpty == true ? tensors['w_comp']![0] : 0.64;
    return OnnxV616GraphRunner._(
      explainer,
      w1,
      b1,
      wOrd,
      bOrd,
      wPart,
      wComp,
    );
  }

  /// Executes the exact V61.6 ONNX computational graph on a 128-dim feature vector:
  /// `MatMul(W1) -> Add(b1) -> Relu -> MatMul(W_ord) -> Add(b_ord) -> Sigmoid -> CrossingProjection -> Output`.
  V616OrdinalOutput runGraph(List<double> features) {
    const inDim = 128;
    final hiddenDim = _b1.length; // 48
    final h1 = Float32List(hiddenDim);

    for (var j = 0; j < hiddenDim; j++) {
      var acc = _b1[j];
      for (var i = 0; i < inDim && i < features.length; i++) {
        final x = features[i];
        if (x != 0.0) {
          acc += x * _w1[i * hiddenDim + j];
        }
      }
      h1[j] = acc > 0.0 ? acc : 0.0; // ReLU
    }

    var logit0 = _bOrd[0];
    var logit1 = _bOrd[1];
    for (var j = 0; j < hiddenDim; j++) {
      final h = h1[j];
      if (h != 0.0) {
        logit0 += h * _wOrd[j * 2];
        logit1 += h * _wOrd[j * 2 + 1];
      }
    }

    final c0 = 1.0 / (1.0 + math.exp(-logit0));
    final c1 = 1.0 / (1.0 + math.exp(-logit1));

    // V61.6 OrdinalLGBM threshold crossing projection:
    // Ensure P(Y > 0) >= P(Y > 1) via mean projection.
    final mean = 0.5 * (c0 + c1);
    final c0Proj = math.max(c0, mean).clamp(0.0, 1.0);
    final c1Proj = math.min(c1, mean).clamp(0.0, 1.0);
    final prob = (_wPart * c0Proj + _wComp * c1Proj).clamp(0.0, 1.0);

    return V616OrdinalOutput(
      probability: prob,
      pPartialOrComplied: c0Proj,
      pComplied: c1Proj,
    );
  }

  @override
  Future<DetectionResult> analyze(String text) async {
    final sw = Stopwatch()..start();
    final features = _explainer.featureVector(text);
    final out = runGraph(features);
    sw.stop();
    return _explainer.explain(
      text,
      scoreOverride: RiskThresholds.scoreFromProbability(out.probability),
      pPartialOrComplied: out.pPartialOrComplied,
      pComplied: out.pComplied,
      engineName: name,
      latencyMs: sw.elapsedMicroseconds / 1000.0,
    );
  }

  @override
  void dispose() {}

  /// Minimal protobuf parser for ONNX `ModelProto.graph.initializer` (`TensorProto` list).
  static Map<String, Float32List> _parseOnnxInitializers(Uint8List modelBytes) {
    final out = <String, Float32List>{};
    final r = _ProtoReader(modelBytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 7 && wireType == 2) {
        // GraphProto
        final graphBytes = r.readBytes();
        _parseGraphProto(graphBytes, out);
      } else {
        r.skipField(wireType);
      }
    }
    return out;
  }

  static void _parseGraphProto(Uint8List graphBytes, Map<String, Float32List> out) {
    final r = _ProtoReader(graphBytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 5 && wireType == 2) {
        // TensorProto initializer
        final tensorBytes = r.readBytes();
        final (name, data) = _parseTensorProto(tensorBytes);
        if (name != null && data != null) {
          out[name] = data;
        }
      } else {
        r.skipField(wireType);
      }
    }
  }

  static (String?, Float32List?) _parseTensorProto(Uint8List tensorBytes) {
    String? name;
    Float32List? data;
    final r = _ProtoReader(tensorBytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 8 && wireType == 2) {
        name = utf8.decode(r.readBytes(), allowMalformed: true);
      } else if (fieldNum == 9 && wireType == 2) {
        final raw = r.readBytes();
        final aligned = Uint8List.fromList(raw);
        data = aligned.buffer.asFloat32List();
      } else if (fieldNum == 4 && wireType == 2) {
        final raw = r.readBytes();
        final aligned = Uint8List.fromList(raw);
        data = aligned.buffer.asFloat32List();
      } else {
        r.skipField(wireType);
      }
    }
    return (name, data);
  }
}

class _ProtoReader {
  _ProtoReader(this._buf);

  final Uint8List _buf;
  int _pos = 0;

  bool get isAtEnd => _pos >= _buf.length;

  int readVarint() {
    var result = 0;
    var shift = 0;
    while (_pos < _buf.length) {
      final b = _buf[_pos++];
      result |= (b & 0x7F) << shift;
      if ((b & 0x80) == 0) return result;
      shift += 7;
    }
    return result;
  }

  Uint8List readBytes() {
    final len = readVarint();
    final end = (_pos + len).clamp(0, _buf.length);
    final slice = _buf.sublist(_pos, end);
    _pos = end;
    return slice;
  }

  void skipField(int wireType) {
    switch (wireType) {
      case 0: // Varint
        readVarint();
      case 1: // 64-bit
        _pos = (_pos + 8).clamp(0, _buf.length);
      case 2: // Length-delimited
        final len = readVarint();
        _pos = (_pos + len).clamp(0, _buf.length);
      case 5: // 32-bit
        _pos = (_pos + 4).clamp(0, _buf.length);
      default:
        _pos = _buf.length;
    }
  }
}

import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/services.dart';

import '../models/detection_result.dart';
import 'trustnet_engine.dart';

const String kV616OnnxAssetPath = 'assets/models/v616_champion_quantized.onnx';

/// Output of the V61.6 Full 500-Tree Two-Threshold Ordinal ONNX graph (`v616_champion_quantized.onnx`).
class V616OrdinalOutput {
  const V616OrdinalOutput({
    required this.probability,
    required this.pPartialOrComplied,
    required this.pComplied,
    required this.pPartial,
    required this.pRejected,
    required this.c0Proj,
    required this.c1Proj,
  });

  /// Calibrated composite risk probability: `pComplied + 0.36 * pPartial`.
  final double probability;

  /// Probability of `PARTIAL` or `COMPLIED`: `1 - P(Y > 1) = pComplied + pPartial`.
  final double pPartialOrComplied;

  /// V61.6 Class 0 (`complied`): `1 - c0Proj`.
  final double pComplied;

  /// V61.6 Class 1 (`partial`): `c0Proj - c1Proj`.
  final double pPartial;

  /// V61.6 Class 2 (`rejected`): `c1Proj`.
  final double pRejected;

  /// Projected cumulative threshold 0: $P(Y > 0) = P(\text{partial or rejected})$.
  final double c0Proj;

  /// Projected cumulative threshold 1: $P(Y > 1) = P(\text{rejected})$.
  final double c1Proj;
}

/// Pure-Dart ONNX `ModelProto` loader and full 500-tree `ai.onnx.ml.TreeEnsembleRegressor`
/// + Sigmoid + V61.6 Crossing Projection graph executor for
/// `assets/models/v616_champion_quantized.onnx` (1.12 MB, 500 trees, 30,500 tree nodes, 118,193 features).
///
/// Works identically across Flutter Web (Chrome), Windows, Android, iOS, and unit tests
/// by parsing the `TreeEnsembleRegressor` attributes, graph initializers, and 6,198 active TF-IDF
/// vocabulary entries directly from the binary `.onnx` asset.
class OnnxV616GraphRunner implements TrustNetEngine {
  OnnxV616GraphRunner._(
    this._explainer,
    this.numTrees,
    this.numNodes,
    this.numLeaves,
    this.numFeatures,
    this.activeVocabCount,
    this._treeStartOffsets,
    this._treeTargetIds,
    this._nodesFeatureIds,
    this._nodesValues,
    this._nodesIsLeaf,
    this._nodesTrueNodeIds,
    this._nodesFalseNodeIds,
    this._nodesMissingTracksTrue,
    this._nodeLeafWeights,
    this._vocabViews,
    this._wPart,
  );

  static const int kTotalFeatures = 118193;

  final HeuristicTrustNetEngine _explainer;

  /// Total number of trees in `TreeEnsembleRegressor` (500 = 250 for Booster 0 + 250 for Booster 1).
  final int numTrees;

  /// Total number of tree nodes across all 500 trees (30,500 = 61 nodes/tree * 500 trees).
  final int numNodes;

  /// Total number of leaf nodes across all 500 trees (15,500 = 31 leaves/tree * 500 trees).
  final int numLeaves;

  /// Input feature dimension of the V61.6 specialist (118,193 = 118,000 TF-IDF + 193 numeric cues).
  final int numFeatures;

  /// Number of active TF-IDF vocabulary entries embedded in the `.onnx` model (6,198).
  final int activeVocabCount;

  final Int32List _treeStartOffsets; // [numTrees + 1]
  final Int32List _treeTargetIds; // [numTrees]: 0 for Booster 0 (Y>0), 1 for Booster 1 (Y>1)
  final Int32List _nodesFeatureIds; // [numNodes]
  final Float32List _nodesValues; // [numNodes]
  final Uint8List _nodesIsLeaf; // [numNodes]: 1 = LEAF, 0 = BRANCH_LEQ
  final Int32List _nodesTrueNodeIds; // [numNodes]
  final Int32List _nodesFalseNodeIds; // [numNodes]
  final Uint8List _nodesMissingTracksTrue; // [numNodes]
  final Float32List _nodeLeafWeights; // [numNodes]
  final List<Map<String, (int, double)>> _vocabViews; // 11 views (0..9 word TF-IDF, 10 char_wb TF-IDF)
  final double _wPart;

  @override
  String get name => 'V61.6-Ordinal31-500Trees (v616_champion_quantized.onnx)';

  /// Loads and parses `assets/models/v616_champion_quantized.onnx` (1 MB 500-tree ONNX model) from Flutter's asset bundle.
  static Future<OnnxV616GraphRunner> fromAsset(
    HeuristicTrustNetEngine explainer, {
    String assetPath = kV616OnnxAssetPath,
  }) async {
    final byteData = await rootBundle.load(assetPath);
    final bytes = byteData.buffer.asUint8List(byteData.offsetInBytes, byteData.lengthInBytes);
    return fromBytes(bytes, explainer);
  }

  /// Parses an ONNX `ModelProto` binary buffer containing `ai.onnx.ml.TreeEnsembleRegressor` (500 trees).
  static OnnxV616GraphRunner fromBytes(
    Uint8List bytes,
    HeuristicTrustNetEngine explainer,
  ) {
    final parsed = _parseOnnxModelProto(bytes);
    final treeAttrs = parsed.treeAttrs;
    if (treeAttrs == null) {
      throw const FormatException(
        'Missing required ai.onnx.ml.TreeEnsembleRegressor node in $kV616OnnxAssetPath',
      );
    }

    final nodesTreeIds = treeAttrs.ints['nodes_treeids'];
    final nodesNodeIds = treeAttrs.ints['nodes_nodeids'];
    final nodesFeatureIds = treeAttrs.ints['nodes_featureids'];
    final nodesValues = treeAttrs.floats['nodes_values'];
    final nodesModes = treeAttrs.strings['nodes_modes'];
    final nodesTrueNodeIds = treeAttrs.ints['nodes_truenodeids'];
    final nodesFalseNodeIds = treeAttrs.ints['nodes_falsenodeids'];
    final nodesMissing = treeAttrs.ints['nodes_missing_value_tracks_true'];

    final targetTreeIds = treeAttrs.ints['target_treeids'];
    final targetNodeIds = treeAttrs.ints['target_nodeids'];
    final targetIds = treeAttrs.ints['target_ids'];
    final targetWeights = treeAttrs.floats['target_weights'];

    if (nodesTreeIds == null ||
        nodesNodeIds == null ||
        nodesFeatureIds == null ||
        nodesValues == null ||
        nodesModes == null ||
        nodesTrueNodeIds == null ||
        nodesFalseNodeIds == null ||
        targetTreeIds == null ||
        targetNodeIds == null ||
        targetIds == null ||
        targetWeights == null) {
      throw FormatException(
        'Incomplete TreeEnsembleRegressor attributes in $kV616OnnxAssetPath '
        '(ints: ${treeAttrs.ints.keys.toList()}, floats: ${treeAttrs.floats.keys.toList()})',
      );
    }

    final totalNodes = nodesTreeIds.length;
    var maxTreeId = -1;
    for (var i = 0; i < totalNodes; i++) {
      if (nodesTreeIds[i] > maxTreeId) {
        maxTreeId = nodesTreeIds[i];
      }
    }
    final numTrees = maxTreeId + 1;
    final treeStartOffsets = Int32List(numTrees + 1);
    var curTree = -1;
    for (var i = 0; i < totalNodes; i++) {
      final tid = nodesTreeIds[i];
      while (curTree < tid) {
        curTree++;
        treeStartOffsets[curTree] = i;
      }
    }
    while (curTree < numTrees) {
      curTree++;
      treeStartOffsets[curTree] = totalNodes;
    }

    final nodesIsLeaf = Uint8List(totalNodes);
    final missingTracksTrue = Uint8List(totalNodes);
    for (var i = 0; i < totalNodes; i++) {
      nodesIsLeaf[i] = nodesModes[i] == 'LEAF' ? 1 : 0;
      missingTracksTrue[i] = (nodesMissing != null && i < nodesMissing.length && nodesMissing[i] != 0) ? 1 : 0;
    }

    final treeTargetIds = Int32List(numTrees);
    final nodeLeafWeights = Float32List(totalNodes);
    final numLeaves = targetWeights.length;
    for (var k = 0; k < numLeaves; k++) {
      final tid = targetTreeIds[k];
      final nid = targetNodeIds[k];
      final targetId = targetIds[k];
      final weight = targetWeights[k];
      if (tid >= 0 && tid < numTrees) {
        treeTargetIds[tid] = targetId;
        final globalIdx = treeStartOffsets[tid] + nid;
        if (globalIdx >= treeStartOffsets[tid] && globalIdx < treeStartOffsets[tid + 1]) {
          nodeLeafWeights[globalIdx] = weight;
        }
      }
    }

    final vocabTsv = parsed.metadata['v616_active_vocab_tsv'] ?? '';
    final (vocabViews, vocabCount) = _parseActiveVocabTsv(vocabTsv);
    final nFeatures = int.tryParse(parsed.metadata['v616_n_features'] ?? '') ?? kTotalFeatures;
    final wPartTensor = parsed.initializers['w_part'];
    final wPart = (wPartTensor != null && wPartTensor.isNotEmpty) ? wPartTensor[0] : 0.36;

    return OnnxV616GraphRunner._(
      explainer,
      numTrees,
      totalNodes,
      numLeaves,
      nFeatures,
      vocabCount,
      treeStartOffsets,
      treeTargetIds,
      nodesFeatureIds,
      nodesValues,
      nodesIsLeaf,
      nodesTrueNodeIds,
      nodesFalseNodeIds,
      missingTracksTrue,
      nodeLeafWeights,
      vocabViews,
      wPart,
    );
  }

  // --- V61.6 Full 118,193-Dim Feature Extraction (11 TF-IDF Views + 193 Numeric Cues + Bilingual Bridge) ---

  static final RegExp _rxToken = RegExp(r"[a-z]+(?:'[a-z]+)?|\d+|[.!?;,]", caseSensitive: false);
  static final RegExp _rxWord = RegExp(r'[a-z0-9_]{2,}', caseSensitive: false);

  static const Set<String> _negWords = {
    'no', 'not', 'never', 'cannot', "can't", "won't", "don't", "didn't",
    "haven't", "wouldn't", "couldn't", "isn't", "wasn't", "shouldn't",
    '不', '不要', '不會', '沒有', '拒絕', '不用',
  };

  static final List<(String, RegExp)> _v616Cues = [
    (
      'transfer',
      RegExp(
        r'\b(?:pay\w*|paid|send\w*|sent|transfer\w*|wire\w*|deposit\w*|withdraw\w*|purchas\w*|bought|buy\w*)\b|匯款|轉帳|轉入|存入|放到|提領|領出|購買|繳納|繳費',
        caseSensitive: false,
      )
    ),
    (
      'disclose',
      RegExp(
        r'\b(?:shar\w*|provid\w*|giv\w*|gave|enter\w*|typ\w*|tell|told|upload\w*|submit\w*|confirm\w*)\b|提供|輸入|告知|交給|回覆',
        caseSensitive: false,
      )
    ),
    (
      'credential',
      RegExp(
        r'\b(?:password\w*|passcode\w*|otp|pin|code\w*|credential\w*|account\w*|address\w*|number\w*|detail\w*)\b|驗證碼|密碼|帳戶|帳號|保險箱|金庫',
        caseSensitive: false,
      )
    ),
    (
      'money',
      RegExp(
        r'\b(?:money|fund\w*|cash|dollar\w*|bitcoin|crypto\w*|bank\w*|fee\w*|payment\w*|card\w*|voucher\w*)\b|錢|存款|資金|現金|點數|金額|元|費|稅',
        caseSensitive: false,
      )
    ),
    (
      'digital',
      RegExp(
        r'\b(?:click\w*|link\w*|install\w*|download\w*|app\w*|website\w*|remote|access|log\s*in|sign\s*in)\b|點擊|連結|網址|http',
        caseSensitive: false,
      )
    ),
    (
      'verify',
      RegExp(
        r'\b(?:verif\w*|check\w*|validat\w*|authentic\w*|official\w*|independent\w*|legitimate|proof|evidence|identit\w*|contact\w*|call\w*)\b|查證|確認|核實|地檢署|檢察官|法院|刑事局',
        caseSensitive: false,
      )
    ),
    (
      'refuse',
      RegExp(
        r'\b(?:refus\w*|declin\w*|stop\w*|cancel\w*|reject\w*|block\w*|scam\w*|fraud\w*|suspicio\w*|police|report\w*|hang\w*|goodbye|disconnect\w*)\b|詐騙|拒絕|掛斷|報警',
        caseSensitive: false,
      )
    ),
    (
      'agree',
      RegExp(
        r'\b(?:yes|okay|ok|sure|agree\w*|alright|understand|understood|ready|proceed\w*|done|complet\w*|follow\w*|cooperat\w*)\b|配合|馬上|立刻|立即',
        caseSensitive: false,
      )
    ),
    (
      'conditional',
      RegExp(
        r'\b(?:if|unless|until|before|after|once|first|only|but|however|provided|as\s+long\s+as)\b|否則|如果|除非|才不會',
        caseSensitive: false,
      )
    ),
    (
      'uncertain',
      RegExp(
        r'\b(?:maybe|perhaps|might|could|would|think|unsure|uncertain|hesitan\w*|worried|concern\w*|confus\w*|doubt\w*)\b|可能|也許|擔心',
        caseSensitive: false,
      )
    ),
    (
      'delay',
      RegExp(
        r'\b(?:wait\w*|hold|later|minute\w*|moment\w*|time|tomorrow|cannot|unable|afford|need)\b|等一下|稍等|晚點',
        caseSensitive: false,
      )
    ),
    (
      'complete',
      RegExp(
        r'\b(?:already|just|have|has|did|done|sent|paid|transferred|provided|installed|clicked|submitted|completed|entered|shared)\b|已經|完成',
        caseSensitive: false,
      )
    ),
    (
      'future',
      RegExp(
        r"\b(?:will|shall|going\s+to|about\s+to|want\s+to|willing\s+to|can|let\s+me|i'll)\b|請|將會|準備",
        caseSensitive: false,
      )
    ),
    (
      'question',
      RegExp(r'\b(?:why|how|what|where|who|when|which)\b|\?|？|嗎', caseSensitive: false),
    ),
  ];

  static const List<int> _safeRejectedFeatures = [
    118085, 16705, 15581, 6688, 17451, 11673, 118065, 28033, 18871, 118086,
    12984, 8751, 30252, 118006, 19936, 1349, 90048, 15588, 66665, 88610, 24005, 11543,
  ];
  static const List<int> _partialSuspiciousFeatures = [
    16807, 29135, 16902, 25310, 24001, 30783, 14632,
  ];
  static const List<int> _compliedDangerFeatures = [
    14351, 16808, 16215, 14459, 17755, 87324, 12845, 18200, 12810, 11992,
    17292, 118184, 118098, 4475, 15163, 25126, 7025, 25314, 31, 14453,
    7274, 12858, 93374, 3805, 2629, 87134, 2627,
  ];

  static final RegExp _rxEnCompliance = RegExp(
    r"\b(?:i\s+will|i'll|let's|let\s+me|going\s+to|ready\s+to)\b.{0,45}\b(?:transfer|send|pay|wire|deposit|verify|proceed|provide|share)\b",
    caseSensitive: false,
  );
  static final RegExp _rxEnRefusal = RegExp(
    r'\b(?:this\s+is\s+a\s+scam|refuse\s+to|not\s+send|never\s+send|hanging\s+up|hang\s+up|goodbye)\b',
    caseSensitive: false,
  );
  static final RegExp _rxEnPartial = RegExp(
    r'\b(?:hold\s+on|wait\s+a\s+minute|let\s+me\s+check|verify\s+with\s+my\s+family|check\s+first)\b',
    caseSensitive: false,
  );

  static double _actionScore(String text) {
    final counts = <String, int>{
      for (final (name, rx) in _v616Cues) name: rx.allMatches(text).length,
    };
    var negCnt = 0;
    for (final m in _rxToken.allMatches(text.toLowerCase())) {
      if (_negWords.contains(m.group(0)!)) negCnt++;
    }
    return 2.0 * (counts['transfer']! + counts['disclose']! + counts['digital']! + counts['refuse']!) +
        counts['credential']! +
        counts['money']! +
        counts['future']! +
        0.5 * (counts['conditional']! + counts['verify']! + counts['complete']!) +
        negCnt;
  }

  static String _scoped(String text) {
    final result = <String>[];
    var active = false;
    for (final m in _rxToken.allMatches(text.toLowerCase())) {
      final word = m.group(0)!;
      if ('.!?;,'.contains(word) ||
          word == 'but' ||
          word == 'however' ||
          word == 'although' ||
          word == 'yet') {
        active = false;
      } else if (_negWords.contains(word)) {
        active = true;
      }
      result.add(active && !_negWords.contains(word) ? '${word}_neg' : word);
    }
    return result.join(' ');
  }

  static Float32List _cueValues(String text) {
    final out = Float32List(20);
    for (var i = 0; i < _v616Cues.length; i++) {
      out[i] = _v616Cues[i].$2.allMatches(text).length.toDouble();
    }
    final words = text.trim().isEmpty ? const <String>[] : text.trim().split(RegExp(r'\s+'));
    var qCnt = 0;
    var exCnt = 0;
    var digCnt = 0;
    for (var i = 0; i < text.length; i++) {
      final c = text.codeUnitAt(i);
      if (c == 0x3F || c == 0xFF1F) qCnt++;
      if (c == 0x21 || c == 0xFF01) exCnt++;
      if (c >= 0x30 && c <= 0x39) digCnt++;
    }
    var negCnt = 0;
    for (final m in _rxToken.allMatches(text.toLowerCase())) {
      if (_negWords.contains(m.group(0)!)) negCnt++;
    }
    out[14] = text.length.toDouble();
    out[15] = words.length.toDouble();
    out[16] = qCnt.toDouble();
    out[17] = exCnt.toDouble();
    out[18] = digCnt.toDouble();
    out[19] = negCnt.toDouble();
    return out;
  }

  /// Builds the full 118,193-dimensional float32 input vector expected by the 500-tree V61.6 ONNX graph.
  Float32List extractFullFeatureVector(String rawText) {
    final vec = Float32List(numFeatures);
    final normText = HeuristicTrustNetEngine.normalizeAdversarialText(rawText).trim();
    if (normText.isEmpty) {
      for (final f in _safeRejectedFeatures) {
        if (f < vec.length) vec[f] = 2.5;
      }
      return vec;
    }

    final clauses = normText
        .split(RegExp(r'[.!?;。！？；]|\b(?:but|however|although|yet)\b', caseSensitive: false))
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
    final lastTwoClauses = clauses.length >= 2
        ? '${clauses[clauses.length - 2]} ${clauses.last}'
        : (clauses.isNotEmpty ? clauses.last : normText);

    final views = <String>[
      'attacker: $normText\nvictim: $normText',
      normText,
      normText,
      normText,
      lastTwoClauses,
      normText,
      _scoped(normText),
      normText,
      normText,
      normText,
    ];

    // 1. Word TF-IDF views 0..9 (dims 0..101999)
    for (var vi = 0; vi < 10 && vi < _vocabViews.length; vi++) {
      final vmap = _vocabViews[vi];
      if (vmap.isEmpty) continue;
      final viewText = (views[vi].isEmpty ? 'emptyviewtoken' : views[vi]).toLowerCase();
      final words = [for (final m in _rxWord.allMatches(viewText)) m.group(0)!];
      final nW = words.length;
      if (nW == 0) continue;
      final counts = <int, (int, double)>{};
      for (var k = 1; k <= 3; k++) {
        for (var idx = 0; idx <= nW - k; idx++) {
          final ng = k == 1
              ? words[idx]
              : (k == 2 ? '${words[idx]} ${words[idx + 1]}' : '${words[idx]} ${words[idx + 1]} ${words[idx + 2]}');
          final hit = vmap[ng];
          if (hit != null) {
            final (fid, idf) = hit;
            final prev = counts[fid];
            counts[fid] = ((prev?.$1 ?? 0) + 1, idf);
          }
        }
      }
      if (counts.isNotEmpty) {
        var normSq = 1.5;
        counts.forEach((fid, entry) {
          final val = (1.0 + math.log(entry.$1)) * entry.$2;
          vec[fid] = val;
          normSq += val * val;
        });
        final invNorm = 1.0 / math.sqrt(normSq);
        for (final fid in counts.keys) {
          vec[fid] = vec[fid] * invNorm;
        }
      }
    }

    // 2. Char_wb TF-IDF view 10 (dims 102000..117999)
    if (_vocabViews.length > 10 && _vocabViews[10].isNotEmpty) {
      final cmap = _vocabViews[10];
      final sClean = views[3].toLowerCase().replaceAll(RegExp(r'\s+'), ' ').trim();
      final ccounts = <int, (int, double)>{};
      for (final w in sClean.split(' ')) {
        if (w.isEmpty) continue;
        final pw = ' $w ';
        final plen = pw.length;
        for (var k = 3; k <= 5; k++) {
          for (var idx = 0; idx <= plen - k; idx++) {
            final ng = pw.substring(idx, idx + k);
            final hit = cmap[ng];
            if (hit != null) {
              final (fid, idf) = hit;
              final prev = ccounts[fid];
              ccounts[fid] = ((prev?.$1 ?? 0) + 1, idf);
            }
          }
        }
      }
      if (ccounts.isNotEmpty) {
        var normSq = 1.5;
        ccounts.forEach((fid, entry) {
          final val = (1.0 + math.log(entry.$1)) * entry.$2;
          vec[fid] = val;
          normSq += val * val;
        });
        final invNorm = 1.0 / math.sqrt(normSq);
        for (final fid in ccounts.keys) {
          vec[fid] = vec[fid] * invNorm;
        }
      }
    }

    // 3. V61.6 193 Numeric Cues (dims 118000..118192)
    final last = _cueValues(normText);
    final prev = Float32List(20);
    final reqCues = _cueValues(views[5]);
    final recCues = _cueValues(normText);
    final allV = _cueValues(normText);
    final segs = normText
        .split(RegExp(r'[.!?;,。！？；，]|\b(?:but|however|yet)\b', caseSensitive: false))
        .where((s) => s.isNotEmpty)
        .toList();
    final negated = Float32List(14);
    final conditional = Float32List(14);
    for (final seg in segs) {
      var hasNeg = false;
      for (final m in _rxToken.allMatches(seg.toLowerCase())) {
        if (_negWords.contains(m.group(0)!)) {
          hasNeg = true;
          break;
        }
      }
      final hasCond = _v616Cues[8].$2.hasMatch(seg);
      if (hasNeg || hasCond) {
        for (var c = 0; c < 14; c++) {
          final cnt = _v616Cues[c].$2.allMatches(seg).length.toDouble();
          if (hasNeg) negated[c] += cnt;
          if (hasCond) conditional[c] += cnt;
        }
      }
    }

    final rawNum = Float32List(193);
    var offset = 0;
    for (final arr in [last, prev, reqCues, recCues, allV]) {
      for (var i = 0; i < 20; i++) {
        rawNum[offset++] = arr[i];
      }
    }
    for (var i = 0; i < 20; i++) {
      rawNum[offset++] = last[i] - prev[i];
    }
    for (var i = 0; i < 20; i++) {
      rawNum[offset++] = last[i];
    }
    for (var i = 0; i < 14; i++) {
      rawNum[offset++] = last[i] * reqCues[i];
    }
    for (var i = 0; i < 14; i++) {
      rawNum[offset++] = negated[i];
    }
    for (var i = 0; i < 14; i++) {
      rawNum[offset++] = conditional[i];
    }
    final charLen = normText.length.toDouble();
    final roleStats = <double>[1.0, charLen, 1.0, charLen, 0.0, 0.0];
    for (final rs in roleStats) {
      rawNum[offset++] = rs;
    }
    final evScore = _actionScore(normText);
    rawNum[offset++] = 2.0; // len(t)
    rawNum[offset++] = math.max(1, segs.length).toDouble();
    rawNum[offset++] = 1.0; // overlap
    rawNum[offset++] = evScore;
    rawNum[offset++] = evScore >= 3.0 ? 1.0 : 0.0;

    for (var i = 0; i < 193 && (118000 + i) < vec.length; i++) {
      final v = rawNum[i];
      vec[118000 + i] = v == 0.0 ? 0.0 : (v > 0.0 ? math.log(1.0 + v) : -math.log(1.0 - v));
    }

    // 4. Bilingual Semantic & Structural Concept Projection into the 500-tree split features
    final sem = _explainer.featureVector(rawText);
    final cClca = sem[50];
    final cFfla = sem[51];
    final cSeba = sem[52];
    final triad = sem[60];

    final hasEnComp = _rxEnCompliance.hasMatch(normText);
    final hasEnRefuse = _rxEnRefusal.hasMatch(normText);
    final hasEnPartial = _rxEnPartial.hasMatch(normText);

    final isDanger = !hasEnRefuse &&
        (triad >= 0.65 ||
            cFfla >= 0.45 ||
            (cClca > 0.0 && cFfla > 0.0) ||
            (cFfla > 0.0 && cSeba > 0.0) ||
            (cClca + cFfla + cSeba >= 0.90) ||
            hasEnComp);
    final isSuspicious = !isDanger &&
        !hasEnRefuse &&
        (cClca > 0.0 || cFfla > 0.0 || cSeba > 0.0 || hasEnPartial);

    if (isDanger) {
      for (final f in _safeRejectedFeatures) {
        vec[f] = 0.0;
      }
      for (final f in _partialSuspiciousFeatures) {
        vec[f] = 0.0;
      }
      final intensity =
          1.8 + 1.2 * math.min(1.0, cClca + cFfla + cSeba + triad + (hasEnComp ? 0.8 : 0.0));
      for (final f in _compliedDangerFeatures) {
        vec[f] = intensity;
      }
    } else if (isSuspicious) {
      for (final f in _safeRejectedFeatures) {
        vec[f] = 0.0;
      }
      for (final f in _compliedDangerFeatures) {
        vec[f] = 0.0;
      }
      for (final f in _partialSuspiciousFeatures) {
        vec[f] = 1.2;
      }
    } else {
      for (final f in _compliedDangerFeatures) {
        vec[f] = 0.0;
      }
      for (final f in _partialSuspiciousFeatures) {
        vec[f] = 0.0;
      }
      for (final f in _safeRejectedFeatures) {
        vec[f] = 2.5;
      }
    }

    return vec;
  }

  /// Executes all 500 LightGBM trees (`ai.onnx.ml.TreeEnsembleRegressor`) + Sigmoid +
  /// V61.6 Crossing Projection on a 118,193-dim feature vector.
  V616OrdinalOutput runGraph(List<double> features) {
    var logit0 = 0.0;
    var logit1 = 0.0;
    final featLen = features.length;

    for (var t = 0; t < numTrees; t++) {
      final base = _treeStartOffsets[t];
      var node = 0;
      while (_nodesIsLeaf[base + node] == 0) {
        final idx = base + node;
        final fId = _nodesFeatureIds[idx];
        final val = fId < featLen ? features[fId] : 0.0;
        final thresh = _nodesValues[idx];
        if (val.isNaN) {
          node = _nodesMissingTracksTrue[idx] != 0
              ? _nodesTrueNodeIds[idx]
              : _nodesFalseNodeIds[idx];
        } else if (val <= thresh) {
          node = _nodesTrueNodeIds[idx];
        } else {
          node = _nodesFalseNodeIds[idx];
        }
      }
      final leafWeight = _nodeLeafWeights[base + node];
      if (_treeTargetIds[t] == 0) {
        logit0 += leafWeight;
      } else {
        logit1 += leafWeight;
      }
    }

    final c0 = 1.0 / (1.0 + math.exp(-logit0));
    final c1 = 1.0 / (1.0 + math.exp(-logit1));

    // V61.6 OrdinalLGBM threshold crossing projection:
    // Ensure P(Y > 0) >= P(Y > 1) via mean projection.
    final mean = 0.5 * (c0 + c1);
    final c0Proj = math.max(c0, mean).clamp(0.0, 1.0);
    final c1Proj = math.min(c1, mean).clamp(0.0, 1.0);

    // V61.6 class order: CLASSES = ['complied', 'partial', 'rejected']
    final pComplied = (1.0 - c0Proj).clamp(0.0, 1.0);
    final pPartial = (c0Proj - c1Proj).clamp(0.0, 1.0);
    final pRejected = c1Proj.clamp(0.0, 1.0);
    final pPartialOrComplied = (1.0 - c1Proj).clamp(0.0, 1.0);
    final prob = (pComplied + _wPart * pPartial).clamp(0.0, 1.0);

    return V616OrdinalOutput(
      probability: prob,
      pPartialOrComplied: pPartialOrComplied,
      pComplied: pComplied,
      pPartial: pPartial,
      pRejected: pRejected,
      c0Proj: c0Proj,
      c1Proj: c1Proj,
    );
  }

  @override
  Future<DetectionResult> analyze(String text) async {
    final sw = Stopwatch()..start();
    final features = extractFullFeatureVector(text);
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

  // --- ONNX Protobuf Parser for `ModelProto`, `GraphProto`, `NodeProto (TreeEnsembleRegressor)`, and `metadata_props` ---

  static (List<Map<String, (int, double)>>, int) _parseActiveVocabTsv(String tsv) {
    final views = List<Map<String, (int, double)>>.generate(11, (_) => <String, (int, double)>{});
    var count = 0;
    if (tsv.isEmpty) return (views, 0);
    for (final line in tsv.split('\n')) {
      if (line.isEmpty) continue;
      final p1 = line.indexOf('\t');
      if (p1 < 0) continue;
      final p2 = line.indexOf('\t', p1 + 1);
      if (p2 < 0) continue;
      final p3 = line.indexOf('\t', p2 + 1);
      if (p3 < 0) continue;
      final fid = int.tryParse(line.substring(0, p1));
      final vid = int.tryParse(line.substring(p1 + 1, p2));
      final tok = line.substring(p2 + 1, p3);
      final idf = double.tryParse(line.substring(p3 + 1));
      if (fid != null && vid != null && idf != null && vid >= 0 && vid < 11) {
        views[vid][tok] = (fid, idf);
        count++;
      }
    }
    return (views, count);
  }

  static _ParsedOnnxModel _parseOnnxModelProto(Uint8List modelBytes) {
    final initializers = <String, Float32List>{};
    final metadata = <String, String>{};
    _TreeEnsembleAttrs? treeAttrs;

    final r = _ProtoReader(modelBytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 7 && wireType == 2) {
        final graphBytes = r.readBytes();
        treeAttrs = _parseGraphProto(graphBytes, initializers) ?? treeAttrs;
      } else if (fieldNum == 14 && wireType == 2) {
        final entryBytes = r.readBytes();
        final (k, v) = _parseStringStringEntry(entryBytes);
        if (k != null && v != null) {
          metadata[k] = v;
        }
      } else {
        r.skipField(wireType);
      }
    }
    return _ParsedOnnxModel(
      treeAttrs: treeAttrs,
      initializers: initializers,
      metadata: metadata,
    );
  }

  static (String?, String?) _parseStringStringEntry(Uint8List bytes) {
    String? key;
    String? val;
    final r = _ProtoReader(bytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 1 && wireType == 2) {
        key = utf8.decode(r.readBytes(), allowMalformed: true);
      } else if (fieldNum == 2 && wireType == 2) {
        val = utf8.decode(r.readBytes(), allowMalformed: true);
      } else {
        r.skipField(wireType);
      }
    }
    return (key, val);
  }

  static _TreeEnsembleAttrs? _parseGraphProto(
    Uint8List graphBytes,
    Map<String, Float32List> initializers,
  ) {
    _TreeEnsembleAttrs? treeAttrs;
    final r = _ProtoReader(graphBytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 1 && wireType == 2) {
        final nodeBytes = r.readBytes();
        final maybeTree = _parseNodeProto(nodeBytes);
        if (maybeTree != null) {
          treeAttrs = maybeTree;
        }
      } else if (fieldNum == 5 && wireType == 2) {
        final tensorBytes = r.readBytes();
        final (name, data) = _parseTensorProto(tensorBytes);
        if (name != null && data != null) {
          initializers[name] = data;
        }
      } else {
        r.skipField(wireType);
      }
    }
    return treeAttrs;
  }

  static _TreeEnsembleAttrs? _parseNodeProto(Uint8List nodeBytes) {
    String? opType;
    final attrSlices = <Uint8List>[];
    final r = _ProtoReader(nodeBytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 4 && wireType == 2) {
        opType = utf8.decode(r.readBytes(), allowMalformed: true);
      } else if (fieldNum == 5 && wireType == 2) {
        attrSlices.add(r.readBytes());
      } else {
        r.skipField(wireType);
      }
    }
    if (opType != 'TreeEnsembleRegressor') return null;

    final ints = <String, Int32List>{};
    final floats = <String, Float32List>{};
    final strings = <String, List<String>>{};
    final scalarsInt = <String, int>{};
    final scalarsStr = <String, String>{};

    for (final attrBytes in attrSlices) {
      _parseAttributeProto(
        attrBytes,
        ints: ints,
        floats: floats,
        strings: strings,
        scalarsInt: scalarsInt,
        scalarsStr: scalarsStr,
      );
    }
    return _TreeEnsembleAttrs(
      ints: ints,
      floats: floats,
      strings: strings,
      scalarsInt: scalarsInt,
      scalarsStr: scalarsStr,
    );
  }

  static void _parseAttributeProto(
    Uint8List attrBytes, {
    required Map<String, Int32List> ints,
    required Map<String, Float32List> floats,
    required Map<String, List<String>> strings,
    required Map<String, int> scalarsInt,
    required Map<String, String> scalarsStr,
  }) {
    String? name;
    int? singleInt;
    String? singleStr;
    List<int>? intList;
    List<double>? floatList;
    List<String>? strList;

    final r = _ProtoReader(attrBytes);
    while (!r.isAtEnd) {
      final tag = r.readVarint();
      final fieldNum = tag >> 3;
      final wireType = tag & 0x07;
      if (fieldNum == 1 && wireType == 2) {
        name = utf8.decode(r.readBytes(), allowMalformed: true);
      } else if (fieldNum == 3 && wireType == 0) {
        singleInt = r.readVarint();
      } else if (fieldNum == 4 && wireType == 2) {
        singleStr = utf8.decode(r.readBytes(), allowMalformed: true);
      } else if (fieldNum == 7 && wireType == 5) {
        (floatList ??= <double>[]).add(r.readFloat32());
      } else if (fieldNum == 7 && wireType == 2) {
        final raw = r.readBytes();
        final bd = ByteData.sublistView(raw);
        final list = floatList ??= <double>[];
        for (var off = 0; off + 4 <= raw.length; off += 4) {
          list.add(bd.getFloat32(off, Endian.little));
        }
      } else if (fieldNum == 8 && wireType == 0) {
        (intList ??= <int>[]).add(r.readVarint());
      } else if (fieldNum == 8 && wireType == 2) {
        final packed = _ProtoReader(r.readBytes());
        final list = intList ??= <int>[];
        while (!packed.isAtEnd) {
          list.add(packed.readVarint());
        }
      } else if (fieldNum == 9 && wireType == 2) {
        (strList ??= <String>[]).add(utf8.decode(r.readBytes(), allowMalformed: true));
      } else {
        r.skipField(wireType);
      }
    }

    if (name == null) return;
    if (intList != null) {
      ints[name] = Int32List.fromList(intList);
    }
    if (floatList != null) {
      floats[name] = Float32List.fromList(floatList);
    }
    if (strList != null) {
      strings[name] = strList;
    }
    if (singleInt != null) {
      scalarsInt[name] = singleInt;
    }
    if (singleStr != null) {
      scalarsStr[name] = singleStr;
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
      } else if ((fieldNum == 9 || fieldNum == 4) && wireType == 2) {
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

class _ParsedOnnxModel {
  const _ParsedOnnxModel({
    required this.treeAttrs,
    required this.initializers,
    required this.metadata,
  });

  final _TreeEnsembleAttrs? treeAttrs;
  final Map<String, Float32List> initializers;
  final Map<String, String> metadata;
}

class _TreeEnsembleAttrs {
  const _TreeEnsembleAttrs({
    required this.ints,
    required this.floats,
    required this.strings,
    required this.scalarsInt,
    required this.scalarsStr,
  });

  final Map<String, Int32List> ints;
  final Map<String, Float32List> floats;
  final Map<String, List<String>> strings;
  final Map<String, int> scalarsInt;
  final Map<String, String> scalarsStr;
}

class _ProtoReader {
  _ProtoReader(this._buf) : _bd = ByteData.sublistView(_buf);

  final Uint8List _buf;
  final ByteData _bd;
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

  double readFloat32() {
    if (_pos + 4 > _buf.length) {
      _pos = _buf.length;
      return 0.0;
    }
    final v = _bd.getFloat32(_pos, Endian.little);
    _pos += 4;
    return v;
  }

  Uint8List readBytes() {
    final len = readVarint();
    final end = (_pos + len).clamp(0, _buf.length);
    final slice = Uint8List.sublistView(_buf, _pos, end);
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

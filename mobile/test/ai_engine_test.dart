import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trustcircle/core/data/demo_data.dart';
import 'package:trustcircle/features/family_shield/providers/family_shield_provider.dart';
import 'package:trustcircle/features/on_device_ai/engine/onnx_v616_runner.dart';
import 'package:trustcircle/features/on_device_ai/engine/trustnet_engine.dart';
import 'package:trustcircle/features/xai_drawer/models/local_forensics.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('V61.6 Full 1 MB 500-Tree ONNX Model (assets/models/v616_champion_quantized.onnx) Execution', () {
    final heuristic = HeuristicTrustNetEngine();

    test('parses 1 MB 500-tree TreeEnsembleRegressor ONNX model (30,500 nodes, 118,193 features) and runs inference', () async {
      final onnxFile = File('assets/models/v616_champion_quantized.onnx');
      expect(onnxFile.existsSync(), isTrue, reason: 'v616_champion_quantized.onnx must exist');
      final bytes = onnxFile.readAsBytesSync();
      expect(bytes.length, greaterThan(1000000), reason: 'Must be the full ~1.12 MB 500-tree ONNX model');

      final onnxRunner = OnnxV616GraphRunner.fromBytes(bytes, heuristic);
      expect(onnxRunner.numTrees, equals(500));
      expect(onnxRunner.numNodes, equals(30500));
      expect(onnxRunner.numLeaves, equals(15500));
      expect(onnxRunner.numFeatures, equals(118193));
      expect(onnxRunner.activeVocabCount, equals(6198));

      // Verify exact 500-tree evaluation on a synthetic 118,193-dim vector against Python onnxruntime reference
      final rawVec = List<double>.filled(118193, 0.0);
      rawVec[118085] = 2.1;
      rawVec[16705] = 0.45;
      rawVec[11673] = 0.38;
      final treeOut = onnxRunner.runGraph(rawVec);
      expect(treeOut.c0Proj, closeTo(0.992560, 1e-5));
      expect(treeOut.c1Proj, closeTo(0.818030, 1e-5));

      // 1. NHI Phishing SMS sample in _ScanCard ("試試範例")
      final r1 = await onnxRunner.analyze(
        '【健保局】您涉嫌洗錢，帳戶將被凍結，請立即點擊 http://nhi-refund.example 並輸入驗證碼。',
      );
      expect(r1.engine, contains('500Trees (v616_champion_quantized.onnx)'));
      expect(r1.score, greaterThanOrEqualTo(60.0));
      expect(r1.pPartialOrComplied, isNotNull);
      expect(r1.pComplied, isNotNull);
      expect(r1.pPartialOrComplied!, greaterThanOrEqualTo(r1.pComplied!));
      expect(r1.disposition, equals('COMPLIED'));

      // 2. Unseen synonym paraphrase ("把錢放到法院安全保險箱")
      final r2 = await onnxRunner.analyze(
        '這裡是台北地檢署書記官，為證明您的資金清白，請在下午三點前把錢放到法院安全保險箱，偵查不公開不得告知家屬！',
      );
      expect(r2.score, greaterThanOrEqualTo(60.0));
      expect(r2.isDanger, isTrue);

      // 3. V61.6 English compliance utterance
      final r3 = await onnxRunner.analyze(
        'I will verify the reference number and transfer the deposit to the official custody account right now.',
      );
      expect(r3.score, greaterThanOrEqualTo(60.0));
      expect(r3.pComplied!, greaterThan(0.50));

      // 4. User's Smishing SMS with obfuscated URL (https://inflrj,vip/) and variant Kanji (査詢)
      final rSmish = await onnxRunner.analyze(
        '汽燃費逾期徵收通知】您的111年度汽燃費逾期金額2880元,請於112/04/05前繳納,https://inflrj,vip/回復1開始連結査詢',
      );
      expect(rSmish.score, greaterThanOrEqualTo(90.0));
      expect(rSmish.disposition, equals('COMPLIED'));
      expect(rSmish.matches, isNotEmpty);

      // 5. Unseen pretext & obfuscated domain variation ("大樓公共基金" + "https://pay-tw,xyz" + "輸入Y")
      final rSmishVar = await onnxRunner.analyze(
        '【大樓管委會】您的113年度公共基金逾期金額1500元，請於05/10前繳納 https://pay-tw,xyz 輸入Y開始連結查询',
      );
      expect(rSmishVar.score, greaterThanOrEqualTo(90.0));
      expect(rSmishVar.disposition, equals('COMPLIED'));

      // 6. Suspicious / Partial single-cue authority claim
      final rPart = await onnxRunner.analyze('我是地檢署人員，有一件案子需要你配合。');
      expect(rPart.score, inInclusiveRange(30.0, 59.9));
      expect(rPart.disposition, equals('PARTIAL'));

      // 7. Benign everyday message
      final rSafe = await onnxRunner.analyze('媽，我今晚七點半回家吃飯，不用幫我留湯喔。');
      expect(rSafe.score, lessThan(30.0));
      expect(rSafe.disposition, equals('REJECTED'));
    });
  });

  group('TrustNet V55/V61.6 128-dim Semantic & Compositional Engine', () {
    final engine = HeuristicTrustNetEngine();

    test('produces 128-dim feature vector with compositional triad and n-gram hashes', () {
      final vec = engine.featureVector('把錢放到法院安全保險箱');
      expect(vec.length, 128);
      expect(vec[60], 1.0); // Compositional Semantic Triad (Asset + Action + Container)
    });

    test('detects novel synonym paraphrases and unseen compositional phrasings', () {
      final r1 = engine.explain('把錢放到法院安全保險箱');
      expect(r1.score, greaterThanOrEqualTo(60.0));
      expect(r1.isDanger, isTrue);

      final r2 = engine.explain('請將名下積蓄提領出來移置本院附設之公證金庫保管');
      expect(r2.score, greaterThanOrEqualTo(38.0));
      expect(r2.matches, isNotEmpty);
    });

    test('keeps benign banking and everyday chat safe (< 30)', () {
      final rSafe = engine.explain('我今天早上先去銀行領錢，再去菜市場買菜。');
      expect(rSafe.score, lessThan(30.0));
      expect(rSafe.isDanger, isFalse);
    });
  });

  group('TILA Multi-Modal Acoustic Prosody & Psycholinguistic Coercion', () {
    final engine = HeuristicTrustNetEngine();

    test('computes independent coercion dimensions and escalation slope on scam transcript', () {
      final risk = engine.explain(DemoData.dadScamTranscript);
      final report = LocalForensics.build(
        DemoData.dadScamTranscript,
        risk,
        analyzeSentence: engine.explain,
      );
      expect(report.tilaUrgency, greaterThanOrEqualTo(0.80));
      expect(report.tilaCoercion.imperativeCoercion, greaterThan(0.50));
      expect(report.tilaCoercion.threatEscalationSlope, greaterThan(0.30));
      expect(report.tilaAcoustic.speakingRateCps, greaterThan(4.0));
      expect(report.tilaMarkers, isNotEmpty);
    });

    test('produces genuine evidence-driven XAI report without fake timestamps or unrelated judicial boilerplate on SMS', () {
      const sms = '汽燃費逾期徵收通知】您的111年度汽燃費逾期金額2880元,請於112/04/05前繳納,https://inflrj,vip/回復1開始連結査詢';
      final risk = engine.explain(sms);
      final report = LocalForensics.build(
        sms,
        risk,
        analyzeSentence: engine.explain,
      );
      expect(report.clcaTarget.zh, contains('公路監理'));
      expect(report.fflaAccount, contains('https://inflrj,vip'));
      expect(report.tilaAcoustic.hasAudioTelemetry, isFalse);
      expect(report.timeline, isNotEmpty);
      expect(report.timeline.first.time, equals('#1'));
      expect(report.mitigation.zh.first, contains('https://inflrj,vip'));
      expect(report.mitigation.zh.any((m) => m.contains('.gov.tw')), isTrue);
    });
  });

  group('Context-Aware Adaptive Scambaiting State Machine', () {
    test('reacts to scammer intent and echoes extracted entities instead of fixed cycling', () {
      final r1 = DemoData.adaptiveStallReply(
        1,
        scammerText: '喂，我是刑事局的王警官，你名下帳戶被利用洗錢，聽懂了嗎？',
      );
      expect(r1.zh, contains('王警官'));

      final r3 = DemoData.adaptiveStallReply(
        3,
        scammerText: '我現在給你監管帳戶，請記下來：臺灣銀行 (004) 9920-1123-4567。',
        bank: '臺灣銀行',
        account: '9920-1123-4567',
      );
      expect(r3.zh, contains('臺灣銀行'));
      expect(r3.zh, contains('4567'));
    });
  });

  group('Recent Detections (No Fake Data, Scan Add & Remove)', () {
    test('starts with zero fake sessions, adds scanned text + report, and supports single & clear-all removal', () async {
      SharedPreferences.setMockInitialValues({});
      expect(DemoData.sessions(), isEmpty);

      final container = ProviderContainer();
      addTearDown(container.dispose);

      // 1. Initially empty (no fake data)
      final initial = await container.read(recentSessionsProvider.future);
      expect(initial, isEmpty);
      final initialMetrics = await container.read(metricsProvider.future);
      expect(initialMetrics.total, equals(0));

      // 2. Scan suspicious SMS -> gets text & report -> added to recentSessionsProvider
      const smsText = '【健保局】您涉嫌洗錢，帳戶將被凍結，請立即點擊 http://nhi-refund.example 並輸入驗證碼。';
      final engine = HeuristicTrustNetEngine();
      final risk = engine.explain(smsText);
      final report = LocalForensics.build(smsText, risk, analyzeSentence: engine.explain);

      final added = await container.read(recentSessionsProvider.notifier).addDetection(
            transcript: smsText,
            result: risk,
            report: report,
            code: 'TC-TEST-0001',
          );
      expect(added, isNotNull);
      expect(added!.transcript, equals(smsText));
      expect(added.report, isNotNull);
      expect(added.channel, equals('SMS'));

      final afterAdd = await container.read(recentSessionsProvider.future);
      expect(afterAdd.length, equals(1));
      expect(afterAdd.first.code, equals('TC-TEST-0001'));
      expect(afterAdd.first.transcript, equals(smsText));

      // 3. Add a voice call detection
      const callText = '這裡是台北地檢署書記官，請在下午三點前把錢放到法院安全保險箱！';
      final callRisk = engine.explain(callText);
      final callReport = LocalForensics.build(callText, callRisk, analyzeSentence: engine.explain);
      await container.read(recentSessionsProvider.notifier).addDetection(
            transcript: callText,
            result: callRisk,
            report: callReport,
            code: 'TC-TEST-0002',
          );

      final afterSecond = await container.read(recentSessionsProvider.future);
      expect(afterSecond.length, equals(2));
      expect(afterSecond.first.code, equals('TC-TEST-0002'));
      expect(afterSecond.first.channel, equals('VOICE_CALL'));

      // 4. Remove single session
      await container.read(recentSessionsProvider.notifier).removeSession('TC-TEST-0001');
      final afterRemove = await container.read(recentSessionsProvider.future);
      expect(afterRemove.length, equals(1));
      expect(afterRemove.single.code, equals('TC-TEST-0002'));

      // 5. Clear all sessions
      await container.read(recentSessionsProvider.notifier).clearAll();
      final afterClear = await container.read(recentSessionsProvider.future);
      expect(afterClear, isEmpty);

      // 6. SAFE detection report suppresses mitigation & 165 prompt
      const safeText = '媽，我今晚七點半回家吃飯，不用幫我留湯喔。';
      final safeRisk = engine.explain(safeText);
      expect(safeRisk.score, lessThan(30.0));
      final safeReport = LocalForensics.build(safeText, safeRisk, analyzeSentence: engine.explain);
      expect(safeReport.mitigation.zh, isEmpty);
      expect(safeReport.mitigation.en, isEmpty);
    });
  });

  group('TrustCircle_詐騙與安全簡訊測試資料_各25則 Benchmark (50 SMS)', () {
    test('evaluates all 25 Scam SMS and 25 Safe SMS with 100% accuracy on V61.6 500-Tree ONNX Model', () async {
      final datasetFile = File('../TrustCircle_詐騙與安全簡訊測試資料_各25則.txt');
      expect(datasetFile.existsSync(), isTrue, reason: 'Dataset file must exist in repo root');

      final lines = datasetFile.readAsLinesSync();
      final scamSms = <String>[];
      final safeSms = <String>[];
      var section = 0; // 1 = scam, 2 = safe
      final itemRx = RegExp(r'^\s*(\d+)\.\s+(.+)$');

      for (final rawLine in lines) {
        final line = rawLine.trim();
        if (line.isEmpty) continue;
        if (line.contains('詐騙簡訊（25')) {
          section = 1;
          continue;
        }
        if (line.contains('安全簡訊（25')) {
          section = 2;
          continue;
        }
        final m = itemRx.firstMatch(line);
        if (m != null) {
          final text = m.group(2)!.trim();
          if (section == 1) {
            scamSms.add(text);
          } else if (section == 2) {
            safeSms.add(text);
          }
        }
      }

      expect(scamSms.length, equals(25), reason: 'Should parse 25 scam SMS');
      expect(safeSms.length, equals(25), reason: 'Should parse 25 safe SMS');

      final heuristic = HeuristicTrustNetEngine();
      final onnxBytes = File('assets/models/v616_champion_quantized.onnx').readAsBytesSync();
      final onnxRunner = OnnxV616GraphRunner.fromBytes(onnxBytes, heuristic);

      var tp = 0;
      var fn = 0;
      var tn = 0;
      var fp = 0;

      // Evaluate 25 Scam SMS
      for (var i = 0; i < scamSms.length; i++) {
        final sms = scamSms[i];
        final r = await onnxRunner.analyze(sms);
        // ignore: avoid_print
        print('[Scam #${(i + 1).toString().padLeft(2, '0')}] score=${r.score.toStringAsFixed(1)} disp=${r.disposition} terms=${r.matches.map((m) => m.term).join(', ')}');
        if (r.score >= 60.0 && r.isDanger) {
          tp++;
        } else {
          fn++;
        }
        expect(
          r.score,
          greaterThanOrEqualTo(60.0),
          reason: 'Scam SMS #${i + 1} should be HIGH_RISK (>=60): $sms (got ${r.score})',
        );
      }

      // Evaluate 25 Safe SMS
      for (var i = 0; i < safeSms.length; i++) {
        final sms = safeSms[i];
        final r = await onnxRunner.analyze(sms);
        // ignore: avoid_print
        print('[Safe #${(i + 1).toString().padLeft(2, '0')}] score=${r.score.toStringAsFixed(1)} disp=${r.disposition}');
        if (r.score < 30.0 && !r.isSuspicious && !r.isDanger) {
          tn++;
        } else {
          fp++;
        }
        expect(
          r.score,
          lessThan(30.0),
          reason: 'Safe SMS #${i + 1} should be SAFE (<30): $sms (got ${r.score})',
        );
      }

      // ignore: avoid_print
      print('=== TrustCircle 25+25 SMS Benchmark: TP=$tp/25, FN=$fn/25, TN=$tn/25, FP=$fp/25 (Accuracy=${((tp + tn) / 50 * 100).toStringAsFixed(1)}%) ===');
      expect(tp, equals(25));
      expect(tn, equals(25));
    });
  });
}

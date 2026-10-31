import 'package:flutter_test/flutter_test.dart';
import 'package:trustcircle/core/data/demo_data.dart';
import 'package:trustcircle/features/on_device_ai/engine/trustnet_engine.dart';
import 'package:trustcircle/features/xai_drawer/models/local_forensics.dart';

void main() {
  group('TrustNet V55 128-dim Semantic & Compositional Engine', () {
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
}

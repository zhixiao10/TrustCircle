import 'package:flutter_test/flutter_test.dart';
import 'package:trustcircle/features/on_device_ai/engine/trustnet_engine.dart';
import 'package:trustcircle/features/on_device_ai/models/detection_result.dart';

void main() {
  final engine = HeuristicTrustNetEngine();

  test('benign text is Safe (<30)', () async {
    final r = await engine.analyze('媽，今天晚上要不要一起吃飯？');
    expect(r.score, lessThan(30));
    expect(r.level, RiskLevel.safe);
  });

  test('single authority term is Suspicious (30-59)', () async {
    final r = await engine.analyze('我是地檢署的人員');
    expect(r.level, RiskLevel.suspicious);
  });

  test('custody account scam is High Risk (>=60) with proper snippet', () async {
    final r = await engine.analyze('我是地檢署檢察官，請轉帳到監管帳戶，否則拘提');
    expect(r.level, RiskLevel.danger);
    expect(r.snippetZh, '假冒地檢署要求資金監管');
    expect(r.termsOf('FFLA'), isNotEmpty);
  });

  test('English transcripts are detected too', () async {
    final r = await engine.analyze('This is the prosecutor. Transfer funds to the custody account within 30 minutes.');
    expect(r.isDanger, isTrue);
  });

  test('probability <-> score mapping keeps V55 operating points', () {
    expect(RiskThresholds.scoreFromProbability(0.28), closeTo(30, 0.2));
    expect(RiskThresholds.scoreFromProbability(0.50), closeTo(60, 0.01));
    expect(RiskThresholds.scoreFromProbability(1.0), 100);
    expect(RiskThresholds.probabilityFromScore(60), closeTo(0.5, 0.001));
    expect(RiskThresholds.levelFor(29.9), RiskLevel.safe);
    expect(RiskThresholds.levelFor(30), RiskLevel.suspicious);
    expect(RiskThresholds.levelFor(60), RiskLevel.danger);
  });
}

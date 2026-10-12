/// Simulator scripts: realistic call transcripts used to demo real-time interception
/// without telephony access. Only the caller's lines are scored.
class ScriptLine {
  const ScriptLine(this.zh, this.en, {this.fromUser = false});
  final String zh;
  final String en;
  final bool fromUser;
}

class CallScenario {
  const CallScenario({
    required this.id,
    required this.nameKey,
    required this.caller,
    required this.number,
    required this.emoji,
    required this.lines,
  });
  final String id;
  final String nameKey;
  final String caller;
  final String number;
  final String emoji;
  final List<ScriptLine> lines;
}

const kScenarios = <CallScenario>[
  CallScenario(
    id: 'prosecutor',
    nameKey: 'scenario.prosecutor',
    caller: '未知號碼',
    number: '+886 2 5555 0187',
    emoji: '🏛️',
    lines: [
      ScriptLine('喂，請問是陳先生嗎？', 'Hello, is this Mr. Chen?'),
      ScriptLine('是的，我是，請問哪裡找？', 'Yes, speaking. Who is this?', fromUser: true),
      ScriptLine('我是地檢署的人員，有一件案子需要你配合。', 'I am from the District Prosecutors Office; we need your cooperation on a case.'),
      ScriptLine('你的帳戶涉及洗錢，現在要凍結你的資產。', 'Your account is tied to money laundering and your assets must be frozen.'),
      ScriptLine('這是偵查不公開案件，不得告知任何家人。', 'This is a confidential investigation - you must not tell any family member.'),
      ScriptLine('請立刻至網銀匯款到公正監管帳戶：臺灣銀行 (004) 9920-1123-4567。', 'Immediately transfer funds to the official custody account: Bank of Taiwan (004) 9920-1123-4567.'),
      ScriptLine('你必須在三十分鐘內完成，否則我們核發拘票。', 'Complete it within thirty minutes or we will issue an arrest warrant.'),
    ],
  ),
  CallScenario(
    id: 'points',
    nameKey: 'scenario.points',
    caller: '未知號碼',
    number: '+886 4 2222 0933',
    emoji: '🎮',
    lines: [
      ScriptLine('您好，這裡是購物網站客服中心。', 'Hello, this is the online shop customer service center.'),
      ScriptLine('因作業疏失，您的訂單被重複扣款了。', 'Due to an error, your order has been charged twice.'),
      ScriptLine('請您到 ATM 操作，才能取消分期付款。', 'Please go to an ATM to cancel the installment payment.'),
      ScriptLine('操作前，請先去超商購買點數，並唸出背面序號。', 'Before that, buy point cards at a convenience store and read out the serial numbers.'),
      ScriptLine('最後請告訴我手機收到的驗證碼，馬上幫您退款。', 'Finally, tell me the verification code on your phone and I will refund you right now.'),
    ],
  ),
  CallScenario(
    id: 'family',
    nameKey: 'scenario.family',
    caller: '女兒',
    number: '+886 912 000 001',
    emoji: '👨‍👩‍👧',
    lines: [
      ScriptLine('媽，今天晚上要不要一起吃飯？', 'Mom, want to have dinner together tonight?'),
      ScriptLine('好啊，你想吃什麼？', 'Sure, what would you like?', fromUser: true),
      ScriptLine('我訂了你喜歡的那家小火鍋，七點見。', "I booked that hotpot place you like - see you at seven."),
      ScriptLine('記得帶外套，晚上會變冷。', "Remember to bring a jacket, it will get cold tonight."),
    ],
  ),
];

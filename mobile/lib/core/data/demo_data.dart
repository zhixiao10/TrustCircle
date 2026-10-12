import 'dart:math';

import '../../features/family_shield/models/family_models.dart';
import '../../features/xai_drawer/models/xai_report_model.dart';

/// Offline demo content used when the backend is unreachable and as simulator scripts.
class DemoData {
  DemoData._();

  static const dadScamTranscript = '我是臺中地檢署林檢察官，你的帳戶涉及跨國洗錢案，現在要凍結你的資產。'
      '請立刻至網銀匯款到指定的公正監管帳號，臺灣銀行 (004) 9920-1123-4567，否則我們半小時內核發拘票。'
      '本案偵查不公開，不得告知子女。';

  static const dadSessionCode = 'TC-20261012-8871';

  static List<FamilyMember> family() => [
        const FamilyMember(
          id: 'demo-mom',
          relationship: 'MOTHER',
          emoji: '👵',
          displayName: Bi('媽媽的手機', "Mom's phone"),
          shortName: Bi('媽媽', 'Mom'),
          phone: '+886912000002',
          status: MemberStatus.safe,
        ),
        const FamilyMember(
          id: 'demo-dad',
          relationship: 'FATHER',
          emoji: '👴',
          displayName: Bi('爸爸的手機', "Dad's phone"),
          shortName: Bi('爸爸', 'Dad'),
          phone: '+886912345456',
          status: MemberStatus.danger,
          lastEventCode: dadSessionCode,
          lastEventSnippet: Bi('假冒地檢署要求資金監管', 'Demanding fund transfer to custody account'),
        ),
      ];

  static const metrics = Metrics24h(total: 3, byChannel: {'VOICE_CALL': 1, 'SMS': 1, 'WEB_LINK': 1});

  static List<SessionSummary> sessions() {
    final now = DateTime.now();
    return [
      SessionSummary(
          code: dadSessionCode,
          channel: 'VOICE_CALL',
          score: 92.4,
          snippet: const Bi('假冒地檢署要求資金監管', 'Demanding fund transfer to custody account'),
          intercepted: true,
          createdAt: now.subtract(const Duration(minutes: 18))),
      SessionSummary(
          code: 'TC-20261012-7742',
          channel: 'SMS',
          score: 81.0,
          snippet: const Bi('要求匯款、驗證碼或購買點數', 'Requesting money, codes or point cards'),
          intercepted: true,
          createdAt: now.subtract(const Duration(hours: 3))),
      SessionSummary(
          code: 'TC-20261012-6120',
          channel: 'WEB_LINK',
          score: 76.0,
          snippet: const Bi('要求匯款、驗證碼或購買點數', 'Requesting money, codes or point cards'),
          intercepted: true,
          createdAt: now.subtract(const Duration(hours: 6))),
      SessionSummary(
          code: 'TC-20261012-5001',
          channel: 'VOICE_CALL',
          score: 4.0,
          snippet: const Bi('未偵測到詐騙特徵', 'No scam indicators detected'),
          intercepted: false,
          createdAt: now.subtract(const Duration(hours: 2))),
    ];
  }

  static const _stall = [
    Bi('喔喔，檢察官你說什麼？我耳朵不太好，可以再說一次嗎？',
        'Oh, Prosecutor, what did you say? My hearing is poor - could you repeat that?'),
    Bi('我要找老花眼鏡，等我一下喔⋯⋯你剛剛說要轉去哪個帳戶？',
        'Let me find my reading glasses... which account did you say to transfer to?'),
    Bi('好好好，我手機銀行不太會用，你可以把銀行名稱和帳號慢慢唸給我嗎？',
        'Okay okay, I am bad with mobile banking - can you read me the bank name and account number slowly?'),
    Bi('我再確認一次，帳號是哪一個？我怕寫錯。', "Let me double-check, what was the account number? I'm afraid to write it wrong."),
    Bi('網址怎麼打？我孫子不在，我一個字一個字慢慢輸入。',
        "How do I type the web address? My grandson is out, I'll type it letter by letter."),
  ];

  static Bi stallReply(int turn) => _stall[turn % _stall.length];

  /// Scripted scammer lines used by the scambaiting simulator.
  static const scammerScript = <Bi>[
    Bi('喂，我是刑事局的王警官，你名下帳戶被利用洗錢，聽懂了嗎？', 'Hello, this is Officer Wang from the Criminal Investigation Bureau - your account is used for money laundering.'),
    Bi('你不要掛電話，這是偵查不公開案件，不得告知家人。', 'Do not hang up. This is a confidential investigation - do not tell your family.'),
    Bi('我現在給你監管帳戶，請記下來：臺灣銀行 (004) 9920-1123-4567。', 'Here is the custody account: Bank of Taiwan (004) 9920-1123-4567.'),
    Bi('帳號再說一次：9920-1123-4567，今天內必須轉入，否則拘提。', 'Again: 9920-1123-4567. You must transfer today or face arrest.'),
    Bi('你用手機打開 http://tw-court-notary.example/pay 輸入驗證碼。', 'Open http://tw-court-notary.example/pay on your phone and enter the verification code.'),
  ];

  static final _rng = Random();
  static String newSessionCode() {
    final n = DateTime.now();
    final d = '${n.year}${n.month.toString().padLeft(2, '0')}${n.day.toString().padLeft(2, '0')}';
    return 'TC-$d-${1000 + _rng.nextInt(9000)}';
  }
}

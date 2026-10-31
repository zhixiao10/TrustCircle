import 'dart:math';

import '../../features/family_shield/models/family_models.dart';
import '../../features/xai_drawer/models/xai_report_model.dart';

/// Offline demo content & context-aware adaptive scambaiting engine used when the backend is unreachable.
class DemoData {
  DemoData._();

  static const dadScamTranscript = '我是臺中地檢署林檢察官，你的帳戶涉及跨國洗錢案，現在要凍結你的資產。'
      '請立刻至網銀匯款到指定的公正監管帳號，臺灣銀行 (004) 9920-1123-4567，否則我們半小時內核發拘票。'
      '本案偵查不公開，不得告知子女。';

  static const dadSessionCode = 'TC-20261012-8871';

  static List<FamilyMember> family() => const [];

  static const metrics = Metrics24h(total: 2, byChannel: {'VOICE_CALL': 1, 'SMS': 1});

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
          code: 'TC-20261012-5001',
          channel: 'VOICE_CALL',
          score: 4.0,
          snippet: const Bi('未偵測到詐騙特徵', 'No scam indicators detected'),
          intercepted: false,
          createdAt: now.subtract(const Duration(hours: 2))),
    ];
  }

  static final _titleRx = RegExp(
      r'([陳林黃張李王吳劉蔡楊許鄭謝郭洪曾邱廖賴周徐蘇葉莊呂江何蕭羅高潘簡朱鍾游彭詹胡施沈余盧梁趙顏柯翁魏孫戴]\s*(?:檢察官|警官|偵查佐|書記官|主任|科長|專員)|檢察官|警官|書記官|專員)');

  /// Context-aware & slot-filling scambaiting reply generator (replaces fixed turn % 5 rotation).
  static Bi adaptiveStallReply(
    int turn, {
    String scammerText = '',
    String? bank,
    String? account,
    String? url,
  }) {
    if (turn == 0 && scammerText.trim().isEmpty) {
      return const Bi(
        '喂？你好⋯⋯請問是哪位？我剛才去廚房關火，耳朵比較重聽，你慢慢講喔。',
        "Hello? Who is this? I was just in the kitchen turning off the stove - my hearing isn't great, please speak slowly.",
      );
    }

    final titleM = _titleRx.firstMatch(scammerText);
    final titleZh = titleM != null ? titleM.group(1)!.replaceAll(' ', '') : '長官';
    final titleEn = titleZh.contains('警') ? 'Officer' : (titleZh.contains('檢') ? 'Prosecutor' : 'Official');

    // 1. URL / OTP request intent
    if (url != null && scammerText.contains(url) ||
        RegExp(r'網址|網站|連結|驗證碼|OTP|點數|http|link|code', caseSensitive: false).hasMatch(scammerText)) {
      final urlLabel = url ?? '那個網站';
      return Bi(
        '唉唷，手機字好小，你說打開「$urlLabel」是不是？我一個英文字母一個字母慢慢按喔，現在畫面一直在轉圈圈，驗證碼還沒跳出來耶，你等我一下！',
        "Oh dear, the text on my phone is tiny. You said open '$urlLabel', right? I'm typing it letter by letter. The screen is still spinning and no verification code has popped up yet - hold on!",
      );
    }

    // 2. Bank account disclosure intent
    if (RegExp(r'監管帳[戶號]|帳號記下來|保險箱|\d{4}-\d{3,5}', caseSensitive: false).hasMatch(scammerText)) {
      final bankZh = bank ?? '那家銀行';
      final tail = (account != null && account.length >= 4) ? account.substring(account.length - 4) : '4567';
      return Bi(
        '好、好，我找到老花眼鏡跟紙筆了！你說要轉去「$bankZh」對嗎？最後面四碼是 $tail 嗎？我怕按錯，你再跟我確認一次，還是有沒有網址可以讓我核對？',
        "Okay, I found my reading glasses and pen! You said transfer to '$bankZh', right? Are the last 4 digits $tail? I'm afraid of typing it wrong - could you confirm or share a web link to verify?",
      );
    }

    // 3. Secrecy / isolation order intent
    if (RegExp(r"偵查不公開|不要掛|不准掛|不得告知|不要告訴|保密|do not hang up|don't tell", caseSensitive: false)
        .hasMatch(scammerText)) {
      if (account == null || account.isEmpty) {
        return Bi(
          '$titleZh你放心，我絕對不掛電話，也不會打給我兒子！我一個人在家很配合調查的⋯⋯那我現在要把存款轉去哪一個銀行的監管帳號才不會被凍結？',
          "Don't worry $titleEn, I won't hang up and I won't call my son! I'm home alone and cooperating fully... Which bank and custody account number should I transfer my savings to so they aren't frozen?",
        );
      }
      return Bi(
        '好啦好啦，門我都鎖起來了，沒有跟別人講！我正在開網路銀行，可是它問我要不要輸入什麼驗證網址或專員編號，$titleZh你有網址嗎？',
        "Okay, okay, I locked the door and told nobody! I'm opening mobile banking now, but it's asking for a verification link or officer code - $titleEn, do you have a URL?",
      );
    }

    // 4. Arrest / deadline threat intent
    if (RegExp(r'拘提|拘票|收押|半小時|30\s*分鐘|今天內|否則|凍結|arrest|warrant|minutes', caseSensitive: false)
        .hasMatch(scammerText)) {
      if (account != null && account.isNotEmpty && (url == null || url.isEmpty)) {
        return Bi(
          '別生氣、別生氣！我已經輸入帳號「$account」了，可是網銀顯示需要法院公證網址認證才能匯大額存款，你有那個認證網址嗎？',
          "Please don't be angry! I already entered account '$account', but my banking app says large transfers require a court notary verification URL - do you have that link?",
        );
      }
      return Bi(
        '冤枉啊$titleZh！不要拘提我啦，我心臟不好手一直在抖⋯⋯我馬上配合轉帳，你趕快把銀行名稱跟帳號唸給我，我現在就抄下來！',
        "Please don't arrest me, $titleEn! My heart is weak and my hands are shaking... I'll transfer the money right away, please read me the bank name and account number now so I can write it down!",
      );
    }

    // 5. Authority accusation opening
    if (RegExp(r'地檢署|檢察官|刑事局|警官|法院|洗錢|涉案|prosecutor|police|officer|laundering', caseSensitive: false)
        .hasMatch(scammerText)) {
      return Bi(
        '什麼？！$titleZh你說我的帳戶被拿去洗錢喔？我一輩子奉公守法怎麼會這樣！那我存摺裡面的退休金怎麼辦？我要怎麼配合你們保管？',
        "What?! $titleEn, you're saying my account was used for money laundering? I've been a law-abiding citizen my whole life! What about my pension savings in the passbook? How do I cooperate with your custody procedure?",
      );
    }

    return Bi(
      '喔喔，$titleZh你講太快了我聽不太清楚，你說要把錢轉去哪一家銀行的哪個帳戶？可以一個字一個字慢慢唸嗎？',
      "Oh, $titleEn, you're speaking too fast for my ears - which bank and account number did you say to transfer the money to? Could you read it word by word?",
    );
  }

  static Bi stallReply(int turn) => adaptiveStallReply(turn);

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

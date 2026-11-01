/// On-device scam lexicon & semantic concept clusters (mirror of the backend risk engine).
/// Each entry: regex pattern, sub-agent category, weight, EN gloss, ZH gloss.
class LexEntry {
  const LexEntry(this.pattern, this.category, this.weight, this.glossEn, this.glossZh);
  final String pattern;
  final String category; // CLCA | FFLA | SEBA
  final int weight;
  final String glossEn;
  final String glossZh;
}

/// 50 bilingual patterns (37 core keywords + 13 semantic synonym/paraphrase & smishing clusters).
/// Order is strictly aligned with dims [0..49] of `v55_champion_quantized.onnx`.
const List<LexEntry> kLexicon = [
  // --- 0..11: CLCA (authority impersonation)
  LexEntry(r'地檢署|地方檢察署', 'CLCA', 30, 'District Prosecutors Office', '地檢署'),
  LexEntry(r'檢察官', 'CLCA', 25, 'Prosecutor', '檢察官'),
  LexEntry(r'刑事局|警政通知|線上辦案', 'CLCA', 25, 'Police / Criminal Investigation Bureau', '警政/刑事局'),
  LexEntry(r'健保局|健保署', 'CLCA', 15, 'National Health Insurance Administration', '健保局'),
  LexEntry(r'金管會|財政部', 'CLCA', 20, 'Financial / Tax Authority', '金管會/財政部'),
  LexEntry(r'公安局', 'CLCA', 30, 'Mainland-style Public Security (not a Taiwan agency)', '公安'),
  LexEntry(r'通緝', 'CLCA', 25, 'Wanted notice', '通緝'),
  LexEntry(r'洗錢', 'CLCA', 25, 'Money laundering accusation', '洗錢'),
  LexEntry(r'涉嫌|涉及(?:刑事|金融)案件|身分證遭冒用', 'CLCA', 18, 'Criminal suspect / identity theft accusation', '涉嫌案件/身分遭冒用'),
  LexEntry(r'district prosecutors?|prosecutor', 'CLCA', 28, 'Prosecutor', '檢察官'),
  LexEntry(r'money laundering', 'CLCA', 25, 'Money laundering accusation', '洗錢'),
  LexEntry(r'criminal investigation bureau', 'CLCA', 25, 'Criminal Investigation Bureau', '刑事局'),
  // --- 12..25: FFLA (financial demands)
  LexEntry(r'監管帳[戶號]', 'FFLA', 40, 'Asset custody account', '監管帳戶'),
  LexEntry(r'匯款|(?:先匯|繳交|先支付)\s*\d+[,\d]*\s*元\s*(?:保證金|手續費|開辦費)', 'FFLA', 24, 'Wire transfer / advance-fee demand', '匯款/預付保證金或手續費'),
  LexEntry(r'轉帳|轉入', 'FFLA', 18, 'Fund transfer demand', '轉帳'),
  LexEntry(r'(?:操作|去|至|到)\s*(?:ATM|提款機)|(?:ATM|提款機)\s*(?:操作|解除|設定|轉帳|匯款|分期)', 'FFLA', 22, 'ATM operation instruction', '操作 ATM'),
  LexEntry(r'購買點數|遊戲點數|買點數|買幾張.{0,4}點數|點數.{0,6}序號', 'FFLA', 32, 'Point-card purchase demand', '購買遊戲點數'),
  LexEntry(r'\bOTP\b|驗證碼|一次性密碼', 'FFLA', 30, 'OTP / verification-code demand', 'OTP 驗證碼'),
  LexEntry(r'提款卡|金融卡密碼|信用卡資料|卡號.{0,6}有效期限|(?:提供|填寫|輸入|傳送).{0,8}(?:銀行|帳戶|網銀).{0,6}(?:帳號|資料|密碼)', 'FFLA', 28, 'Bank card / account credential demand', '要求銀行帳戶或信用卡資料'),
  LexEntry(r'網銀密碼|網路銀行密碼|(?:至|開|登入)?(?:網銀|網路銀行)(?:匯款|轉帳|帳戶.{0,8}(?:暫停|凍結|異常|停用))', 'FFLA', 20, 'Online banking credential / phishing instruction', '網銀異常或密碼要求'),
  LexEntry(r'凍結', 'FFLA', 20, 'Asset freeze threat', '凍結'),
  LexEntry(r'custody account|safe account', 'FFLA', 40, 'Asset custody account', '監管帳戶'),
  LexEntry(r'wire transfer|transfer (all )?(your )?(funds|money|deposits)', 'FFLA', 18, 'Wire transfer demand', '匯款'),
  LexEntry(r'gift ?cards?|game points?', 'FFLA', 30, 'Point-card purchase demand', '購買點數'),
  LexEntry(r'one[- ]time (password|passcode)|\botp\b|verification code', 'FFLA', 30, 'OTP / verification-code demand', 'OTP'),
  LexEntry(r'(asset|account)s? (freez|frozen)|frozen', 'FFLA', 18, 'Asset freeze threat', '凍結'),
  // --- 26..36: SEBA (psychological manipulation)
  LexEntry(r'偵查不公開', 'SEBA', 30, 'Confidential-investigation secrecy order (CCP Art. 245)', '偵查不公開'),
  LexEntry(r'不得告知|不要告訴|不可告訴|不能告訴|不要聯絡其他家人|先不要打電話|(?:手機壞掉|換手機).{0,18}(?:新號碼|新帳號)|親友發生車禍|急需醫療費|急需\s*\d+[,\d]*\s*元', 'SEBA', 34, 'Isolation or friend/relative emergency pretext', '隔離家屬或假冒親友急難借錢'),
  LexEntry(r'保密', 'SEBA', 18, 'Secrecy demand', '保密'),
  LexEntry(r'拘提|拘票|通緝|收押', 'SEBA', 25, 'Arrest / coercive-summons threat', '拘提'),
  LexEntry(r'30\s*分鐘|三十分鐘|半小時|半個小時|\d+\s*小時(?:內|後)(?:停話|點擊|填寫|繳費)|今日\s*23:59\s*前|永久停用|加倍罰款', 'SEBA', 24, 'Artificial deadline & suspension/penalty threat', '限時催辦與停權罰款威脅'),
  LexEntry(r'限時|立刻|馬上|立即', 'SEBA', 10, 'Urgency pressure', '限時'),
  LexEntry(r"do(n'?t| not) tell (anyone|your family|your (son|daughter|children))", 'SEBA', 30, 'Isolation: do not tell family', '不得告知'),
  LexEntry(r'confidential investigation|secrecy', 'SEBA', 28, 'Confidential-investigation secrecy order (CCP Art. 245)', '偵查不公開'),
  LexEntry(r'arrest warrant|will be arrested', 'SEBA', 25, 'Arrest / coercive-summons threat', '拘提'),
  LexEntry(r'within (30|thirty) minutes|half an hour', 'SEBA', 20, 'Artificial 30-minute deadline', '限時 30 分鐘'),
  LexEntry(r'immediately|right now|urgent', 'SEBA', 8, 'Urgency pressure', '限時'),
  // --- 37..49: Semantic Synonym Clusters, Paraphrase Frames & Smishing Invariants
  LexEntry(r'法院|地方法院|高等法院|最高法院|公證處|書記官|調查局|廉政署', 'CLCA', 24, 'Court / Judicial investigator impersonation', '法院/司法機關'),
  LexEntry(r'專案小組|秘密調查|涉案|盜用身分|人頭帳戶|警示帳戶|高風險帳戶', 'CLCA', 24, 'Criminal case / high-risk account accusation', '涉案與高風險帳戶指控'),
  LexEntry(r'supreme court|district court|federal agent|investigation bureau|interpol', 'CLCA', 25, 'Court / Investigation agency impersonation', '法院/司法機關'),
  LexEntry(r'(安全|公證|指定|專用|法院|臨時|保護|保全).{0,6}(帳[戶號]|保險[箱櫃]|保管[箱櫃]|金庫|專戶)', 'FFLA', 42, 'Disguised safe-custody vault / account demand', '安全保管箱/指定專戶'),
  LexEntry(r'(把錢|存款|資金|現金|財產|積蓄).{0,8}(放到|存入|交給|轉到|移至|移置|領出|提領).{0,8}(法院|公證|保險[箱櫃]|保管|安全|專員|地檢|金庫)', 'FFLA', 42, 'Semantic frame: moving assets to judicial safe/custody', '將資金移交司法保管/保險箱'),
  LexEntry(r'面交|收款專員|監管專員|公證人員|把現金領出來|領出現金交給|代收款項|賺取佣金|身分證正反面', 'FFLA', 38, 'Cash courier handover / money-mule recruitment', '面交取款或徵求代收人頭帳戶'),
  LexEntry(r'取消分期|解除分期|解除設定|重複扣款|自動扣款|扣款設定錯誤|約定轉帳|螢幕共享|遠端協助|遠端操作\s*App|下載遠端', 'FFLA', 34, 'Installment / auto-debit cancellation or remote-control app scam', '解除扣款設定或遠端操作詐騙'),
  LexEntry(r'USDT|泰達幣|虛擬貨幣|加密貨幣|冷錢包|託管錢包|老師帶單|老師代操|飆股|保證獲利|內線消息|必漲|立即核貸|免工作證明|保證過件|保證金即可開始接單|日賺\s*\d+', 'FFLA', 38, 'Crypto / stock investment / loan / task-deposit scam', '假投資飆股/假貸款/刷單詐騙'),
  LexEntry(r'(safe|court|official|protective|escrow) (box|vault|locker|account|custody)|(put|move|deposit) .{0,15}(money|funds|savings|cash) .{0,15}(court|safe|vault|box)', 'FFLA', 40, 'Semantic frame: moving assets to safe vault/custody', '將資金移交司法保管/保險箱'),
  LexEntry(
    r'不准掛斷|不要掛電話|不可掛斷|保持通話|全天候監控|全程錄音監控|傳票|羈押|收押禁見|強制執行|坐牢|判刑|連累家人|聽懂了?嗎|後果自負|不賺不收費|名額只剩|保證過件|完成任務後本金全額退還|do not hang up|stay on the line|under surveillance',
    'SEBA',
    26,
    'Call-lock, detention threat & high-pressure inducement',
    '強制威脅與高壓話術誘導',
  ),
  // 47: Obfuscated URL (https://...,vip) or Suspicious Non-Gov Phishing Link
  LexEntry(
    r'https?://(?![a-z0-9.-]*\.gov\.tw\b)[^\s，。]+|(?:bit\.ly|tinyurl\.com|reurl\.cc|pse\.is|t\.cn)/[a-z0-9]+',
    'FFLA',
    38,
    'Phishing URL or obfuscated domain',
    '釣魚網址或可疑外部連結',
  ),
  // 48: SMS Link-Activation, Click-Bait & Fake Prize/Lottery Social Engineering
  LexEntry(
    r'(?:回[覆復]|輸入|傳送)\s*[0-9a-zA-Z]+\s*(?:開始|啟用|激活|開啟|即可)?\s*(?:連結|網址|查[詢訊])|(?:開始|啟用|激活|點擊)\s*(?:以下)?(?:連結|網址)\s*(?:查[詢訊]|繳[納費]|驗證|領取|進行實名認證)?|複製(?:網址|連結)至瀏覽器|(?:恭喜.{0,12}(?:獲得|幸運會員)|現金紅利).{0,28}(?:運費|手續費|領取獎品|領獎)|加入指定\s*LINE',
    'SEBA',
    36,
    'SMS link-unlock, fake prize fee, or off-platform LINE lure',
    '誘騙點擊連結、假中獎預付費或誘導加 LINE',
  ),
  // 49: Public Utility / Tax / Traffic Fee / Parcel / Account Anomaly Smishing Pretext
  LexEntry(
    r'(?:汽燃費|燃料費|牌照稅|通行費|遠通|eTag|ETC|停車費|停車欠費|水電費|自來水|台電|罰單|罰鍰|交通違規|稅單|退稅|健保費|健保卡|包裹|快遞|海關|發票|載具|普發|門號|網路銀行帳戶|帳戶).{0,14}(?:逾期|欠費|未繳|徵收|催繳|補繳|扣款|異常|退費|尚未領取|即將失效|無法配送|無法投遞|扣留|暫停使用|停話|高風險帳戶)|(?:逾期|欠費|未繳)(?:徵收|催繳)?通知|(?:逾期|應繳)金額\s*\d+\s*元|異常消費|網購退款',
    'CLCA',
    30,
    'Public fee / bill / parcel / account anomaly smishing pretext',
    '假冒民生規費、包裹或帳戶異常通知',
  ),
];

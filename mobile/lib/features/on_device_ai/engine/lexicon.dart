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

/// 50 bilingual patterns (37 core keywords + 13 semantic synonym/paraphrase clusters).
/// Order is strictly aligned with dims [0..49] of `v55_champion_quantized.onnx`.
const List<LexEntry> kLexicon = [
  // --- 0..11: CLCA (authority impersonation)
  LexEntry(r'地檢署|地方檢察署', 'CLCA', 30, 'District Prosecutors Office', '地檢署'),
  LexEntry(r'檢察官', 'CLCA', 25, 'Prosecutor', '檢察官'),
  LexEntry(r'刑事局', 'CLCA', 25, 'Criminal Investigation Bureau', '刑事局'),
  LexEntry(r'健保局|健保署', 'CLCA', 15, 'National Health Insurance Administration', '健保局'),
  LexEntry(r'金管會', 'CLCA', 20, 'Financial Supervisory Commission', '金管會'),
  LexEntry(r'公安局?', 'CLCA', 30, 'Mainland-style Public Security (not a Taiwan agency)', '公安'),
  LexEntry(r'通緝', 'CLCA', 25, 'Wanted notice', '通緝'),
  LexEntry(r'洗錢', 'CLCA', 25, 'Money laundering accusation', '洗錢'),
  LexEntry(r'涉嫌', 'CLCA', 12, 'Suspect accusation', '涉嫌'),
  LexEntry(r'district prosecutors?|prosecutor', 'CLCA', 28, 'Prosecutor', '檢察官'),
  LexEntry(r'money laundering', 'CLCA', 25, 'Money laundering accusation', '洗錢'),
  LexEntry(r'criminal investigation bureau', 'CLCA', 25, 'Criminal Investigation Bureau', '刑事局'),
  // --- 12..25: FFLA (financial demands)
  LexEntry(r'監管帳[戶號]', 'FFLA', 40, 'Asset custody account', '監管帳戶'),
  LexEntry(r'匯款', 'FFLA', 15, 'Wire transfer demand', '匯款'),
  LexEntry(r'轉帳|轉入', 'FFLA', 15, 'Fund transfer demand', '轉帳'),
  LexEntry(r'\bATM\b|提款機', 'FFLA', 18, 'ATM operation instruction', 'ATM'),
  LexEntry(r'購買點數|遊戲點數|買點數', 'FFLA', 30, 'Point-card purchase demand', '購買點數'),
  LexEntry(r'\bOTP\b|驗證碼|一次性密碼', 'FFLA', 30, 'OTP / verification-code demand', 'OTP'),
  LexEntry(r'提款卡|金融卡密碼', 'FFLA', 25, 'Bank card disclosure demand', '提款卡'),
  LexEntry(r'網銀|網路銀行', 'FFLA', 12, 'Online banking instruction', '網銀'),
  LexEntry(r'凍結', 'FFLA', 20, 'Asset freeze threat', '凍結'),
  LexEntry(r'custody account|safe account', 'FFLA', 40, 'Asset custody account', '監管帳戶'),
  LexEntry(r'wire transfer|transfer (all )?(your )?(funds|money|deposits)', 'FFLA', 18, 'Wire transfer demand', '匯款'),
  LexEntry(r'gift ?cards?|game points?', 'FFLA', 30, 'Point-card purchase demand', '購買點數'),
  LexEntry(r'one[- ]time (password|passcode)|\botp\b|verification code', 'FFLA', 30, 'OTP / verification-code demand', 'OTP'),
  LexEntry(r'(asset|account)s? (freez|frozen)|frozen', 'FFLA', 18, 'Asset freeze threat', '凍結'),
  // --- 26..36: SEBA (psychological manipulation)
  LexEntry(r'偵查不公開', 'SEBA', 30, 'Confidential-investigation secrecy order (CCP Art. 245)', '偵查不公開'),
  LexEntry(r'不得告知|不要告訴|不可告訴|不能告訴', 'SEBA', 30, 'Isolation: do not tell family', '不得告知'),
  LexEntry(r'保密', 'SEBA', 18, 'Secrecy demand', '保密'),
  LexEntry(r'拘提|拘票|通緝|收押', 'SEBA', 25, 'Arrest / coercive-summons threat', '拘提'),
  LexEntry(r'30\s*分鐘|三十分鐘|半小時|半個小時', 'SEBA', 20, 'Artificial 30-minute deadline', '限時 30 分鐘'),
  LexEntry(r'限時|立刻|馬上|立即', 'SEBA', 8, 'Urgency pressure', '限時'),
  LexEntry(r"do(n'?t| not) tell (anyone|your family|your (son|daughter|children))", 'SEBA', 30, 'Isolation: do not tell family', '不得告知'),
  LexEntry(r'confidential investigation|secrecy', 'SEBA', 28, 'Confidential-investigation secrecy order (CCP Art. 245)', '偵查不公開'),
  LexEntry(r'arrest warrant|will be arrested', 'SEBA', 25, 'Arrest / coercive-summons threat', '拘提'),
  LexEntry(r'within (30|thirty) minutes|half an hour', 'SEBA', 20, 'Artificial 30-minute deadline', '限時 30 分鐘'),
  LexEntry(r'immediately|right now|urgent', 'SEBA', 8, 'Urgency pressure', '限時'),
  // --- 37..49: Semantic Synonym Clusters & Paraphrase Frames
  LexEntry(r'法院|地方法院|高等法院|最高法院|公證處|書記官|調查局|廉政署', 'CLCA', 24, 'Court / Judicial investigator impersonation', '法院/司法機關'),
  LexEntry(r'專案小組|秘密調查|涉案|盜用身分|人頭帳戶|警示帳戶', 'CLCA', 22, 'Criminal case / mule-account accusation', '涉案與警示帳戶指控'),
  LexEntry(r'supreme court|district court|federal agent|investigation bureau|interpol', 'CLCA', 25, 'Court / Investigation agency impersonation', '法院/司法機關'),
  LexEntry(r'(安全|公證|指定|專用|法院|臨時|保護|保全).{0,6}(帳[戶號]|保險[箱櫃]|保管[箱櫃]|金庫|專戶)', 'FFLA', 42, 'Disguised safe-custody vault / account demand', '安全保管箱/公證專戶'),
  LexEntry(r'(把錢|存款|資金|現金|財產|積蓄).{0,8}(放到|存入|交給|轉到|移至|移置|領出|提領).{0,8}(法院|公證|保險[箱櫃]|保管|安全|專員|地檢|金庫)', 'FFLA', 42, 'Semantic frame: moving assets to judicial safe/custody', '將資金移交司法保管/保險箱'),
  LexEntry(r'面交|收款專員|監管專員|公證人員|把現金領出來|領出現金交給', 'FFLA', 38, 'Cash withdrawal & courier handover demand', '提領現金面交專員'),
  LexEntry(r'取消分期|解除分期|重複扣款|扣款設定錯誤|約定轉帳|螢幕共享|遠端協助', 'FFLA', 32, 'Installment cancellation / screen-sharing scam', '解除分期/遠端操作詐騙'),
  LexEntry(r'USDT|泰達幣|虛擬貨幣|加密貨幣|冷錢包|託管錢包', 'FFLA', 30, 'Cryptocurrency / virtual asset transfer demand', '虛擬貨幣轉移要求'),
  LexEntry(r'(safe|court|official|protective|escrow) (box|vault|locker|account|custody)|(put|move|deposit) .{0,15}(money|funds|savings|cash) .{0,15}(court|safe|vault|box)', 'FFLA', 40, 'Semantic frame: moving assets to safe vault/custody', '將資金移交司法保管/保險箱'),
  LexEntry(r'不准掛斷|不要掛電話|不可掛斷|保持通話|全天候監控|全程錄音監控', 'SEBA', 26, 'Call-lock & continuous surveillance coercion', '強制保持通話與監控'),
  LexEntry(r'傳票|羈押|收押禁見|強制執行|坐牢|判刑|連累家人|影響子女', 'SEBA', 26, 'Judicial detention / family implication threat', '羈押與連累家屬恐嚇'),
  LexEntry(r'聽懂了?嗎|聽清楚了?嗎|配不配合|後果自負|自己看著辦', 'SEBA', 20, 'Interrogative dominance & verbal intimidation', '高壓詰問與恐嚇語氣'),
  LexEntry(r'do not hang up|stay on the line|under surveillance|consequences|go to prison', 'SEBA', 25, 'Call-lock & imprisonment coercion', '強制保持通話與監控'),
];

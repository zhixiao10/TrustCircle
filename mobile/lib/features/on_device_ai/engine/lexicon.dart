/// On-device scam lexicon (mirror of the backend risk engine).
/// Each entry: regex pattern, sub-agent category, weight, EN gloss, ZH gloss.
class LexEntry {
  const LexEntry(this.pattern, this.category, this.weight, this.glossEn, this.glossZh);
  final String pattern;
  final String category; // CLCA | FFLA | SEBA
  final int weight;
  final String glossEn;
  final String glossZh;
}

const List<LexEntry> kLexicon = [
  // --- CLCA: authority impersonation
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
  // --- FFLA: financial demands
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
  // --- SEBA: psychological manipulation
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
];

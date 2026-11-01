import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

enum AppLocale {
  zhTW('zh-TW', '繁中'),
  enUS('en-US', 'EN');

  const AppLocale(this.code, this.shortLabel);
  final String code;
  final String shortLabel;

  bool get isZh => this == AppLocale.zhTW;
  static AppLocale fromCode(String? c) => c == 'en-US' ? AppLocale.enUS : AppLocale.zhTW;
}


/// Bilingual string table: key -> [zh-TW, en-US]. `{n}` style placeholders are
/// substituted via [S.t]'s `args` parameter.
const Map<String, List<String>> kStrings = {
  // Navigation
  'nav.hub': ['防護中心', 'Defense Hub'],
  'nav.shield': ['即時防護', 'Live Shield'],
  'nav.screening': ['來電過濾', 'Screening'],
  'nav.settings': ['設定', 'Settings'],

  // Hub (Screen 2)
  'hub.privacy': ['聯邦學習本機隱私保護中', 'On-Device Privacy Active'],
  'hub.title': ['全通路防護中心', 'Omnichannel Defense Hub'],
  'hub.greeting': ['今天也在守護你與家人', 'Protecting you and your family today'],
  'hub.metric.title': ['24 小時攔截詐騙', 'Scams intercepted in 24h'],
  'hub.metric.sub': ['涵蓋語音通話與簡訊', 'Across voice calls & SMS'],
  'hub.demoBadge': ['模擬示範資料', 'Mock Demo Data'],
  'channel.VOICE_CALL': ['語音通話', 'Voice Calls'],
  'channel.SMS': ['簡訊', 'SMS'],
  'family.title': ['家人守護', 'Family Shield'],
  'family.safe': ['安全守護中', 'Safe & protected'],
  'family.danger': ['剛攔截高風險詐騙通話', 'Just intercepted a high-risk scam call'],
  'family.call': ['撥打關心 ({name})', 'Call {name}'],
  'family.report': ['查看報告', 'View Report'],
  'family.offlineNote': ['使用步驟', 'How to Use'],
  'family.empty.title': ['幫家人建立防詐保護', 'Protect your family from scams'],
  'family.empty.sub': ['透過以下 3 個步驟，協助長輩與家人辨識可疑簡訊與詐騙來電', 'Follow these 3 steps to help family members identify scam SMS and calls'],
  'family.guide.step1.title': ['幫家人下載', 'Download for family'],
  'family.guide.step1.sub': ['在家人手機下載安裝 TrustCircle，無須註冊即可本機離線運作', 'Install TrustCircle on your family member\'s phone—works offline on-device'],
  'family.guide.step2.title': ['使用檢測與防護功能', 'Use scan & protection'],
  'family.guide.step2.sub': ['貼上可疑簡訊立即檢測，或使用即時通話防護與 AI 來電過濾', 'Paste suspicious SMS to scan, or use live call protection & AI screening'],
  'family.guide.step3.title': ['查看鑑識報告', 'View forensic report'],
  'family.guide.step3.sub': ['於檢測結果或近期偵測紀錄點擊「查看報告」，檢視 AI 風險拆解與應對建議', 'Tap "View report" in scan results or recent detections for AI evidence & guidance'],
  'family.guide.preview': ['預覽高風險攔截鑑識報告範例', 'Preview sample forensic report'],
  'scan.title': ['簡訊內容檢測', 'Scan SMS content'],
  'scan.hint': ['貼上可疑簡訊內容…', 'Paste suspicious SMS content…'],
  'scan.button': ['立即檢測', 'Scan now'],
  'scan.sample': ['試試範例', 'Try a sample'],
  'scan.clear': ['清除重置', 'Clear & Reset'],
  'scan.result': ['檢測結果', 'Scan result'],
  'scan.evidence': ['查看鑑識證據', 'Open forensic evidence'],
  'recent.title': ['近期偵測紀錄', 'Recent detections'],
  'recent.empty': ['目前沒有紀錄', 'No detections yet'],
  'recent.clearAll': ['全部清除', 'Clear all'],
  'recent.delete': ['移除紀錄', 'Remove'],
  'recent.removed': ['已移除偵測紀錄', 'Detection record removed'],
  'recent.viewReport': ['查看報告', 'View report'],

  // Risk labels (spec Section II)
  'risk.safe': ['安全', 'Safe'],
  'risk.suspicious': ['疑似風險', 'Suspicious'],
  'risk.danger': ['極高風險', 'High Risk'],
  'risk.action.safe': ['本機靜默監控，不打擾', 'Silent on-device monitoring'],
  'risk.action.suspicious': ['已啟動背景錄音緩衝與預先分析', 'Background buffer & pre-analysis started'],
  'risk.action.danger': ['已啟動即時防護 HUD', 'Real-time protection HUD engaged'],
  'risk.score': ['風險分數', 'Risk score'],

  // Live Shield (Screen 1 simulator)
  'shield.title': ['即時防護模擬', 'Live Shield Simulator'],
  'shield.subtitle': ['選擇情境，體驗通話中的即時詐騙攔截', 'Pick a scenario and watch real-time interception'],
  'shield.start': ['開始通話', 'Start call'],
  'shield.stop': ['結束', 'End'],
  'shield.restart': ['重新開始', 'Restart'],
  'shield.live': ['通話中', 'On call'],
  'shield.idle': ['待機中', 'Standby'],
  'shield.transcript': ['即時字幕', 'Live captions'],
  'shield.waiting': ['按下「開始通話」後，字幕與風險分數會即時更新', 'Press “Start call” to see captions and risk update live'],
  'shield.toast.suspicious': ['⚠ 疑似風險：已開始背景錄音緩衝', '⚠ Suspicious: background buffer recording started'],
  'shield.blocked': ['已斷開通話並封鎖來電', 'Call ended and number blocked'],
  'shield.latency': ['推論延遲', 'Inference latency'],
  'shield.engine': ['本機模型', 'On-device model'],
  'shield.backend.live': ['雲端鑑識連線中', 'Cloud forensics connected'],
  'shield.backend.local': ['本機鑑識模式', 'Local forensics mode'],
  'scenario.prosecutor': ['假冒檢察官', 'Fake Prosecutor'],
  'scenario.points': ['假客服／購買點數', 'Fake CS / Point Cards'],
  'scenario.family': ['家人來電', 'Family Call'],

  // Overlay HUD (Screen 1)
  'overlay.badge': ['即時防護中 / Active Protection', 'Active Protection / 即時防護中'],
  'overlay.title': ['偵測到嚴重詐騙威脅！', 'Critical Scam Threat Detected!'],
  'overlay.hangup': ['斷開通話並封鎖', 'Hang Up & Block'],
  'overlay.call165': ['一鍵撥打 165 反詐專線', 'Call 165 Anti-Scam Hotline'],
  'overlay.evidence': ['查看 AI 鑑識證據', 'View AI forensic evidence'],
  'overlay.flag': ['詐騙話術摘要', 'Red-flag summary'],

  // Call screening (Screen 3)
  'screen.title': ['智慧來電過濾', 'Smart Call Screening'],
  'screen.subtitle': ['誘捕中心：拖延詐騙集團並蒐證', 'Scambaiting center: stall scammers & gather evidence'],
  'screen.incoming': ['來電中', 'Incoming call'],
  'screen.callerRisk': ['來電風險', 'Caller risk'],
  'screen.unknown': ['未知號碼 · 疑似境外來電', 'Unknown number · suspected overseas call'],
  'screen.hangup': ['直接掛斷並封鎖', 'Hang Up & Block'],
  'screen.ai': ['讓 AI 接聽誘捕', 'Let AI Answer'],
  'screen.new': ['模擬下一通來電', 'Simulate next incoming call'],
  'screen.blocked': ['已掛斷並封鎖此號碼', 'Call dropped and number blocked'],
  'screen.baiting': ['AI 誘捕中', 'AI scambaiting in progress'],
  'screen.stalled': ['已拖延詐騙集團', 'Scammer time wasted'],
  'screen.turns': ['對話輪數', 'Turns'],
  'screen.bank': ['銀行', 'Bank'],
  'screen.account': ['帳號', 'Account'],
  'screen.url': ['釣魚網址', 'Phishing URL'],
  'screen.notFound': ['尚未取得', 'Not captured yet'],
  'screen.scammer': ['詐騙集團', 'Scammer'],
  'screen.ai.label': ['AI 長輩', 'AI persona'],
  'screen.end': ['結束通話並產生情報', 'End call & generate intel'],
  'screen.postcall': ['通話後情報', 'Post-call intelligence'],
  'screen.report165': ['回報 165 反詐專線', 'Report to 165'],
  'screen.reported': ['已回報 165', 'Reported to 165'],
  'screen.push.title': ['TrustCircle 誘捕戰報', 'TrustCircle scambait report'],
  'screen.push.body': ['已拖延詐騙集團 {sec} 秒，並取得金融帳戶情報。', 'Wasted {sec}s of the scammer\'s time and captured account intel.'],

  // XAI drawer (Screen 4)
  'xai.title': ['多代理人鑑識證據', 'Multi-Agent Forensic Evidence'],
  'xai.engine.llm': ['Llama-3-Taiwan-70B', 'Llama-3-Taiwan-70B'],
  'xai.engine.local': ['本機多模態鑑識', 'Local multi-modal forensics'],
  'xai.clca': ['CLCA · 機構與公權力冒充', 'CLCA · Authority / Institution Impersonation'],
  'xai.clca.desc': ['辨識假檢警、假法院及假冒民生規費／公用事業機構', 'Flags fake judicial agencies, public utilities & tax authorities'],
  'xai.ffla': ['FFLA · 金流與釣魚連結風險', 'FFLA · Financial & Phishing Link Risk'],
  'xai.ffla.desc': ['辨識匯款指示、安全保管箱、混淆釣魚網址與人頭帳戶', 'Identifies wire instructions, safe boxes, phishing URLs & mule accounts'],
  'xai.seba': ['SEBA · 心理操控與社交工程', 'SEBA · Psychological & Social Engineering'],
  'xai.seba.desc': ['辨識假期限催繳、保密命令與誘騙回覆啟用連結', 'Identifies artificial deadlines, secrecy orders & link-unlock tricks'],
  'xai.tila': ['TILA · 聲學韻律與語言脅迫', 'TILA · Acoustic & Linguistic Coercion'],
  'xai.tila.desc': ['評估語速壓迫、強制祈使語態、威脅梯度與高壓張力', 'Evaluates speech pace, imperative coercion, threat slope & tension'],
  'xai.tila.imperative': ['強制祈使語態密度', 'Imperative Coercion'],
  'xai.tila.pace': ['語句緊湊與時限壓迫', 'Pace & Deadline Pressure'],
  'xai.tila.escalation': ['威脅遞增梯度 (ΔThreat/Δt)', 'Threat Escalation Slope'],
  'xai.tila.arousal': ['恐嚇詞彙與情緒張力', 'Threat Arousal & Tension'],
  'xai.tila.acoustic': ['聲學韻律遙測 (CPS / F0 / RMS)', 'Acoustic Telemetry (CPS / F0 / RMS)'],
  'xai.tila.markers': ['實際擷取之高壓標記詞', 'Extracted coercive markers'],
  'xai.target': ['冒充對象', 'Impersonated entity'],
  'xai.terms': ['偵測關鍵詞', 'Detected terms'],
  'xai.actions': ['要求行為與風險特徵', 'Requested actions & risk features'],
  'xai.account': ['偵測到的帳戶／可疑網址', 'Detected account / phishing URL'],
  'xai.tactics': ['使用手法', 'Tactics used'],
  'xai.urgency': ['綜合脅迫急迫度', 'Composite Urgency Rating'],
  'xai.tone': ['語氣判定', 'Tone Assessment'],
  'xai.timeline': ['關鍵風險證據片段', 'Flagged Evidence Segments'],
  'xai.original': ['原始訊息片段（實際擷取證據）', 'Original segment (extracted evidence)'],
  'xai.mitigation': ['針對本次風險之應對建議', 'Context-Specific Mitigation Guidance'],
  'xai.none': ['未偵測到', 'None detected'],
  'xai.loading': ['鑑識分析中…', 'Running forensic analysis…'],
  'xai.status.CRITICAL': ['嚴重', 'CRITICAL'],
  'xai.status.HIGH_RISK': ['高風險', 'HIGH RISK'],
  'xai.status.SAFE': ['安全', 'SAFE'],
  'xai.call165': ['撥打 165 反詐專線', 'Call 165 Anti-Scam Hotline'],
  'xai.empty': ['此次偵測沒有可顯示的證據', 'No evidence to display for this detection'],

  // Settings (Screen 5)
  'settings.title': ['設定與隱私', 'Settings & Privacy'],
  'settings.language': ['語言', 'Language'],
  'settings.language.sub': ['介面與鑑識報告語言', 'App and forensic report language'],
  'settings.model': ['本機 AI 模型', 'On-device AI model'],
  'settings.model.version': ['V61.6-Ordinal31 · INT8 量化', 'V61.6-Ordinal31 · INT8 quantized'],
  'settings.model.autoUpdate': ['自動更新模型權重', 'Auto-update model weights'],
  'settings.model.check': ['檢查更新', 'Check for updates'],
  'settings.sensors': ['感測器與遙測', 'Sensors & telemetry'],
  'settings.sensor.call': ['來電狀態偵測', 'Call-state detection'],
  'settings.sensor.mic': ['通話語音轉文字（僅本機）', 'Call speech-to-text (on-device only)'],
  'settings.sensor.sms': ['簡訊內容掃描', 'SMS content scanning'],
  'settings.sensor.link': ['網頁連結檢查', 'Web-link checking'],
  'settings.privacy': ['隱私保護', 'Privacy'],
  'settings.federated': ['聯邦學習（只上傳模型梯度）', 'Federated learning (gradients only)'],
  'settings.federated.sub': ['原始通話內容不會離開手機', 'Raw call content never leaves your phone'],
  'settings.telemetry': ['匿名遙測', 'Anonymous telemetry'],
  'settings.permissions': ['權限', 'Permissions'],
  'settings.overlay': ['懸浮視窗權限', 'Floating overlay permission'],
  'settings.overlay.sub': ['高風險時顯示於通話畫面上方', 'Show over the dialer on high-risk calls'],
  'settings.overlay.request': ['授予', 'Grant'],
  'settings.overlay.na': ['僅 Android 可用（此裝置使用應用內模擬）', 'Android only (in-app simulation on this device)'],
  'settings.overlay.granted': ['已授權', 'Granted'],
  'settings.notifications': ['推播通知', 'Push notifications'],
  'settings.server': ['雲端鑑識伺服器', 'Cloud forensics server'],
  'settings.server.use': ['啟用雲端多代理人鑑識', 'Enable cloud multi-agent forensics'],
  'settings.server.url': ['伺服器位址', 'Server URL'],
  'settings.server.test': ['測試連線', 'Test connection'],
  'settings.server.ok': ['連線成功', 'Connected'],
  'settings.server.fail': ['無法連線，將使用本機模式', 'Unreachable - using local mode'],
  'settings.about': ['關於', 'About'],
  'common.save': ['儲存', 'Save'],
  'common.close': ['關閉', 'Close'],
  'common.loading': ['載入中…', 'Loading…'],
  'common.retry': ['重試', 'Retry'],
};

/// Resolved translator for the active locale.
class S {
  const S(this.locale);
  final AppLocale locale;

  String t(String key, [Map<String, String>? args]) {
    final entry = kStrings[key];
    if (entry == null) {
      assert(false, 'Missing i18n key: $key');
      return key;
    }
    var v = entry[locale.isZh ? 0 : 1];
    args?.forEach((k, val) => v = v.replaceAll('{$k}', val));
    return v;
  }

  /// Picks between literal zh/en strings (used for data-driven content).
  String pick(String zh, String en) => locale.isZh ? zh : en;

  String riskLabel(double score) => t(score >= 60
      ? 'risk.danger'
      : (score >= 30 ? 'risk.suspicious' : 'risk.safe'));
}

class LocaleNotifier extends Notifier<AppLocale> {
  static const _prefKey = 'app_locale';

  @override
  AppLocale build() {
    _load();
    return AppLocale.zhTW;
  }

  Future<void> _load() async {
    try {
      final p = await SharedPreferences.getInstance();
      final saved = p.getString(_prefKey);
      if (saved != null && AppLocale.fromCode(saved) != state) {
        state = AppLocale.fromCode(saved);
      }
    } catch (e) {
      debugPrint('locale load failed: $e');
    }
  }

  Future<void> set(AppLocale l) async {
    state = l;
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_prefKey, l.code);
    } catch (e) {
      debugPrint('locale save failed: $e');
    }
  }

  void toggle() => set(state.isZh ? AppLocale.enUS : AppLocale.zhTW);
}

final localeProvider = NotifierProvider<LocaleNotifier, AppLocale>(LocaleNotifier.new);
final stringsProvider = Provider<S>((ref) => S(ref.watch(localeProvider)));

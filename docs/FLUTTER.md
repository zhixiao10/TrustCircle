# TrustCircle Flutter Architecture

> Mobile application architecture, screen specifications, state management, and design system.

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Directory Layout](#directory-layout)
- [Core Layer](#core-layer)
- [Feature Modules](#feature-modules)
- [State Management](#state-management)
- [On-Device AI Engine](#on-device-ai-engine)
- [Design System](#design-system)
- [Localization (i18n)](#localization-i18n)
- [Network Layer](#network-layer)
- [Platform Abstractions](#platform-abstractions)
- [Screen Specifications](#screen-specifications)

---

## Architecture Overview

TrustCircle follows **Feature-First Clean Architecture** with Riverpod for state management:

```
┌─────────────────────────────────────────┐
│                main.dart                │
│         AppShell + Navigation           │
├──────────┬──────────────────────────────┤
│  core/   │         features/            │
│          │ ┌──────────────────────────┐  │
│ theme    │ │ on_device_ai/           │  │
│ network  │ │ overlay_hud/            │  │
│ i18n     │ │ live_shield/            │  │
│ widgets  │ │ hub/                    │  │
│ data     │ │ call_screening/         │  │
│ consts   │ │ family_shield/          │  │
│ notif    │ │ xai_drawer/             │  │
│          │ │ settings/               │  │
│          │ └──────────────────────────┘  │
└──────────┴──────────────────────────────┘
```

### Design Principles

1. **Feature isolation** — Each feature is self-contained with its own `presentation/`, `providers/`, `models/`, `data/`, and `service/` subdirectories
2. **Core reusability** — Shared infrastructure (theme, network, i18n, widgets) lives in `core/`
3. **Riverpod-first** — All mutable state flows through Riverpod providers
4. **Platform abstraction** — Android-only plugins (ONNX, overlay) are behind conditional imports
5. **Offline-first** — The app works fully offline with local demo data and on-device scoring

---

## Directory Layout

```
lib/
├── main.dart                              # Entry point, AppShell, NavigationBar
├── core/
│   ├── constants/
│   │   └── app_constants.dart             # Version, thresholds, URLs
│   ├── data/
│   │   ├── demo_data.dart                 # Offline mock data for all features
│   │   └── trustcircle_repository.dart    # Repository pattern (API + local fallback)
│   ├── localization/
│   │   └── app_strings.dart               # Bilingual string table + locale provider
│   ├── network/
│   │   ├── api_client.dart                # Dio HTTP client with error handling
│   │   └── web_socket_manager.dart        # WebSocket lifecycle manager
│   ├── notifications/
│   │   └── notification_service.dart      # Local push notifications
│   ├── theme/
│   │   └── app_theme.dart                 # Design tokens (TC class) + ThemeData
│   └── widgets/
│       ├── glass.dart                     # GlassCard, AuroraBackground, StatusPill, PulseDot
│       ├── lang_switcher.dart             # 🌐 EN | 繁中 toggle widget
│       └── risk_gauge.dart                # Animated circular risk gauge + RiskSparkline
├── features/
│   ├── on_device_ai/
│   │   ├── engine/
│   │   │   ├── trustnet_engine.dart        # TrustNet engine interface + heuristic impl
│   │   │   ├── trustnet_factory_io.dart    # Android/desktop: real ONNX loader
│   │   │   ├── trustnet_factory_stub.dart  # Web: heuristic-only stub
│   │   │   └── lexicon.dart               # Bilingual scam detection lexicon
│   │   └── models/
│   │       └── detection_result.dart       # DetectionResult, RiskThresholds, TermMatch
│   ├── overlay_hud/
│   │   ├── presentation/
│   │   │   └── floating_shield_overlay_widget.dart  # HUD + in-app simulation
│   │   └── service/
│   │       └── overlay_controller.dart     # Platform-aware overlay management
│   ├── live_shield/
│   │   ├── data/
│   │   │   └── scenarios.dart             # 3 demo call scenarios with scripts
│   │   ├── presentation/
│   │   │   └── live_shield_screen.dart    # Screen 1: real-time call simulator
│   │   └── providers/
│   │       └── live_shield_controller.dart # Stateful simulation controller
│   ├── hub/
│   │   └── presentation/
│   │       └── hub_screen.dart            # Screen 2: dashboard + scanner
│   ├── call_screening/
│   │   ├── presentation/
│   │   │   └── pre_call_screening_widget.dart  # Screen 3: incoming call + scambaiting
│   │   ├── providers/
│   │   │   └── screening_controller.dart  # Phase state machine (incoming→baiting→summary)
│   │   └── service/
│   │       └── call_detection_service.dart # MethodChannel bridge (Android)
│   ├── family_shield/
│   │   ├── models/
│   │   │   └── family_models.dart         # FamilyMember, SessionSummary DTOs
│   │   ├── presentation/
│   │   │   └── family_shield_dashboard_view.dart  # Family member cards
│   │   └── providers/
│   │       └── family_shield_provider.dart # Async data providers
│   ├── xai_drawer/
│   │   ├── models/
│   │   │   ├── xai_report_model.dart      # XaiReport data class
│   │   │   └── local_forensics.dart       # On-device forensic report builder
│   │   └── presentation/
│   │       └── multi_agent_xai_bottom_sheet.dart  # Screen 4: evidence drawer
│   └── settings/
│       ├── presentation/
│       │   └── settings_screen.dart       # Screen 5: configuration
│       └── providers/
│           └── settings_provider.dart     # Settings state + persistence
```

---

## Core Layer

### Theme (`core/theme/app_theme.dart`)

The `TC` class holds all design tokens:

```dart
class TC {
  // Risk palette (spec Section II)
  static const danger  = Color(0xFFFF1744);  // Crimson
  static const warning = Color(0xFFFFC400);  // Amber
  static const safe    = Color(0xFF00E676);  // Emerald

  // Surfaces
  static const bg       = Color(0xFF060A14);
  static const surface  = Color(0xFF111A30);
  static const surfaceHi = Color(0xFF18233F);

  // Brand
  static const indigo = Color(0xFF6C63FF);
  static const cyan   = Color(0xFF22D3EE);

  // Risk color mapping
  static Color riskColor(double score) =>
    score >= 60 ? danger : (score >= 30 ? warning : safe);
}
```

Typography uses **Google Fonts Outfit** for Latin text with **Noto Sans TC** fallback for Traditional Chinese.

### Widgets (`core/widgets/`)

| Widget | Description |
|--------|-------------|
| `GlassCard` | Frosted-glass card with configurable gradient, border glow, blur, and tap handler |
| `AuroraBackground` | Animated gradient backdrop with optional tint (turns red during danger) |
| `StatusPill` | Rounded badge with optional pulse dot (e.g., `🔴 極高風險`) |
| `PulseDot` | Animated pulsing indicator dot |
| `RiskGauge` | Animated circular gauge (0–100) with color-coded arc and label |
| `RiskSparkline` | Mini line chart showing risk score history over time |
| `LangSwitcher` | `🌐 EN | 繁中` toggle button for the hub header |

### Localization (`core/localization/app_strings.dart`)

Custom i18n system with 90+ bilingual key pairs:

```dart
// Usage in widgets:
final s = ref.watch(stringsProvider);
Text(s.t('hub.privacy'))  // → "● 聯邦學習本機隱私保護中" (zh-TW)
                          // → "● On-Device Privacy Active" (en-US)

// With arguments:
Text(s.t('screen.push.body', {'sec': '120'}))

// Data-driven content:
Text(s.pick(zhText, enText))
```

**3 Language Switch Touchpoints** (per spec):
1. **Settings screen** — `SegmentedButton<AppLocale>` with full locale names
2. **Hub header** — `LangSwitcher` widget (`🌐 EN | 繁中`)
3. **XAI drawer** — Inline pill toggle `[繁中 | EN]`

### Repository (`core/data/trustcircle_repository.dart`)

Unified data access with API-first, offline-fallback pattern:

```dart
class TrustCircleRepository {
  Future<Map<String, dynamic>> analyze(String text, String channel);
  Future<Map<String, dynamic>> forensics({required String transcript, ...});
  Future<List<SessionSummary>> recentSessions(String userId);
  Future<MetricsData> metrics24h(String userId);
  Future<List<FamilyMember>> family(String guardianId);
  Future<bool> isOnline();
  Future<void> syncLanguage(String code);
}
```

---

## State Management

All state is managed through **Riverpod** providers:

### Global Providers

| Provider | Type | Purpose |
|----------|------|---------|
| `localeProvider` | `NotifierProvider<LocaleNotifier, AppLocale>` | Active locale (persisted via SharedPreferences) |
| `stringsProvider` | `Provider<S>` | Resolved translator for active locale |
| `engineProvider` | `FutureProvider<TrustNetEngine>` | On-device AI engine (async init) |
| `repositoryProvider` | `Provider<TrustCircleRepository>` | Data repository |
| `backendOnlineProvider` | `FutureProvider<bool>` | Backend reachability |
| `metricsProvider` | `FutureProvider<MetricsData>` | 24h metrics |
| `recentSessionsProvider` | `FutureProvider<List<SessionSummary>>` | Recent detection list |

### Feature Providers

| Provider | Feature | Type |
|----------|---------|------|
| `liveShieldProvider` | Live Shield | `NotifierProvider<LiveShieldController, LiveShieldState>` |
| `screeningProvider` | Call Screening | `NotifierProvider<ScreeningController, ScreeningState>` |
| `familyProvider` | Family Shield | `FutureProvider<List<FamilyMember>>` |
| `settingsProvider` | Settings | `NotifierProvider<SettingsNotifier, SettingsState>` |

---

## On-Device AI Engine

### Architecture

```
TrustNetEngine (abstract)
    ├── HeuristicEngine (always available)
    │   └── Uses Lexicon (bilingual regex patterns)
    └── OnnxEngine (Android/desktop only)
        └── Loads v55_champion_quantized.onnx
```

The engine is loaded via **conditional imports**:

- `trustnet_factory_io.dart` — Real ONNX loader for platforms with `dart:ffi`
- `trustnet_factory_stub.dart` — Heuristic-only fallback for web

### Detection Result

```dart
class DetectionResult {
  final double score;          // 0.0 – 100.0
  final String engine;         // "heuristic" | "trustnet-v55"
  final double latencyMs;
  final String snippetZh;      // Bilingual summary
  final String snippetEn;
  final String reasonZh;       // Bilingual reason
  final String reasonEn;
  final List<TermMatch> matches;  // Matched lexicon terms

  bool get isSafe => score < 30;
  bool get isSuspicious => score >= 30 && score < 60;
  bool get isDanger => score >= 60;
}
```

### Lexicon

The `Lexicon` class contains 30+ bilingual regex patterns organized by category:

- **CLCA** — 地檢署, 檢察官, 刑事局, 公安, prosecutor, money laundering...
- **FFLA** — 監管帳戶, OTP, 驗證碼, custody account, wire transfer...
- **SEBA** — 偵查不公開, 不得告知, 拘提, arrest warrant, secrecy...

Cross-category corroboration gets a bonus: if terms from 2+ categories match, the score increases.

---

## Screen Specifications

### Screen 1: Live Shield (Real-Time Call Monitoring)

**File:** `features/live_shield/presentation/live_shield_screen.dart`

```
┌─────────────────────────────────────┐
│  即時防護模擬 / Live Shield Simulator │
│  Pick a scenario...                  │
├─────────────────────────────────────┤
│  [假冒檢察官] [假客服] [家人來電]     │  ← Scenario chips
├─────────────────────────────────────┤
│  👤 Caller Card                      │
│  Emoji · Name · Number · Timer       │
├─────────────────────────────────────┤
│  Risk Score Card                     │
│  ┌──────────────────────┐           │
│  │   RiskGauge (0-100)  │           │
│  └──────────────────────┘           │
│  [🟢 安全] [🟡 疑似風險] [🔴 極高風險]│  ← Decision Matrix
│  Engine: TrustNet V55 · 0.03ms      │
│  Sparkline ─────────────            │
├─────────────────────────────────────┤
│  即時字幕 / Live Captions            │
│  ┌─── Scammer bubble ──────────┐    │
│  │ 我是檢察官，你的帳戶涉嫌洗錢  │    │
│  │ I am a prosecutor...         │    │
│  └──────────────────────────────┘    │
│          ┌─── User bubble ────┐     │
│          │ 什麼？請問您是誰？  │     │
│          └────────────────────┘     │
├─────────────────────────────────────┤
│  [▶ 開始通話 / Start call]          │
└─────────────────────────────────────┘
```

**When score ≥ 60:** A full-screen overlay appears with:
- Status badge: `🔴 即時防護中 / Active Protection`
- Alert: `偵測到嚴重詐騙威脅！`
- Hang Up & Block button (crimson `#FF1744`)
- Call 165 button
- View Evidence button → opens XAI drawer

### Screen 2: Defense Hub & Family Shield

**File:** `features/hub/presentation/hub_screen.dart`

```
┌─────────────────────────────────────┐
│ 🛡️ TrustCircle          [🌐 EN|繁中]│
│ ● 聯邦學習本機隱私保護中              │
├─────────────────────────────────────┤
│  24 小時攔截詐騙                      │
│  ╔══════════════╗                    │
│  ║     7        ║  Across voice      │
│  ╚══════════════╝  calls, SMS & web  │
│  📞 3    💬 2    🔗 2               │
├─────────────────────────────────────┤
│  家人守護 / Family Shield            │
│  👵 媽媽的手機    🟢 安全守護中       │
│    [📞 撥打關心]                      │
│  👴 爸爸的手機    🔴 剛攔截高風險      │
│    [📞 撥打關心] [📢 查看報告]         │
├─────────────────────────────────────┤
│  訊息／連結檢測                       │
│  ┌───────────────────────────────┐  │
│  │ Paste suspicious text here... │  │
│  └───────────────────────────────┘  │
│  [試試範例]              [立即檢測]   │
├─────────────────────────────────────┤
│  🕘 近期偵測紀錄                      │
│  ┌ Session tile ────────── 12 ─┐    │
│  ├ Session tile ────────── 88 ─┤    │
│  └ Session tile ────────── 4  ─┘    │
└─────────────────────────────────────┘
```

### Screen 3: Call Screening & Scambaiting

**File:** `features/call_screening/presentation/pre_call_screening_widget.dart`

**Phase state machine:**
```
INCOMING → BLOCKED (if hang up)
INCOMING → BAITING (if "Let AI Answer")
BAITING  → SUMMARY (when call ends)
SUMMARY  → INCOMING (next call)
```

**Intelligence extraction during scambaiting:**
- Stalled time counter
- Dialogue turn count
- Extracted bank name
- Extracted account number
- Extracted phishing URL
- 165 report status

### Screen 4: Multi-Agent XAI Forensic Drawer

**File:** `features/xai_drawer/presentation/multi_agent_xai_bottom_sheet.dart`

Bottom sheet modal displaying 4 evidence agents:
- 🏛️ **CLCA** — Authority impersonation detection
- 💰 **FFLA** — Financial risk & fund demands
- 🎭 **SEBA** — Psychological manipulation tactics
- 🧠 **TILA** — Urgency rating & tone analysis

Plus: Red-flag timeline, mitigation guidance, Taiwan legal glossary, bilingual toggle.

### Screen 5: Settings

**File:** `features/settings/presentation/settings_screen.dart`

Sections: Language, On-device AI Model, Sensors & Telemetry, Privacy, Permissions, Cloud Server, About.

---

## Platform Abstractions

### Overlay Controller

```dart
class OverlayController {
  static bool get supported;  // true on Android only
  static Future<bool> isPermissionGranted();
  static Future<void> requestOverlayPermission();
  static Future<void> showThreatOverlay({...});
  static Future<void> closeOverlay();
}
```

On web/desktop, the overlay is simulated as an in-app dialog within the Live Shield screen.

### Conditional Imports

```dart
// trustnet_engine.dart uses conditional export:
export 'trustnet_factory_stub.dart'
    if (dart.library.ffi) 'trustnet_factory_io.dart';
```

This ensures ONNX Runtime (which requires `dart:ffi`) is never imported on web.

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `flutter_riverpod` | ^3.4.3 | State management |
| `dio` | ^5.11.1 | HTTP client |
| `web_socket_channel` | ^3.0.3 | WebSocket communication |
| `google_fonts` | ^8.2.1 | Outfit + Noto Sans TC typography |
| `shared_preferences` | ^2.5.6 | Locale persistence |
| `flutter_local_notifications` | ^22.3.1 | Push notifications |
| `flutter_overlay_window` | ^0.5.0 | Android system overlay |
| `onnxruntime` | ^1.4.1 | On-device ONNX inference |
| `url_launcher` | ^6.3.3 | 165 hotline dialing |

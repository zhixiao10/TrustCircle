import 'package:flutter/foundation.dart';
import 'package:flutter_overlay_window/flutter_overlay_window.dart';

import '../../../core/notifications/notification_service.dart';

/// System-wide floating shield (Android `SYSTEM_ALERT_WINDOW`).
/// On other platforms the in-app HUD in the Live Shield screen is used instead.
class OverlayController {
  OverlayController._();

  static bool get supported => isAndroidNative;

  static Future<bool> isPermissionGranted() async {
    if (!supported) return false;
    return FlutterOverlayWindow.isPermissionGranted();
  }

  static Future<void> requestOverlayPermission() async {
    if (!supported) return;
    final isGranted = await FlutterOverlayWindow.isPermissionGranted();
    if (!isGranted) {
      await FlutterOverlayWindow.requestPermission();
    }
  }

  static Future<void> showThreatOverlay({
    required double riskScore,
    required String reasonZh,
    required String reasonEn,
    String localeCode = 'zh-TW',
  }) async {
    if (!supported) return;
    try {
      if (!await FlutterOverlayWindow.isPermissionGranted()) return;
      if (!await FlutterOverlayWindow.isActive()) {
        await FlutterOverlayWindow.showOverlay(
          enableDrag: false,
          overlayTitle: 'TrustCircle Guard',
          overlayContent: reasonZh,
          flag: OverlayFlag.defaultFlag,
          visibility: NotificationVisibility.visibilityPublic,
          positionGravity: PositionGravity.auto,
          height: 1100,
          width: WindowSize.matchParent,
          alignment: OverlayAlignment.center,
        );
      }
      await FlutterOverlayWindow.shareData({
        'risk_score': riskScore,
        'reason_zh': reasonZh,
        'reason_en': reasonEn,
        'locale': localeCode,
      });
    } catch (e) {
      debugPrint('[Overlay] show failed: $e');
    }
  }

  static Future<void> closeOverlay() async {
    if (!supported) return;
    try {
      if (await FlutterOverlayWindow.isActive()) {
        await FlutterOverlayWindow.closeOverlay();
      }
    } catch (e) {
      debugPrint('[Overlay] close failed: $e');
    }
  }
}

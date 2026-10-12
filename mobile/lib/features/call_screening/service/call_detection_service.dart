import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../../../core/notifications/notification_service.dart';

/// Bridge to native telephony (Android `TelecomManager`) over a MethodChannel.
/// Every call degrades gracefully on platforms without the native implementation.
class CallDetectionService {
  CallDetectionService._();

  static const MethodChannel _channel = MethodChannel('com.trustcircle/call_control');

  static bool get supported => isAndroidNative;

  /// Ends the active phone call. Returns true when the OS accepted the request.
  static Future<bool> endCall() async {
    if (!supported) return false;
    try {
      return await _channel.invokeMethod<bool>('endCall') ?? false;
    } on PlatformException catch (e) {
      debugPrint('[CallControl] endCall failed: $e');
      return false;
    } on MissingPluginException {
      return false;
    }
  }

  /// Adds the number to the local block list (native call-screening role).
  static Future<bool> blockNumber(String number) async {
    if (!supported) return false;
    try {
      return await _channel.invokeMethod<bool>('blockNumber', {'number': number}) ?? false;
    } on PlatformException catch (e) {
      debugPrint('[CallControl] blockNumber failed: $e');
      return false;
    } on MissingPluginException {
      return false;
    }
  }
}

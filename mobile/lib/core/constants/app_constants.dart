import 'package:flutter/foundation.dart';

class AppConstants {
  AppConstants._();

  static const appName = 'TrustCircle';
  static const version = '5.5.0';

  /// Demo identity seeded by the backend (see backend/app/seed.py).
  static const guardianId = '00000000-0000-0000-0000-0000000000a1';
  static const hotline165 = '165';

  /// Backend base URL; Android emulators reach the host machine at 10.0.2.2.
  static String get defaultBackendUrl {
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }
}

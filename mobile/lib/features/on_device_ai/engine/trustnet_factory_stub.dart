import 'trustnet_engine.dart';

/// Web / unsupported platforms: dart:ffi is unavailable, use the lexicon engine.
Future<TrustNetEngine> createPlatformEngine(HeuristicTrustNetEngine fallback) async => fallback;

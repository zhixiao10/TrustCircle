import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

/// Manages the `/ws/v1/stream-detect` real-time channel.
/// Frames from the server are exposed on [messages]; failures never throw into the UI.
class WebSocketManager {
  WebSocketManager(this.baseUrl);

  final String baseUrl;
  WebSocketChannel? _channel;
  StreamSubscription? _sub;
  final _controller = StreamController<Map<String, dynamic>>.broadcast();
  bool _connected = false;

  Stream<Map<String, dynamic>> get messages => _controller.stream;
  bool get isConnected => _connected;

  Uri get _uri {
    final u = Uri.parse(baseUrl);
    return u.replace(scheme: u.scheme == 'https' ? 'wss' : 'ws', path: '/ws/v1/stream-detect');
  }

  /// Returns true when the socket handshake succeeds.
  Future<bool> connect({Duration timeout = const Duration(seconds: 3)}) async {
    await close();
    try {
      final ch = WebSocketChannel.connect(_uri);
      await ch.ready.timeout(timeout);
      _channel = ch;
      _connected = true;
      _sub = ch.stream.listen(
        (data) {
          try {
            final decoded = jsonDecode(data as String);
            if (decoded is Map<String, dynamic>) _controller.add(decoded);
          } catch (e) {
            debugPrint('[WS] bad frame: $e');
          }
        },
        onDone: () => _connected = false,
        onError: (_) => _connected = false,
        cancelOnError: true,
      );
      return true;
    } catch (e) {
      debugPrint('[WS] connect failed: $e');
      _connected = false;
      return false;
    }
  }

  void send(Map<String, dynamic> frame) {
    if (!_connected) return;
    try {
      _channel?.sink.add(jsonEncode(frame));
    } catch (e) {
      debugPrint('[WS] send failed: $e');
      _connected = false;
    }
  }

  Future<void> close() async {
    _connected = false;
    await _sub?.cancel();
    _sub = null;
    try {
      await _channel?.sink.close();
    } catch (_) {}
    _channel = null;
  }

  Future<void> dispose() async {
    await close();
    await _controller.close();
  }
}

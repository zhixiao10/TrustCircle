import 'package:dio/dio.dart';

/// Thin REST client for the TrustCircle FastAPI backend.
class ApiClient {
  ApiClient(String baseUrl)
      : _dio = Dio(BaseOptions(
          baseUrl: baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl,
          connectTimeout: const Duration(seconds: 4),
          receiveTimeout: const Duration(seconds: 25),
          sendTimeout: const Duration(seconds: 6),
        ));

  final Dio _dio;
  String get baseUrl => _dio.options.baseUrl;

  Future<T> _get<T>(String path, {Map<String, dynamic>? query}) async =>
      (await _dio.get<T>(path, queryParameters: query)).data as T;

  Future<T> _post<T>(String path, [Object? body]) async =>
      (await _dio.post<T>(path, data: body)).data as T;

  Future<bool> health() async {
    try {
      final r = await _get<Map<String, dynamic>>('/health');
      return r['status'] == 'ok';
    } catch (_) {
      return false;
    }
  }

  Future<List<dynamic>> family(String guardianId) => _get<List<dynamic>>('/api/v1/family/$guardianId');

  Future<Map<String, dynamic>> metrics(String userId) =>
      _get<Map<String, dynamic>>('/api/v1/metrics/24h', query: {'user_id': userId});

  Future<List<dynamic>> sessions(String userId, {int limit = 20}) =>
      _get<List<dynamic>>('/api/v1/sessions', query: {'user_id': userId, 'limit': limit});

  Future<void> deleteSession(String sessionCode) async {
    await _dio.delete('/api/v1/sessions/$sessionCode');
  }

  Future<void> clearSessions(String userId) async {
    await _dio.delete('/api/v1/sessions', queryParameters: {'user_id': userId});
  }

  Future<Map<String, dynamic>> report(String sessionCode) =>
      _get<Map<String, dynamic>>('/api/v1/sessions/$sessionCode/report');

  Future<Map<String, dynamic>> analyze({
    required String transcript,
    required String channel,
    String? userId,
    String? sessionCode,
  }) =>
      _post<Map<String, dynamic>>('/api/v1/analyze', {
        'transcript': transcript,
        'channel': channel,
        if (userId != null) 'user_id': userId,
        if (sessionCode != null) 'session_code': sessionCode,
      });

  Future<Map<String, dynamic>> forensics(String sessionCode, String transcript) =>
      _post<Map<String, dynamic>>('/api/v1/sessions/$sessionCode/forensics', {'transcript': transcript});

  Future<Map<String, dynamic>> scambaitStart(String userId, {String? caller}) =>
      _post<Map<String, dynamic>>('/api/v1/scambaiting/start', {
        'user_id': userId,
        if (caller != null) 'caller_number': caller,
      });

  Future<Map<String, dynamic>> scambaitTurn(String code, String text, int elapsed) =>
      _post<Map<String, dynamic>>('/api/v1/scambaiting/$code/turn', {
        'scammer_text': text,
        'elapsed_seconds': elapsed,
      });

  Future<Map<String, dynamic>> report165(String code) =>
      _post<Map<String, dynamic>>('/api/v1/scambaiting/$code/report-165');

  Future<void> setLanguage(String userId, String code) async {
    await _dio.patch('/api/v1/users/$userId/language', data: {'preferred_language': code});
  }
}

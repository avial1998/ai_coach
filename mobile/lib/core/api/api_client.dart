import 'dart:convert';

import 'package:http/http.dart' as http;

/// Thin REST client for the FastAPI backend.
/// The UI never talks to Coros directly — only through this client.
class ApiClient {
  ApiClient({required this.baseUrl, http.Client? client})
      : _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;

  Future<dynamic> _send(String method, String path,
      [Map<String, dynamic>? body]) async {
    final uri = Uri.parse('$baseUrl$path');
    final encoded = body == null ? null : jsonEncode(body);
    late http.Response resp;
    switch (method) {
      case 'GET':
        resp = await _client.get(uri);
        break;
      case 'POST':
        resp = await _client.post(uri,
            headers: {'Content-Type': 'application/json'}, body: encoded);
        break;
      case 'PUT':
        resp = await _client.put(uri,
            headers: {'Content-Type': 'application/json'}, body: encoded);
        break;
      default:
        throw ArgumentError('Unsupported method $method');
    }
    if (resp.statusCode >= 400) {
      throw ApiException(resp.statusCode, resp.body);
    }
    return resp.body.isEmpty ? null : jsonDecode(resp.body);
  }

  Future<dynamic> get(String path) => _send('GET', path);
  Future<dynamic> post(String path, [Map<String, dynamic>? body]) =>
      _send('POST', path, body);
  Future<dynamic> put(String path, [Map<String, dynamic>? body]) =>
      _send('PUT', path, body);

  // ---- Goals ----
  Future<List<dynamic>> listGoals() => get('/goals').then((v) => v as List);
  Future<dynamic> createGoal(Map<String, dynamic> goal) =>
      post('/goals', goal);
  Future<dynamic> updateGoal(int id, Map<String, dynamic> fields) =>
      put('/goals/$id', fields);

  // ---- Preferences ----
  Future<dynamic> getAvailability() => get('/athlete/availability');
  Future<dynamic> putAvailability(Map<String, dynamic> availability) =>
      put('/athlete/availability', {'availability': availability});
  Future<dynamic> getLongSessions() => get('/athlete/long-sessions');
  Future<dynamic> putLongSessions(Map<String, dynamic> sessions) =>
      put('/athlete/long-sessions', {'long_sessions': sessions});
  Future<dynamic> getStrength() => get('/athlete/strength');
  Future<dynamic> putStrength(List<String> environments) =>
      put('/athlete/strength', {'environments': environments});
  Future<dynamic> getMultiWorkoutConfig() =>
      get('/athlete/multi-workout-config');
  Future<dynamic> putMultiWorkoutConfig(
          bool allowTwo, List<Map<String, dynamic>> combinations) =>
      put('/athlete/multi-workout-config', {
        'allow_two_workouts': allowTwo,
        'combinations': combinations,
      });

  // ---- Plans ----
  Future<dynamic> generatePlan(int goalId) =>
      post('/plans/generate', {'goal_id': goalId});
  Future<dynamic> getPlan(int id) => get('/plans/$id');
  Future<dynamic> getLatestPlan(int goalId) =>
      get('/plans/latest?goal_id=$goalId');
  Future<dynamic> commentOnPlan(int id, String comment) =>
      post('/plans/$id/comments', {'comment': comment});
  Future<dynamic> approvePlan(int id) => post('/plans/$id/approve');
  Future<dynamic> syncPlan(int id) => post('/plans/$id/sync');

  // ---- Home / Analysis ----
  Future<dynamic> getHome({String? sport}) =>
      get('/home${sport == null ? '' : '?sport=$sport'}');
  Future<dynamic> analyze({String? sport}) =>
      post('/analysis', {'sport': ?sport});
}

class ApiException implements Exception {
  ApiException(this.statusCode, this.body);
  final int statusCode;
  final String body;

  @override
  String toString() => 'ApiException($statusCode): $body';
}

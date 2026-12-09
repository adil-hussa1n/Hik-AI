import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class HikApiService {
  static const _keyBaseUrl = 'hik_base_url';
  static const _keyToken = 'hik_token';

  String baseUrl = 'http://192.168.0.121:8000';
  String? token;

  Future<void> loadSaved() async {
    final prefs = await SharedPreferences.getInstance();
    baseUrl = prefs.getString(_keyBaseUrl) ?? baseUrl;
    token = prefs.getString(_keyToken);
  }

  Future<void> saveConfig(String url, String? newToken) async {
    final prefs = await SharedPreferences.getInstance();
    baseUrl = url.trim().replaceAll(RegExp(r'/$'), '');
    await prefs.setString(_keyBaseUrl, baseUrl);
    if (newToken != null) {
      token = newToken;
      await prefs.setString(_keyToken, newToken);
    }
  }

  Future<void> logout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_keyToken);
    token = null;
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  Future<String> login(String serverUrl, String username, String password) async {
    final cleanUrl = serverUrl.trim().replaceAll(RegExp(r'/$'), '');
    final resp = await http.post(
      Uri.parse('$cleanUrl/api/v1/auth/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'username': username, 'password': password}),
    );
    if (resp.statusCode != 200) {
      throw Exception('Login failed (${resp.statusCode})');
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    final t = data['access_token'] as String;
    await saveConfig(cleanUrl, t);
    return t;
  }

  Future<List<dynamic>> getCameras() async {
    final resp = await http.get(Uri.parse('$baseUrl/api/v1/cameras'), headers: _headers);
    if (resp.statusCode != 200) throw Exception('Failed to load cameras');
    return jsonDecode(resp.body) as List<dynamic>;
  }

  Future<List<dynamic>> getEvents({int limit = 40}) async {
    final resp = await http.get(Uri.parse('$baseUrl/api/v1/events?limit=$limit'), headers: _headers);
    if (resp.statusCode != 200) throw Exception('Failed to load events');
    return jsonDecode(resp.body) as List<dynamic>;
  }

  String snapshotUrl(int cameraId) =>
      '$baseUrl/api/v1/streams/$cameraId/snapshot?token=${Uri.encodeComponent(token ?? '')}';

  String evidenceUrl(String relativePath) =>
      '$baseUrl$relativePath?token=${Uri.encodeComponent(token ?? '')}';
}

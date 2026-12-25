import 'dart:convert';
import 'dart:io';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

const apiOrigin = 'https://smartbus.example.com';

class ApiFailure implements Exception {
  final int status;
  final String message;
  const ApiFailure(this.status, this.message);
  @override
  String toString() => message;
}

class SmartBusApi {
  final HttpClient _client = HttpClient()..connectionTimeout = const Duration(seconds: 12);
  final FlutterSecureStorage _storage = const FlutterSecureStorage();
  final String mode;
  String? _cookie;
  String? _csrf;
  String workspace = '';
  Set<String> permissions = {};
  bool can(String permission) => permissions.contains(permission);

  SmartBusApi(this.mode);

  Future<void> restoreCredentials() async {
    try {
      _cookie = await _storage.read(key: 'gm_${mode}_cookie');
      _csrf = await _storage.read(key: 'gm_${mode}_csrf');
    } catch (_) {
      _cookie = null;
      _csrf = null;
    }
  }

  bool get hasCredentials => _cookie != null && _csrf != null;

  Future<void> clearCredentials() async {
    _cookie = null;
    _csrf = null;
    permissions.clear();
    try {
      await _storage.delete(key: 'gm_${mode}_cookie');
      await _storage.delete(key: 'gm_${mode}_csrf');
    } catch (_) {}
  }

  Uri _scopedUri(String path) {
    final uri = Uri.parse('$apiOrigin/api$path');
    final tenantPaths = path.startsWith('/fleet/') || path.startsWith('/routes') ||
        path.startsWith('/stops') || path.startsWith('/reports/') ||
        path.startsWith('/quick-setup') || path.startsWith('/deployment/device-security') ||
        path.startsWith('/notifications/events');
    return mode == 'platform' && tenantPaths && workspace.isNotEmpty
        ? uri.replace(queryParameters: {...uri.queryParameters, 'workspace': workspace})
        : uri;
  }

  Future<String> downloadCsv(String path) async {
    final req = await _client.getUrl(_scopedUri(path)).timeout(const Duration(seconds: 15));
    req.headers.set(HttpHeaders.acceptHeader, 'text/csv');
    if (_cookie != null) req.headers.set(HttpHeaders.cookieHeader, _cookie!);
    final res = await req.close().timeout(const Duration(seconds: 20));
    final raw = await utf8.decoder.bind(res).join();
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw ApiFailure(res.statusCode, 'CSV export failed (${res.statusCode})');
    }
    return raw;
  }

  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async {
    final req = await _client.openUrl(method, _scopedUri(path)).timeout(const Duration(seconds: 15));
    req.headers.set(HttpHeaders.acceptHeader, 'application/json');
    req.headers.set(HttpHeaders.userAgentHeader, 'GM-SmartBus-Native-Admin/0.1.0');
    if (_cookie != null) req.headers.set(HttpHeaders.cookieHeader, _cookie!);
    if (method != 'GET') {
      req.headers.set('Origin', apiOrigin);
      if (_csrf != null) req.headers.set('X-CSRF-Token', _csrf!);
    }
    if (data != null) {
      req.headers.contentType = ContentType.json;
      req.write(jsonEncode(data));
    }
    final res = await req.close().timeout(const Duration(seconds: 20));
    final raw = await utf8.decoder.bind(res).join();
    dynamic result;
    try { result = raw.isEmpty ? <String, dynamic>{} : jsonDecode(raw); }
    catch (_) { throw ApiFailure(res.statusCode, 'Server returned an invalid response'); }
    if (res.statusCode < 200 || res.statusCode >= 300) {
      final detail = result is Map ? result['detail'] : null;
      throw ApiFailure(res.statusCode, detail is String ? detail : 'Request failed (${res.statusCode})');
    }
    if (path == '/auth/verify' && method == 'POST' && data?['password'] == null) {
      final session = res.cookies.where((c) => c.name == 'gm_session').firstOrNull;
      final csrf = result is Map ? result['csrf'] : null;
      if (session == null || csrf is! String) throw const ApiFailure(500, 'Session was not returned');
      _cookie = '${session.name}=${session.value}';
      _csrf = csrf;
      try {
        await _storage.write(key: 'gm_${mode}_cookie', value: _cookie);
        await _storage.write(key: 'gm_${mode}_csrf', value: _csrf);
      } catch (_) {
        // A locked desktop keyring must not invalidate an otherwise valid session.
        // The session remains in memory until sign-out or restart.
      }
    }
    return result;
  }

  Future<Map<String, dynamic>> login(String email, String password) async =>
      Map<String, dynamic>.from(await request('/auth/login', method: 'POST', data: {'email': email.trim(), 'password': password}));

  Future<Map<String, dynamic>> sendReset(String email) async =>
      Map<String, dynamic>.from(await request('/auth/challenge', method: 'POST', data: {'email': email.trim(), 'purpose': 'reset'}));

  Future<void> finishReset(String workspace, String challenge, String otp, String password) async {
    await request('/auth/verify', method: 'POST', data: {
      'workspace': workspace, 'challenge_id': challenge, 'token': otp.trim(), 'password': password,
    });
  }

  Future<Map<String, dynamic>> verify(String workspace, String challenge, String otp) async {
    await request('/auth/verify', method: 'POST', data: {
      'workspace': workspace, 'challenge_id': challenge, 'token': otp.trim(),
    });
    return profile();
  }

  Future<Map<String, dynamic>> profile() async {
    final user = Map<String, dynamic>.from(await request('/auth/me'));
    final platform = user['code'] == 'platform';
    final requiredRole = mode == 'platform' ? 'Super Admin' : 'Client Admin';
    if (platform != (mode == 'platform') || user['role'] != requiredRole) {
      await clearCredentials();
      throw ApiFailure(403, 'This app requires a $requiredRole account.');
    }
    permissions = (user['permissions'] as List? ?? []).map((e) => '$e').toSet();
    return user;
  }

  Future<void> logout() async {
    try { await request('/auth/logout', method: 'POST'); } catch (_) {}
    await clearCredentials();
  }

  void dispose() => _client.close(force: true);
}

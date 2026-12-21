import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/models.dart';
import 'session.dart';

class ApiException implements Exception {
  ApiException(this.message, {this.status});
  final String message;
  final int? status;

  bool get isUnauthorized => status == 401 || status == 403;

  @override
  String toString() => message;
}

/// Goi REST API cua backend FastAPI (tien to /api/v1).
class ApiClient {
  ApiClient(this.session);
  final Session session;

  static const _timeout = Duration(seconds: 20);

  Uri _uri(String path) => Uri.parse('${session.baseUrl}/api/v1$path');

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (session.token != null) 'Authorization': 'Bearer ${session.token}',
      };

  Future<dynamic> _send(Future<http.Response> Function() call) async {
    http.Response r;
    try {
      r = await call().timeout(_timeout);
    } on TimeoutException {
      throw ApiException('Máy chủ không phản hồi. Kiểm tra lại kết nối mạng.');
    } catch (_) {
      throw ApiException('Không kết nối được tới máy chủ ${session.baseUrl}');
    }
    final text = utf8.decode(r.bodyBytes);
    final dynamic body = text.isEmpty ? null : jsonDecode(text);
    if (r.statusCode >= 200 && r.statusCode < 300) return body;
    final ex = ApiException(_detail(body) ?? 'Lỗi máy chủ (${r.statusCode})', status: r.statusCode);
    if (ex.isUnauthorized && session.isLoggedIn) {
      await session.logout(); // token het han -> quay ve man hinh dang nhap
    }
    throw ex;
  }

  String? _detail(dynamic body) {
    if (body is Map && body['detail'] != null) {
      final d = body['detail'];
      if (d is String) return d;
      if (d is List && d.isNotEmpty) return d.map((e) => e is Map ? e['msg'] : '$e').join('\n');
      if (d is Map && d['message'] != null) return d['message'];
    }
    return null;
  }

  Future<dynamic> _get(String path) => _send(() => http.get(_uri(path), headers: _headers));
  Future<dynamic> _post(String path, [Object? body]) =>
      _send(() => http.post(_uri(path), headers: _headers, body: body == null ? null : jsonEncode(body)));
  Future<dynamic> _put(String path, Object body) =>
      _send(() => http.put(_uri(path), headers: _headers, body: jsonEncode(body)));

  // ------------------------------------------------------------- tai khoan

  Future<bool> healthCheck() async {
    await _get('/utils/health-check/');
    return true;
  }

  Future<void> login(String email, String password) async {
    final data = await _send(() => http.post(
          _uri('/login/access-token'),
          headers: {'Content-Type': 'application/x-www-form-urlencoded'},
          body: {'username': email.trim(), 'password': password},
        ));
    final token = data['access_token'] as String;
    // Lay thong tin nguoi dung TRUOC khi luu token (luu token se chuyen sang trang chu)
    final me = await _send(() => http.get(_uri('/users/me'), headers: {'Authorization': 'Bearer $token'}));
    await session.saveLogin(token: token, email: me['email'], fullName: me['full_name']);
  }

  Future<void> register({required String fullName, required String email, required String password}) async {
    await _post('/users/signup', {'email': email.trim(), 'password': password, 'full_name': fullName.trim()});
  }

  // ------------------------------------------------------------- de thi & lam bai

  Future<List<ExamItem>> exams() async {
    final data = await _get('/exams');
    return (data['data'] as List).map((e) => ExamItem.fromJson(e)).toList();
  }

  /// Bat dau luot thi moi hoac tiep tuc luot dang lam do.
  Future<AttemptSession> startAttempt(String examId) async =>
      AttemptSession.fromJson(await _post('/exams/$examId/attempts'));

  Future<AttemptSession> getAttempt(String attemptId) async =>
      AttemptSession.fromJson(await _get('/attempts/$attemptId'));

  /// Luu tam dap an; optionId = null de huy lua chon. clientSeq tang dan theo tung cau:
  /// server bo qua thay doi co clientSeq cu hon ban dang luu (stale) va tra ve gia tri hien tai.
  Future<AnswerSaved> saveAnswer(String attemptId, String questionId, String? optionId, {int? clientSeq}) async =>
      AnswerSaved.fromJson(await _put('/attempts/$attemptId/answers', {
        'question_id': questionId,
        'option_id': optionId,
        'client_seq': ?clientSeq,
      }));

  Future<AttemptSummary> submit(String attemptId) async =>
      AttemptSummary.fromJson(await _post('/attempts/$attemptId/submit'));

  Future<AttemptResult> result(String attemptId) async =>
      AttemptResult.fromJson(await _get('/attempts/$attemptId/result'));

  Future<List<AttemptSummary>> myAttempts() async {
    final data = await _get('/me/attempts') as List;
    return data.map((e) => AttemptSummary.fromJson(e)).toList();
  }
}

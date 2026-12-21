import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Dia chi may chu goi y cho tung moi truong chay app.
class ServerPreset {
  const ServerPreset(this.label, this.url);
  final String label;
  final String url;
}

// Genymotion/Emulator + `adb reverse tcp:8000 tcp:8000`: 127.0.0.1 trong may ao chuyen ve may tinh
// (da kiem chung tren Genymotion QEMU). Khong co adb reverse: Android Emulator 10.0.2.2,
// Genymotion VirtualBox 10.0.3.2 (tuy mang may ao).
const serverPresets = [
  ServerPreset('Genymotion (adb reverse)', 'http://127.0.0.1:8000'),
  ServerPreset('Genymotion (VirtualBox)', 'http://10.0.3.2:8000'),
  ServerPreset('Android Emulator', 'http://10.0.2.2:8000'),
  ServerPreset('Web / máy tính', 'http://localhost:8000'),
];

/// Luu dia chi server, token dang nhap va thong tin nguoi dung.
class Session extends ChangeNotifier {
  static const _kBaseUrl = 'base_url';
  static const _kToken = 'token';
  static const _kName = 'full_name';
  static const _kEmail = 'email';

  // Co the ghi de khi build: --dart-define=API_BASE_URL=http://192.168.1.10:8000
  String baseUrl = const String.fromEnvironment('API_BASE_URL').isNotEmpty
      ? const String.fromEnvironment('API_BASE_URL')
      : (kIsWeb ? 'http://localhost:8000' : 'http://127.0.0.1:8000');
  String? token;
  String? fullName;
  String? email;

  bool get isLoggedIn => token != null;

  String get displayName =>
      (fullName != null && fullName!.trim().isNotEmpty) ? fullName! : (email ?? 'Sinh viên');

  Future<void> load() async {
    final p = await SharedPreferences.getInstance();
    baseUrl = p.getString(_kBaseUrl) ?? baseUrl;
    token = p.getString(_kToken);
    fullName = p.getString(_kName);
    email = p.getString(_kEmail);
    notifyListeners();
  }

  Future<void> setBaseUrl(String url) async {
    // Bo '/' va '/api/v1' o cuoi de khong ghep /api/v1 hai lan.
    baseUrl = url.trim().replaceAll(RegExp(r'/+$'), '').replaceAll(RegExp(r'/api/v1$'), '');
    final p = await SharedPreferences.getInstance();
    await p.setString(_kBaseUrl, baseUrl);
    notifyListeners();
  }

  Future<void> saveLogin({required String token, String? fullName, String? email}) async {
    this.token = token;
    this.fullName = fullName;
    this.email = email;
    final p = await SharedPreferences.getInstance();
    await p.setString(_kToken, token);
    if (fullName != null) await p.setString(_kName, fullName);
    if (email != null) await p.setString(_kEmail, email);
    notifyListeners();
  }

  Future<void> logout() async {
    token = null;
    fullName = null;
    email = null;
    final p = await SharedPreferences.getInstance();
    await p.remove(_kToken);
    await p.remove(_kName);
    await p.remove(_kEmail);
    notifyListeners();
  }

  /// Duong dan anh trong bai doc la "/media/..." -> them dia chi server.
  String absolutizeHtml(String html) =>
      html.replaceAll('src="/media/', 'src="$baseUrl/media/');
}

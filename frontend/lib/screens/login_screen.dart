import 'package:material_ui/material_ui.dart';

import '../services/app_state.dart';
import '../services/session.dart';
import '../widgets/common.dart';
import 'register_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController(text: session.email ?? '');
  final _password = TextEditingController();
  bool _hide = true;
  bool _loading = false;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _loading = true);
    try {
      await api.login(_email.text, _password.text);
    } catch (e) {
      if (mounted) {
        final msg = e.toString() == 'Incorrect email or password' ? 'Email hoặc mật khẩu không đúng' : e.toString();
        showMessage(context, msg, error: true);
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Form(
                key: _form,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Align(
                      alignment: Alignment.centerRight,
                      child: IconButton(
                        tooltip: 'Cài đặt máy chủ',
                        icon: const Icon(Icons.settings_ethernet),
                        onPressed: () => showServerDialog(context),
                      ),
                    ),
                    Center(
                      child: Container(
                        width: 84,
                        height: 84,
                        alignment: Alignment.center,
                        margin: const EdgeInsets.only(bottom: 16),
                        decoration: BoxDecoration(color: cs.primary, borderRadius: BorderRadius.circular(24)),
                        child: Icon(Icons.menu_book_rounded, size: 46, color: cs.onPrimary),
                      ),
                    ),
                    Text('TOEIC Reading',
                        textAlign: TextAlign.center,
                        style: Theme.of(context).textTheme.headlineMedium!.copyWith(fontWeight: FontWeight.bold)),
                    const SizedBox(height: 4),
                    Text('Luyện thi trắc nghiệm · Part 5, 6, 7',
                        textAlign: TextAlign.center, style: TextStyle(color: cs.onSurfaceVariant)),
                    const SizedBox(height: 32),
                    TextFormField(
                      controller: _email,
                      keyboardType: TextInputType.emailAddress,
                      textInputAction: TextInputAction.next,
                      decoration: const InputDecoration(labelText: 'Email', prefixIcon: Icon(Icons.email_outlined)),
                      validator: (v) => (v == null || !v.contains('@')) ? 'Nhập email hợp lệ' : null,
                    ),
                    const SizedBox(height: 14),
                    TextFormField(
                      controller: _password,
                      obscureText: _hide,
                      onFieldSubmitted: (_) => _login(),
                      decoration: InputDecoration(
                        labelText: 'Mật khẩu',
                        prefixIcon: const Icon(Icons.lock_outline),
                        suffixIcon: IconButton(
                          icon: Icon(_hide ? Icons.visibility_off : Icons.visibility),
                          onPressed: () => setState(() => _hide = !_hide),
                        ),
                      ),
                      validator: (v) => (v == null || v.isEmpty) ? 'Nhập mật khẩu' : null,
                    ),
                    const SizedBox(height: 22),
                    FilledButton(
                      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                      onPressed: _loading ? null : _login,
                      child: _loading
                          ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                          : const Text('Đăng nhập', style: TextStyle(fontSize: 16)),
                    ),
                    const SizedBox(height: 12),
                    TextButton(
                      onPressed: () => Navigator.push(
                          context, MaterialPageRoute(builder: (_) => const RegisterScreen())),
                      child: const Text('Chưa có tài khoản? Đăng ký'),
                    ),
                    const SizedBox(height: 8),
                    ListenableBuilder(
                      listenable: session,
                      builder: (_, _) => Text('Máy chủ: ${session.baseUrl}',
                          textAlign: TextAlign.center, style: TextStyle(fontSize: 12, color: cs.outline)),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Hop thoai chon dia chi backend (Genymotion / Android Emulator / localhost / tuy chinh).
Future<void> showServerDialog(BuildContext context) async {
  final ctrl = TextEditingController(text: session.baseUrl);
  await showDialog<void>(
    context: context,
    builder: (ctx) {
      String? status;
      bool checking = false;
      return StatefulBuilder(builder: (ctx, setLocal) {
        Future<void> check() async {
          setLocal(() => checking = true);
          await session.setBaseUrl(ctrl.text);
          try {
            await api.healthCheck();
            status = 'Kết nối thành công';
          } catch (e) {
            status = e.toString();
          }
          setLocal(() => checking = false);
        }

        return AlertDialog(
          title: const Text('Địa chỉ máy chủ'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(spacing: 8, runSpacing: 4, children: [
                for (final p in serverPresets)
                  ActionChip(label: Text(p.label), onPressed: () => setLocal(() => ctrl.text = p.url)),
              ]),
              const SizedBox(height: 12),
              TextField(controller: ctrl, decoration: const InputDecoration(labelText: 'URL backend')),
              if (status != null) ...[
                const SizedBox(height: 10),
                Text(status!, style: TextStyle(color: status == 'Kết nối thành công' ? Colors.green : Colors.red)),
              ],
            ],
          ),
          actions: [
            TextButton(onPressed: checking ? null : check, child: const Text('Kiểm tra')),
            FilledButton(
              onPressed: () async {
                await session.setBaseUrl(ctrl.text);
                if (ctx.mounted) Navigator.pop(ctx);
              },
              child: const Text('Lưu'),
            ),
          ],
        );
      });
    },
  );
}

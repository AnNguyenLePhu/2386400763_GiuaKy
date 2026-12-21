import 'package:flutter_widget_from_html_core/flutter_widget_from_html_core.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import '../services/app_state.dart';

final dateFmt = DateFormat('HH:mm dd/MM/yyyy');

void showMessage(BuildContext context, String text, {bool error = false}) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(text),
        behavior: SnackBarBehavior.floating,
        backgroundColor: error ? Theme.of(context).colorScheme.error : null,
      ),
    );
}

String partName(int part) => switch (part) {
  5 => 'Part 5 · Hoàn thành câu',
  6 => 'Part 6 · Hoàn thành đoạn văn',
  7 => 'Part 7 · Đọc hiểu',
  _ => 'Part $part',
};

/// Hien thi bai doc (HTML: doan van, in dam, bang, hinh anh).
class PassageView extends StatelessWidget {
  const PassageView({super.key, required this.html});
  final String html;

  @override
  Widget build(BuildContext context) {
    return HtmlWidget(
      session.absolutizeHtml(html),
      textStyle: const TextStyle(fontSize: 15, height: 1.45),
      // Cham vao hinh (hoa don, bieu mau...) de phong to, keo / chum 2 ngon de zoom
      onTapImage: (img) {
        final url = img.sources.isEmpty ? null : img.sources.first.url;
        if (url != null) showImageZoom(context, url);
      },
      customStylesBuilder: (el) {
        if (el.localName == 'table') {
          return {'border': '1px solid #9aa5b8', 'border-collapse': 'collapse'};
        }
        // Chu nho hon trong bang de bang nhieu cot (don hang, lich bay) vua man hinh dien thoai
        if (el.localName == 'td') {
          return {
            'border': '1px solid #c5ccd8',
            'padding': '3px 4px',
            'font-size': '12px',
          };
        }
        if (el.localName == 'p') return {'margin': '0 0 8px 0'};
        return null;
      },
    );
  }
}

void showImageZoom(BuildContext context, String url) {
  showDialog(
    context: context,
    builder: (ctx) => Dialog.fullscreen(
      backgroundColor: Colors.black,
      child: Stack(
        children: [
          Positioned.fill(
            child: InteractiveViewer(
              minScale: 1,
              maxScale: 5,
              child: Center(
                child: Image.network(
                  url,
                  errorBuilder: (_, _, _) => const Text(
                    'Không tải được hình',
                    style: TextStyle(color: Colors.white),
                  ),
                ),
              ),
            ),
          ),
          Positioned(
            top: 8,
            right: 8,
            child: SafeArea(
              child: IconButton.filled(
                tooltip: 'Đóng',
                onPressed: () => Navigator.pop(ctx),
                icon: const Icon(Icons.close),
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

/// O lua chon A/B/C/D. Dung chung cho man hinh lam bai va xem lai.
enum OptionState { normal, selected, correct, wrong }

class OptionTile extends StatelessWidget {
  const OptionTile({
    super.key,
    required this.label,
    required this.text,
    this.state = OptionState.normal,
    this.onTap,
  });

  final String label;
  final String text;
  final OptionState state;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final (
      Color bg,
      Color border,
      Color badge,
      Color badgeText,
    ) = switch (state) {
      OptionState.selected => (
        cs.primaryContainer,
        cs.primary,
        cs.primary,
        cs.onPrimary,
      ),
      OptionState.correct => (
        const Color(0xFFE3F6E8),
        const Color(0xFF2E9E5B),
        const Color(0xFF2E9E5B),
        Colors.white,
      ),
      OptionState.wrong => (
        const Color(0xFFFDE7E7),
        cs.error,
        cs.error,
        Colors.white,
      ),
      OptionState.normal => (
        Colors.white,
        cs.outlineVariant,
        cs.surfaceContainerHighest,
        cs.onSurface,
      ),
    };
    // Semantics: bao cho TalkBack / kiem thu tu dong biet lua chon nao dang duoc chon
    // (cham lai lua chon dang chon = huy chon).
    return Semantics(
      selected: state == OptionState.selected,
      button: onTap != null,
      child: Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Material(
          color: bg,
          borderRadius: BorderRadius.circular(12),
          child: InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: onTap,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(12),
                border: Border.all(
                  color: border,
                  width: state == OptionState.normal ? 1 : 1.6,
                ),
              ),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 15,
                    backgroundColor: badge,
                    child: Text(
                      label,
                      style: TextStyle(
                        color: badgeText,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(text, style: const TextStyle(fontSize: 15)),
                  ),
                  if (state == OptionState.correct)
                    const Icon(Icons.check_circle, color: Color(0xFF2E9E5B)),
                  if (state == OptionState.wrong)
                    Icon(Icons.cancel, color: cs.error),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The thong tin nho (icon + chu)
class InfoChip extends StatelessWidget {
  const InfoChip({
    super.key,
    required this.icon,
    required this.text,
    this.color,
  });
  final IconData icon;
  final String text;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final c = color ?? Theme.of(context).colorScheme.onSurfaceVariant;
    // Flexible: chu dai (ten ca + gio dong + so luot) tu xuong dong tren man hinh nho, khong tran.
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 1),
          child: Icon(icon, size: 16, color: c),
        ),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            text,
            softWrap: true,
            style: TextStyle(color: c, fontSize: 13),
          ),
        ),
      ],
    );
  }
}

class ErrorRetry extends StatelessWidget {
  const ErrorRetry({super.key, required this.message, required this.onRetry});
  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.cloud_off,
              size: 48,
              color: Theme.of(context).colorScheme.outline,
            ),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            FilledButton.tonalIcon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh),
              label: const Text('Thử lại'),
            ),
          ],
        ),
      ),
    );
  }
}

import 'package:material_ui/material_ui.dart';

import '../services/app_state.dart';
import '../models/models.dart';
import '../widgets/common.dart';

const _green = Color(0xFF2E9E5B);
const _red = Color(0xFFD64545);
const _grey = Color(0xFF8A94A6);

/// Ket qua bai thi: diem, so cau dung / sai / bo qua, thong ke theo Part, xem lai tung cau.
class ResultScreen extends StatefulWidget {
  const ResultScreen({super.key, required this.attemptId});
  final String attemptId;

  @override
  State<ResultScreen> createState() => _ResultScreenState();
}

class _ResultScreenState extends State<ResultScreen> {
  late Future<AttemptResult> _future = api.result(widget.attemptId);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Kết quả bài thi')),
      body: FutureBuilder<AttemptResult>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return ErrorRetry(
                message: snap.error.toString(),
                onRetry: () => setState(() => _future = api.result(widget.attemptId)));
          }
          return _body(snap.data!);
        },
      ),
    );
  }

  Widget _body(AttemptResult r) {
    final s = r.summary;
    final cs = Theme.of(context).colorScheme;
    final total = s.totalQuestions == 0 ? 1 : s.totalQuestions;
    final duration = s.submittedAt?.difference(s.startedAt);
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(children: [
              Text(s.examTitle, textAlign: TextAlign.center, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
              const SizedBox(height: 18),
              SizedBox(
                width: 150,
                height: 150,
                child: Stack(fit: StackFit.expand, children: [
                  CircularProgressIndicator(
                    value: s.correctCount / total,
                    strokeWidth: 12,
                    backgroundColor: cs.surfaceContainerHighest,
                    color: _green,
                    strokeCap: StrokeCap.round,
                  ),
                  Center(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      // Diem = so cau dung (khong quy doi thang diem TOEIC), giong website giang vien
                      Text('${s.correctCount}',
                          style: TextStyle(fontSize: 40, fontWeight: FontWeight.bold, color: cs.primary)),
                      Text('/ ${s.totalQuestions} câu đúng', style: TextStyle(color: cs.onSurfaceVariant)),
                    ]),
                  ),
                ]),
              ),
              const SizedBox(height: 18),
              Row(children: [
                _stat('Đúng', s.correctCount, _green, Icons.check_circle),
                _stat('Sai', s.wrongCount, _red, Icons.cancel),
                _stat('Bỏ qua', s.skippedCount, _grey, Icons.remove_circle),
              ]),
              const SizedBox(height: 14),
              Text('Điểm: ${s.correctCount}/${s.totalQuestions} · '
                  '${(s.correctCount * 100 / total).toStringAsFixed(0)}% · '
                  'Đúng + Sai + Bỏ qua = ${s.correctCount + s.wrongCount + s.skippedCount}'),
              if (s.autoSubmitted) ...[
                const SizedBox(height: 10),
                Chip(
                  avatar: const Icon(Icons.alarm, size: 18),
                  label: const Text('Hệ thống tự động thu bài khi hết giờ'),
                  backgroundColor: const Color(0xFFFFE8D1),
                  side: BorderSide.none,
                ),
              ],
            ]),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Kết quả theo từng phần', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 15)),
              const SizedBox(height: 10),
              for (final p in r.byPart) _partBar(p),
              const Divider(height: 24),
              InfoChip(icon: Icons.play_circle_outline, text: 'Bắt đầu: ${dateFmt.format(s.startedAt)}'),
              const SizedBox(height: 6),
              if (s.submittedAt != null)
                InfoChip(icon: Icons.flag_outlined, text: 'Nộp bài: ${dateFmt.format(s.submittedAt!)}'),
              if (duration != null) ...[
                const SizedBox(height: 6),
                InfoChip(
                    icon: Icons.timer_outlined,
                    text: 'Thời gian làm: ${duration.inMinutes} phút ${duration.inSeconds.remainder(60)} giây'),
              ],
            ]),
          ),
        ),
        const SizedBox(height: 16),
        FilledButton.icon(
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ReviewScreen(result: r))),
          icon: const Icon(Icons.fact_check_outlined),
          label: const Text('Xem lại bài làm & gợi ý'),
        ),
        const SizedBox(height: 10),
        OutlinedButton.icon(
          style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          onPressed: () => Navigator.of(context).popUntil((r) => r.isFirst),
          icon: const Icon(Icons.home_outlined),
          label: const Text('Về danh sách đề thi'),
        ),
      ],
    );
  }

  Widget _stat(String label, int value, Color color, IconData icon) => Expanded(
        child: Container(
          margin: const EdgeInsets.symmetric(horizontal: 4),
          padding: const EdgeInsets.symmetric(vertical: 12),
          decoration: BoxDecoration(color: color.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(12)),
          child: Column(children: [
            Icon(icon, color: color),
            const SizedBox(height: 4),
            Text('$value', style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: color)),
            Text(label, style: TextStyle(color: color)),
          ]),
        ),
      );

  Widget _partBar(PartStat p) {
    final t = p.total == 0 ? 1 : p.total;
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Text(partName(p.partNumber)),
          const Spacer(),
          Text('${p.correct}/${p.total}', style: const TextStyle(fontWeight: FontWeight.w600)),
        ]),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(6),
          child: SizedBox(
            height: 10,
            child: Row(children: [
              if (p.correct > 0) Expanded(flex: p.correct, child: Container(color: _green)),
              if (p.wrong > 0) Expanded(flex: p.wrong, child: Container(color: _red)),
              if (p.skipped > 0) Expanded(flex: p.skipped, child: Container(color: _grey.withValues(alpha: 0.4))),
              if (p.total == 0) Expanded(child: Container(color: _grey)),
            ]),
          ),
        ),
        Text('Đúng ${p.correct} · Sai ${p.wrong} · Bỏ qua ${p.skipped} · ${(p.correct * 100 / t).toStringAsFixed(0)}%',
            style: const TextStyle(fontSize: 12, color: _grey)),
      ]),
    );
  }
}

/// Xem lai tung cau: dap an da chon, dap an dung va goi y.
class ReviewScreen extends StatefulWidget {
  const ReviewScreen({super.key, required this.result});
  final AttemptResult result;

  @override
  State<ReviewScreen> createState() => _ReviewScreenState();
}

class _ReviewScreenState extends State<ReviewScreen> {
  String _filter = 'all';

  @override
  Widget build(BuildContext context) {
    final r = widget.result;
    final list = r.questions.where((q) => _filter == 'all' || q.result == _filter).toList();
    final count = {
      'all': r.questions.length,
      'wrong': r.summary.wrongCount,
      'skipped': r.summary.skippedCount,
      'correct': r.summary.correctCount,
    };
    const labels = {'all': 'Tất cả', 'wrong': 'Sai', 'skipped': 'Bỏ qua', 'correct': 'Đúng'};
    return Scaffold(
      appBar: AppBar(title: const Text('Xem lại bài làm')),
      body: Column(children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
          child: Row(children: [
            for (final k in labels.keys)
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(
                  label: Text('${labels[k]} (${count[k]})'),
                  selected: _filter == k,
                  onSelected: (_) => setState(() => _filter = k),
                ),
              ),
          ]),
        ),
        Expanded(
          child: list.isEmpty
              ? const Center(child: Text('Không có câu nào.'))
              : ListView.builder(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
                  itemCount: list.length,
                  itemBuilder: (_, i) => _card(list[i], r),
                ),
        ),
      ]),
    );
  }

  Widget _card(ReviewQuestion q, AttemptResult r) {
    final (Color color, String text, IconData icon) = switch (q.result) {
      'correct' => (_green, 'Đúng', Icons.check_circle),
      'wrong' => (_red, 'Sai', Icons.cancel),
      _ => (_grey, 'Bỏ qua', Icons.remove_circle),
    };
    final group = q.groupId != null ? r.groups[q.groupId] : null;
    final hasContent = q.content != null && q.content!.trim().isNotEmpty;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Text('Câu ${q.number}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
            const SizedBox(width: 8),
            Text('· Part ${q.partNumber}', style: const TextStyle(color: _grey)),
            const Spacer(),
            Icon(icon, color: color, size: 18),
            const SizedBox(width: 4),
            Text(text, style: TextStyle(color: color, fontWeight: FontWeight.w600)),
          ]),
          if (group != null)
            Theme(
              data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
              child: ExpansionTile(
                tilePadding: EdgeInsets.zero,
                childrenPadding: const EdgeInsets.only(bottom: 8),
                leading: const Icon(Icons.article_outlined),
                title: Text('Xem bài đọc (câu ${group.label})', style: const TextStyle(fontSize: 14)),
                children: [PassageView(html: group.html)],
              ),
            ),
          const SizedBox(height: 6),
          Text(hasContent ? q.content! : 'Chỗ trống (${q.number}) trong bài đọc.',
              style: TextStyle(fontSize: 15, height: 1.4, fontStyle: hasContent ? null : FontStyle.italic)),
          const SizedBox(height: 10),
          for (final o in q.options)
            OptionTile(
              label: o.label,
              text: o.content,
              state: o.isCorrect
                  ? OptionState.correct
                  : (o.label == q.selectedLabel ? OptionState.wrong : OptionState.normal),
            ),
          if (q.selectedLabel == null)
            const Padding(
              padding: EdgeInsets.only(bottom: 6),
              child: Text('Bạn chưa chọn đáp án cho câu này.', style: TextStyle(color: _grey, fontStyle: FontStyle.italic)),
            ),
          if (q.explanation != null)
            Container(
              width: double.infinity,
              margin: const EdgeInsets.only(top: 4),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFFFF8E1),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFFFE08A)),
              ),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Icon(Icons.lightbulb_outline, color: Color(0xFFB7791F), size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text('Gợi ý (đáp án ${q.correctLabel}): ${q.explanation}',
                      style: const TextStyle(height: 1.4)),
                ),
              ]),
            ),
        ]),
      ),
    );
  }
}

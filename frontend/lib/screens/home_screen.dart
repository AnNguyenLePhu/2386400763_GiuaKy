import 'package:material_ui/material_ui.dart';

import '../services/app_state.dart';
import '../models/models.dart';
import '../widgets/common.dart';
import 'exam_screen.dart';
import 'result_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  final _examsKey = GlobalKey<_ExamListTabState>();
  final _historyKey = GlobalKey<_HistoryTabState>();

  void _refreshAll() {
    _examsKey.currentState?.reload();
    _historyKey.currentState?.reload();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('TOEIC Reading', style: TextStyle(fontWeight: FontWeight.bold)),
          Text('Xin chào, ${session.displayName}',
              style: TextStyle(fontSize: 13, color: Theme.of(context).colorScheme.onSurfaceVariant)),
        ]),
        actions: [
          PopupMenuButton<String>(
            icon: const CircleAvatar(radius: 16, child: Icon(Icons.person, size: 18)),
            onSelected: (v) async {
              if (v == 'logout') await session.logout();
            },
            itemBuilder: (_) => [
              PopupMenuItem(enabled: false, child: Text(session.email ?? '')),
              const PopupMenuItem(value: 'logout', child: ListTile(leading: Icon(Icons.logout), title: Text('Đăng xuất'))),
            ],
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: IndexedStack(index: _tab, children: [
        _ExamListTab(key: _examsKey, onChanged: _refreshAll),
        _HistoryTab(key: _historyKey, onChanged: _refreshAll),
      ]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) {
          setState(() => _tab = i);
          if (i == 1) _historyKey.currentState?.reload();
        },
        destinations: const [
          NavigationDestination(icon: Icon(Icons.assignment_outlined), selectedIcon: Icon(Icons.assignment), label: 'Đề thi'),
          NavigationDestination(icon: Icon(Icons.history), label: 'Lịch sử'),
        ],
      ),
    );
  }
}

/// Mo man hinh lam bai cho de [examId] (bat dau moi hoac tiep tuc).
Future<void> openExam(BuildContext context, String examId, {required VoidCallback onDone}) async {
  showDialog(context: context, barrierDismissible: false, builder: (_) => const Center(child: CircularProgressIndicator()));
  try {
    final s = await api.startAttempt(examId);
    if (!context.mounted) return;
    Navigator.pop(context);
    if (s.isSubmitted) {
      await Navigator.push(context, MaterialPageRoute(builder: (_) => ResultScreen(attemptId: s.attemptId)));
    } else {
      await Navigator.push(context, MaterialPageRoute(builder: (_) => ExamScreen(attempt: s)));
    }
  } catch (e) {
    if (!context.mounted) return;
    Navigator.pop(context);
    showMessage(context, e.toString(), error: true);
  }
  onDone();
}

// ------------------------------------------------------------- tab de thi

class _ExamListTab extends StatefulWidget {
  const _ExamListTab({super.key, required this.onChanged});
  final VoidCallback onChanged;

  @override
  State<_ExamListTab> createState() => _ExamListTabState();
}

class _ExamListTabState extends State<_ExamListTab> {
  late Future<List<ExamItem>> _future = api.exams();

  Future<void> reload() async {
    setState(() => _future = api.exams());
    await _future.catchError((_) => <ExamItem>[]);
  }

  Future<void> _confirmStart(ExamItem e) async {
    if (e.inProgressAttemptId != null) {
      return openExam(context, e.id, onDone: widget.onChanged);
    }
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(e.title),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          _rule(Icons.timer_outlined, 'Thời gian làm bài: ${e.durationMinutes} phút theo đồng hồ máy chủ; thoát app vẫn tính giờ.'),
          _rule(Icons.format_list_numbered, '${e.totalQuestions} câu hỏi trắc nghiệm, ${e.partCount} phần.'),
          _rule(Icons.edit_note, 'Có thể đổi hoặc bỏ chọn đáp án trước khi nộp bài.'),
          _rule(Icons.alarm_on, 'Hết giờ hệ thống sẽ tự động thu bài.'),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Để sau')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Bắt đầu làm bài')),
        ],
      ),
    );
    if (ok == true && mounted) await openExam(context, e.id, onDone: widget.onChanged);
  }

  Widget _rule(IconData icon, String text) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icon, size: 20),
          const SizedBox(width: 10),
          Expanded(child: Text(text)),
        ]),
      );

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<ExamItem>>(
      future: _future,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) return ErrorRetry(message: snap.error.toString(), onRetry: reload);
        final exams = snap.data!;
        return RefreshIndicator(
          onRefresh: reload,
          child: exams.isEmpty
              ? ListView(children: const [
                  SizedBox(height: 120),
                  Icon(Icons.inbox_outlined, size: 56, color: Colors.grey),
                  SizedBox(height: 12),
                  Center(child: Text('Chưa có đề thi nào được mở.\nKéo xuống để tải lại.', textAlign: TextAlign.center)),
                ])
              : ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: exams.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 12),
                  itemBuilder: (_, i) => _ExamCard(exam: exams[i], onStart: () => _confirmStart(exams[i])),
                ),
        );
      },
    );
  }
}

class _ExamCard extends StatelessWidget {
  const _ExamCard({required this.exam, required this.onStart});
  final ExamItem exam;
  final VoidCallback onStart;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final resume = exam.inProgressAttemptId != null;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(color: cs.primaryContainer, borderRadius: BorderRadius.circular(12)),
              child: Icon(Icons.description_outlined, color: cs.primary),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Text(exam.title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
            ),
          ]),
          if (exam.description != null) ...[
            const SizedBox(height: 8),
            Text(exam.description!, maxLines: 2, overflow: TextOverflow.ellipsis,
                style: TextStyle(color: cs.onSurfaceVariant, fontSize: 13)),
          ],
          const SizedBox(height: 12),
          Wrap(spacing: 16, runSpacing: 6, children: [
            InfoChip(icon: Icons.timer_outlined, text: '${exam.durationMinutes} phút'),
            InfoChip(icon: Icons.quiz_outlined, text: '${exam.totalQuestions} câu'),
            InfoChip(icon: Icons.layers_outlined, text: '${exam.partCount} phần'),
            if (exam.myAttemptCount > 0)
              InfoChip(icon: Icons.replay, text: 'Đã làm ${exam.myAttemptCount} lần'),
            if (exam.bestScore != null)
              InfoChip(icon: Icons.emoji_events_outlined,
                  text: 'Cao nhất ${exam.bestScore!.toStringAsFixed(0)}/${exam.totalQuestions}',
                  color: const Color(0xFFB7791F)),
          ]),
          if (exam.sessionName != null) ...[
            const SizedBox(height: 8),
            InfoChip(
              icon: Icons.event_available,
              text: '${exam.sessionName}'
                  '${exam.sessionEndAt != null ? ' · mở đến ${dateFmt.format(exam.sessionEndAt!)}' : ''}'
                  ' · còn ${exam.attemptsLeft} lượt',
            ),
          ],
          const SizedBox(height: 14),
          SizedBox(
            width: double.infinity,
            child: !resume && exam.attemptsLeft <= 0
                ? const FilledButton(onPressed: null, child: Text('Đã hết lượt thi trong ca này'))
                : resume
                ? FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: const Color(0xFFE07A1F)),
                    onPressed: onStart,
                    icon: const Icon(Icons.play_circle_outline),
                    label: const Text('Tiếp tục làm bài'))
                : FilledButton.icon(
                    onPressed: onStart, icon: const Icon(Icons.play_arrow), label: const Text('Bắt đầu thi')),
          ),
        ]),
      ),
    );
  }
}

// ------------------------------------------------------------- tab lich su

class _HistoryTab extends StatefulWidget {
  const _HistoryTab({super.key, required this.onChanged});
  final VoidCallback onChanged;

  @override
  State<_HistoryTab> createState() => _HistoryTabState();
}

class _HistoryTabState extends State<_HistoryTab> {
  late Future<List<AttemptSummary>> _future = api.myAttempts();

  Future<void> reload() async {
    setState(() => _future = api.myAttempts());
    await _future.catchError((_) => <AttemptSummary>[]);
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<AttemptSummary>>(
      future: _future,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) return ErrorRetry(message: snap.error.toString(), onRetry: reload);
        final list = snap.data!;
        return RefreshIndicator(
          onRefresh: reload,
          child: list.isEmpty
              ? ListView(children: const [
                  SizedBox(height: 120),
                  Center(child: Text('Bạn chưa làm bài thi nào.')),
                ])
              : ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: list.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 10),
                  itemBuilder: (_, i) => _historyTile(list[i]),
                ),
        );
      },
    );
  }

  Widget _historyTile(AttemptSummary a) {
    final cs = Theme.of(context).colorScheme;
    final done = a.isSubmitted;
    return Card(
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
        leading: CircleAvatar(
          radius: 24,
          backgroundColor: done ? cs.primaryContainer : const Color(0xFFFFE8D1),
          child: done
              ? Text('${a.correctCount}', style: TextStyle(fontWeight: FontWeight.bold, color: cs.primary))
              : const Icon(Icons.hourglass_top, color: Color(0xFFE07A1F)),
        ),
        title: Text(a.examTitle, maxLines: 1, overflow: TextOverflow.ellipsis),
        subtitle: Text(done
            ? 'Điểm ${a.correctCount}/${a.totalQuestions} · Sai ${a.wrongCount} · Bỏ qua ${a.skippedCount}'
                '${a.autoSubmitted ? ' · tự thu' : ''}\n${dateFmt.format(a.startedAt)}'
            : 'Đang làm dở · bắt đầu ${dateFmt.format(a.startedAt)}'),
        isThreeLine: done,
        trailing: const Icon(Icons.chevron_right),
        onTap: () async {
          if (done) {
            await Navigator.push(context, MaterialPageRoute(builder: (_) => ResultScreen(attemptId: a.attemptId)));
          } else {
            await openExam(context, a.examId, onDone: widget.onChanged);
          }
        },
      ),
    );
  }
}

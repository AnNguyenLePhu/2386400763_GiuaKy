import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../services/app_state.dart';
import '../models/models.dart';
import '../services/answer_sync.dart';
import '../services/api_client.dart';
import '../widgets/common.dart';
import 'result_screen.dart';

/// Man hinh lam bai:
///  - dem nguoc thoi gian thuc, canh bao khi sap het gio, het gio tu thu bai & khoa dap an
///  - luu tam dap an len server ngay khi chon; cham lai lua chon dang chon de huy
///  - nop bai: canh bao so cau chua lam truoc khi gui
class ExamScreen extends StatefulWidget {
  const ExamScreen({super.key, required this.attempt});
  final AttemptSession attempt;

  @override
  State<ExamScreen> createState() => _ExamScreenState();
}

class _ExamScreenState extends State<ExamScreen> with WidgetsBindingObserver {
  late final AttemptSession s = widget.attempt;
  late final AnswerSync _sync = AnswerSync(
    attemptId: s.attemptId,
    serverAnswers: s.answers,
    serverSeq: s.answerSeq,
    send: (qid, opt, seq) => api.saveAnswer(s.attemptId, qid, opt, clientSeq: seq),
    onLocked: _onServerLocked,
  );
  Map<String, String?> get _answers => _sync.answers;
  late final List<QuestionView> _questions = s.allQuestions;
  late final Map<String, int> _pageOfQuestion = {
    for (var i = 0; i < s.pages.length; i++)
      for (final q in s.pages[i].questions) q.id: i,
  };

  final _pageCtrl = PageController();
  Timer? _timer;
  // Han nop tinh theo dong ho may = now + so giay con lai do SERVER tra ve (tranh lech gio dien thoai)
  late DateTime _deadline = s.deadline;
  Duration _remaining = Duration.zero;
  int _page = 0;
  bool _locked = false;
  bool _submitting = false;
  final Set<int> _warned = {};

  int get _answeredCount => _sync.answeredCount;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _sync.addListener(_onSyncChanged);
    _sync.restore(); // khoi phuc dap an chua dong bo tu lan mo truoc
    _remaining = _deadline.difference(DateTime.now());
    if (_remaining.isNegative) _remaining = Duration.zero;
    // Chay tick dau tien sau khi khung hinh dau ve xong (de dung duoc SnackBar / Dialog)
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _tick();
      _timer = Timer.periodic(const Duration(seconds: 1), (_) => _tick());
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    _sync.removeListener(_onSyncChanged);
    _sync.dispose();
    _pageCtrl.dispose();
    super.dispose();
  }

  void _onSyncChanged() {
    if (mounted) setState(() {});
  }

  /// App quay lai tu nen: dong bo lai gio va trang thai voi server (co the da bi tu thu bai).
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && !_locked) _resync();
  }

  Future<void> _resync() async {
    try {
      final fresh = await api.getAttempt(s.attemptId);
      if (!mounted) return;
      if (fresh.isSubmitted) {
        _onServerLocked();
        return;
      }
      setState(() => _deadline = fresh.deadline);
      _sync.flushAll();
    } catch (_) {
      // mat mang: tiep tuc dem theo han da biet, dap an van nam trong hang doi
    }
  }

  void _onServerLocked() {
    if (!mounted) return;
    _timer?.cancel();
    setState(() => _locked = true);
    showMessage(context, 'Bài đã được máy chủ thu (hết giờ hoặc đã nộp).', error: true);
    _goToResult();
  }

  // ------------------------------------------------------------- thoi gian

  void _tick() {
    final left = _deadline.difference(DateTime.now());
    if (left <= Duration.zero) {
      setState(() => _remaining = Duration.zero);
      _timeUp();
      return;
    }
    setState(() => _remaining = left);
    // Canh bao khi con 10, 5 va 1 phut
    for (final m in const [10, 5, 1]) {
      if (left.inSeconds <= m * 60 && !_warned.contains(m) && s.durationMinutes > m) {
        _warned.add(m);
        showMessage(context, '⏰ Chỉ còn $m phút! Hãy kiểm tra lại các câu chưa làm.', error: m <= 5);
      }
    }
  }

  String _fmt(Duration d) {
    final h = d.inHours;
    final m = d.inMinutes.remainder(60).toString().padLeft(2, '0');
    final sec = d.inSeconds.remainder(60).toString().padLeft(2, '0');
    return h > 0 ? '$h:$m:$sec' : '$m:$sec';
  }

  Future<void> _timeUp() async {
    if (_locked) return;
    _timer?.cancel();
    setState(() => _locked = true); // khoa chon dap an ngay lap tuc
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (_) => const AlertDialog(
        icon: Icon(Icons.alarm, size: 40),
        title: Text('Hết giờ làm bài'),
        content: Row(children: [
          SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5)),
          SizedBox(width: 16),
          Expanded(child: Text('Hệ thống đang tự động thu bài...')),
        ]),
      ),
    );
    await _doSubmit(fromTimer: true);
  }

  // ------------------------------------------------------------- tra loi

  void _choose(QuestionView q, OptionView o) {
    if (_locked || _submitting) return;
    final next = _answers[q.id] == o.id ? null : o.id; // cham lai lua chon hien tai -> huy chon
    _sync.set(q.id, next);
  }

  void _clear(QuestionView q) {
    if (_locked || _answers[q.id] == null) return;
    _sync.set(q.id, null);
  }

  // ------------------------------------------------------------- nop bai

  Future<void> _confirmSubmit() async {
    final total = _questions.length;
    final left = total - _answeredCount;
    final firstEmpty = _questions.where((q) => _answers[q.id] == null).map((q) => q.number).take(10).toList();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        icon: Icon(left > 0 ? Icons.warning_amber_rounded : Icons.task_alt, size: 40,
            color: left > 0 ? const Color(0xFFE07A1F) : Colors.green),
        title: const Text('Nộp bài?'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          Text('Bạn đã trả lời $_answeredCount/$total câu.', style: const TextStyle(fontWeight: FontWeight.w600)),
          if (left > 0) ...[
            const SizedBox(height: 8),
            Text('Còn $left câu chưa làm${firstEmpty.isNotEmpty ? ': ${firstEmpty.join(', ')}${left > 10 ? ', ...' : ''}' : ''}.',
                textAlign: TextAlign.center),
          ],
          const SizedBox(height: 8),
          const Text('Sau khi nộp bạn không thể thay đổi đáp án.', textAlign: TextAlign.center),
        ]),
        actions: [
          if (left > 0)
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text('Đến câu ${firstEmpty.first}'))
          else
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Làm tiếp')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Nộp bài')),
        ],
      ),
    );
    if (ok == false && left > 0) {
      // Chuyen toi cau dau tien chua lam
      final q = _questions.firstWhere((q) => _answers[q.id] == null);
      _goTo(_pageOfQuestion[q.id]!);
    }
    if (ok == true) {
      // Day het dap an trong hang doi truoc khi nop; neu van con (mat mang) thi bao ro
      setState(() => _submitting = true);
      final left = await _sync.drain();
      if (!mounted) return;
      setState(() => _submitting = false);
      if (left > 0) {
        final force = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            icon: const Icon(Icons.cloud_off, size: 40),
            title: const Text('Còn đáp án chưa lưu lên máy chủ'),
            content: Text('$left câu vừa chọn chưa gửi được (mất kết nối). Nếu nộp ngay, máy chủ chấm theo '
                'đáp án đã lưu trước đó cho các câu này. Nên kết nối mạng lại rồi thử nộp.'),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Chờ, thử lại')),
              FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Vẫn nộp')),
            ],
          ),
        );
        if (force != true) return;
      }
      setState(() => _locked = true);
      await _doSubmit();
    }
  }

  Future<void> _doSubmit({bool fromTimer = false}) async {
    if (_submitting) return;
    setState(() => _submitting = true);
    // Gui not cac dap an trong hang doi (server con nhan trong vai giay an han sau deadline)
    await _sync.drain(timeout: const Duration(seconds: 4));
    try {
      await api.submit(s.attemptId); // nop lai nhieu lan van chi co mot ket qua (server idempotent)
      await _sync.clearAfterSubmit();
      _goToResult();
    } on ApiException catch (e) {
      if (!mounted) return;
      if (fromTimer) Navigator.of(context).pop(); // dong hop thoai "dang thu bai"
      setState(() {
        _submitting = false;
        _locked = fromTimer; // het gio thi van khoa
      });
      showMessage(context, 'Nộp bài thất bại: ${e.message}', error: true);
      if (fromTimer) _showRetrySubmit();
    }
  }

  void _showRetrySubmit() {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: const Text('Chưa nộp được bài'),
        content: const Text('Hết giờ làm bài nhưng chưa gửi được lên máy chủ. Kiểm tra kết nối rồi thử lại. '
            'Máy chủ cũng sẽ tự thu bài của bạn.'),
        actions: [
          FilledButton(
            onPressed: () {
              Navigator.pop(ctx);
              _doSubmit();
            },
            child: const Text('Thử lại'),
          ),
        ],
      ),
    );
  }

  void _goToResult() {
    if (!mounted) return;
    _timer?.cancel();
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => ResultScreen(attemptId: s.attemptId)),
      (r) => r.isFirst,
    );
  }

  Future<bool> _confirmLeave() async {
    if (_locked) return false;
    final leave = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Tạm rời bài thi?'),
        content: const Text('Đáp án đã chọn được lưu lại và bạn có thể quay lại làm tiếp. '
            'Lưu ý: thời gian vẫn tiếp tục được tính.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Rời đi')),
          FilledButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Ở lại làm bài')),
        ],
      ),
    );
    return leave == true;
  }

  // ------------------------------------------------------------- dieu huong

  void _goTo(int page) {
    if (page < 0 || page >= s.pages.length) return;
    _pageCtrl.animateToPage(page, duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
  }

  void _openNavigator() {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.7,
        maxChildSize: 0.95,
        builder: (ctx, scroll) => _QuestionGrid(
          scroll: scroll,
          pages: s.pages,
          answers: _answers,
          currentPage: _page,
          onTap: (page) {
            Navigator.pop(ctx);
            _goTo(page);
          },
        ),
      ),
    );
  }

  // ------------------------------------------------------------- giao dien

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final page = s.pages[_page];
    final mins = _remaining.inSeconds;
    final timerColor = mins <= 300 ? cs.error : (mins <= 600 ? const Color(0xFFE07A1F) : cs.primary);
    final firstNum = page.questions.first.number;
    final lastNum = page.questions.last.number;

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop) return;
        if (await _confirmLeave() && context.mounted) Navigator.of(context).pop();
      },
      child: Scaffold(
        appBar: AppBar(
          titleSpacing: 0,
          title: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(s.examTitle, style: const TextStyle(fontSize: 16), maxLines: 1, overflow: TextOverflow.ellipsis),
            Text(partName(page.partNumber), style: TextStyle(fontSize: 12, color: cs.onSurfaceVariant)),
          ]),
          actions: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: timerColor.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Row(children: [
                Icon(Icons.timer_outlined, size: 18, color: timerColor),
                const SizedBox(width: 4),
                Text(_fmt(_remaining),
                    style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: timerColor,
                        fontFeatures: const [FontFeature.tabularFigures()])),
              ]),
            ),
            IconButton(tooltip: 'Danh sách câu hỏi', onPressed: _openNavigator, icon: const Icon(Icons.grid_view_rounded)),
          ],
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(4),
            child: LinearProgressIndicator(
              value: _questions.isEmpty ? 0 : _answeredCount / _questions.length,
              minHeight: 4,
            ),
          ),
        ),
        body: Column(children: [
          Container(
            width: double.infinity,
            color: cs.surfaceContainerLow,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            child: Row(children: [
              Text(firstNum == lastNum ? 'Câu $firstNum' : 'Câu $firstNum–$lastNum',
                  style: const TextStyle(fontWeight: FontWeight.w600)),
              const Spacer(),
              Text('Đã làm $_answeredCount/${_questions.length}', style: TextStyle(color: cs.onSurfaceVariant)),
              const SizedBox(width: 10),
              _SyncChip(status: _sync.status, pending: _sync.pendingCount),
            ]),
          ),
          if (_locked && !_submitting)
            MaterialBanner(
              content: const Text('Bài thi đã bị khóa, không thể thay đổi đáp án.'),
              actions: [TextButton(onPressed: _doSubmit, child: const Text('Nộp lại'))],
            ),
          Expanded(
            child: PageView.builder(
              controller: _pageCtrl,
              itemCount: s.pages.length,
              onPageChanged: (i) => setState(() => _page = i),
              itemBuilder: (_, i) => _PageBody(
                page: s.pages[i],
                showDirections: i == 0 || s.pages[i - 1].partNumber != s.pages[i].partNumber,
                answers: _answers,
                saving: _sync.pendingIds,
                locked: _locked,
                onChoose: _choose,
                onClear: _clear,
              ),
            ),
          ),
        ]),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 6, 12, 8),
            child: Row(children: [
              IconButton.outlined(
                  tooltip: 'Câu trước', onPressed: _page > 0 ? () => _goTo(_page - 1) : null, icon: const Icon(Icons.chevron_left)),
              const SizedBox(width: 10),
              Expanded(
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(46)),
                  onPressed: (_locked || _submitting) ? null : _confirmSubmit,
                  icon: _submitting
                      ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.send),
                  label: const Text('Nộp bài'),
                ),
              ),
              const SizedBox(width: 10),
              IconButton.filledTonal(
                  tooltip: 'Câu sau',
                  onPressed: _page < s.pages.length - 1 ? () => _goTo(_page + 1) : null,
                  icon: const Icon(Icons.chevron_right)),
            ]),
          ),
        ),
      ),
    );
  }
}

/// Trang thai luu dap an: luon co bieu tuong + chu (khong chi dua vao mau).
class _SyncChip extends StatelessWidget {
  const _SyncChip({required this.status, required this.pending});
  final SyncStatus status;
  final int pending;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final (IconData icon, String text, Color color) = switch (status) {
      SyncStatus.synced => (Icons.cloud_done_outlined, 'Đã lưu', const Color(0xFF2E9E5B)),
      SyncStatus.saving => (Icons.cloud_upload_outlined, 'Đang lưu…', cs.primary),
      SyncStatus.offline => (Icons.cloud_off, 'Mất mạng · $pending chưa lưu', cs.error),
    };
    return Semantics(
      liveRegion: true,
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 16, color: color),
        const SizedBox(width: 3),
        Text(text, style: TextStyle(fontSize: 12, color: color, fontWeight: FontWeight.w600)),
      ]),
    );
  }
}

/// Noi dung 1 trang: huong dan Part (neu la trang dau cua Part), bai doc (neu co) va cac cau hoi.
class _PageBody extends StatelessWidget {
  const _PageBody({
    required this.page,
    required this.showDirections,
    required this.answers,
    required this.saving,
    required this.locked,
    required this.onChoose,
    required this.onClear,
  });

  final ExamPage page;
  final bool showDirections;
  final Map<String, String?> answers;
  final Set<String> saving;
  final bool locked;
  final void Function(QuestionView, OptionView) onChoose;
  final void Function(QuestionView) onClear;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final g = page.group;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
      children: [
        if (showDirections && page.directions != null)
          Card(
            color: cs.secondaryContainer.withValues(alpha: 0.5),
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Text(page.directions!, style: const TextStyle(fontSize: 13, fontStyle: FontStyle.italic)),
            ),
          ),
        if (g != null)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Icon(Icons.article_outlined, size: 18, color: cs.primary),
                  const SizedBox(width: 6),
                  Text('Bài đọc · Câu ${g.label}${g.title != null ? ' · ${g.title}' : ''}',
                      style: TextStyle(color: cs.primary, fontWeight: FontWeight.w600)),
                ]),
                const Divider(height: 18),
                PassageView(html: g.passageHtml),
              ]),
            ),
          ),
        for (final q in page.questions) _questionCard(context, q),
      ],
    );
  }

  Widget _questionCard(BuildContext context, QuestionView q) {
    final cs = Theme.of(context).colorScheme;
    final selected = answers[q.id];
    final hasContent = q.content != null && q.content!.trim().isNotEmpty;
    return Card(
      margin: const EdgeInsets.only(top: 12),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: selected != null ? cs.primary : cs.surfaceContainerHighest,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text('${q.number}',
                  style: TextStyle(
                      fontWeight: FontWeight.bold, color: selected != null ? cs.onPrimary : cs.onSurface)),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                hasContent ? q.content! : 'Chọn đáp án phù hợp cho chỗ trống (${q.number}) trong bài đọc.',
                style: TextStyle(fontSize: 15.5, height: 1.4, fontStyle: hasContent ? null : FontStyle.italic),
              ),
            ),
          ]),
          const SizedBox(height: 12),
          for (final o in q.options)
            OptionTile(
              label: o.displayLabel,
              text: o.content,
              state: selected == o.id ? OptionState.selected : OptionState.normal,
              onTap: locked ? null : () => onChoose(q, o),
            ),
          if (selected != null && !locked)
            Align(
              alignment: Alignment.centerRight,
              child: TextButton.icon(
                onPressed: () => onClear(q),
                icon: const Icon(Icons.backspace_outlined, size: 18),
                label: const Text('Bỏ chọn'),
              ),
            ),
        ]),
      ),
    );
  }
}

/// Luoi so cau de chuyen nhanh; xanh = da lam, vien = chua lam.
class _QuestionGrid extends StatelessWidget {
  const _QuestionGrid({
    required this.scroll,
    required this.pages,
    required this.answers,
    required this.currentPage,
    required this.onTap,
  });

  final ScrollController scroll;
  final List<ExamPage> pages;
  final Map<String, String?> answers;
  final int currentPage;
  final void Function(int page) onTap;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final byPart = <int, List<(QuestionView, int)>>{};
    for (var i = 0; i < pages.length; i++) {
      for (final q in pages[i].questions) {
        byPart.putIfAbsent(pages[i].partNumber, () => []).add((q, i));
      }
    }
    final total = byPart.values.fold<int>(0, (a, l) => a + l.length);
    final done = answers.values.where((v) => v != null).length;
    return ListView(
      controller: scroll,
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
      children: [
        Text('Danh sách câu hỏi', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 4),
        Text('Đã làm $done/$total · Chưa làm ${total - done}', style: TextStyle(color: cs.onSurfaceVariant)),
        const SizedBox(height: 8),
        Row(children: [
          _legend(cs.primary, 'Đã làm', filled: true),
          const SizedBox(width: 16),
          _legend(cs.outline, 'Chưa làm'),
          const SizedBox(width: 16),
          _legend(const Color(0xFFE07A1F), 'Đang xem'),
        ]),
        for (final entry in byPart.entries) ...[
          const SizedBox(height: 16),
          Text(partName(entry.key), style: const TextStyle(fontWeight: FontWeight.w600)),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 8, children: [
            for (final (q, pageIndex) in entry.value)
              InkWell(
                borderRadius: BorderRadius.circular(10),
                onTap: () => onTap(pageIndex),
                child: Container(
                  width: 46,
                  height: 40,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: answers[q.id] != null ? cs.primary : Colors.white,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                      color: pageIndex == currentPage ? const Color(0xFFE07A1F) : cs.outlineVariant,
                      width: pageIndex == currentPage ? 2.5 : 1,
                    ),
                  ),
                  child: Text('${q.number}',
                      style: TextStyle(
                          fontWeight: FontWeight.w600,
                          color: answers[q.id] != null ? cs.onPrimary : cs.onSurface)),
                ),
              ),
          ]),
        ],
      ],
    );
  }

  Widget _legend(Color c, String text, {bool filled = false}) => Row(children: [
        Container(
          width: 14,
          height: 14,
          decoration: BoxDecoration(
            color: filled ? c : Colors.white,
            border: Border.all(color: c, width: 2),
            borderRadius: BorderRadius.circular(4),
          ),
        ),
        const SizedBox(width: 6),
        Text(text, style: const TextStyle(fontSize: 13)),
      ]);
}

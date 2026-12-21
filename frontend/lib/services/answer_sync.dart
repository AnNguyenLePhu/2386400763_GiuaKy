import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/models.dart';
import 'api_client.dart';

typedef SendAnswer = Future<AnswerSaved> Function(String questionId, String? optionId, int clientSeq);

enum SyncStatus { synced, saving, offline }

/// Dong bo dap an cua MOT luot thi voi server.
///
/// - Moi thay doi cua mot cau nhan `client_seq` tang dan (khoi phuc tu `answer_seq` cua server
///   va hang doi luu tren may), nen phan hoi cu / yeu cau gui lai khong ghi de lua chon moi hon.
/// - Tuan tu hoa theo cau: moi cau toi da 1 yeu cau dang bay; doi nhanh A->B->C chi gui them
///   ban moi nhat sau khi yeu cau truoc xong.
/// - Mat mang: thay doi nam trong hang doi `pending`, duoc luu vao SharedPreferences
///   (khoi phuc khi app bi tat / mo lai) va tu thu lai moi 5 giay.
/// - Server tu choi (409: het gio / da nop) -> goi [onLocked].
class AnswerSync extends ChangeNotifier {
  AnswerSync({
    required this.attemptId,
    required Map<String, String> serverAnswers,
    required Map<String, int> serverSeq,
    required this.send,
    this.onLocked,
    this.retryEvery = const Duration(seconds: 5),
  })  : answers = {...serverAnswers},
        _seq = {...serverSeq};

  final String attemptId;
  final SendAnswer send;
  final VoidCallback? onLocked;
  final Duration retryEvery;

  /// Lua chon hien tai tren may (da tinh ca thay doi chua dong bo)
  final Map<String, String?> answers;
  final Map<String, int> _seq;
  final Map<String, ({String? option, int seq})> _pending = {};
  final Set<String> _inFlight = {};
  Timer? _retry;
  bool _offline = false;
  bool locked = false;

  String get _prefsKey => 'pending_answers_$attemptId';

  int get answeredCount => answers.values.where((v) => v != null).length;
  int get pendingCount => _pending.length;
  bool isPending(String qid) => _pending.containsKey(qid);
  Set<String> get pendingIds => _pending.keys.toSet();
  SyncStatus get status => _pending.isEmpty
      ? SyncStatus.synced
      : (_offline ? SyncStatus.offline : SyncStatus.saving);

  /// Nap hang doi chua dong bo tu lan mo truoc (app bi tat khi dang mat mang).
  Future<void> restore() async {
    final p = await SharedPreferences.getInstance();
    final raw = p.getString(_prefsKey);
    if (raw == null) return;
    final map = jsonDecode(raw) as Map<String, dynamic>;
    map.forEach((qid, v) {
      final seq = v['seq'] as int;
      if (seq > (_seq[qid] ?? 0)) {
        // thay doi tren may moi hon ban server dang co -> giu va gui lai
        _pending[qid] = (option: v['option'] as String?, seq: seq);
        _seq[qid] = seq;
        answers[qid] = v['option'] as String?;
      }
    });
    await _persist();
    notifyListeners();
    flushAll();
  }

  /// Nguoi dung chon / bo chon (optionId = null).
  void set(String qid, String? optionId) {
    if (locked) return;
    final seq = (_seq[qid] ?? 0) + 1;
    _seq[qid] = seq;
    answers[qid] = optionId;
    _pending[qid] = (option: optionId, seq: seq);
    _persist();
    notifyListeners();
    _flush(qid);
  }

  Future<void> flushAll() async {
    await Future.wait(_pending.keys.toList().map(_flush));
  }

  /// Cho toi khi het hang doi hoac het thoi gian cho. Tra ve so thay doi con chua luu.
  Future<int> drain({Duration timeout = const Duration(seconds: 8)}) async {
    final end = DateTime.now().add(timeout);
    while (_pending.isNotEmpty && !locked && DateTime.now().isBefore(end)) {
      await flushAll();
      if (_pending.isNotEmpty) await Future.delayed(const Duration(milliseconds: 300));
    }
    return _pending.length;
  }

  Future<void> _flush(String qid) async {
    if (_inFlight.contains(qid) || locked) return;
    final item = _pending[qid];
    if (item == null) return;
    _inFlight.add(qid);
    try {
      final r = await send(qid, item.option, item.seq);
      _offline = false;
      final cur = _pending[qid];
      if (cur != null && cur.seq <= r.clientSeq) {
        _pending.remove(qid);
        // server giu ban moi hon (vd tu thiet bi khac) -> hien thi dung gia tri server
        if (r.stale) {
          answers[qid] = r.optionId;
          _seq[qid] = r.clientSeq;
        }
      }
      await _persist();
    } on ApiException catch (e) {
      if (e.status == 409) {
        locked = true;
        onLocked?.call();
      } else if (e.status == 422 || e.status == 404) {
        _pending.remove(qid); // du lieu khong hop le: bo thay doi
        await _persist();
      } else {
        _markOffline();
      }
    } catch (_) {
      _markOffline();
    } finally {
      _inFlight.remove(qid);
      notifyListeners();
    }
    // co thay doi moi hon trong luc dang gui -> gui tiep
    final next = _pending[qid];
    if (next != null && next.seq > item.seq && !locked && !_offline) await _flush(qid);
  }

  void _markOffline() {
    _offline = true;
    _retry ??= Timer.periodic(retryEvery, (_) {
      if (_pending.isEmpty) {
        _retry?.cancel();
        _retry = null;
        return;
      }
      flushAll();
    });
  }

  Future<void> _persist() async {
    final p = await SharedPreferences.getInstance();
    if (_pending.isEmpty) {
      await p.remove(_prefsKey);
    } else {
      await p.setString(_prefsKey, jsonEncode({
        for (final e in _pending.entries) e.key: {'option': e.value.option, 'seq': e.value.seq},
      }));
    }
  }

  /// Xoa hang doi sau khi da nop (cac thay doi chua luu khong con hieu luc).
  Future<void> clearAfterSubmit() async {
    _pending.clear();
    locked = true;
    await _persist();
  }

  @override
  void dispose() {
    _retry?.cancel();
    super.dispose();
  }
}

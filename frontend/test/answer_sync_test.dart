import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:toeic_reading/models/models.dart';
import 'package:toeic_reading/services/answer_sync.dart';
import 'package:toeic_reading/services/api_client.dart';

/// Server gia lap: luu (option, seq) theo cau va ap dung quy tac stale nhu API that.
class FakeServer {
  final Map<String, ({String? option, int seq})> store = {};
  bool online = true;
  bool locked = false;
  final List<Completer<void>> gates = [];
  bool holdRequests = false;
  int calls = 0;

  Future<AnswerSaved> send(String qid, String? opt, int seq) async {
    calls++;
    if (holdRequests) {
      final c = Completer<void>();
      gates.add(c);
      await c.future;
    }
    if (!online) throw ApiException('offline');
    if (locked) throw ApiException('locked', status: 409);
    final cur = store[qid];
    var stale = false;
    if (cur != null && seq <= cur.seq) {
      stale = seq < cur.seq || cur.option != opt;
    } else {
      store[qid] = (option: opt, seq: seq);
    }
    final now = store[qid]!;
    return AnswerSaved.fromJson({
      'question_id': qid, 'option_id': now.option, 'client_seq': now.seq, 'stale': stale, 'remaining_seconds': 100,
    });
  }
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  AnswerSync make(FakeServer srv, {Map<String, String> answers = const {}, Map<String, int> seq = const {}, VoidCallback? onLocked}) =>
      AnswerSync(
        attemptId: 'att1',
        serverAnswers: answers,
        serverSeq: seq,
        send: srv.send,
        onLocked: onLocked,
        retryEvery: const Duration(milliseconds: 50),
      );

  test('doi nhanh A -> B -> C: tuan tu theo cau, server giu C', () async {
    final srv = FakeServer()..holdRequests = true;
    final s = make(srv);
    s.set('q1', 'A');
    s.set('q1', 'B');
    s.set('q1', 'C');
    expect(srv.gates.length, 1, reason: 'chi 1 yeu cau dang bay cho moi cau');
    srv.holdRequests = false;
    srv.gates.first.complete();
    await s.drain();
    expect(srv.store['q1']!.option, 'C');
    expect(srv.store['q1']!.seq, 3);
    expect(s.answers['q1'], 'C');
    expect(s.pendingCount, 0);
  });

  test('bo chon gui option null va tang seq', () async {
    final srv = FakeServer();
    final s = make(srv);
    s.set('q1', 'A');
    await s.drain();
    s.set('q1', null);
    await s.drain();
    expect(srv.store['q1'], (option: null, seq: 2));
    expect(s.answeredCount, 0);
  });

  test('mo lai bai: tiep tuc seq tu answer_seq, khong bi coi la cu', () async {
    final srv = FakeServer()..store['q1'] = (option: 'A', seq: 7);
    final s = make(srv, answers: {'q1': 'A'}, seq: {'q1': 7});
    s.set('q1', 'B');
    await s.drain();
    expect(srv.store['q1'], (option: 'B', seq: 8));
  });

  test('mat mang: giu trong hang doi, luu vao may, tu gui lai khi co mang', () async {
    final srv = FakeServer()..online = false;
    final s = make(srv);
    s.set('q1', 'A');
    await Future.delayed(const Duration(milliseconds: 20));
    expect(s.status, SyncStatus.offline);
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('pending_answers_att1'), contains('"q1"'));
    srv.online = true;
    await Future.delayed(const Duration(milliseconds: 200));
    expect(srv.store['q1']!.option, 'A');
    expect(s.status, SyncStatus.synced);
    expect(prefs.getString('pending_answers_att1'), isNull);
  });

  test('app bi tat khi mat mang: mo lai khoi phuc hang doi va gui', () async {
    final srv = FakeServer()..online = false;
    final s1 = make(srv);
    s1.set('q1', 'D');
    await Future.delayed(const Duration(milliseconds: 20));
    s1.dispose(); // "tat app"
    srv.online = true;
    final s2 = make(srv); // server chua co dap an nao
    await s2.restore();
    await s2.drain();
    expect(s2.answers['q1'], 'D');
    expect(srv.store['q1']!.option, 'D');
  });

  test('phan hoi stale: server co ban moi hon -> hien thi gia tri server', () async {
    final srv = FakeServer()..store['q1'] = (option: 'C', seq: 5);
    final s = make(srv, seq: {'q1': 2}); // may nay biet seq cu
    s.set('q1', 'A'); // seq 3 < 5 -> stale
    await s.drain();
    expect(s.answers['q1'], 'C');
    expect(srv.store['q1']!.option, 'C');
  });

  test('409 (het gio / da nop): khoa va bao len man hinh', () async {
    var lockedCalled = false;
    final srv = FakeServer()..locked = true;
    final s = make(srv, onLocked: () => lockedCalled = true);
    s.set('q1', 'A');
    await s.drain();
    expect(lockedCalled, isTrue);
    expect(s.locked, isTrue);
    s.set('q1', 'B'); // bi bo qua khi da khoa
    expect(s.answers['q1'], 'A');
  });
}

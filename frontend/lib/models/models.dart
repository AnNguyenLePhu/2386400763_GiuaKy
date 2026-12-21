// Mo hinh du lieu tra ve tu API FastAPI (/api/v1).

double? _toDouble(dynamic v) => v == null ? null : (v as num).toDouble();
DateTime? _toDate(dynamic v) => v == null ? null : DateTime.parse(v as String).toLocal();

/// De thi da xuat ban (GET /exams)
class ExamItem {
  ExamItem.fromJson(Map<String, dynamic> j)
      : id = j['id'],
        title = j['title'],
        description = j['description'],
        durationMinutes = j['duration_minutes'],
        totalQuestions = j['total_questions'],
        partCount = j['part_count'] ?? 0,
        myAttemptCount = j['my_attempt_count'] ?? 0,
        bestScore = _toDouble(j['best_score']),
        inProgressAttemptId = j['in_progress_attempt_id'],
        sessionId = j['session_id'],
        sessionName = j['session_name'],
        sessionEndAt = _toDate(j['session_end_at']),
        attemptsLeft = j['attempts_left'] ?? 0;

  final String? sessionId;
  final String? sessionName;
  final DateTime? sessionEndAt;
  final int attemptsLeft;
  final String id;
  final String title;
  final String? description;
  final int durationMinutes;
  final int totalQuestions;
  final int partCount;
  final int myAttemptCount;
  final double? bestScore;
  final String? inProgressAttemptId;
}

// ------------------------------------------------------------- luot thi

class OptionView {
  OptionView.fromJson(Map<String, dynamic> j)
      : id = j['id'],
        displayLabel = j['display_label'],
        content = j['content'];
  final String id;
  final String displayLabel;
  final String content;
}

class QuestionView {
  QuestionView.fromJson(Map<String, dynamic> j)
      : id = j['id'],
        number = j['number'],
        partNumber = j['part_number'],
        content = j['content'],
        options = (j['options'] as List).map((o) => OptionView.fromJson(o)).toList();
  final String id;
  final int number;
  final int partNumber;
  final String? content;
  final List<OptionView> options;
}

class GroupView {
  GroupView.fromJson(Map<String, dynamic> j)
      : id = j['id'],
        label = j['label'],
        title = j['title'],
        passageHtml = j['passage_html'],
        questions = (j['questions'] as List).map((q) => QuestionView.fromJson(q)).toList();
  final String id;
  final String label;
  final String? title;
  final String passageHtml;
  final List<QuestionView> questions;
}

/// Mot "trang" trong man hinh lam bai: 1 cau doc lap (Part 5) hoac 1 nhom bai doc.
class ExamPage {
  ExamPage({required this.partNumber, required this.directions, this.question, this.group});
  final int partNumber;
  final String? directions;
  final QuestionView? question;
  final GroupView? group;

  List<QuestionView> get questions => group?.questions ?? [question!];
}

class AttemptSession {
  AttemptSession.fromJson(Map<String, dynamic> j)
      : attemptId = j['attempt_id'],
        examId = j['exam_id'],
        examTitle = j['exam_title'],
        status = j['status'],
        durationMinutes = j['duration_minutes'],
        totalQuestions = j['total_questions'],
        // Tinh han nop theo dong ho may minh, tranh lech gio giua dien thoai va server
        deadline = DateTime.now().add(Duration(seconds: j['remaining_seconds'] as int)),
        answers = Map<String, String>.from(j['answers'] as Map),
        answerSeq = Map<String, int>.from((j['answer_seq'] ?? const {}) as Map),
        pages = [] {
    for (final part in (j['parts'] as List)) {
      final pn = part['part_number'] as int;
      final dir = part['directions'] as String?;
      for (final item in (part['items'] as List)) {
        if (item['type'] == 'question') {
          pages.add(ExamPage(partNumber: pn, directions: dir, question: QuestionView.fromJson(item['question'])));
        } else {
          pages.add(ExamPage(partNumber: pn, directions: dir, group: GroupView.fromJson(item['group'])));
        }
      }
    }
  }

  final String attemptId;
  final String examId;
  final String examTitle;
  final String status;
  final int durationMinutes;
  final int totalQuestions;
  final DateTime deadline;
  final Map<String, String> answers;

  /// question_id -> client_seq lon nhat server da nhan (khoi phuc bo dem khi mo lai bai)
  final Map<String, int> answerSeq;
  final List<ExamPage> pages;

  bool get isSubmitted => status == 'submitted';

  List<QuestionView> get allQuestions => [for (final p in pages) ...p.questions];
}

/// Phan hoi PUT /attempts/{id}/answers
class AnswerSaved {
  AnswerSaved.fromJson(Map<String, dynamic> j)
      : questionId = j['question_id'],
        optionId = j['option_id'],
        clientSeq = j['client_seq'] ?? 0,
        stale = j['stale'] ?? false,
        remainingSeconds = j['remaining_seconds'] ?? 0;
  final String questionId;
  final String? optionId;
  final int clientSeq;
  final bool stale;
  final int remainingSeconds;
}

// ------------------------------------------------------------- ket qua

class AttemptSummary {
  AttemptSummary.fromJson(Map<String, dynamic> j)
      : attemptId = j['attempt_id'],
        examId = j['exam_id'],
        examTitle = j['exam_title'],
        status = j['status'],
        startedAt = _toDate(j['started_at'])!,
        submittedAt = _toDate(j['submitted_at']),
        autoSubmitted = j['auto_submitted'] ?? false,
        totalQuestions = j['total_questions'],
        correctCount = j['correct_count'],
        wrongCount = j['wrong_count'],
        skippedCount = j['skipped_count'],
        score = _toDouble(j['score']) ?? 0;

  final String attemptId;
  final String examId;
  final String examTitle;
  final String status;
  final DateTime startedAt;
  final DateTime? submittedAt;
  final bool autoSubmitted;
  final int totalQuestions;
  final int correctCount;
  final int wrongCount;
  final int skippedCount;
  final double score;

  bool get isSubmitted => status == 'submitted';
}

class ReviewOption {
  ReviewOption.fromJson(Map<String, dynamic> j)
      : label = j['label'],
        content = j['content'],
        isCorrect = j['is_correct'];
  final String label;
  final String content;
  final bool isCorrect;
}

class ReviewQuestion {
  ReviewQuestion.fromJson(Map<String, dynamic> j)
      : number = j['number'],
        partNumber = j['part_number'],
        groupId = j['group_id'],
        content = j['content'],
        options = (j['options'] as List).map((o) => ReviewOption.fromJson(o)).toList(),
        correctLabel = j['correct_label'],
        selectedLabel = j['selected_label'],
        result = j['result'],
        explanation = j['explanation'];
  final int number;
  final int partNumber;
  final String? groupId;
  final String? content;
  final List<ReviewOption> options;
  final String correctLabel;
  final String? selectedLabel;
  final String result; // correct | wrong | skipped
  final String? explanation;
}

class PartStat {
  PartStat.fromJson(Map<String, dynamic> j)
      : partNumber = j['part_number'],
        correct = j['correct'],
        wrong = j['wrong'],
        skipped = j['skipped'],
        total = j['total'];
  final int partNumber;
  final int correct;
  final int wrong;
  final int skipped;
  final int total;
}

class AttemptResult {
  AttemptResult.fromJson(Map<String, dynamic> j)
      : summary = AttemptSummary.fromJson(j),
        byPart = (j['by_part'] as List).map((p) => PartStat.fromJson(p)).toList(),
        groups = {
          for (final g in (j['groups'] as List))
            g['id'] as String: (label: g['label'] as String, title: g['title'] as String?, html: g['passage_html'] as String)
        },
        questions = (j['questions'] as List).map((q) => ReviewQuestion.fromJson(q)).toList();

  final AttemptSummary summary;
  final List<PartStat> byPart;
  final Map<String, ({String label, String? title, String html})> groups;
  final List<ReviewQuestion> questions;
}

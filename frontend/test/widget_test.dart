import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:toeic_reading/models/models.dart';
import 'package:toeic_reading/screens/login_screen.dart';
import 'package:toeic_reading/widgets/common.dart';

void main() {
  test('AttemptSession tach trang: Part 5 moi cau mot trang, Part 6/7 moi nhom mot trang', () {
    final s = AttemptSession.fromJson({
      'attempt_id': 'a1',
      'exam_id': 'e1',
      'exam_title': 'Test',
      'status': 'in_progress',
      'duration_minutes': 75,
      'total_questions': 3,
      'remaining_seconds': 600,
      'answers': {'q1': 'o1'},
      'parts': [
        {
          'part_number': 5,
          'directions': 'Directions',
          'items': [
            {
              'type': 'question',
              'question': {
                'id': 'q1', 'number': 101, 'part_number': 5, 'content': 'A ---- B',
                'options': [
                  {'id': 'o1', 'display_label': 'A', 'content': 'x'},
                  {'id': 'o2', 'display_label': 'B', 'content': 'y'},
                ],
              },
            },
          ],
        },
        {
          'part_number': 7,
          'directions': null,
          'items': [
            {
              'type': 'group',
              'group': {
                'id': 'g1', 'label': '147-148', 'title': 'Receipt', 'passage_html': '<p>Hi</p>',
                'questions': [
                  {'id': 'q2', 'number': 147, 'part_number': 7, 'content': '?', 'options': []},
                  {'id': 'q3', 'number': 148, 'part_number': 7, 'content': '?', 'options': []},
                ],
              },
            },
          ],
        },
      ],
    });
    expect(s.pages.length, 2);
    expect(s.allQuestions.map((q) => q.number), [101, 147, 148]);
    expect(s.answers['q1'], 'o1');
    expect(s.deadline.isAfter(DateTime.now().add(const Duration(seconds: 590))), isTrue);
  });

  testWidgets('Man hinh dang nhap hien thi form', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: LoginScreen()));
    expect(find.text('TOEIC Reading'), findsOneWidget);
    expect(find.text('Đăng nhập'), findsOneWidget);
    await tester.tap(find.text('Đăng nhập'));
    await tester.pump();
    expect(find.text('Nhập email hợp lệ'), findsOneWidget);
  });

  testWidgets('OptionTile goi onTap', (tester) async {
    var tapped = false;
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(body: OptionTile(label: 'A', text: 'answer', onTap: () => tapped = true)),
    ));
    await tester.tap(find.text('answer'));
    expect(tapped, isTrue);
  });
}

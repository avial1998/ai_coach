import 'package:flutter_test/flutter_test.dart';

import 'package:ai_coach/main.dart';

void main() {
  testWidgets('App shell builds without backend', (WidgetTester tester) async {
    await tester.pumpWidget(const AiCoachApp());
    await tester.pump();
    // Backend is unreachable in tests -> error or loading state renders.
    expect(find.byType(AiCoachApp), findsOneWidget);
  });
}

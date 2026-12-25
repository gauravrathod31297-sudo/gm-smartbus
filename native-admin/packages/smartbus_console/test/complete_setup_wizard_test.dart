import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/api.dart';
import 'package:smartbus_console/complete_setup.dart';

void main() {
  testWidgets('Complete Setup shows one stage at a time and advances after validation', (tester) async {
    tester.view.physicalSize = const Size(1200, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = SmartBusApi('client');
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: CompleteSetupPage(api: api))));
    expect(find.text('Bus details'), findsOneWidget);
    expect(find.text('Driver details'), findsNothing);
    await tester.tap(find.text('Continue'));
    await tester.pump();
    expect(find.text('Required'), findsWidgets);
    await tester.enterText(find.widgetWithText(TextFormField, 'Bus name'), 'QA Bus');
    await tester.enterText(find.widgetWithText(TextFormField, 'Registration'), 'QA001');
    await tester.ensureVisible(find.text('Continue'));
    await tester.tap(find.text('Continue'));
    await tester.pump();
    expect(find.text('Driver details'), findsOneWidget);
    expect(find.text('Bus details'), findsNothing);
    api.dispose();
  });
}

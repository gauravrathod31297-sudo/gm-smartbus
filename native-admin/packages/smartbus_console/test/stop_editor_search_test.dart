import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/api.dart';
import 'package:smartbus_console/stop_editor.dart';

class SearchApi extends SmartBusApi {
  SearchApi() : super('client');

  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async {
    if (path.startsWith('/stops/map-search')) {
      return [
        {'name': 'New Hospital', 'address': 'Airport Road, Gujarat', 'latitude': 23.0718, 'longitude': 70.1317},
        {'name': 'Bus Stand', 'address': 'Main Road, Gujarat', 'latitude': 23.0818, 'longitude': 70.1417},
      ];
    }
    if (path.startsWith('/stops/name-suggestions')) {
      return {'name_hi': 'न्यू हॉस्पिटल', 'name_mr': 'न्यू हॉस्पिटल', 'name_gu': 'ન્યૂ હોસ્પિટલ'};
    }
    throw StateError('Unexpected $path');
  }
}

void main() {
  testWidgets('Search plus replaces stale stop and keeps editor open for another stop', (tester) async {
    tester.view.physicalSize = const Size(1100, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = SearchApi();
    final added = <Map<String, dynamic>>[];
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: StopEditor(
      api: api, pickOnly: true, initialMode: 'search',
      existing: const {'name': 'Old Padana', 'address': 'Old address', 'latitude': 23.0, 'longitude': 70.0},
      onAddSearchResult: (data) { added.add(data); return true; },
    ))));
    await tester.enterText(find.widgetWithText(TextField, 'Search a place'), 'hospital');
    await tester.tap(find.byTooltip('Search places'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Add this stop').first);
    await tester.pumpAndSettle();
    expect(added, hasLength(1));
    expect(added.first['name'], 'New Hospital');
    expect(added.first['address'], 'Airport Road, Gujarat');
    expect(added.first['name_gu'], 'ન્યૂ હોસ્પિટલ');
    expect(find.text('Done'), findsOneWidget);
    await tester.tap(find.byTooltip('Add this stop').last);
    await tester.pumpAndSettle();
    expect(added, hasLength(2));
    api.dispose();
  });
}

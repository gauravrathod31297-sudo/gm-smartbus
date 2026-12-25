import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/smartbus_console.dart';

class NavigationApi extends SmartBusApi {
  NavigationApi(super.mode);
  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async {
    if (path.startsWith('/clients')) return <Map<String, dynamic>>[];
    if (path == '/dashboard') return {'counts': {'buses': 3, 'devices': 2}, 'insights': {'active_clients': 1}};
    if (path == '/deployment') return {'android': {'version': '0.7.15', 'url': 'https://example.org/driver.apk'}};
    return <Map<String, dynamic>>[];
  }
}

class WorkspaceApi extends NavigationApi {
  WorkspaceApi() : super('platform');
  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async {
    if (path.startsWith('/clients?')) return [
      {'id': 'company-1', 'code': 'test', 'name': 'Test Company', 'status': 'active'},
    ];
    return super.request(path, method: method, data: data);
  }
}

void main() {
  final profile = <String, dynamic>{
    'name': 'Admin', 'email': 'admin@example.org',
    'permissions': ['dashboard.read', 'fleet.read', 'clients.read'],
  };
  testWidgets('Super Admin dashboard opens its drawer on a phone-sized screen', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = NavigationApi('platform');
    addTearDown(api.dispose);
    await tester.pumpWidget(MaterialApp(home: DashboardShell(api: api, profile: profile,
      platform: true, onSignedOut: () {})));
    await tester.pumpAndSettle();
    expect(find.text('Platform at a glance'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.menu_rounded));
    await tester.pumpAndSettle();
    expect(find.text('Companies'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  testWidgets('Client Admin renders its navigation and downloads on desktop', (tester) async {
    tester.view.physicalSize = const Size(1280, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = NavigationApi('client');
    addTearDown(api.dispose);
    await tester.pumpWidget(MaterialApp(home: DashboardShell(api: api, profile: profile,
      platform: false, onSignedOut: () {})));
    await tester.pumpAndSettle();
    expect(find.text('Your fleet at a glance'), findsOneWidget);
    await tester.tap(find.text('Downloads'));
    await tester.pumpAndSettle();
    expect(find.text('Published installers and verified release details.'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  testWidgets('Super Admin can leave a selected company and return to platform', (tester) async {
    tester.view.physicalSize = const Size(1280, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = WorkspaceApi();
    addTearDown(api.dispose);
    await tester.pumpWidget(MaterialApp(home: DashboardShell(api: api, profile: profile,
      platform: true, onSignedOut: () {})));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Platform • Super Admin'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Test Company').last);
    await tester.pumpAndSettle();
    expect(api.workspace, 'test');
    expect(find.text('Close Test Company'), findsOneWidget);
    await tester.tap(find.text('Close Test Company'));
    await tester.pumpAndSettle();
    expect(api.workspace, isEmpty);
    expect(find.text('Platform • Super Admin'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}

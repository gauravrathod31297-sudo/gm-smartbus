import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/api.dart';
import 'package:smartbus_console/screens.dart';

class PlatformPageApi extends SmartBusApi {
  PlatformPageApi() : super('platform') {
    workspace = 'test';
    permissions.addAll(['dashboard.read', 'clients.read', 'clients.write', 'fleet.read',
      'fleet.write', 'routes.read', 'routes.write', 'users.read', 'roles.read',
      'announcements.read', 'reports.read', 'licences.read', 'settings.write',
      'notifications.read', 'audit.read']);
  }
  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async {
    if (path == '/dashboard') return {'counts': {'clients': 2}, 'insights': {'active_clients': 1}};
    if (path == '/licence') return {'plan': 'Platform', 'portfolio': {'total': 2, 'valid': 1}};
    if (path == '/licence/clients') return <Map<String, dynamic>>[];
    if (path == '/deployment') return <String, dynamic>{};
    if (path == '/settings/smtp') return {'port': 587, 'tls': true, 'host': '', 'sender': '', 'username': ''};
    if (path == '/settings/branding') return {'display_name': 'GM SmartBus', 'accent_color': '#087C69'};
    if (path == '/settings/announcements') return {'languages': ['en', 'hi']};
    if (path == '/notifications/preferences') return {'email_notifications': false, 'trip_alerts': false, 'device_alerts': false};
    if (path == '/deployment/device-security') return {'configured': false};
    if (path == '/permissions') return <String>['fleet.read'];
    if (path.startsWith('/settings/') || path.startsWith('/deployment/')) return <String, dynamic>{};
    return <Map<String, dynamic>>[];
  }
}

void main() {
  const pages = [
    'overview', 'clients', 'applications', 'users', 'roles', 'setup', 'buses',
    'drivers', 'devices', 'routes', 'stops', 'reports', 'licence', 'downloads',
    'mail', 'branding', 'smtp', 'notifications', 'sessions', 'audit',
    'announcements', 'device-security',
  ];
  testWidgets('Super Admin main screens render at desktop size without exceptions', (tester) async {
    tester.view.physicalSize = const Size(1200, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = PlatformPageApi();
    addTearDown(api.dispose);
    for (final page in pages) {
      await tester.pumpWidget(MaterialApp(home: Scaffold(body: ConsolePageView(
        key: ValueKey(page), api: api, platform: true, page: page))));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull, reason: 'Screen: $page');
      expect(find.textContaining('being connected'), findsNothing, reason: 'Screen: $page');
    }
  });
  testWidgets('Super Admin main screens render at phone size without overflow', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = PlatformPageApi();
    addTearDown(api.dispose);
    for (final page in pages) {
      await tester.pumpWidget(MaterialApp(home: Scaffold(body: ConsolePageView(
        key: ValueKey(page), api: api, platform: true, page: page))));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull, reason: 'Phone screen: $page');
    }
  });
}

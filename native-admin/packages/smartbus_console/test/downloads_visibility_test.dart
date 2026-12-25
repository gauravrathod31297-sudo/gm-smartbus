import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/api.dart';
import 'package:smartbus_console/screens.dart';

class ReleaseApi extends SmartBusApi {
  ReleaseApi(super.mode);
  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async => {
    'android': {'version': '1.0', 'url': 'https://example.org/driver.apk', 'sha256': 'a' * 64},
    'admin_client': {'version': '1.0', 'url': 'https://example.org/client.apk', 'sha256': 'b' * 64},
    'admin_platform': {'version': '1.0', 'url': 'https://example.org/super.apk', 'sha256': 'c' * 64},
    'admin_linux_client': {'version': '0.1.3', 'url': 'https://example.org/client.deb', 'sha256': 'd' * 64},
    'admin_linux_platform': {'version': '0.1.3', 'url': 'https://example.org/super.deb', 'sha256': 'e' * 64},
  };
}

void main() {
  testWidgets('client downloads exclude Super Admin installer', (tester) async {
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: DownloadsPage(api: ReleaseApi('client'), platform: false))));
    await tester.pumpAndSettle();
    expect(find.text('Admin Client'), findsOneWidget);
    expect(find.text('Admin Platform'), findsNothing);
    expect(find.textContaining('super.apk'), findsNothing);
    expect(find.textContaining('super.deb'), findsNothing);
  });
  testWidgets('platform downloads include its own installer', (tester) async {
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: DownloadsPage(api: ReleaseApi('platform'), platform: true))));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Admin Platform'), 180,
      scrollable: find.byType(Scrollable).first);
    expect(find.text('Admin Platform'), findsOneWidget);
  });
}

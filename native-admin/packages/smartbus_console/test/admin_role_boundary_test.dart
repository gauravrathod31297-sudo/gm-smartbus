import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/api.dart';

class RoleApi extends SmartBusApi {
  final String code;
  final String role;
  RoleApi(super.mode, this.code, this.role);
  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async => {
    'code': code, 'role': role, 'permissions': ['dashboard.read'], 'name': 'Test user',
  };
  @override
  Future<void> clearCredentials() async { permissions.clear(); }
}

void main() {
  test('Client Admin app rejects Viewer and platform accounts', () async {
    for (final api in [RoleApi('client', 'test', 'Viewer'), RoleApi('client', 'platform', 'Super Admin')]) {
      await expectLater(api.profile(), throwsA(isA<ApiFailure>()));
      expect(api.permissions, isEmpty);
      api.dispose();
    }
  });
  test('Super Admin app rejects tenant roles', () async {
    final api = RoleApi('platform', 'test', 'Client Admin');
    await expectLater(api.profile(), throwsA(isA<ApiFailure>()));
    api.dispose();
  });
  test('each app accepts only its own admin role', () async {
    for (final api in [RoleApi('client', 'test', 'Client Admin'), RoleApi('platform', 'platform', 'Super Admin')]) {
      await api.profile();
      expect(api.can('dashboard.read'), isTrue);
      api.dispose();
    }
  });
}

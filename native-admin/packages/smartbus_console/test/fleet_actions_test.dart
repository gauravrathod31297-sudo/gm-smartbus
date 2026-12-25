import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartbus_console/api.dart';
import 'package:smartbus_console/screens.dart';

class FleetApi extends SmartBusApi {
  FleetApi() : super('client') { permissions.addAll(['fleet.read', 'fleet.write']); }
  String? changedPath;
  Map<String, dynamic>? changedData;
  @override
  Future<dynamic> request(String path, {String method = 'GET', Map<String, dynamic>? data}) async {
    if (method == 'PUT') { changedPath = path; changedData = data; return {'ok': true}; }
    if (path.startsWith('/fleet/buses?')) return [
      {'id': 'bus-1', 'name': 'Test Bus', 'registration': 'GJ01AB1234', 'driver_id': 'driver-1',
        'device_id': 'device-1', 'status': 'active'},
    ];
    if (path.startsWith('/fleet/drivers?')) return [
      {'id': 'driver-1', 'name': 'Driver One', 'licence_number': 'LIC123'},
    ];
    if (path.startsWith('/fleet/devices?')) return [
      {'id': 'device-1', 'name': 'Bus Device', 'serial_number': '1234567890'},
    ];
    return <Map<String, dynamic>>[];
  }
}

void main() {
  testWidgets('Bus assignment drawer saves the selected driver and device', (tester) async {
    tester.view.physicalSize = const Size(920, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = FleetApi();
    addTearDown(api.dispose);
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: ResourcePage(
      api: api, spec: resources['buses']!, platform: false))));
    await tester.pumpAndSettle();
    expect(find.textContaining('GJ01AB1234'), findsOneWidget);
    await tester.tap(find.byTooltip('Manage'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Assign driver and device'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Save assignment'));
    await tester.pumpAndSettle();
    expect(api.changedPath, '/fleet/buses/bus-1/assignment');
    expect(api.changedData, {'driver_id': 'driver-1', 'device_id': 'device-1'});
    expect(tester.takeException(), isNull);
  });
}

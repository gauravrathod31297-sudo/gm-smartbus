import 'dart:convert';
import 'dart:io';
import 'package:csv/csv.dart';
import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import 'api.dart';
import 'stop_editor.dart';

class SetupStop {
  final name = TextEditingController();
  final latitude = TextEditingController();
  final longitude = TextEditingController();
  final address = TextEditingController();
  final nameHi = TextEditingController();
  final nameMr = TextEditingController();
  final nameGu = TextEditingController();
  void dispose() { for (final c in [name, latitude, longitude, address, nameHi, nameMr, nameGu]) { c.dispose(); } }
  Map<String, dynamic> get data => {
    'name': name.text.trim(),
    'latitude': double.parse(latitude.text.trim()),
    'longitude': double.parse(longitude.text.trim()),
    'address': address.text.trim(),
    'name_hi': nameHi.text.trim().isEmpty ? null : nameHi.text.trim(),
    'name_mr': nameMr.text.trim().isEmpty ? null : nameMr.text.trim(),
    'name_gu': nameGu.text.trim().isEmpty ? null : nameGu.text.trim(),
  };
}

class CompleteSetupPage extends StatefulWidget {
  final SmartBusApi api;
  const CompleteSetupPage({super.key, required this.api});
  @override
  State<CompleteSetupPage> createState() => _CompleteSetupPageState();
}

class _CompleteSetupPageState extends State<CompleteSetupPage> {
  final key = GlobalKey<FormState>();
  final busName = TextEditingController();
  final registration = TextEditingController();
  final capacity = TextEditingController(text: '40');
  final driverName = TextEditingController();
  final driverPhone = TextEditingController();
  final driverLicence = TextEditingController();
  final driverExpiry = TextEditingController();
  final deviceName = TextEditingController();
  final routeName = TextEditingController();
  final routeCode = TextEditingController();
  final stops = <SetupStop>[SetupStop(), SetupStop()];
  String platform = 'android';
  int step = 0;
  bool busy = false;
  String? error;

  @override
  void dispose() {
    for (final c in [busName, registration, capacity, driverName, driverPhone, driverLicence, driverExpiry, deviceName, routeName, routeCode]) { c.dispose(); }
    for (final stop in stops) { stop.dispose(); }
    super.dispose();
  }

  Future<void> _chooseLocation(SetupStop stop, String mode) async {
    var usedTarget = false;
    bool addResult(Map<String, dynamic> chosen) {
      final lat = '${chosen['latitude'] ?? ''}', lon = '${chosen['longitude'] ?? ''}';
      if (stops.any((s) => s.latitude.text == lat && s.longitude.text == lon && s.name.text == '${chosen['name'] ?? ''}')) return false;
      if (usedTarget && stops.length >= 100) return false;
      setState(() {
        final target = usedTarget ? SetupStop() : stop;
        if (usedTarget) stops.add(target);
        target.name.text = '${chosen['name'] ?? ''}';
        target.latitude.text = lat; target.longitude.text = lon;
        target.address.text = '${chosen['address'] ?? ''}';
        target.nameHi.text = '${chosen['name_hi'] ?? ''}' == 'null' ? '' : '${chosen['name_hi'] ?? ''}';
        target.nameMr.text = '${chosen['name_mr'] ?? ''}' == 'null' ? '' : '${chosen['name_mr'] ?? ''}';
        target.nameGu.text = '${chosen['name_gu'] ?? ''}' == 'null' ? '' : '${chosen['name_gu'] ?? ''}';
        usedTarget = true; error = null;
      });
      return true;
    }
    final chosen = await showModalBottomSheet<dynamic>(
      context: context, isScrollControlled: true, useSafeArea: true,
      builder: (_) => StopEditor(api: widget.api, pickOnly: true, initialMode: mode,
        onAddSearchResult: mode == 'search' ? addResult : null,
        existing: {'name': stop.name.text, 'latitude': stop.latitude.text,
          'longitude': stop.longitude.text, 'address': stop.address.text,
          'name_hi': stop.nameHi.text, 'name_mr': stop.nameMr.text, 'name_gu': stop.nameGu.text}),
    );
    if (!mounted || chosen is! Map) return;
    if (mode != 'search') {
      setState(() {
        stop.name.text = '${chosen['name'] ?? ''}';
        stop.latitude.text = '${chosen['latitude'] ?? ''}';
        stop.longitude.text = '${chosen['longitude'] ?? ''}';
        stop.address.text = '${chosen['address'] ?? ''}';
        stop.nameHi.text = '${chosen['name_hi'] ?? ''}';
        stop.nameMr.text = '${chosen['name_mr'] ?? ''}';
        stop.nameGu.text = '${chosen['name_gu'] ?? ''}';
        error = null;
      });
    } else if (!usedTarget) {
      addResult(Map<String, dynamic>.from(chosen));
    }
  }

  bool _advance() {
    if (step == 4) {
      if (stops.length < 2 || stops.any((s) {
        final lat = double.tryParse(s.latitude.text.trim());
        final lon = double.tryParse(s.longitude.text.trim());
        return s.name.text.trim().length < 2 || lat == null || lon == null || lat.abs() > 90 || lon.abs() > 180;
      })) {
        setState(() => error = 'Add at least two named stops with valid map locations.');
        return false;
      }
    } else if (!(key.currentState?.validate() ?? false)) {
      return false;
    }
    setState(() { step++; error = null; });
    return true;
  }

  Future<void> _importCsv() async {
    try {
      final file = await openFile(acceptedTypeGroups: [const XTypeGroup(label: 'CSV', extensions: ['csv'], uniformTypeIdentifiers: ['public.comma-separated-values-text'])]);
      if (file == null) return;
      final rows = csv.decode(await file.readAsString());
      if (rows.length < 3 || rows.length > 101) throw const FormatException('CSV needs 2–100 stops.');
      final headers = rows.first.map((e) => '$e'.trim().toLowerCase()).toList();
      for (final required in ['name', 'latitude', 'longitude']) {
        if (!headers.contains(required)) throw FormatException('Missing $required column.');
      }
      final imported = <SetupStop>[];
      for (final row in rows.skip(1)) {
        if (row.every((e) => '$e'.trim().isEmpty)) continue;
        String cell(String name) => headers.indexOf(name) < row.length ? '${row[headers.indexOf(name)]}'.trim() : '';
        final lat = double.tryParse(cell('latitude'));
        final lon = double.tryParse(cell('longitude'));
        if (cell('name').length < 2 || lat == null || lon == null || lat.abs() > 90 || lon.abs() > 180) {
          throw FormatException('Invalid stop at CSV row ${imported.length + 2}.');
        }
        final stop = SetupStop();
        stop.name.text = cell('name'); stop.latitude.text = cell('latitude'); stop.longitude.text = cell('longitude');
        if (headers.contains('address')) stop.address.text = cell('address');
        if (headers.contains('name_hi')) stop.nameHi.text = cell('name_hi');
        if (headers.contains('name_mr')) stop.nameMr.text = cell('name_mr');
        if (headers.contains('name_gu')) stop.nameGu.text = cell('name_gu');
        imported.add(stop);
      }
      if (imported.length < 2) throw const FormatException('At least two valid stops are required.');
      final first = rows.skip(1).firstWhere((row) => row.any((e) => '$e'.trim().isNotEmpty));
      String setupCell(String name) => headers.contains(name) && headers.indexOf(name) < first.length
          ? '${first[headers.indexOf(name)]}'.trim() : '';
      setState(() {
        final fields = <String, TextEditingController>{
          'bus_name': busName, 'registration': registration, 'capacity': capacity,
          'driver_name': driverName, 'driver_phone': driverPhone,
          'driver_licence': driverLicence, 'driver_expiry': driverExpiry,
          'device_name': deviceName, 'route_name': routeName, 'route_code': routeCode,
        };
        for (final entry in fields.entries) {
          if (headers.contains(entry.key) && setupCell(entry.key).isNotEmpty) {
            entry.value.text = setupCell(entry.key);
          }
        }
        if (['android', 'linux', 'iphone_web'].contains(setupCell('device_platform'))) {
          platform = setupCell('device_platform');
        }
        for (final stop in stops) { stop.dispose(); }
        stops..clear()..addAll(imported);
        error = null;
      });
    } catch (e) { if (mounted) setState(() => error = 'CSV import: $e'); }
  }

  Future<void> _exportCsv({bool sample = false}) async {
    try {
      final rows = <List<dynamic>>[
        ['bus_name', 'registration', 'capacity', 'driver_name', 'driver_phone', 'driver_licence',
          'driver_expiry', 'device_name', 'device_platform', 'route_name', 'route_code',
          'name', 'latitude', 'longitude', 'address', 'name_hi', 'name_mr', 'name_gu'],
        if (sample) ...[
          ['Sample Bus', 'GJ01AB1234', 40, 'Sample Driver', '', 'LIC123', '2030-12-31',
            'Bus device', 'android', 'Office Route', 'OFFICE', 'First stop', 23.0225, 72.5714, '', 'फर्स्ट स्टॉप', 'फर्स्ट स्टॉप', 'ફર્સ્ટ સ્ટોપ'],
          ['Sample Bus', 'GJ01AB1234', 40, 'Sample Driver', '', 'LIC123', '2030-12-31',
            'Bus device', 'android', 'Office Route', 'OFFICE', 'Second stop', 23.0300, 72.5800, '', 'सेकंड स्टॉप', 'सेकंड स्टॉप', 'સેકન્ડ સ્ટોપ'],
        ] else
          for (final stop in stops)
            [busName.text, registration.text, capacity.text, driverName.text, driverPhone.text,
              driverLicence.text, driverExpiry.text, deviceName.text, platform, routeName.text,
              routeCode.text, stop.name.text, stop.latitude.text, stop.longitude.text, stop.address.text,
              stop.nameHi.text, stop.nameMr.text, stop.nameGu.text],
      ];
      final content = csv.encode(rows);
      final name = sample ? 'gm-smartbus-setup-sample.csv' : 'gm-smartbus-current-setup.csv';
      final bytes = utf8.encode(content);
      if (Platform.isIOS) {
        await SharePlus.instance.share(ShareParams(files: [XFile.fromData(bytes, mimeType: 'text/csv', name: name)]));
      } else {
        final location = await getSaveLocation(suggestedName: name,
          acceptedTypeGroups: [const XTypeGroup(label: 'CSV', extensions: ['csv'])]);
        if (location != null) await XFile.fromData(bytes, mimeType: 'text/csv', name: name).saveTo(location.path);
      }
    } catch (e) { if (mounted) setState(() => error = 'CSV export: $e'); }
  }

  Future<void> _submit() async {
    final capacityValue = int.tryParse(capacity.text.trim());
    final requiredFields = [busName, registration, driverName, driverLicence, driverExpiry, deviceName, routeName, routeCode];
    if (requiredFields.any((field) => field.text.trim().isEmpty) || capacityValue == null || capacityValue < 1) {
      setState(() => error = 'Complete the bus, driver, device and route details before creating.');
      return;
    }
    setState(() { busy = true; error = null; });
    try {
      if (stops.length < 2) throw const FormatException('Add at least two stops.');
      final payload = {
        'bus': {'name': busName.text.trim(), 'registration': registration.text.trim(), 'capacity': capacityValue, 'status': 'active'},
        'driver': {'name': driverName.text.trim(), 'phone': driverPhone.text.trim(), 'licence_number': driverLicence.text.trim(), 'licence_expires_on': driverExpiry.text.trim(), 'active': true},
        'device': {'name': deviceName.text.trim(), 'serial_number': '', 'platform': platform, 'active': true},
        'route': {'name': routeName.text.trim(), 'code': routeCode.text.trim(), 'status': 'active'},
        'stops': stops.map((s) => s.data).toList(),
      };
      final result = Map<String, dynamic>.from(await widget.api.request('/quick-setup', method: 'POST', data: payload));
      if (mounted) showDialog<void>(context: context, barrierDismissible: false, builder: (context) => AlertDialog(
        title: const Text('Bus setup completed'),
        content: SelectableText('Device serial: ${result['device_serial_number']}\n\nOne-time activation: ${result['activation_code']}\n\nCode expires: ${result['expires_at']}'),
        actions: [FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Done'))],
      ));
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => busy = false); }
  }

  Widget field(TextEditingController controller, String title, {bool number = false, bool required = true}) => Padding(
    padding: const EdgeInsets.only(bottom: 12), child: TextFormField(controller: controller,
      keyboardType: number ? const TextInputType.numberWithOptions(decimal: true, signed: true) : TextInputType.text,
      decoration: InputDecoration(labelText: title),
      validator: (v) => required && (v ?? '').trim().isEmpty ? 'Required' : null));

  Widget section(String title, List<Widget> children) => Card(child: Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)), const SizedBox(height: 15), ...children,
  ])));

  static const stages = ['Bus', 'Driver', 'Device', 'Route', 'Stops', 'Review'];

  Widget _stopCard(int i, SetupStop stop) => Card(
    color: const Color(0xFFF4F8F7),
    child: Padding(padding: const EdgeInsets.all(15), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [CircleAvatar(radius: 16, child: Text('${i + 1}')), const SizedBox(width: 10),
        Expanded(child: Text(stop.name.text.isEmpty ? 'Stop ${i + 1}' : stop.name.text,
          style: const TextStyle(fontWeight: FontWeight.w700))),
        if (i > 0) IconButton(tooltip: 'Move up', onPressed: () => setState(() { final item = stops.removeAt(i); stops.insert(i - 1, item); }), icon: const Icon(Icons.arrow_upward)),
        if (i < stops.length - 1) IconButton(tooltip: 'Move down', onPressed: () => setState(() { final item = stops.removeAt(i); stops.insert(i + 1, item); }), icon: const Icon(Icons.arrow_downward)),
        if (stops.length > 2) IconButton(tooltip: 'Remove stop', onPressed: () => setState(() { stops.removeAt(i); stop.dispose(); }), icon: const Icon(Icons.delete_outline)),
      ]),
      Text(stop.latitude.text.isEmpty ? 'Location not selected' : '${stop.latitude.text}, ${stop.longitude.text}',
        style: const TextStyle(color: Colors.black54)),
      if ([stop.nameHi.text, stop.nameMr.text, stop.nameGu.text].any((s) => s.isNotEmpty))
        Text('HI ${stop.nameHi.text} · MR ${stop.nameMr.text} · GU ${stop.nameGu.text}', style: const TextStyle(color: Colors.black54)),
      const SizedBox(height: 9),
      Wrap(spacing: 8, runSpacing: 8, children: [
        OutlinedButton.icon(onPressed: () => _chooseLocation(stop, 'link'), icon: const Icon(Icons.link), label: const Text('Maps link')),
        OutlinedButton.icon(onPressed: () => _chooseLocation(stop, 'search'), icon: const Icon(Icons.add_location_alt), label: const Text('Search & add')),
        OutlinedButton.icon(onPressed: () => _chooseLocation(stop, 'manual'), icon: const Icon(Icons.translate), label: const Text('Edit names')),
        PopupMenuButton<String>(tooltip: 'Other location options', onSelected: (mode) => _chooseLocation(stop, mode),
          itemBuilder: (_) => const [PopupMenuItem(value: 'search', child: Text('Search map')),
            PopupMenuItem(value: 'my', child: Text('My location')),
            PopupMenuItem(value: 'manual', child: Text('Enter manually'))],
          child: Container(padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 10),
            decoration: BoxDecoration(border: Border.all(color: Colors.black26), borderRadius: BorderRadius.circular(20)),
            child: const Row(mainAxisSize: MainAxisSize.min,
              children: [Text('Other options'), SizedBox(width: 7), Icon(Icons.arrow_drop_down)]))),
      ]),
    ])),
  );

  Widget _stageContent() {
    switch (step) {
      case 0: return section('Bus details', [field(busName, 'Bus name'), field(registration, 'Registration'), field(capacity, 'Capacity', number: true)]);
      case 1: return section('Driver details', [field(driverName, 'Driver name'), field(driverPhone, 'Phone', required: false), field(driverLicence, 'Licence number'), field(driverExpiry, 'Licence expiry (YYYY-MM-DD)')]);
      case 2: return section('Device details', [field(deviceName, 'Device name'), DropdownButtonFormField<String>(initialValue: platform,
        decoration: const InputDecoration(labelText: 'Device platform'),
        items: const [DropdownMenuItem(value: 'android', child: Text('Android bus device')),
          DropdownMenuItem(value: 'linux', child: Text('Linux bus device')),
          DropdownMenuItem(value: 'iphone_web', child: Text('iPhone test device'))],
        onChanged: (v) => setState(() => platform = v ?? 'android'))]);
      case 3: return section('Route details', [field(routeName, 'Route name'), field(routeCode, 'Route code')]);
      case 4: return section('Stops in travel order', [
        Wrap(spacing: 8, runSpacing: 8, children: [
          OutlinedButton.icon(onPressed: _importCsv, icon: const Icon(Icons.upload_file), label: const Text('Import setup CSV')),
          TextButton.icon(onPressed: () => _exportCsv(sample: true), icon: const Icon(Icons.download_outlined), label: const Text('Sample CSV')),
          TextButton.icon(onPressed: _exportCsv, icon: const Icon(Icons.save_alt), label: const Text('Export setup')),
        ]),
        const SizedBox(height: 10), const Text('Choose each stop on the map or paste a Maps link. Your order is used for the outbound trip.',
          style: TextStyle(color: Colors.black54)),
        const SizedBox(height: 10),
        ...stops.asMap().entries.map((entry) => _stopCard(entry.key, entry.value)),
        OutlinedButton.icon(onPressed: stops.length >= 100 ? null : () => setState(() => stops.add(SetupStop())),
          icon: const Icon(Icons.add), label: const Text('Add stop')),
      ]);
      default: return section('Review and create', [
        const Text('Check the setup before saving. The bus, driver, device, route and stops are created together.'),
        const SizedBox(height: 14),
        ListTile(leading: const Icon(Icons.directions_bus), title: Text(busName.text), subtitle: Text(registration.text), onTap: () => setState(() => step = 0)),
        ListTile(leading: const Icon(Icons.badge), title: Text(driverName.text), subtitle: const Text('Driver'), onTap: () => setState(() => step = 1)),
        ListTile(leading: const Icon(Icons.router), title: Text(deviceName.text), subtitle: Text(platform), onTap: () => setState(() => step = 2)),
        ListTile(leading: const Icon(Icons.route), title: Text(routeName.text), subtitle: Text(routeCode.text), onTap: () => setState(() => step = 3)),
        ListTile(leading: const Icon(Icons.pin_drop), title: Text('${stops.length} ordered stops'),
          subtitle: Text(stops.map((s) => s.name.text).join(' → ')), onTap: () => setState(() => step = 4)),
      ]);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (widget.api.mode == 'platform' && widget.api.workspace.isEmpty) return const Center(child: Text('Select a company workspace first.'));
    return LayoutBuilder(builder: (context, constraints) => ListView(padding: const EdgeInsets.all(20), children: [
      Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 820), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('Complete bus setup', style: TextStyle(fontSize: 27, fontWeight: FontWeight.w800)),
        const SizedBox(height: 5), const Text('One guided setup for a bus and its route.'),
        const SizedBox(height: 20),
        LinearProgressIndicator(value: (step + 1) / stages.length, minHeight: 7, borderRadius: BorderRadius.circular(8)),
        const SizedBox(height: 10),
        Wrap(spacing: 7, runSpacing: 7, children: [for (var i = 0; i < stages.length; i++)
          ActionChip(label: Text('${i + 1}  ${stages[i]}'),
            backgroundColor: i == step ? const Color(0xFFDDF2EB) : null,
            onPressed: i < step ? () => setState(() { step = i; error = null; }) : null)]),
        const SizedBox(height: 20),
        Form(key: key, child: _stageContent()),
        if (error != null) Padding(padding: const EdgeInsets.symmetric(vertical: 12), child: Text(error!, style: const TextStyle(color: Colors.red))),
        const SizedBox(height: 12),
        Wrap(spacing: 10, children: [
          if (step > 0) OutlinedButton.icon(onPressed: busy ? null : () => setState(() { step--; error = null; }),
            icon: const Icon(Icons.arrow_back), label: const Text('Back')),
          FilledButton.icon(onPressed: busy ? null : step == stages.length - 1 ? _submit : _advance,
            icon: Icon(step == stages.length - 1 ? Icons.check : Icons.arrow_forward),
            label: Text(busy ? 'Creating…' : step == stages.length - 1 ? 'Create complete setup' : 'Continue')),
        ]),
        const SizedBox(height: 30),
      ]))),
    ]));
  }
}

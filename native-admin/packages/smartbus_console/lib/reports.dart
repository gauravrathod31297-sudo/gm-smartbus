import 'dart:convert';
import 'dart:io';
import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import 'api.dart';

class ReportsPage extends StatefulWidget {
  final SmartBusApi api;
  const ReportsPage({super.key, required this.api});
  @override
  State<ReportsPage> createState() => _ReportsPageState();
}

class _ReportsPageState extends State<ReportsPage> {
  String type = 'trips';
  int offset = 0;
  DateTimeRange? range;
  List<Map<String, dynamic>> rows = [];
  bool loading = true, exporting = false;
  String? error;
  static const paths = {
    'trips': '/reports/trips',
    'gps': '/reports/gps',
    'events': '/reports/device-events',
    'announcements': '/reports/announcements',
  };
  @override
  void initState() { super.initState(); _load(); }
  String path({bool csv = false}) {
    final base = paths[type]! + (csv ? '.csv' : '');
    final query = <String, String>{if (!csv) 'limit': '100', if (!csv) 'offset': '$offset'};
    if (range != null) {
      query['from_at'] = range!.start.toUtc().toIso8601String();
      final end = DateTime(range!.end.year, range!.end.month, range!.end.day + 1).toUtc();
      query['to_at'] = end.isAfter(DateTime.now().toUtc()) ? DateTime.now().toUtc().toIso8601String() : end.toIso8601String();
    }
    return Uri(path: base, queryParameters: query).toString();
  }
  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try {
      final result = await widget.api.request(path());
      if (mounted) setState(() => rows = (result as List).map((e) => Map<String, dynamic>.from(e as Map)).toList());
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => loading = false); }
  }
  Future<void> _range() async {
    final selected = await showDateRangePicker(context: context,
      firstDate: DateTime.now().subtract(const Duration(days: 365)), lastDate: DateTime.now(),
      initialDateRange: range ?? DateTimeRange(start: DateTime.now().subtract(const Duration(days: 7)), end: DateTime.now()));
    if (selected != null) { setState(() { range = selected; offset = 0; }); _load(); }
  }
  Future<void> _export() async {
    if (!widget.api.can('reports.export')) return;
    setState(() { exporting = true; error = null; });
    try {
      final content = await widget.api.downloadCsv(path(csv: true));
      final name = 'gm-smartbus-$type.csv';
      if (Platform.isIOS) {
        await SharePlus.instance.share(ShareParams(files: [XFile.fromData(utf8.encode(content), mimeType: 'text/csv', name: name)]));
      } else {
        final location = await getSaveLocation(suggestedName: name,
          acceptedTypeGroups: [const XTypeGroup(label: 'CSV', extensions: ['csv'])]);
        if (location != null) await XFile.fromData(utf8.encode(content), mimeType: 'text/csv', name: name).saveTo(location.path);
      }
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => exporting = false); }
  }
  @override
  Widget build(BuildContext context) {
    if (widget.api.mode == 'platform' && widget.api.workspace.isEmpty) return const Center(child: Text('Select a company workspace first.'));
    return ListView(padding: const EdgeInsets.all(22), children: [
      const Text('Reports', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800)),
      const SizedBox(height: 5), const Text('Trips, GPS fixes, device events and announcement playback.'),
      const SizedBox(height: 15),
      SingleChildScrollView(scrollDirection: Axis.horizontal, child: SegmentedButton<String>(segments: const [
        ButtonSegment(value: 'trips', label: Text('Trips'), icon: Icon(Icons.route)),
        ButtonSegment(value: 'gps', label: Text('GPS'), icon: Icon(Icons.location_on)),
        ButtonSegment(value: 'events', label: Text('Events'), icon: Icon(Icons.notifications)),
        ButtonSegment(value: 'announcements', label: Text('Playback'), icon: Icon(Icons.volume_up)),
      ], selected: {type}, showSelectedIcon: false, onSelectionChanged: (v) { setState(() { type = v.first; offset = 0; }); _load(); })),
      const SizedBox(height: 13),
      Wrap(spacing: 8, children: [
        OutlinedButton.icon(onPressed: _range, icon: const Icon(Icons.date_range), label: Text(range == null ? 'Last 7 days' : '${range!.start.day}/${range!.start.month} – ${range!.end.day}/${range!.end.month}')),
        OutlinedButton.icon(onPressed: _load, icon: const Icon(Icons.refresh), label: const Text('Refresh')),
        if (type != 'announcements' && widget.api.can('reports.export')) OutlinedButton.icon(onPressed: exporting ? null : _export,
          icon: const Icon(Icons.download), label: Text(exporting ? 'Exporting…' : 'Export CSV')),
      ]),
      const SizedBox(height: 15),
      if (loading) const LinearProgressIndicator(),
      if (error != null) Card(color: const Color(0xFFFFF0EE), child: Padding(padding: const EdgeInsets.all(15), child: Text(error!, style: const TextStyle(color: Colors.red)))),
      if (!loading && rows.isEmpty && error == null) const Card(child: Padding(padding: EdgeInsets.all(25), child: Text('No records for this period.'))),
      ...rows.map((row) => Card(child: Padding(padding: const EdgeInsets.all(15), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('${row['bus_registration'] ?? row['device_name'] ?? row['stop_name'] ?? row['id'] ?? 'Record'}', style: const TextStyle(fontWeight: FontWeight.w700)),
        const SizedBox(height: 5),
        ...row.entries.where((e) => !['id', 'bus_registration', 'device_name'].contains(e.key) && e.value != null).take(9).map((e) => Padding(padding: const EdgeInsets.only(bottom: 2), child: Text('${e.key.replaceAll('_', ' ')}: ${e.value}', style: const TextStyle(fontSize: 12, color: Colors.black54)))),
      ])))),
      Row(mainAxisAlignment: MainAxisAlignment.end, children: [
        TextButton(onPressed: offset == 0 ? null : () { offset -= 100; _load(); }, child: const Text('Previous')),
        Text('Page ${offset ~/ 100 + 1}'),
        TextButton(onPressed: rows.length < 100 ? null : () { offset += 100; _load(); }, child: const Text('Next')),
      ]),
    ]);
  }
}

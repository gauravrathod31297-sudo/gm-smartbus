import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';
import 'api.dart';

class StopCsvImport extends StatefulWidget {
  final SmartBusApi api;
  const StopCsvImport({super.key, required this.api});
  @override
  State<StopCsvImport> createState() => _StopCsvImportState();
}

class _StopCsvImportState extends State<StopCsvImport> {
  String? csvText;
  String? filename;
  String? error;
  List<Map<String, dynamic>> preview = [];
  bool busy = false;

  Future<void> _pick() async {
    try {
      final file = await openFile(acceptedTypeGroups: [const XTypeGroup(
        label: 'CSV', extensions: ['csv'],
        uniformTypeIdentifiers: ['public.comma-separated-values-text'])]);
      if (file == null) return;
      final text = await file.readAsString();
      if (text.length > 1000000) throw const FormatException('CSV is too large (maximum 1 MB).');
      setState(() { csvText = text; filename = file.name; preview = []; error = null; });
      await _request(previewOnly: true);
    } catch (e) { if (mounted) setState(() => error = '$e'); }
  }

  Future<void> _request({required bool previewOnly}) async {
    if (csvText == null) return;
    setState(() { busy = true; error = null; });
    try {
      final value = Map<String, dynamic>.from(await widget.api.request('/stops/import',
        method: 'POST', data: {'csv_text': csvText, 'preview': previewOnly}));
      if (!mounted) return;
      if (previewOnly) {
        setState(() => preview = (value['rows'] as List? ?? [])
          .map((row) => Map<String, dynamic>.from(row as Map)).toList());
      } else {
        final messenger = ScaffoldMessenger.of(context);
        Navigator.pop(context, true);
        messenger.showSnackBar(SnackBar(content: Text('Imported ${value['count']} stops.')));
      }
    } catch (e) { if (mounted) setState(() => error = '$e'); }
    finally { if (mounted) setState(() => busy = false); }
  }

  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: SizedBox(
    height: MediaQuery.sizeOf(context).height * .84,
    child: Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('Import stops CSV', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
      const SizedBox(height: 5),
      const Text('Preview coordinates and names before saving to your company.'),
      const SizedBox(height: 15),
      OutlinedButton.icon(onPressed: busy ? null : _pick, icon: const Icon(Icons.upload_file), label: Text(filename ?? 'Choose CSV file')),
      const SizedBox(height: 8),
      const Text('Columns: name, latitude, longitude; optional name_hi, name_mr, name_gu, address, landmark, active.',
        style: TextStyle(fontSize: 12, color: Colors.black54)),
      if (busy) const LinearProgressIndicator(),
      if (error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(error!, style: const TextStyle(color: Colors.red))),
      const SizedBox(height: 10),
      Expanded(child: ListView.builder(itemCount: preview.length, itemBuilder: (context, index) {
        final row = preview[index];
        return Card(child: ListTile(leading: CircleAvatar(child: Text('${index + 1}')),
          title: Text('${row['name'] ?? ''}'),
          subtitle: Text('${row['latitude']}, ${row['longitude']}')));
      })),
      Row(mainAxisAlignment: MainAxisAlignment.end, children: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        const SizedBox(width: 10),
        FilledButton(onPressed: busy || preview.isEmpty ? null : () => _request(previewOnly: false),
          child: Text('Import ${preview.length} stops')),
      ]),
    ])),
  ));
}

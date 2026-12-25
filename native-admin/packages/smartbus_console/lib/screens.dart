import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'api.dart';
import 'desktop_updates.dart';
import 'complete_setup.dart';
import 'stop_editor.dart';
import 'stop_import.dart';
import 'reports.dart';
import 'smartbus_console.dart' show brand, ink;

class FieldSpec {
  final String key, label;
  final bool required;
  final String kind;
  const FieldSpec(this.key, this.label, {this.required = true, this.kind = 'text'});
}

class ResourceSpec {
  final String title, path, permission, kind;
  final List<FieldSpec> fields;
  final List<String> summary;
  const ResourceSpec(this.title, this.path, this.permission, this.kind, this.fields, this.summary);
}

const resources = <String, ResourceSpec>{
  'clients': ResourceSpec('Companies', '/clients', 'clients.write', 'clients', [
    FieldSpec('name', 'Company name'), FieldSpec('admin_email', 'Admin email', kind: 'email'),
  ], ['name', 'code', 'status', 'admin_email']),
  'users': ResourceSpec('Users', '/users', 'users.write', 'users', [
    FieldSpec('name', 'Name'), FieldSpec('email', 'Email', kind: 'email'),
    FieldSpec('role_id', 'Role ID'), FieldSpec('active', 'Active', kind: 'bool'),
  ], ['name', 'email', 'role', 'active']),
  'buses': ResourceSpec('Buses', '/fleet/buses', 'fleet.write', 'buses', [
    FieldSpec('name', 'Bus name'), FieldSpec('registration', 'Registration'),
    FieldSpec('capacity', 'Capacity', kind: 'int'), FieldSpec('status', 'Status', kind: 'bus_status'),
    FieldSpec('route_id', 'Route ID', required: false),
  ], ['name', 'registration', 'route_name', 'driver_name', 'device_name', 'status']),
  'drivers': ResourceSpec('Drivers', '/fleet/drivers', 'fleet.write', 'drivers', [
    FieldSpec('name', 'Driver name'), FieldSpec('phone', 'Phone', required: false),
    FieldSpec('licence_number', 'Licence number'), FieldSpec('licence_expires_on', 'Licence expiry (YYYY-MM-DD)', kind: 'date'),
    FieldSpec('active', 'Active', kind: 'bool'),
  ], ['name', 'phone', 'licence_number', 'licence_expires_on', 'active']),
  'devices': ResourceSpec('Devices', '/fleet/devices', 'fleet.write', 'devices', [
    FieldSpec('name', 'Device name'), FieldSpec('serial_number', 'Serial number', required: false),
    FieldSpec('platform', 'Platform', kind: 'platform'), FieldSpec('active', 'Active', kind: 'bool'),
  ], ['name', 'serial_number', 'platform', 'bus_registration', 'connection_status']),
  'routes': ResourceSpec('Routes', '/routes', 'routes.write', 'routes', [
    FieldSpec('name', 'Route name'), FieldSpec('code', 'Route code'), FieldSpec('status', 'Status', kind: 'route_status'),
  ], ['name', 'code', 'assigned_bus_registration', 'up_stops', 'down_stops', 'status']),
  'stops': ResourceSpec('Stops', '/stops', 'routes.write', 'stops', [
    FieldSpec('name', 'Stop name'), FieldSpec('latitude', 'Latitude', kind: 'double'),
    FieldSpec('longitude', 'Longitude', kind: 'double'), FieldSpec('name_hi', 'Hindi name', required: false),
    FieldSpec('name_mr', 'Marathi name', required: false), FieldSpec('name_gu', 'Gujarati name', required: false),
    FieldSpec('address', 'Address', required: false), FieldSpec('landmark', 'Landmark', required: false),
    FieldSpec('active', 'Active', kind: 'bool'),
  ], ['name', 'latitude', 'longitude', 'address', 'active']),
};

const readOnlyPaths = <String, String>{
  'applications': '/applications?limit=100',
  'device-history': '/fleet/devices/history?limit=100',
  'trips': '/reports/trips?limit=100',
  'gps': '/reports/gps?limit=100',
  'mail': '/mail?limit=100',
  'audit': '/audit?limit=100',
};

String label(String key) => key.replaceAll('_', ' ').split(' ').map((part) =>
  part.isEmpty ? part : '${part[0].toUpperCase()}${part.substring(1)}').join(' ');
String valueText(dynamic value) => value == null || '$value'.isEmpty ? '—' : '$value';

class ConsolePageView extends StatelessWidget {
  final SmartBusApi api;
  final bool platform;
  final String page;
  final Map<String, dynamic>? selectedCompany;
  const ConsolePageView({super.key, required this.api, required this.platform, required this.page, this.selectedCompany});

  @override
  Widget build(BuildContext context) {
    if (page == 'overview') return OverviewPage(api: api, platform: platform);
    if (page == 'setup') return CompleteSetupPage(api: api);
    if (page == 'reports') return ReportsPage(api: api);
    if (page == 'live') return LiveMapPage(api: api, platform: platform);
    if (resources.containsKey(page)) {
      if (platform && page != 'clients' && page != 'users' && api.workspace.isEmpty) return const PickCompany();
      return ResourcePage(api: api, spec: resources[page]!, platform: platform);
    }
    if (page == 'notifications') return NotificationsPage(api: api);
    if (page == 'smtp') return SettingsFormPage(api: api, title: 'SMTP', path: '/settings/smtp', fields: const ['host', 'port', 'username', 'sender', 'password', 'tls']);
    if (page == 'device-security' && platform && api.workspace.isEmpty) return const PickCompany();
    if (page == 'device-security') return SettingsFormPage(api: api, title: 'Device security', path: '/deployment/device-security', fields: const ['password']);
    if (readOnlyPaths.containsKey(page)) {
      if (platform && page == 'device-history' && api.workspace.isEmpty) return const PickCompany();
      return ReadOnlyPage(api: api, title: label(page), path: readOnlyPaths[page]!, page: page);
    }
    if (page == 'roles') return RolesPage(api: api);
    if (page == 'announcements') return AnnouncementPage(api: api);
    if (page == 'branding') return SettingsFormPage(api: api, title: 'Branding', path: '/settings/branding', fields: const ['display_name', 'accent_color', 'support_email']);
    if (page == 'sessions') return SessionsPage(api: api);
    if (page == 'licence') return platform ? LicencePortfolioPage(api: api) : ClientLicencePage(api: api);
    if (page == 'downloads') return DownloadsPage(api: api, platform: platform);
    
    return Center(child: Text('$page is being connected to the native app.'));
  }
}

class PickCompany extends StatelessWidget {
  const PickCompany({super.key});
  @override
  Widget build(BuildContext context) => const Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
    Icon(Icons.business_rounded, size: 48, color: brand), SizedBox(height: 12),
    Text('Select a company workspace in the sidebar', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
  ]));
}

class OverviewPage extends StatefulWidget {
  final SmartBusApi api;
  final bool platform;
  const OverviewPage({super.key, required this.api, required this.platform});
  @override
  State<OverviewPage> createState() => _OverviewPageState();
}

class _OverviewPageState extends State<OverviewPage> {
  Map<String, dynamic>? data;
  String? error;
  bool cached = false;
  final storage = const FlutterSecureStorage();
  String get cacheKey => 'gm_dashboard_${widget.api.mode}_${widget.api.workspace}';
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try { final v = Map<String, dynamic>.from(await widget.api.request('/dashboard'));
      if (mounted) setState(() { data = v; error = null; cached = false; });
      try { await storage.write(key: cacheKey, value: jsonEncode(v)); } catch (_) {}
    }
    catch (e) {
      Map<String, dynamic>? snapshot;
      try {
        final raw = await storage.read(key: cacheKey);
        if (raw != null) snapshot = Map<String, dynamic>.from(jsonDecode(raw) as Map);
      } catch (_) {}
      if (mounted) setState(() { data = snapshot; cached = snapshot != null; error = snapshot == null ? e.toString() : null; });
    }
  }
  @override
  Widget build(BuildContext context) {
    final counts = Map<String, dynamic>.from(data?['counts'] as Map? ?? {});
    final insights = Map<String, dynamic>.from(data?['insights'] as Map? ?? {});
    final total = (counts[widget.platform ? 'clients' : 'buses'] as num?)?.toDouble() ?? 0;
    final healthy = (insights[widget.platform ? 'active_clients' : 'ready_buses'] as num?)?.toDouble() ?? 0;
    final rate = total > 0 ? (healthy / total).clamp(0.0, 1.0) : 0.0;
    final breakdown = widget.platform
      ? <({String title, String key, IconData icon, Color color, double denominator})>[
          (title: 'Active companies', key: 'active_clients', icon: Icons.verified_rounded, color: brand, denominator: total),
          (title: 'Pending companies', key: 'pending_clients', icon: Icons.hourglass_top_rounded, color: Color(0xFFB7791F), denominator: total),
          (title: 'Suspended companies', key: 'suspended_clients', icon: Icons.pause_circle_rounded, color: Color(0xFFB24B48), denominator: total),
        ]
      : <({String title, String key, IconData icon, Color color, double denominator})>[
          (title: 'Service-ready buses', key: 'ready_buses', icon: Icons.verified_rounded, color: brand, denominator: total),
          (title: 'Buses needing setup', key: 'needs_setup', icon: Icons.build_circle_rounded, color: Color(0xFFB7791F), denominator: total),
          (title: 'Devices online', key: 'online_devices', icon: Icons.sensors_rounded, color: Color(0xFF316EA5), denominator: (counts['devices'] as num?)?.toDouble() ?? 0),
        ];
    return ListView(padding: const EdgeInsets.all(24), children: [
      Text(widget.platform ? 'Platform at a glance' : 'Your fleet at a glance', style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: ink)),
      const SizedBox(height: 6),
      const Text('Live operational figures from your SmartBus workspace.', style: TextStyle(color: Colors.black54)),
      const SizedBox(height: 22),
      if (error != null) ErrorCard(error!, onRetry: _load),
      if (cached) Card(color: const Color(0xFFFFF6DF), child: Padding(padding: const EdgeInsets.all(14),
        child: Row(children: [const Icon(Icons.cloud_off), const SizedBox(width: 10),
          const Expanded(child: Text('Offline snapshot. Connect to refresh live figures.')),
          TextButton(onPressed: _load, child: const Text('Retry'))]))),
      if (data == null && error == null) const Center(child: CircularProgressIndicator()),
      if (data != null) ...[
        Container(padding: const EdgeInsets.all(24), decoration: BoxDecoration(
          gradient: const LinearGradient(colors: [Color(0xFF073D37), Color(0xFF087560)]),
          borderRadius: BorderRadius.circular(22)),
          child: Wrap(spacing: 30, runSpacing: 18, crossAxisAlignment: WrapCrossAlignment.center, children: [
            SizedBox(width: 300, child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(widget.platform ? 'Active company portfolio' : 'Fleet readiness',
                style: const TextStyle(color: Colors.white70, fontWeight: FontWeight.w600)),
              const SizedBox(height: 7),
              Text('${(rate * 100).round()}%', style: const TextStyle(color: Colors.white, fontSize: 42, fontWeight: FontWeight.w800)),
              Text('${healthy.toInt()} of ${total.toInt()} ${widget.platform ? 'companies active' : 'buses ready'}',
                style: const TextStyle(color: Colors.white70)),
              const SizedBox(height: 16),
              LinearProgressIndicator(value: rate, minHeight: 8, color: const Color(0xFFB6F4D0),
                backgroundColor: Colors.white24, borderRadius: BorderRadius.circular(8)),
            ])),
            SizedBox(width: 190, child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Icon(Icons.insights_rounded, color: Color(0xFFB6F4D0), size: 28),
              const SizedBox(height: 12),
              Text(widget.platform ? '${insights['pending_applications'] ?? 0} pending applications' :
                '${insights['online_devices'] ?? 0} devices online',
                style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w700)),
              const SizedBox(height: 5),
              Text(widget.platform ? 'Review new company requests' : '${insights['active_trips'] ?? 0} active trips',
                style: const TextStyle(color: Colors.white70)),
            ])),
          ])),
        const SizedBox(height: 18),
        Wrap(spacing: 14, runSpacing: 14, children: counts.entries.map((e) => StatCard(label(e.key), '${e.value}', iconFor(e.key))).toList()),
        const SizedBox(height: 22),
        Card(child: Padding(padding: const EdgeInsets.all(22), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [const Icon(Icons.stacked_bar_chart_rounded, color: brand), const SizedBox(width: 10),
            Expanded(child: Text(widget.platform ? 'Company health' : 'Service readiness',
              style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: ink)))]),
          const SizedBox(height: 5),
          Text(widget.platform ? 'Current company status across the platform.' : 'Current fleet setup and connectivity.',
            style: const TextStyle(color: Colors.black54)),
          const SizedBox(height: 20),
          ...breakdown.map((item) => OverviewBar(
            title: item.title, icon: item.icon, color: item.color,
            count: (insights[item.key] as num?)?.toInt() ?? 0, total: item.denominator.toInt())),
          const Divider(height: 28),
          Wrap(spacing: 10, runSpacing: 10, children: insights.entries
            .where((e) => !breakdown.any((item) => item.key == e.key))
            .map((e) => Chip(avatar: Icon(iconFor(e.key), size: 17, color: brand),
              label: Text('${label(e.key)}  ${e.value ?? '—'}'),
              backgroundColor: const Color(0xFFF3F8F6), side: const BorderSide(color: Color(0xFFE1E9E7))))
            .toList()),
        ]))),
      ],
    ]);
  }
}

IconData iconFor(String key) {
  if (key.contains('bus')) return Icons.directions_bus_rounded;
  if (key.contains('device')) return Icons.sensors_rounded;
  if (key.contains('client')) return Icons.business_rounded;
  if (key.contains('driver')) return Icons.badge_rounded;
  if (key.contains('route') || key.contains('trip')) return Icons.route_rounded;
  if (key.contains('stop')) return Icons.location_on_rounded;
  if (key.contains('user')) return Icons.group_rounded;
  if (key.contains('role')) return Icons.shield_rounded;
  if (key.contains('session')) return Icons.key_rounded;
  if (key.contains('application')) return Icons.mark_email_unread_rounded;
  return Icons.analytics_rounded;
}

class OverviewBar extends StatelessWidget {
  final String title;
  final IconData icon;
  final Color color;
  final int count, total;
  const OverviewBar({super.key, required this.title, required this.icon,
    required this.color, required this.count, required this.total});
  @override
  Widget build(BuildContext context) {
    final proportion = total <= 0 ? 0.0 : (count / total).clamp(0.0, 1.0);
    return Padding(padding: const EdgeInsets.only(bottom: 16), child: Column(children: [
      Row(children: [Container(width: 34, height: 34, decoration: BoxDecoration(
          color: color.withValues(alpha: .11), borderRadius: BorderRadius.circular(10)),
        child: Icon(icon, color: color, size: 19)), const SizedBox(width: 10),
        Expanded(child: Text(title, style: const TextStyle(fontWeight: FontWeight.w600))),
        Text('$count / $total', style: const TextStyle(fontWeight: FontWeight.w800, color: ink))]),
      const SizedBox(height: 7),
      Semantics(label: '$title: $count of $total', child: LinearProgressIndicator(
        value: proportion, minHeight: 7, color: color,
        backgroundColor: const Color(0xFFEBF0EE), borderRadius: BorderRadius.circular(8))),
    ]));
  }
}

class StatCard extends StatelessWidget {
  final String title, value;
  final IconData icon;
  const StatCard(this.title, this.value, this.icon, {super.key});
  @override
  Widget build(BuildContext context) => SizedBox(width: 215, child: Card(child: Padding(padding: const EdgeInsets.all(21), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Icon(icon, color: brand), const SizedBox(height: 20),
    Text(value, style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: ink)),
    Text(title, style: const TextStyle(color: Colors.black54)),
  ]))));
}

class ErrorCard extends StatelessWidget {
  final String message;
  final VoidCallback onRetry;
  const ErrorCard(this.message, {super.key, required this.onRetry});
  @override
  Widget build(BuildContext context) => Card(color: const Color(0xFFFFF0EE), child: Padding(padding: const EdgeInsets.all(18), child: Row(children: [
    const Icon(Icons.error_outline, color: Colors.red), const SizedBox(width: 12),
    Expanded(child: Text(message)), TextButton(onPressed: onRetry, child: const Text('Retry')),
  ])));
}

class ResourcePage extends StatefulWidget {
  final SmartBusApi api;
  final ResourceSpec spec;
  final bool platform;
  const ResourcePage({super.key, required this.api, required this.spec, required this.platform});
  @override
  State<ResourcePage> createState() => _ResourcePageState();
}

class _ResourcePageState extends State<ResourcePage> {
  List<Map<String, dynamic>> rows = [];
  final query = TextEditingController();
  final selected = <String>{};
  bool loading = true;
  String? error;
  int offset = 0;

  @override
  void initState() { super.initState(); _load(); }
  @override
  void dispose() { query.dispose(); super.dispose(); }

  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try {
      final path = '${widget.spec.path}?limit=100&offset=$offset${query.text.trim().isEmpty ? '' : '&q=${Uri.encodeQueryComponent(query.text.trim())}'}';
      final result = await widget.api.request(path);
      if (mounted) setState(() { rows = (result as List).map((e) => Map<String, dynamic>.from(e as Map)).toList(); selected.clear(); });
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => loading = false); }
  }

  Future<void> _openForm([Map<String, dynamic>? row]) async {
    final changed = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, useSafeArea: true,
      constraints: const BoxConstraints(maxWidth: 670),
      builder: (context) => widget.spec.kind == 'stops'
          ? StopEditor(api: widget.api, existing: row)
          : ResourceForm(api: widget.api, spec: widget.spec, existing: row));
    if (changed == true) _load();
  }

  Future<void> _importStops() async {
    final changed = await showModalBottomSheet<bool>(context: context, isScrollControlled: true,
      useSafeArea: true, constraints: const BoxConstraints(maxWidth: 650),
      builder: (context) => StopCsvImport(api: widget.api));
    if (changed == true) _load();
  }

  Future<void> _delete() async {
    if (selected.isEmpty) return;
    final allowed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: const Text('Delete selected records?'),
      content: Text('${selected.length} ${widget.spec.title.toLowerCase()} will be removed. Assigned or historical records may be protected.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete'))],
    ));
    if (allowed != true) return;
    try {
      final spec = widget.spec;
      if (['buses', 'drivers', 'devices'].contains(spec.kind)) {
        await widget.api.request('/fleet/bulk-delete', method: 'POST', data: {'kind': spec.kind, 'ids': selected.toList()});
      } else if (['routes', 'stops'].contains(spec.kind)) {
        await widget.api.request('/routes-and-stops/bulk-delete', method: 'POST', data: {'kind': spec.kind, 'ids': selected.toList()});
      } else if (spec.kind == 'users') {
        for (final id in selected) { await widget.api.request('/users/$id', method: 'DELETE'); }
      } else { throw const ApiFailure(0, 'Companies cannot be deleted. Suspend them instead.'); }
      _load();
    } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
  }

  Future<void> _rowAction(Map<String, dynamic> row) async {
    final kind = widget.spec.kind;
    final id = '${row['id']}';
    if (kind == 'clients') {
      final changed = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, useSafeArea: true,
        constraints: const BoxConstraints(maxWidth: 650), builder: (context) => CompanyManage(api: widget.api, company: row));
      if (changed == true) _load();
      return;
    }
    if (kind == 'buses') {
      final action = await showModalBottomSheet<String>(context: context, builder: (context) => SafeArea(child: Wrap(children: [
        ListTile(leading: const Icon(Icons.edit), title: const Text('Edit bus and route'), onTap: () => Navigator.pop(context, 'edit')),
        ListTile(leading: const Icon(Icons.link), title: const Text('Assign driver and device'), onTap: () => Navigator.pop(context, 'assign')),
      ])));
      if (action == 'edit') { _openForm(row); return; }
      if (action == 'assign') {
        final changed = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, useSafeArea: true,
          constraints: const BoxConstraints(maxWidth: 600), builder: (context) => BusAssignment(api: widget.api, bus: row));
        if (changed == true) _load();
      }
      return;
    }
    if (kind == 'routes') {
      final action = await showModalBottomSheet<String>(context: context, builder: (context) => SafeArea(child: Wrap(children: [
        ListTile(leading: const Icon(Icons.edit), title: const Text('Edit route'), onTap: () => Navigator.pop(context, 'edit')),
        ListTile(leading: const Icon(Icons.format_list_numbered), title: const Text('Order route stops'), onTap: () => Navigator.pop(context, 'stops')),
        ListTile(leading: const Icon(Icons.schedule), title: const Text('Timetable & shifts'), onTap: () => Navigator.pop(context, 'timetable')),
        ListTile(leading: const Icon(Icons.history), title: const Text('Route versions'), onTap: () => Navigator.pop(context, 'versions')),
      ])));
      if (action == 'edit') { _openForm(row); return; }
      if (action == 'timetable') {
        await showModalBottomSheet<void>(context: context, isScrollControlled: true, useSafeArea: true,
          constraints: const BoxConstraints(maxWidth: 670), builder: (context) => RouteTimetable(api: widget.api, route: row));
      }
      if (action == 'stops') {
        await showModalBottomSheet<void>(context: context, isScrollControlled: true, useSafeArea: true,
          constraints: const BoxConstraints(maxWidth: 650), builder: (context) => RouteOrder(api: widget.api, route: row));
        _load();
      }
      if (action == 'versions') {
        await showModalBottomSheet<void>(context: context, isScrollControlled: true, useSafeArea: true,
          constraints: const BoxConstraints(maxWidth: 650),
          builder: (context) => RouteVersions(api: widget.api, route: row));
        _load();
      }
      return;
    }
    if (kind == 'devices') {
      final action = await showModalBottomSheet<String>(context: context, builder: (context) => SafeArea(child: Wrap(children: [
        ListTile(leading: const Icon(Icons.edit), title: const Text('Edit device'), onTap: () => Navigator.pop(context, 'edit')),
        ListTile(leading: const Icon(Icons.key), title: const Text('Generate pairing code'), onTap: () => Navigator.pop(context, 'pair')),
        ListTile(leading: const Icon(Icons.volume_up), title: const Text('Test announcement'), onTap: () => Navigator.pop(context, 'test')),
        ListTile(leading: const Icon(Icons.block), title: const Text('Revoke access'), onTap: () => Navigator.pop(context, 'revoke')),
      ])));
      if (action == 'edit') { _openForm(row); return; }
      if (action == null) return;
      try {
        final path = action == 'pair' ? '/fleet/devices/$id/activation' : action == 'test' ? '/fleet/devices/$id/announcement-test' : '/fleet/devices/$id/revoke';
        final result = await widget.api.request(path, method: 'POST');
        if (mounted) showDialog<void>(context: context, builder: (context) => AlertDialog(
          title: Text(action == 'pair' ? 'One-time pairing code' : 'Device command'),
          content: SelectableText(action == 'pair' ? '${result['activation_code'] ?? result}' : '$result'),
          actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Close'))],
        ));
        _load();
      } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
      return;
    }
    if (kind == 'users') {
      final action = await showModalBottomSheet<String>(context: context, builder: (context) => SafeArea(child: Wrap(children: [
        ListTile(leading: const Icon(Icons.edit), title: const Text('Edit user'), onTap: () => Navigator.pop(context, 'edit')),
        ListTile(leading: const Icon(Icons.lock_reset), title: const Text('Send password reset'), onTap: () => Navigator.pop(context, 'reset')),
      ])));
      if (action == 'edit') { _openForm(row); return; }
      if (action == 'reset') {
        try { await widget.api.request('/users/$id/reset', method: 'POST');
          if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Reset email queued.'))); }
        catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
      }
      return;
    }
    _openForm(row);
  }

  @override
  Widget build(BuildContext context) {
    final spec = widget.spec;
    return ListView(padding: const EdgeInsets.all(22), children: [
      Wrap(alignment: WrapAlignment.spaceBetween, crossAxisAlignment: WrapCrossAlignment.center, spacing: 15, runSpacing: 15, children: [
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(spec.title, style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: ink)),
          Text('${rows.length} records on this page', style: const TextStyle(color: Colors.black54)),
        ]),
        Wrap(spacing: 8, children: [
          OutlinedButton.icon(onPressed: _load, icon: const Icon(Icons.refresh), label: const Text('Refresh')),
          if (spec.kind == 'stops' && widget.api.can(spec.permission)) OutlinedButton.icon(
            onPressed: _importStops, icon: const Icon(Icons.upload_file), label: const Text('Import CSV')),
          if (widget.api.can(spec.permission) && spec.kind != 'clients') FilledButton.icon(onPressed: () => _openForm(), icon: const Icon(Icons.add), label: Text('Add ${spec.title.toLowerCase().replaceAll(RegExp(r's$'), '')}')),
        ]),
      ]),
      const SizedBox(height: 18),
      Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(children: [
        Row(children: [
          Expanded(child: TextField(controller: query, decoration: InputDecoration(prefixIcon: const Icon(Icons.search), hintText: 'Search ${spec.title.toLowerCase()}'), onSubmitted: (_) { offset = 0; _load(); })),
          const SizedBox(width: 9), IconButton(onPressed: () { offset = 0; _load(); }, icon: const Icon(Icons.arrow_forward)),
        ]),
        const SizedBox(height: 10),
        Row(children: [
          Checkbox(value: rows.isNotEmpty && selected.length == rows.length, tristate: false,
            onChanged: (v) => setState(() { selected.clear(); if (v == true) selected.addAll(rows.map((r) => '${r['id']}')); })),
          const Text('Select all'), const Spacer(),
          if (selected.isNotEmpty && widget.api.can(spec.permission)) TextButton.icon(onPressed: _delete, icon: const Icon(Icons.delete_outline), label: Text('Delete (${selected.length})')),
        ]),
        if (loading) const LinearProgressIndicator(),
        if (error != null) ErrorCard(error!, onRetry: _load),
        if (!loading && error == null && rows.isEmpty) const Padding(padding: EdgeInsets.all(34), child: Text('No records found.')),
        ...rows.map((row) => Column(children: [
          const Divider(height: 1),
          ListTile(contentPadding: const EdgeInsets.symmetric(vertical: 7),
            leading: Checkbox(value: selected.contains('${row['id']}'), onChanged: (v) => setState(() { if (v == true) { selected.add('${row['id']}'); } else { selected.remove('${row['id']}'); } })),
            title: Text(valueText(row[spec.summary.first]), style: const TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Padding(padding: const EdgeInsets.only(top: 5), child: Wrap(spacing: 10, runSpacing: 5, children: spec.summary.skip(1).where((k) => row[k] != null).map((k) => Text('${label(k)}: ${valueText(row[k])}', style: const TextStyle(fontSize: 12, color: Colors.black54))).toList())),
            trailing: widget.api.can(spec.permission) ? IconButton(tooltip: 'Manage', onPressed: () => _rowAction(row), icon: const Icon(Icons.more_vert)) : null,
          ),
        ])),
      ]))),
      const SizedBox(height: 10),
      Row(mainAxisAlignment: MainAxisAlignment.end, children: [
        TextButton(onPressed: offset == 0 ? null : () { offset -= 100; _load(); }, child: const Text('Previous')),
        Text('Page ${offset ~/ 100 + 1}'),
        TextButton(onPressed: rows.length < 100 ? null : () { offset += 100; _load(); }, child: const Text('Next')),
      ]),
    ]);
  }
}

class ResourceForm extends StatefulWidget {
  final SmartBusApi api;
  final ResourceSpec spec;
  final Map<String, dynamic>? existing;
  const ResourceForm({super.key, required this.api, required this.spec, this.existing});
  @override
  State<ResourceForm> createState() => _ResourceFormState();
}

class _ResourceFormState extends State<ResourceForm> {
  final formKey = GlobalKey<FormState>();
  final controllers = <String, TextEditingController>{};
  final flags = <String, bool>{};
  final choices = <String, String>{};
  List<Map<String, dynamic>> roles = [];
  List<Map<String, dynamic>> routes = [];
  bool saving = false;
  String? error;

  @override
  void initState() {
    super.initState();
    for (final field in widget.spec.fields) {
      final value = widget.existing?[field.key];
      if (field.kind == 'bool') flags[field.key] = value is bool ? value : true;
      else if (['platform', 'bus_status', 'route_status'].contains(field.kind)) choices[field.key] =
        '${value ?? (field.kind == 'platform' ? 'android' : 'active')}';
      else controllers[field.key] = TextEditingController(text: value == null ? (field.key == 'capacity' ? '40' : '') : '$value');
    }
    if (widget.spec.kind == 'users') _loadRoles();
    if (widget.spec.kind == 'buses') _loadRoutes();
  }

  Future<void> _loadRoles() async {
    try { final rows = await widget.api.request('/roles/assignable');
      if (mounted) setState(() => roles = (rows as List).map((e) => Map<String, dynamic>.from(e as Map)).toList()); }
    catch (_) {}
  }

  Future<void> _loadRoutes() async {
    try { final rows = await widget.api.request('/routes?limit=100');
      if (mounted) setState(() => routes = (rows as List).map((e) => Map<String, dynamic>.from(e as Map)).toList()); }
    catch (_) {}
  }

  @override
  void dispose() { for (final c in controllers.values) { c.dispose(); } super.dispose(); }

  Future<void> _save() async {
    if (!(formKey.currentState?.validate() ?? false)) return;
    setState(() { saving = true; error = null; });
    try {
      final data = <String, dynamic>{};
      for (final field in widget.spec.fields) {
        if (widget.existing == null && widget.spec.kind == 'users' && field.key == 'active') continue;
        if (widget.existing == null && widget.spec.kind == 'clients' && field.key == 'admin_email') continue;
        if (widget.existing != null && widget.spec.kind == 'users' && field.key == 'email') continue;
        if (field.kind == 'bool') data[field.key] = flags[field.key] ?? true;
        else if (['platform', 'bus_status', 'route_status'].contains(field.kind)) data[field.key] = choices[field.key];
        else {
          final value = controllers[field.key]?.text.trim() ?? '';
          if (field.kind == 'int') data[field.key] = int.parse(value);
          else if (field.kind == 'double') data[field.key] = double.parse(value);
          else data[field.key] = value.isEmpty && !field.required && field.key == 'route_id' ? null : value;
        }
      }
      if (widget.spec.kind == 'devices' && widget.existing == null) data['serial_number'] = '';
      if (widget.spec.kind == 'users' && widget.existing == null) {
        data['password'] = controllers['password']?.text ?? '';
        if (data['password'].length < 14) throw const ApiFailure(0, 'Use a temporary password of at least 14 characters.');
      }
      if (widget.spec.kind == 'clients' && widget.existing == null) throw const ApiFailure(0, 'Use the Applications approval workflow to create a company.');
      final existing = widget.existing;
      final path = existing == null ? widget.spec.path : '${widget.spec.path}/${existing['id']}';
      await widget.api.request(path, method: existing == null ? 'POST' : widget.spec.kind == 'clients' || widget.spec.kind == 'users' ? 'PATCH' : 'PUT', data: data);
      if (mounted) Navigator.pop(context, true);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }

  Widget _field(FieldSpec field) {
    if (field.kind == 'bool') return SwitchListTile(title: Text(field.label), value: flags[field.key] ?? true,
      onChanged: (value) => setState(() => flags[field.key] = value));
    if (['platform', 'bus_status', 'route_status'].contains(field.kind)) {
      final items = field.kind == 'platform' ? ['android', 'linux', 'iphone_web'] : field.kind == 'bus_status' ? ['active', 'maintenance', 'inactive'] : ['active', 'inactive'];
      return DropdownButtonFormField<String>(initialValue: choices[field.key], decoration: InputDecoration(labelText: field.label),
        items: items.map((v) => DropdownMenuItem(value: v, child: Text(label(v)))).toList(),
        onChanged: (v) => setState(() => choices[field.key] = v ?? items.first));
    }
    if (field.key == 'role_id' && roles.isNotEmpty) {
      return DropdownButtonFormField<String>(initialValue: roles.any((r) => '${r['id']}' == controllers[field.key]?.text) ? controllers[field.key]?.text : null,
        decoration: InputDecoration(labelText: field.label),
        items: roles.map((r) => DropdownMenuItem(value: '${r['id']}', child: Text('${r['name']}'))).toList(),
        onChanged: (v) => controllers[field.key]?.text = v ?? '');
    }
    if (field.key == 'route_id' && routes.isNotEmpty) {
      return DropdownButtonFormField<String>(initialValue: routes.any((r) => '${r['id']}' == controllers[field.key]?.text) ? controllers[field.key]?.text : '',
        decoration: InputDecoration(labelText: field.label),
        items: [const DropdownMenuItem(value: '', child: Text('No route')), ...routes.map((r) => DropdownMenuItem(value: '${r['id']}', child: Text('${r['name']}')))],
        onChanged: (v) => controllers[field.key]?.text = v ?? '');
    }
    return TextFormField(controller: controllers[field.key],
      enabled: !(widget.existing != null && widget.spec.kind == 'users' && field.key == 'email'),
      keyboardType: field.kind == 'int' || field.kind == 'double' ? const TextInputType.numberWithOptions(decimal: true, signed: true)
          : field.kind == 'email' ? TextInputType.emailAddress : TextInputType.text,
      decoration: InputDecoration(labelText: field.label, helperText: field.key == 'serial_number' && widget.existing == null ? 'Generated automatically' : null),
      validator: (v) {
        if (field.required && (v ?? '').trim().isEmpty) return 'Required';
        if (field.kind == 'int' && int.tryParse(v ?? '') == null) return 'Enter a whole number';
        if (field.kind == 'double' && double.tryParse(v ?? '') == null) return 'Enter a decimal number';
        if (field.kind == 'email' && !(v ?? '').contains('@')) return 'Enter a valid email';
        return null;
      });
  }

  @override
  Widget build(BuildContext context) {
    final editing = widget.existing != null;
    return Padding(padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom), child: Material(color: Colors.white,
      child: SingleChildScrollView(padding: const EdgeInsets.all(24), child: Form(key: formKey, child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
        Container(height: 5, width: 45, margin: const EdgeInsets.only(bottom: 22), decoration: BoxDecoration(color: Colors.black26, borderRadius: BorderRadius.circular(8))),
        Text(editing ? 'Edit ${widget.spec.title}' : 'Add ${widget.spec.title}', style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w800, color: ink)),
        const SizedBox(height: 6),
        const Text('Changes are saved to your company workspace.', style: TextStyle(color: Colors.black54)),
        const SizedBox(height: 20),
        ...widget.spec.fields.where((f) => !(editing && widget.spec.kind == 'users' && f.key == 'email')).map((f) => Padding(padding: const EdgeInsets.only(bottom: 14), child: _field(f))),
        if (widget.spec.kind == 'users' && !editing) Padding(padding: const EdgeInsets.only(bottom: 14), child: TextFormField(
          controller: controllers.putIfAbsent('password', TextEditingController.new), obscureText: true,
          decoration: const InputDecoration(labelText: 'Temporary password (14+ characters)'),
          validator: (v) => (v ?? '').length < 14 ? 'Use at least 14 characters' : null)),
        if (error != null) Padding(padding: const EdgeInsets.only(bottom: 12), child: Text(error!, style: const TextStyle(color: Colors.red))),
        Row(children: [
          OutlinedButton(onPressed: saving ? null : () => Navigator.pop(context, false), child: const Text('Cancel')),
          const SizedBox(width: 10),
          FilledButton(onPressed: saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save changes')),
        ]),
      ]))),
    ));
  }
}

class ReadOnlyPage extends StatefulWidget {
  final SmartBusApi api;
  final String title, path, page;
  const ReadOnlyPage({super.key, required this.api, required this.title, required this.path, required this.page});
  @override
  State<ReadOnlyPage> createState() => _ReadOnlyPageState();
}

class _ReadOnlyPageState extends State<ReadOnlyPage> {
  List<Map<String, dynamic>> rows = [];
  String? error;
  bool loading = true;
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try { final result = await widget.api.request(widget.path);
      if (mounted) setState(() => rows = (result as List).map((e) => Map<String, dynamic>.from(e as Map)).toList()); }
    catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => loading = false); }
  }
  Future<void> _review(Map<String, dynamic> row, bool approve) async {
    final confirmed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: Text(approve ? 'Approve company application?' : 'Reject company application?'),
      content: Text(approve
          ? 'This will start provisioning a separate company database for ${row['company_name']}. The applicant will receive an email.'
          : '${row['company_name']} will be notified that the application was declined.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(approve ? 'Approve' : 'Reject'))]));
    if (confirmed != true) return;
    try {
      await widget.api.request('/applications/${row['id']}/${approve ? 'approve' : 'reject'}', method: 'POST');
      _load();
    } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
  }
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(22), children: [
    Row(children: [Expanded(child: Text(widget.title, style: const TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: ink))),
      IconButton(onPressed: _load, icon: const Icon(Icons.refresh))]),
    const SizedBox(height: 16),
    if (loading) const LinearProgressIndicator(),
    if (error != null) ErrorCard(error!, onRetry: _load),
    if (!loading && error == null && rows.isEmpty) const Card(child: Padding(padding: EdgeInsets.all(30), child: Text('No records yet.'))),
    ...rows.map((row) => Card(child: Padding(padding: const EdgeInsets.all(17), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(valueText(row['company_name'] ?? row['name'] ?? row['action'] ?? row['route_name'] ?? row['id']), style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
      const SizedBox(height: 8),
      ...row.entries.where((e) => !['id', 'company_name', 'name'].contains(e.key) && e.value != null).take(8).map((e) => Padding(padding: const EdgeInsets.only(bottom: 3), child: Text('${label(e.key)}: ${valueText(e.value)}', style: const TextStyle(fontSize: 12, color: Colors.black54)))),
      if (widget.page == 'applications' && row['status'] == 'pending' && widget.api.can('clients.write')) Wrap(spacing: 8, children: [
        FilledButton(onPressed: () => _review(row, true), child: const Text('Approve')),
        OutlinedButton(onPressed: () => _review(row, false), child: const Text('Reject')),
      ]),
    ])))),
  ]);
}

class ObjectPage extends StatefulWidget {
  final SmartBusApi api;
  final String title, path;
  const ObjectPage({super.key, required this.api, required this.title, required this.path});
  @override
  State<ObjectPage> createState() => _ObjectPageState();
}

class _ObjectPageState extends State<ObjectPage> {
  Map<String, dynamic>? data;
  String? error;
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try { final result = await widget.api.request(widget.path);
      if (mounted) setState(() { data = Map<String, dynamic>.from(result as Map); error = null; }); }
    catch (e) { if (mounted) setState(() => error = e.toString()); }
  }
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(24), children: [
    Row(children: [Expanded(child: Text(widget.title, style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: ink))),
      IconButton(onPressed: _load, icon: const Icon(Icons.refresh))]),
    const SizedBox(height: 20),
    if (error != null) ErrorCard(error!, onRetry: _load),
    if (data == null && error == null) const Center(child: CircularProgressIndicator()),
    if (data != null) Card(child: Padding(padding: const EdgeInsets.all(22), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      ...data!.entries.map((e) => Padding(padding: const EdgeInsets.symmetric(vertical: 9), child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(width: 170, child: Text(label(e.key), style: const TextStyle(color: Colors.black54))),
        Expanded(child: SelectableText(e.value is Map || e.value is List ? '${e.value}' : valueText(e.value), style: const TextStyle(fontWeight: FontWeight.w600))),
      ]))),
    ]))),
  ]);
}

class LiveMapPage extends StatefulWidget {
  final SmartBusApi api;
  final bool platform;
  const LiveMapPage({super.key, required this.api, required this.platform});
  @override
  State<LiveMapPage> createState() => _LiveMapPageState();
}

class _LiveMapPageState extends State<LiveMapPage> {
  List<Map<String, dynamic>> locations = [];
  List<Map<String, dynamic>> stops = [];
  List<Map<String, dynamic>> routes = [];
  Map<String, dynamic>? navigation;
  Timer? refresh;
  String? error;
  String? selected;
  String? selectedStop;
  bool showStops = true;
  final map = MapController();

  @override
  void initState() { super.initState(); _load(); refresh = Timer.periodic(const Duration(seconds: 15), (_) => _load()); }
  @override
  void dispose() { refresh?.cancel(); map.dispose(); super.dispose(); }
  Future<void> _load() async {
    if (widget.platform && widget.api.workspace.isEmpty) return;
    try {
      final result = await Future.wait([widget.api.request('/fleet/locations'), widget.api.request('/fleet/map-stops?limit=500'), widget.api.request('/fleet/live-routes')]);
      if (mounted) setState(() {
        locations = (result[0] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
        stops = (result[1] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
        routes = (result[2] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
        error = null;
      });
      if (selected != null) _loadNavigation();
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
  }
  LatLng? point(Map<String, dynamic> row) {
    final lat = double.tryParse('${row['latitude']}');
    final lon = double.tryParse('${row['longitude']}');
    return lat == null || lon == null ? null : LatLng(lat, lon);
  }
  List<Map<String, dynamic>> get assignedStops {
    final route = routes.where((r) => '${r['device_id']}' == selected).firstOrNull;
    return (route?['stops'] as List? ?? []).map((e) => Map<String, dynamic>.from(e as Map)).toList();
  }
  Future<void> _loadNavigation() async {
    final bus = locations.where((r) => '${r['device_id']}' == selected).firstOrNull;
    final origin = bus == null ? null : point(bus);
    final available = assignedStops.where((r) => point(r) != null).toList();
    if (origin == null || available.isEmpty) { if (mounted) setState(() => navigation = null); return; }
    final stop = available.where((r) => '${r['id']}' == selectedStop).firstOrNull ??
      (available..sort((a, b) => const Distance().as(LengthUnit.Meter, origin, point(a)!)
        .compareTo(const Distance().as(LengthUnit.Meter, origin, point(b)!)))).first;
    final destination = point(stop)!;
    final busId = selected;
    final stopId = '${stop['id']}';
    try {
      final query = 'origin_lat=${origin.latitude}&origin_lon=${origin.longitude}&stop_lat=${destination.latitude}&stop_lon=${destination.longitude}';
      final result = Map<String, dynamic>.from(await widget.api.request('/fleet/navigation?$query'));
      if (mounted && selected == busId && (selectedStop == null || selectedStop == stopId)) {
        setState(() { navigation = {...result, 'stop_name': stop['name']}; });
      }
    } catch (e) { if (mounted && selected == busId) setState(() => navigation = {'available': false, 'reason': '$e'}); }
  }
  void _selectBus(Map<String, dynamic> bus) {
    setState(() { selected = '${bus['device_id']}'; selectedStop = null; navigation = null; });
    map.move(point(bus)!, 15);
    _loadNavigation();
  }
  @override
  Widget build(BuildContext context) {
    if (widget.platform && widget.api.workspace.isEmpty) return const PickCompany();
    final active = locations.where((r) => point(r) != null).toList();
    final current = active.where((r) => '${r['device_id']}' == selected).firstOrNull;
    final center = current == null ? active.isEmpty ? const LatLng(20.5937, 78.9629) : point(active.first)! : point(current)!;
    final markers = <Marker>[
      ...active.map((r) => Marker(point: point(r)!, width: 55, height: 55, child: Tooltip(message: '${r['registration']}', child: GestureDetector(
        onTap: () => _selectBus(r),
        child: const Icon(Icons.directions_bus_rounded, color: brand, size: 36))))),
      if (showStops) ...stops.where((r) => point(r) != null).map((r) => Marker(point: point(r)!, width: 30, height: 30,
        child: Tooltip(message: '${r['name']}', child: const Icon(Icons.location_on_rounded, color: Colors.orange, size: 26)))),
    ];
    return Column(children: [
      Container(color: Colors.white, padding: const EdgeInsets.all(12), child: Wrap(spacing: 9, crossAxisAlignment: WrapCrossAlignment.center, children: [
        Text('${active.length} buses with GPS', style: const TextStyle(fontWeight: FontWeight.w700)),
        FilterChip(label: const Text('Stops'), selected: showStops, onSelected: (v) => setState(() => showStops = v)),
        OutlinedButton.icon(onPressed: _load, icon: const Icon(Icons.refresh), label: const Text('Refresh')),
        if (current != null) Text('${current['registration']} • ${current['recorded_at'] ?? 'No time'}'),
      ])),
      if (error != null) ErrorCard(error!, onRetry: _load),
      Expanded(child: FlutterMap(mapController: map, options: MapOptions(initialCenter: center, initialZoom: active.isEmpty ? 5 : 13), children: [
        TileLayer(urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', userAgentPackageName: 'in.gauravmedia.smartbus.nativeadmin'),
        if (navigation?['available'] == true && navigation?['geometry'] is List)
          PolylineLayer(polylines: [Polyline(points: (navigation!['geometry'] as List).whereType<List>()
            .where((p) => p.length >= 2).map((p) => LatLng((p[1] as num).toDouble(), (p[0] as num).toDouble())).toList(),
            color: const Color(0xFF2563EB), strokeWidth: 6)]),
        MarkerLayer(markers: markers),
        const RichAttributionWidget(attributions: [TextSourceAttribution('© OpenStreetMap contributors')]),
      ])),
      if (selected != null) Container(color: Colors.white, padding: const EdgeInsets.all(8), child: Column(mainAxisSize: MainAxisSize.min, children: [
        if (assignedStops.isNotEmpty) SizedBox(height: 42, child: ListView(scrollDirection: Axis.horizontal,
          children: assignedStops.map((stop) => Padding(padding: const EdgeInsets.only(right: 6), child: ChoiceChip(
            label: Text('${stop['sequence'] ?? ''} ${stop['name']}'), selected: selectedStop == '${stop['id']}',
            onSelected: (_) { setState(() { selectedStop = '${stop['id']}'; navigation = null; }); _loadNavigation(); },
          ))).toList())),
        if (navigation?['available'] == true) Text('${navigation!['stop_name']} • ${((navigation!['distance_m'] as num) / 1000).toStringAsFixed(1)} km by road • ETA ${((navigation!['duration_s'] as num) / 60).round()} min'),
        if (navigation?['available'] == false) Text('${navigation!['reason'] ?? 'Road route unavailable'}', style: const TextStyle(fontSize: 12)),
      ])),
      SizedBox(height: 78, child: active.isEmpty ? const Center(child: Text('Waiting for bus GPS locations')) : ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.all(12), children: active.map((r) => Padding(padding: const EdgeInsets.only(right: 8), child: ActionChip(
        avatar: const Icon(Icons.directions_bus_rounded, size: 18), label: Text('${r['registration']}'),
        onPressed: () => _selectBus(r),
      ))).toList())),
    ]);
  }
}

class BusAssignment extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic> bus;
  const BusAssignment({super.key, required this.api, required this.bus});
  @override
  State<BusAssignment> createState() => _BusAssignmentState();
}

class _BusAssignmentState extends State<BusAssignment> {
  List<Map<String, dynamic>> drivers = [], devices = [];
  String? driver, device, error;
  bool loading = true, saving = false;
  @override
  void initState() { super.initState(); driver = widget.bus['driver_id']?.toString(); device = widget.bus['device_id']?.toString(); _load(); }
  Future<void> _load() async {
    try {
      final result = await Future.wait([widget.api.request('/fleet/drivers?limit=100'), widget.api.request('/fleet/devices?limit=100')]);
      if (mounted) setState(() {
        drivers = (result[0] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
        devices = (result[1] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
        loading = false;
      });
    } catch (e) { if (mounted) setState(() { error = e.toString(); loading = false; }); }
  }
  Future<void> _save() async {
    setState(() { saving = true; error = null; });
    try {
      await widget.api.request('/fleet/buses/${widget.bus['id']}/assignment', method: 'PUT', data: {'driver_id': driver, 'device_id': device});
      if (mounted) Navigator.pop(context, true);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) => Padding(padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom), child: Material(color: Colors.white,
    child: SingleChildScrollView(padding: const EdgeInsets.all(24), child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Text('Assign ${widget.bus['registration']}', style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w800)),
      const SizedBox(height: 8), const Text('A driver or device can belong to only one bus at a time.'),
      const SizedBox(height: 20),
      if (loading) const LinearProgressIndicator(),
      if (!loading) ...[
        DropdownButtonFormField<String>(initialValue: drivers.any((e) => '${e['id']}' == driver) ? driver : null,
          decoration: const InputDecoration(labelText: 'Driver'),
          items: [const DropdownMenuItem(value: '', child: Text('No driver')), ...drivers.map((e) => DropdownMenuItem(value: '${e['id']}', child: Text('${e['name']} • ${e['licence_number']}')))],
          onChanged: (v) => setState(() => driver = v == '' ? null : v)),
        const SizedBox(height: 14),
        DropdownButtonFormField<String>(initialValue: devices.any((e) => '${e['id']}' == device) ? device : null,
          decoration: const InputDecoration(labelText: 'Device'),
          items: [const DropdownMenuItem(value: '', child: Text('No device')), ...devices.map((e) => DropdownMenuItem(value: '${e['id']}', child: Text('${e['name']} • ${e['serial_number']}')))],
          onChanged: (v) => setState(() => device = v == '' ? null : v)),
      ],
      if (error != null) Padding(padding: const EdgeInsets.symmetric(vertical: 10), child: Text(error!, style: const TextStyle(color: Colors.red))),
      const SizedBox(height: 20),
      FilledButton(onPressed: loading || saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save assignment')),
    ])),
  ));
}

class RouteOrder extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic> route;
  const RouteOrder({super.key, required this.api, required this.route});
  @override
  State<RouteOrder> createState() => _RouteOrderState();
}

class _RouteOrderState extends State<RouteOrder> {
  List<Map<String, dynamic>> catalogue = [];
  List<String> ordered = [];
  bool loading = true, saving = false;
  String? error;
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try {
      final result = await Future.wait([
        widget.api.request('/routes/${widget.route['id']}'), widget.api.request('/stops?limit=100'),
      ]);
      final route = Map<String, dynamic>.from(result[0] as Map);
      if (mounted) setState(() {
        ordered = (route['up'] as List).map((e) => '${e['id']}').toList();
        catalogue = (result[1] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
        loading = false;
      });
    } catch (e) { if (mounted) setState(() { error = e.toString(); loading = false; }); }
  }
  Future<void> _save() async {
    setState(() { saving = true; error = null; });
    try {
      await widget.api.request('/routes/${widget.route['id']}/directions/up/stops', method: 'PUT', data: {'stop_ids': ordered});
      if (mounted) Navigator.pop(context);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) {
    final available = catalogue.where((e) => !ordered.contains('${e['id']}')).toList();
    return Material(color: Colors.white, child: Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('Route stops • ${widget.route['name']}', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
      const SizedBox(height: 8), const Text('Outbound follows this order; return uses the reverse order automatically.'),
      const SizedBox(height: 10),
      if (loading) const LinearProgressIndicator(),
      if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
      if (!loading) Expanded(child: ListView(children: [
        ...ordered.asMap().entries.map((entry) {
          final i = entry.key;
          final stop = catalogue.where((e) => '${e['id']}' == entry.value).firstOrNull;
          return ListTile(leading: CircleAvatar(child: Text('${i + 1}')), title: Text('${stop?['name'] ?? entry.value}'),
            trailing: Row(mainAxisSize: MainAxisSize.min, children: [
              IconButton(tooltip: 'Move up', onPressed: i == 0 ? null : () => setState(() { final v = ordered.removeAt(i); ordered.insert(i - 1, v); }), icon: const Icon(Icons.arrow_upward)),
              IconButton(tooltip: 'Move down', onPressed: i == ordered.length - 1 ? null : () => setState(() { final v = ordered.removeAt(i); ordered.insert(i + 1, v); }), icon: const Icon(Icons.arrow_downward)),
              IconButton(tooltip: 'Remove', onPressed: () => setState(() => ordered.removeAt(i)), icon: const Icon(Icons.close)),
            ]));
        }),
        const Divider(),
        ...available.map((stop) => ListTile(title: Text('${stop['name']}'), trailing: const Icon(Icons.add), onTap: () => setState(() => ordered.add('${stop['id']}')))),
      ])),
      const SizedBox(height: 10),
      FilledButton(onPressed: loading || saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save stop order')),
    ])));
  }
}

class RolesPage extends StatefulWidget {
  final SmartBusApi api;
  const RolesPage({super.key, required this.api});
  @override
  State<RolesPage> createState() => _RolesPageState();
}

class _RolesPageState extends State<RolesPage> {
  List<Map<String, dynamic>> roles = [];
  List<String> permissions = [];
  String? error;
  bool loading = true;
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try {
      final result = await Future.wait([widget.api.request('/roles'), widget.api.request('/permissions')]);
      if (mounted) setState(() {
        roles = (result[0] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
        permissions = (result[1] as List).map((e) => '$e').toList()..sort();
        error = null; loading = false;
      });
    } catch (e) { if (mounted) setState(() { error = e.toString(); loading = false; }); }
  }
  Future<void> _edit([Map<String, dynamic>? role]) async {
    final changed = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, useSafeArea: true,
      constraints: const BoxConstraints(maxWidth: 640),
      builder: (context) => RoleForm(api: widget.api, role: role, permissions: permissions));
    if (changed == true) _load();
  }
  Future<void> _delete(Map<String, dynamic> role) async {
    final yes = await showDialog<bool>(context: context, builder: (context) => AlertDialog(title: const Text('Delete custom role?'),
      content: Text('${role['name']} will be removed only if no users are assigned.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete'))]));
    if (yes != true) return;
    try { await widget.api.request('/roles/${role['id']}', method: 'DELETE'); _load(); }
    catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
  }
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(22), children: [
    Row(children: [const Expanded(child: Text('Roles & permissions', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: ink))),
      if (widget.api.can('roles.write')) FilledButton.icon(onPressed: () => _edit(), icon: const Icon(Icons.add), label: const Text('Custom role'))]),
    const SizedBox(height: 12),
    if (loading) const LinearProgressIndicator(),
    if (error != null) ErrorCard(error!, onRetry: _load),
    ...roles.map((role) => Card(child: ListTile(title: Text('${role['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
      subtitle: Text('${(role['permissions'] as List? ?? []).length} permissions • ${role['system'] == true ? 'Built-in' : 'Custom'}'),
      trailing: role['system'] == true || !widget.api.can('roles.write') ? const Icon(Icons.lock_outline) : Row(mainAxisSize: MainAxisSize.min, children: [
        IconButton(tooltip: 'Edit role', onPressed: () => _edit(role), icon: const Icon(Icons.edit_outlined)),
        IconButton(tooltip: 'Delete role', onPressed: () => _delete(role), icon: const Icon(Icons.delete_outline)),
      ])))),
  ]);
}

class RoleForm extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic>? role;
  final List<String> permissions;
  const RoleForm({super.key, required this.api, required this.role, required this.permissions});
  @override
  State<RoleForm> createState() => _RoleFormState();
}

class _RoleFormState extends State<RoleForm> {
  final name = TextEditingController();
  final selected = <String>{};
  bool saving = false;
  String? error;
  @override
  void initState() { super.initState(); name.text = '${widget.role?['name'] ?? ''}'; selected.addAll((widget.role?['permissions'] as List? ?? []).map((e) => '$e')); }
  @override
  void dispose() { name.dispose(); super.dispose(); }
  Future<void> _save() async {
    setState(() { saving = true; error = null; });
    try {
      if (name.text.trim().length < 2) throw const ApiFailure(0, 'Enter a role name.');
      final role = widget.role;
      await widget.api.request(role == null ? '/roles' : '/roles/${role['id']}',
        method: role == null ? 'POST' : 'PATCH', data: {'name': name.text.trim(), 'permissions': selected.toList()});
      if (mounted) Navigator.pop(context, true);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: Padding(padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(widget.role == null ? 'Create custom role' : 'Edit custom role', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
        const SizedBox(height: 14), TextField(controller: name, decoration: const InputDecoration(labelText: 'Role name')),
      ])),
      Expanded(child: ListView(children: widget.permissions.map((p) => CheckboxListTile(title: Text(label(p)), subtitle: Text(p),
        value: selected.contains(p), onChanged: (value) => setState(() { if (value == true) { selected.add(p); } else { selected.remove(p); } }))).toList())),
      if (error != null) Padding(padding: const EdgeInsets.all(10), child: Text(error!, style: const TextStyle(color: Colors.red))),
      Padding(padding: const EdgeInsets.all(20), child: FilledButton(onPressed: saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save role'))),
    ])));
}

class AnnouncementPage extends StatefulWidget {
  final SmartBusApi api;
  const AnnouncementPage({super.key, required this.api});
  @override
  State<AnnouncementPage> createState() => _AnnouncementPageState();
}
class _AnnouncementPageState extends State<AnnouncementPage> {
  final order = <String>[];
  String? error;
  bool loading = true, saving = false;
  static const names = {'en': 'English', 'hi': 'Hindi', 'mr': 'Marathi', 'gu': 'Gujarati'};
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try { final value = Map<String, dynamic>.from(await widget.api.request('/settings/announcements'));
      if (mounted) setState(() { order..clear()..addAll((value['languages'] as List).map((e) => '$e')); loading = false; error = null; }); }
    catch (e) { if (mounted) setState(() { error = e.toString(); loading = false; }); }
  }
  Future<void> _save() async {
    setState(() { saving = true; error = null; });
    try { await widget.api.request('/settings/announcements', method: 'PUT', data: {'languages': order});
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Playback order saved.'))); }
    catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(22), children: [
    const Text('Announcement languages', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: ink)),
    const SizedBox(height: 6), const Text('Devices play selected languages in this order at each approaching stop.'),
    const SizedBox(height: 16),
    if (loading) const LinearProgressIndicator(), if (error != null) ErrorCard(error!, onRetry: _load),
    ...order.asMap().entries.map((e) => Card(child: ListTile(
      leading: CircleAvatar(child: Text('${e.key + 1}')),
      title: Text(names[e.value] ?? e.value),
      trailing: Row(mainAxisSize: MainAxisSize.min, children: [
        IconButton(onPressed: e.key == 0 ? null : () => setState(() { final v = order.removeAt(e.key); order.insert(e.key - 1, v); }), icon: const Icon(Icons.arrow_upward)),
        IconButton(onPressed: e.key == order.length - 1 ? null : () => setState(() { final v = order.removeAt(e.key); order.insert(e.key + 1, v); }), icon: const Icon(Icons.arrow_downward)),
        IconButton(onPressed: order.length == 1 ? null : () => setState(() => order.removeAt(e.key)), icon: const Icon(Icons.close)),
      ])))),
    const SizedBox(height: 10),
    Wrap(spacing: 8, children: names.entries.where((e) => !order.contains(e.key)).map((e) => OutlinedButton.icon(
      onPressed: () => setState(() => order.add(e.key)), icon: const Icon(Icons.add), label: Text(e.value))).toList()),
    const SizedBox(height: 18),
    if (widget.api.can('announcements.write')) Align(alignment: Alignment.centerLeft, child: FilledButton(onPressed: loading || saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save playback order'))),
  ]);
}

class SettingsFormPage extends StatefulWidget {
  final SmartBusApi api;
  final String title, path;
  final List<String> fields;
  const SettingsFormPage({super.key, required this.api, required this.title, required this.path, required this.fields});
  @override
  State<SettingsFormPage> createState() => _SettingsFormPageState();
}
class _SettingsFormPageState extends State<SettingsFormPage> {
  final controllers = <String, TextEditingController>{};
  final flags = <String, bool>{};
  String? error;
  bool loading = true, saving = false;
  @override
  void initState() { super.initState(); _load(); }
  @override
  void dispose() { for (final c in controllers.values) { c.dispose(); } super.dispose(); }
  Future<void> _load() async {
    try {
      final result = Map<String, dynamic>.from(await widget.api.request(widget.path));
      if (mounted) setState(() {
        for (final key in widget.fields) {
          final value = result[key];
          if (value is bool || ['tls', 'email_notifications', 'trip_alerts', 'device_alerts'].contains(key)) flags[key] = value == true;
          else controllers.putIfAbsent(key, TextEditingController.new).text = key == 'password' ? '' : value == null ? '' : '$value';
        }
        loading = false; error = null;
      });
    } catch (e) { if (mounted) setState(() { loading = false; error = e.toString(); }); }
  }
  Future<void> _save() async {
    setState(() { saving = true; error = null; });
    try {
      final data = <String, dynamic>{};
      for (final key in widget.fields) {
        if (flags.containsKey(key)) data[key] = flags[key];
        else if (key == 'port') data[key] = int.parse(controllers[key]?.text ?? '0');
        else if (key == 'support_email' && (controllers[key]?.text.trim().isEmpty ?? true)) data[key] = null;
        else data[key] = controllers[key]?.text.trim() ?? '';
      }
      await widget.api.request(widget.path, method: 'PUT', data: data);
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Settings saved.')));
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(22), children: [
    Text(widget.title, style: const TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: ink)),
    const SizedBox(height: 16),
    if (loading) const LinearProgressIndicator(),
    if (error != null) ErrorCard(error!, onRetry: _load),
    if (!loading) Card(child: Padding(padding: const EdgeInsets.all(22), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      ...widget.fields.map((key) => Padding(padding: const EdgeInsets.only(bottom: 15), child: flags.containsKey(key)
        ? SwitchListTile(title: Text(label(key)), value: flags[key]!, onChanged: (v) => setState(() => flags[key] = v))
        : TextField(controller: controllers[key], obscureText: key == 'password',
            keyboardType: key == 'port' ? TextInputType.number : TextInputType.text,
            decoration: InputDecoration(labelText: label(key), helperText: key == 'password' && widget.path.contains('smtp') ? 'Leave blank to keep current password' : null)))),
      Wrap(spacing: 8, children: [
        FilledButton(onPressed: saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save settings')),
        if (widget.path == '/settings/smtp') OutlinedButton.icon(onPressed: saving ? null : () async {
          try { await widget.api.request('/settings/smtp/test', method: 'POST');
            if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Test email queued.'))); }
          catch (e) { if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
        }, icon: const Icon(Icons.send), label: const Text('Send test email')),
      ]),
    ]))),
  ]);
}

class CompanyManage extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic> company;
  const CompanyManage({super.key, required this.api, required this.company});
  @override
  State<CompanyManage> createState() => _CompanyManageState();
}
class _CompanyManageState extends State<CompanyManage> {
  late final name = TextEditingController(text: '${widget.company['name']}');
  late final email = TextEditingController(text: '${widget.company['admin_email']}');
  late final plan = TextEditingController(text: '${widget.company['plan'] ?? 'Enterprise'}');
  late final seats = TextEditingController(text: '${widget.company['max_users'] ?? 50}');
  late final expiry = TextEditingController(text: '${widget.company['licence_expires_at'] ?? ''}'.split('T').first);
  String? error;
  bool saving = false;
  List<Map<String, dynamic>> admins = [];
  @override
  void initState() { super.initState(); _loadAdmins(); }
  @override
  void dispose() { name.dispose(); email.dispose(); plan.dispose(); seats.dispose(); expiry.dispose(); super.dispose(); }
  Future<void> _loadAdmins() async {
    try { final result = await widget.api.request('/clients/${widget.company['id']}/admins');
      if (mounted) setState(() => admins = (result as List).map((e) => Map<String, dynamic>.from(e as Map)).toList()); }
    catch (_) {}
  }
  Future<void> _act(String action, {String? adminId}) async {
    if (action == 'status') {
      final suspending = widget.company['status'] == 'active';
      final confirmed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
        title: Text(suspending ? 'Suspend company?' : 'Reactivate company?'),
        content: Text(suspending
            ? 'Suspending ${widget.company['name']} will stop all user and device sessions. Users will need to sign in again after reactivation.'
            : '${widget.company['name']} will regain access if its licence is valid.'),
        actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(suspending ? 'Suspend' : 'Reactivate'))]));
      if (confirmed != true) return;
    }
    setState(() { saving = true; error = null; });
    try {
      final id = widget.company['id'];
      if (action == 'details') await widget.api.request('/clients/$id', method: 'PATCH', data: {'name': name.text.trim(), 'admin_email': email.text.trim()});
      if (action == 'licence') await widget.api.request('/clients/$id/licence', method: 'PUT', data: {'plan': plan.text.trim(), 'expires_at': '${expiry.text.trim()}T23:59:59Z', 'max_users': int.parse(seats.text)});
      if (action == 'status') await widget.api.request('/clients/$id/status', method: 'PATCH', data: {'status': widget.company['status'] == 'active' ? 'suspended' : 'active'});
      if (action == 'reset') await widget.api.request('/clients/$id/admins/$adminId/reset', method: 'POST');
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(action == 'reset' ? 'Password reset email queued.' : 'Company updated.')));
      if (action != 'reset' && mounted) Navigator.pop(context, true);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: SingleChildScrollView(padding: const EdgeInsets.all(22), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Text('Manage ${widget.company['name']}', style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w800)),
    const SizedBox(height: 18),
    TextField(controller: name, decoration: const InputDecoration(labelText: 'Company name')),
    const SizedBox(height: 12),
    TextField(controller: email, decoration: const InputDecoration(labelText: 'Admin email')),
    const SizedBox(height: 10),
    OutlinedButton(onPressed: saving ? null : () => _act('details'), child: const Text('Save company details')),
    const Divider(height: 30),
    const Text('Subscription', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
    const SizedBox(height: 12),
    TextField(controller: plan, decoration: const InputDecoration(labelText: 'Plan')),
    const SizedBox(height: 12),
    TextField(controller: seats, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Maximum users')),
    const SizedBox(height: 12),
    TextField(controller: expiry, decoration: const InputDecoration(labelText: 'Expiry (YYYY-MM-DD)')),
    const SizedBox(height: 10),
    OutlinedButton(onPressed: saving ? null : () => _act('licence'), child: const Text('Save licence')),
    const Divider(height: 30),
    Text('Status: ${widget.company['status']}'),
    TextButton.icon(onPressed: saving ? null : () => _act('status'), icon: const Icon(Icons.power_settings_new),
      label: Text(widget.company['status'] == 'active' ? 'Suspend company' : 'Reactivate company')),
    if (admins.isNotEmpty) ...[
      const Divider(height: 30), const Text('Client administrators', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
      ...admins.map((admin) => ListTile(title: Text('${admin['name'] ?? admin['email']}'), subtitle: Text('${admin['email']}'),
        trailing: IconButton(tooltip: 'Email password reset', onPressed: saving ? null : () => _act('reset', adminId: '${admin['id']}'), icon: const Icon(Icons.lock_reset)))),
    ],
    if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
  ])));
}

class ClientLicencePage extends StatefulWidget {
  final SmartBusApi api;
  const ClientLicencePage({super.key, required this.api});
  @override
  State<ClientLicencePage> createState() => _ClientLicencePageState();
}

class _ClientLicencePageState extends State<ClientLicencePage> {
  Map<String, dynamic>? licence;
  String? error;
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try {
      final value = await widget.api.request('/licence');
      if (mounted) setState(() { licence = Map<String, dynamic>.from(value as Map); error = null; });
    } catch (e) { if (mounted) setState(() => error = '$e'); }
  }
  @override
  Widget build(BuildContext context) {
    final data = licence;
    return ListView(padding: const EdgeInsets.all(22), children: [
      Row(children: [const Expanded(child: Text('Company licence', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800))),
        IconButton(tooltip: 'Refresh licence', onPressed: _load, icon: const Icon(Icons.refresh))]),
      const SizedBox(height: 7),
      const Text('Your current plan, account capacity and renewal date.'),
      if (error != null) ErrorCard(error!, onRetry: _load),
      if (data == null && error == null) const LinearProgressIndicator(),
      if (data != null) ...[
        const SizedBox(height: 18),
        Wrap(spacing: 12, runSpacing: 12, children: [
          StatCard('Plan', '${data['plan'] ?? '—'}', Icons.workspace_premium_rounded),
          StatCard('Active users', '${data['active_users'] ?? 0}', Icons.group_rounded),
          StatCard('Available seats', '${data['available_seats'] ?? 0}', Icons.event_seat_rounded),
          StatCard('Days remaining', '${data['days_remaining'] ?? 0}', Icons.today_rounded),
        ]),
        const SizedBox(height: 18),
        Card(child: Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(data['valid'] == true ? 'Licence active' : 'Licence needs attention',
            style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800,
              color: data['valid'] == true ? brand : Colors.deepOrange)),
          const SizedBox(height: 12),
          Text('Maximum users: ${data['max_users'] ?? '—'}'),
          Text('Status: ${data['status'] ?? '—'}'),
          Text('Expires: ${'${data['licence_expires_at'] ?? '—'}'.split('T').first}'),
          const SizedBox(height: 10),
          const Text('Contact your platform administrator to change the plan or renewal date.',
            style: TextStyle(color: Colors.black54)),
        ]))),
      ],
    ]);
  }
}

class LicencePortfolioPage extends StatefulWidget {
  final SmartBusApi api;
  const LicencePortfolioPage({super.key, required this.api});
  @override
  State<LicencePortfolioPage> createState() => _LicencePortfolioPageState();
}

class _LicencePortfolioPageState extends State<LicencePortfolioPage> {
  Map<String, dynamic> summary = {};
  List<Map<String, dynamic>> companies = [];
  final search = TextEditingController();
  String filter = 'All';
  bool loading = true;
  String? error;
  @override
  void initState() { super.initState(); _load(); }
  @override
  void dispose() { search.dispose(); super.dispose(); }
  String statusOf(Map<String, dynamic> company) {
    if (company['status'] == 'suspended') return 'Suspended';
    if (company['status'] != 'active') return 'Pending';
    final expiry = DateTime.tryParse('${company['licence_expires_at'] ?? ''}')?.toLocal();
    if (expiry == null || !expiry.isAfter(DateTime.now())) return 'Expired';
    if (expiry.isBefore(DateTime.now().add(const Duration(days: 30)))) return 'Expiring';
    return 'Valid';
  }
  Future<void> _load() async {
    setState(() { loading = true; error = null; });
    try {
      final values = await Future.wait([widget.api.request('/licence'), widget.api.request('/licence/clients')]);
      if (mounted) setState(() {
        summary = Map<String, dynamic>.from(values[0] as Map);
        companies = (values[1] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
      });
    } catch (e) { if (mounted) setState(() => error = '$e'); }
    finally { if (mounted) setState(() => loading = false); }
  }
  Future<void> _manage(Map<String, dynamic> company) async {
    final changed = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, useSafeArea: true,
      constraints: const BoxConstraints(maxWidth: 650),
      builder: (context) => LicenceEdit(api: widget.api, company: company));
    if (changed == true) _load();
  }
  @override
  Widget build(BuildContext context) {
    final portfolio = Map<String, dynamic>.from(summary['portfolio'] as Map? ?? {});
    final visible = companies.where((c) {
      final matches = '${c['name']} ${c['code']} ${c['plan']}'.toLowerCase().contains(search.text.trim().toLowerCase());
      return matches && (filter == 'All' || statusOf(c) == filter);
    }).toList();
    return ListView(padding: const EdgeInsets.all(22), children: [
      Row(children: [const Expanded(child: Text('Company licences', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800))),
        IconButton(tooltip: 'Refresh licences', onPressed: _load, icon: const Icon(Icons.refresh))]),
      const SizedBox(height: 8), const Text('Subscription status and seat limits for every company.'),
      if (loading) const LinearProgressIndicator(),
      if (error != null) ErrorCard(error!, onRetry: _load),
      const SizedBox(height: 15),
      Wrap(spacing: 10, runSpacing: 10, children: [
        StatCard('Companies', '${portfolio['total'] ?? 0}', Icons.business_rounded),
        StatCard('Valid', '${portfolio['valid'] ?? 0}', Icons.verified_user_rounded),
        StatCard('Expiring soon', '${portfolio['expiring'] ?? 0}', Icons.schedule_rounded),
        StatCard('Expired', '${portfolio['expired'] ?? 0}', Icons.warning_amber_rounded),
      ]),
      const SizedBox(height: 12),
      Wrap(spacing: 8, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
        SizedBox(width: 280, child: TextField(controller: search, onChanged: (_) => setState(() {}),
          decoration: const InputDecoration(prefixIcon: Icon(Icons.search), labelText: 'Search company, code or plan'))),
        ...['All', 'Valid', 'Expiring', 'Expired', 'Suspended', 'Pending'].map((s) => ChoiceChip(
          label: Text(s), selected: filter == s, onSelected: (_) => setState(() => filter = s))),
      ]),
      const SizedBox(height: 10),
      Text('${visible.length} of ${companies.length} companies', style: const TextStyle(color: Colors.black54)),
      const SizedBox(height: 8),
      ...visible.map((company) => Card(child: ListTile(
        title: Text('${company['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
        subtitle: Text('${company['code']} • ${company['plan'] ?? '—'} • ${company['max_users'] ?? '—'} seats\nExpires ${'${company['licence_expires_at'] ?? '—'}'.split('T').first}'),
        isThreeLine: true,
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          Chip(label: Text(statusOf(company))),
          if (widget.api.can('clients.write')) IconButton(tooltip: 'Manage licence',
            onPressed: () => _manage(company), icon: const Icon(Icons.edit_outlined)),
        ]),
      ))),
      if (!loading && visible.isEmpty && error == null) const Card(child: Padding(padding: EdgeInsets.all(24), child: Text('No matching companies.'))),
    ]);
  }
}

class LicenceEdit extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic> company;
  const LicenceEdit({super.key, required this.api, required this.company});
  @override
  State<LicenceEdit> createState() => _LicenceEditState();
}

class _LicenceEditState extends State<LicenceEdit> {
  late final plan = TextEditingController(text: '${widget.company['plan'] ?? 'Enterprise'}');
  late final seats = TextEditingController(text: '${widget.company['max_users'] ?? 50}');
  late final expiry = TextEditingController(text: '${widget.company['licence_expires_at'] ?? ''}'.split('T').first);
  bool saving = false;
  String? error;
  @override
  void dispose() { plan.dispose(); seats.dispose(); expiry.dispose(); super.dispose(); }
  Future<void> _save() async {
    setState(() { saving = true; error = null; });
    try {
      final date = DateTime.tryParse(expiry.text.trim());
      final count = int.tryParse(seats.text.trim());
      if (date == null || count == null || count < 1 || plan.text.trim().length < 2) {
        throw const ApiFailure(0, 'Enter a plan, valid expiry date and at least one seat.');
      }
      await widget.api.request('/clients/${widget.company['id']}/licence', method: 'PUT', data: {
        'plan': plan.text.trim(), 'max_users': count,
        'expires_at': '${expiry.text.trim()}T23:59:59Z',
      });
      if (mounted) Navigator.pop(context, true);
    } catch (e) { if (mounted) setState(() => error = '$e'); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: SingleChildScrollView(
    padding: EdgeInsets.fromLTRB(22, 22, 22, 22 + MediaQuery.viewInsetsOf(context).bottom),
    child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Text('Licence • ${widget.company['name']}', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
      const SizedBox(height: 18),
      TextField(controller: plan, decoration: const InputDecoration(labelText: 'Plan')),
      const SizedBox(height: 12),
      TextField(controller: seats, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Maximum users')),
      const SizedBox(height: 12),
      TextField(controller: expiry, decoration: const InputDecoration(labelText: 'Expiry (YYYY-MM-DD)')),
      const SizedBox(height: 15),
      if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
      FilledButton(onPressed: saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save licence')),
    ]),
  ));
}

class RouteVersions extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic> route;
  const RouteVersions({super.key, required this.api, required this.route});
  @override
  State<RouteVersions> createState() => _RouteVersionsState();
}

class _RouteVersionsState extends State<RouteVersions> {
  List<Map<String, dynamic>> rows = [];
  bool busy = true;
  String? error;
  String get path => '/routes/${widget.route['id']}/versions';
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try {
      final value = await widget.api.request(path);
      if (mounted) setState(() { rows = (value as List).map((e) => Map<String, dynamic>.from(e as Map)).toList(); busy = false; error = null; });
    } catch (e) { if (mounted) setState(() { busy = false; error = '$e'; }); }
  }
  Future<void> _new() async {
    final confirmed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: const Text('Create route version?'),
      content: const Text('The current stop order and route shape will be copied into a new active version. Connected devices will sync the updated version.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Create version'))]));
    if (confirmed != true) return;
    setState(() { busy = true; error = null; });
    try { await widget.api.request(path, method: 'POST'); await _load(); }
    catch (e) { if (mounted) setState(() { busy = false; error = '$e'; }); }
  }
  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: SizedBox(
    height: MediaQuery.sizeOf(context).height * .8,
    child: Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('Route versions • ${widget.route['name']}', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
      const SizedBox(height: 8),
      if (widget.api.can('routes.write')) FilledButton.icon(onPressed: busy ? null : _new,
        icon: const Icon(Icons.add), label: const Text('Create new version')),
      if (busy) const LinearProgressIndicator(),
      if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
      Expanded(child: ListView(children: rows.map((row) => Card(child: ListTile(
        leading: const Icon(Icons.route), title: Text('Version ${row['version']}'),
        subtitle: Text('Created ${row['created_at'] ?? '—'}'),
        trailing: row['active'] == true ? const Chip(label: Text('Active')) : null,
      ))).toList())),
    ])),
  ));
}

class DownloadsPage extends StatefulWidget {
  final SmartBusApi api;
  final bool platform;
  const DownloadsPage({super.key, required this.api, required this.platform});
  @override
  State<DownloadsPage> createState() => _DownloadsPageState();
}
class _DownloadsPageState extends State<DownloadsPage> {
  Map<String, dynamic> releases = {};
  String? error;
  String? notice;
  bool loading = true;
  bool sending = false;
  final recipient = TextEditingController();
  final search = TextEditingController();
  String category = 'All';
  @override
  void dispose() { recipient.dispose(); search.dispose(); super.dispose(); }
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try { final value = Map<String, dynamic>.from(await widget.api.request('/deployment'));
      if (mounted) setState(() { releases = value; loading = false; error = null; }); }
    catch (e) { if (mounted) setState(() { error = e.toString(); loading = false; }); }
  }
  Future<void> _send() async {
    final email = recipient.text.trim();
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(email)) {
      setState(() => error = 'Enter a valid recipient email.'); return;
    }
    setState(() { sending = true; error = null; notice = null; });
    try {
      await widget.api.request('/deployment/email', method: 'POST', data: {'recipient': email});
      if (mounted) setState(() => notice = 'Installation email queued for $email.');
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => sending = false); }
  }
  @override
  Widget build(BuildContext context) {
    final entries = <MapEntry<String, dynamic>>[];
    for (final key in ['android', 'linux', 'admin_client', 'admin_linux_client',
      if (widget.platform) 'admin_platform', if (widget.platform) 'admin_linux_platform']) {
      final value = releases[key];
      final group = key == 'android' || key == 'linux' ? 'Bus devices' : 'Dashboards';
      if (value is Map && (category == 'All' || category == group) &&
          '$key ${value['version'] ?? ''}'.toLowerCase().contains(search.text.trim().toLowerCase())) {
        entries.add(MapEntry(key, value));
      }
    }
    return ListView(padding: const EdgeInsets.all(22), children: [
      const Text('Downloads', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800, color: ink)),
      const SizedBox(height: 6), const Text('Published installers and verified release details.'),
      const SizedBox(height: 20),
      Wrap(spacing: 12, runSpacing: 12, crossAxisAlignment: WrapCrossAlignment.center, children: [
        SizedBox(width: 290, child: TextField(controller: search, onChanged: (_) => setState(() {}), decoration: const InputDecoration(prefixIcon: Icon(Icons.search), labelText: 'Search apps or versions'))),
        DropdownButton<String>(value: category, items: ['All', 'Bus devices', 'Dashboards'].map((v) => DropdownMenuItem(value: v, child: Text(v))).toList(), onChanged: (v) => setState(() => category = v ?? 'All')),
        IconButton(tooltip: 'Refresh', onPressed: _load, icon: const Icon(Icons.refresh)),
        OutlinedButton.icon(onPressed: () => checkForDesktopUpdate(context, widget.api, widget.platform, showUpToDate: true),
          icon: const Icon(Icons.system_update_alt), label: const Text('Check for updates')),
      ]),
      const SizedBox(height: 14),
      if (widget.api.can('settings.write')) Card(child: Padding(padding: const EdgeInsets.all(16), child: Wrap(spacing: 12, runSpacing: 12, crossAxisAlignment: WrapCrossAlignment.center, children: [
        const Text('Email installation links to an approved user'),
        SizedBox(width: 260, child: TextField(controller: recipient, keyboardType: TextInputType.emailAddress, decoration: const InputDecoration(labelText: 'Recipient email'))),
        FilledButton.icon(onPressed: sending ? null : _send, icon: const Icon(Icons.send_outlined), label: Text(sending ? 'Sending…' : 'Send links')),
      ]))),
      if (notice != null) Text(notice!, style: const TextStyle(color: brand)),
      if (loading) const LinearProgressIndicator(),
      if (error != null) ErrorCard(error!, onRetry: _load),
      if (!loading && entries.isEmpty) const Card(child: Padding(padding: EdgeInsets.all(22), child: Text('No installers are published yet.'))),
      ...entries.map((entry) => Card(child: Padding(padding: const EdgeInsets.all(18), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [Icon(entry.key.contains('linux') ? Icons.desktop_windows_rounded : Icons.smartphone_rounded, color: brand),
          const SizedBox(width: 10), Text(label(entry.key), style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700))]),
        const SizedBox(height: 10),
        Text('Version: ${entry.value['version'] ?? '—'}'),
        Text('Action: ${entry.value['action'] ?? 'update'}'),
        const SizedBox(height: 8),
        SelectableText('${entry.value['url'] ?? ''}', style: const TextStyle(color: brand)),
        const SizedBox(height: 8),
        SelectableText('SHA-256: ${entry.value['sha256'] ?? '—'}', style: const TextStyle(fontSize: 11, color: Colors.black54)),
      ])))),
    ]);
  }
}

class RouteTimetable extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic> route;
  const RouteTimetable({super.key, required this.api, required this.route});
  @override
  State<RouteTimetable> createState() => _RouteTimetableState();
}
class _RouteTimetableState extends State<RouteTimetable> {
  List<Map<String, dynamic>> services = [];
  bool loading = true;
  String? error;
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try { final value = await widget.api.request('/routes/${widget.route['id']}/services');
      if (mounted) setState(() { services = (value as List).map((e) => Map<String, dynamic>.from(e as Map)).toList(); loading = false; error = null; }); }
    catch (e) { if (mounted) setState(() { loading = false; error = e.toString(); }); }
  }
  Future<void> _edit([Map<String, dynamic>? row]) async {
    final changed = await showModalBottomSheet<bool>(context: context, isScrollControlled: true, useSafeArea: true,
      constraints: const BoxConstraints(maxWidth: 550), builder: (context) => ServiceForm(api: widget.api, routeId: '${widget.route['id']}', existing: row));
    if (changed == true) _load();
  }
  Future<void> _delete(Map<String, dynamic> row) async {
    final confirmed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(title: const Text('Delete service time?'),
      content: Text('${row['label']} ${row['departure_from']} will be removed.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete'))]));
    if (confirmed != true) return;
    try { await widget.api.request('/routes/${widget.route['id']}/services/${row['id']}', method: 'DELETE'); _load(); }
    catch (e) { if (mounted) setState(() => error = e.toString()); }
  }
  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: SizedBox(height: MediaQuery.sizeOf(context).height * .86,
    child: Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('Timetable • ${widget.route['name']}', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
      const SizedBox(height: 5), const Text('First, General, Second and Night shift times can be configured per route.'),
      const SizedBox(height: 14),
      FilledButton.icon(onPressed: () => _edit(), icon: const Icon(Icons.add), label: const Text('Add service time')),
      if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
      if (loading) const LinearProgressIndicator(),
      Expanded(child: ListView(children: services.map((row) => Card(child: ListTile(
        title: Text('${row['label'] ?? 'Service'} • ${row['direction'] ?? ''}'),
        subtitle: Text('Departure ${row['departure_from']} – ${row['departure_to'] ?? '—'}  •  Arrival ${row['arrival_by'] ?? '—'}'),
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          IconButton(onPressed: () => _edit(row), icon: const Icon(Icons.edit_outlined)),
          IconButton(onPressed: () => _delete(row), icon: const Icon(Icons.delete_outline)),
        ]),
      ))).toList())),
    ]))));
}

class ServiceForm extends StatefulWidget {
  final SmartBusApi api;
  final String routeId;
  final Map<String, dynamic>? existing;
  const ServiceForm({super.key, required this.api, required this.routeId, this.existing});
  @override
  State<ServiceForm> createState() => _ServiceFormState();
}
class _ServiceFormState extends State<ServiceForm> {
  late final title = TextEditingController(text: '${widget.existing?['label'] ?? ''}');
  late final departure = TextEditingController(text: '${widget.existing?['departure_from'] ?? ''}'.substring(0, ('${widget.existing?['departure_from'] ?? ''}'.length >= 5 ? 5 : 0)));
  late final until = TextEditingController(text: '${widget.existing?['departure_to'] ?? ''}'.substring(0, ('${widget.existing?['departure_to'] ?? ''}'.length >= 5 ? 5 : 0)));
  late final arrival = TextEditingController(text: '${widget.existing?['arrival_by'] ?? ''}'.substring(0, ('${widget.existing?['arrival_by'] ?? ''}'.length >= 5 ? 5 : 0)));
  late String direction = '${widget.existing?['direction'] ?? 'up'}';
  late Set<int> days = (widget.existing?['days'] as List? ?? [0,1,2,3,4,5,6]).map((e) => int.parse('$e')).toSet();
  late bool active = widget.existing?['active'] != false;
  String? error;
  bool saving = false;
  @override
  void dispose() { title.dispose(); departure.dispose(); until.dispose(); arrival.dispose(); super.dispose(); }
  Future<void> _save() async {
    setState(() { saving = true; error = null; });
    try {
      if (!RegExp(r'^\d{2}:\d{2}$').hasMatch(departure.text) || days.isEmpty) throw const ApiFailure(0, 'Enter a departure time and at least one day.');
      final data = {'label': title.text.trim(), 'direction': direction, 'departure_from': departure.text.trim(),
        'departure_to': until.text.trim().isEmpty ? null : until.text.trim(),
        'arrival_by': arrival.text.trim().isEmpty ? null : arrival.text.trim(),
        'days': days.toList()..sort(), 'active': active};
      final path = '/routes/${widget.routeId}/services${widget.existing == null ? '' : '/${widget.existing!['id']}'}';
      await widget.api.request(path, method: widget.existing == null ? 'POST' : 'PUT', data: data);
      if (mounted) Navigator.pop(context, true);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: SingleChildScrollView(padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(widget.existing == null ? 'Add service time' : 'Edit service time', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
      const SizedBox(height: 16),
      TextField(controller: title, decoration: const InputDecoration(labelText: 'Shift label (e.g. General shift)')),
      const SizedBox(height: 12),
      DropdownButtonFormField<String>(initialValue: direction, decoration: const InputDecoration(labelText: 'Direction'),
        items: const [DropdownMenuItem(value: 'up', child: Text('Outbound')), DropdownMenuItem(value: 'down', child: Text('Return'))],
        onChanged: (v) => setState(() => direction = v ?? 'up')),
      const SizedBox(height: 12),
      TextField(controller: departure, decoration: const InputDecoration(labelText: 'Departure from (HH:MM)')),
      const SizedBox(height: 12),
      TextField(controller: until, decoration: const InputDecoration(labelText: 'Departure window ends (optional)')),
      const SizedBox(height: 12),
      TextField(controller: arrival, decoration: const InputDecoration(labelText: 'Arrival by (optional)')),
      const SizedBox(height: 14),
      const Text('Service days', style: TextStyle(fontWeight: FontWeight.w700)),
      Wrap(spacing: 6, children: ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].asMap().entries.map((e) => FilterChip(label: Text(e.value),
        selected: days.contains(e.key), onSelected: (v) => setState(() { if (v) { days.add(e.key); } else { days.remove(e.key); } }))).toList()),
      SwitchListTile(title: const Text('Active'), value: active, onChanged: (v) => setState(() => active = v)),
      if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
      const SizedBox(height: 12), FilledButton(onPressed: saving ? null : _save, child: Text(saving ? 'Saving…' : 'Save service time')),
    ])));
}

class NotificationsPage extends StatelessWidget {
  final SmartBusApi api;
  const NotificationsPage({super.key, required this.api});
  @override
  Widget build(BuildContext context) {
    final canEvents = api.can('notifications.read') && (api.mode != 'platform' || api.workspace.isNotEmpty);
    return DefaultTabController(length: canEvents ? 2 : 1, child: Column(children: [
      TabBar(tabs: [const Tab(text: 'Preferences', icon: Icon(Icons.tune)), if (canEvents) const Tab(text: 'Device events', icon: Icon(Icons.notifications_active))]),
      Expanded(child: TabBarView(children: [
        SettingsFormPage(api: api, title: 'Notification preferences', path: '/notifications/preferences',
          fields: const ['email_notifications', 'trip_alerts', 'device_alerts']),
        if (canEvents) ReadOnlyPage(api: api, title: 'Device alerts', path: '/notifications/events?limit=100', page: 'notifications-events'),
      ])),
    ]));
  }
}

class SessionsPage extends StatefulWidget {
  final SmartBusApi api;
  const SessionsPage({super.key, required this.api});
  @override
  State<SessionsPage> createState() => _SessionsPageState();
}
class _SessionsPageState extends State<SessionsPage> {
  List<Map<String, dynamic>> sessions = [];
  bool busy = true;
  String? error;
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try { final value = await widget.api.request('/sessions');
      if (mounted) setState(() { sessions = (value as List).map((e) => Map<String, dynamic>.from(e as Map)).toList(); busy = false; error = null; }); }
    catch (e) { if (mounted) setState(() { error = e.toString(); busy = false; }); }
  }
  Future<void> _revoke() async {
    setState(() { busy = true; error = null; });
    try { await widget.api.request('/sessions/revoke-others', method: 'POST'); _load(); }
    catch (e) { if (mounted) setState(() { error = e.toString(); busy = false; }); }
  }
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(22), children: [
    const Text('Active sessions', style: TextStyle(fontSize: 25, fontWeight: FontWeight.w800)),
    const SizedBox(height: 7), const Text('Review your sign-ins and revoke all other sessions.'),
    const SizedBox(height: 15),
    OutlinedButton.icon(onPressed: busy ? null : _revoke, icon: const Icon(Icons.logout), label: const Text('Sign out other sessions')),
    const SizedBox(height: 12),
    if (busy) const LinearProgressIndicator(),
    if (error != null) ErrorCard(error!, onRetry: _load),
    ...sessions.map((row) => Card(child: ListTile(leading: Icon(row['current'] == true ? Icons.verified_user : Icons.devices),
      title: Text(row['current'] == true ? 'This device' : 'Another session'),
      subtitle: Text('Created: ${row['created_at']}\nExpires: ${row['expires_at']}')))),
  ]);
}

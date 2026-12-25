import 'dart:async';
import 'package:flutter/material.dart';
import 'api.dart';
import 'desktop_updates.dart';
import 'screens.dart';

export 'api.dart';

enum ConsoleMode { client, platform }

void runSmartBusConsole(ConsoleMode mode) {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(SmartBusConsole(mode: mode));
}

const brand = Color(0xFF087C69);
const ink = Color(0xFF132B35);
const pageBg = Color(0xFFF5F8F7);

class AdminBrandMark extends StatelessWidget {
  final bool platform;
  final double size;
  const AdminBrandMark({super.key, required this.platform, this.size = 48});
  @override
  Widget build(BuildContext context) => Semantics(label: platform ? 'GM SmartBus Super Admin' : 'GM SmartBus Client Admin',
    child: SizedBox(width: size, height: size, child: Stack(children: [
      Container(width: size, height: size, decoration: BoxDecoration(
        gradient: LinearGradient(colors: platform
          ? const [Color(0xFF183A57), Color(0xFF0B2035)]
          : const [Color(0xFF087C69), Color(0xFF064638)]),
        borderRadius: BorderRadius.circular(size * .25)),
        child: Icon(Icons.directions_bus_rounded, color: Colors.white, size: size * .56)),
      Positioned(right: 1, bottom: 1, child: Container(width: size * .32, height: size * .32,
        decoration: BoxDecoration(color: platform ? const Color(0xFFD9A837) : const Color(0xFF19A788),
          shape: BoxShape.circle, border: Border.all(color: Colors.white, width: 2)),
        child: Icon(platform ? Icons.security_rounded : Icons.location_on_rounded,
          color: Colors.white, size: size * .19))),
    ])));
}

class SmartBusConsole extends StatefulWidget {
  final ConsoleMode mode;
  const SmartBusConsole({super.key, required this.mode});
  @override
  State<SmartBusConsole> createState() => _SmartBusConsoleState();
}

class _SmartBusConsoleState extends State<SmartBusConsole> {
  late final SmartBusApi api = SmartBusApi(widget.mode == ConsoleMode.platform ? 'platform' : 'client');
  Map<String, dynamic>? profile;
  String? error;
  bool loading = true;

  @override
  void initState() { super.initState(); _restore(); }

  Future<void> _restore() async {
    try {
      await api.restoreCredentials();
      if (api.hasCredentials) profile = await api.profile();
    } catch (e) {
      if (e is ApiFailure && (e.status == 401 || e.status == 403)) await api.clearCredentials();
      error = e.toString();
    }
    if (mounted) setState(() => loading = false);
  }

  @override
  void dispose() { api.dispose(); super.dispose(); }

  @override
  Widget build(BuildContext context) {
    final theme = ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(seedColor: brand,
        primary: brand, secondary: const Color(0xFF1D6A84),
        surface: Colors.white, error: const Color(0xFFB42318)),
      scaffoldBackgroundColor: pageBg,
      fontFamily: 'Roboto',
      visualDensity: VisualDensity.standard,
      inputDecorationTheme: InputDecorationTheme(
        filled: true, fillColor: Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFDCE5E1))),
        enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFDCE5E1))),
        focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: brand, width: 1.6)),
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 16),
      ),
      filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(
        backgroundColor: brand, foregroundColor: Colors.white,
        minimumSize: const Size(0, 46), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontWeight: FontWeight.w700))),
      navigationRailTheme: const NavigationRailThemeData(
        backgroundColor: Colors.white, selectedIconTheme: IconThemeData(color: brand),
        selectedLabelTextStyle: TextStyle(color: brand, fontWeight: FontWeight.w700)),
      appBarTheme: const AppBarTheme(backgroundColor: Colors.white, foregroundColor: ink,
        elevation: 0, scrolledUnderElevation: 1, centerTitle: false),
      cardTheme: CardThemeData(
        color: Colors.white, elevation: 0,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18), side: const BorderSide(color: Color(0xFFE1E9E7))),
      ),
    );
    final title = widget.mode == ConsoleMode.platform ? 'GM SmartBus • Super Admin' : 'GM SmartBus • Client Admin';
    return MaterialApp(
      title: title, debugShowCheckedModeBanner: false, theme: theme,
      home: DesktopUpdatePrompt(api: api, platform: widget.mode == ConsoleMode.platform, enabled: !loading, child: loading
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : profile == null
              ? SignInScreen(api: api, platform: widget.mode == ConsoleMode.platform,
                  initialError: error, onSignedIn: (value) => setState(() { profile = value; error = null; }))
              : DashboardShell(api: api, profile: profile!, platform: widget.mode == ConsoleMode.platform,
                  onSignedOut: () => setState(() => profile = null))),
    );
  }
}

class SignInScreen extends StatefulWidget {
  final SmartBusApi api;
  final bool platform;
  final String? initialError;
  final ValueChanged<Map<String, dynamic>> onSignedIn;
  const SignInScreen({super.key, required this.api, required this.platform, required this.onSignedIn, this.initialError});
  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final email = TextEditingController();
  final password = TextEditingController();
  final otp = TextEditingController();
  final repeat = TextEditingController();
  String? challenge;
  String? workspace;
  String? error;
  bool resetting = false;
  bool busy = false;

  @override
  void dispose() { email.dispose(); password.dispose(); otp.dispose(); repeat.dispose(); super.dispose(); }

  Future<void> _submit() async {
    if (busy) return;
    setState(() { busy = true; error = null; });
    try {
      if (challenge == null) {
        if (email.text.trim().isEmpty || (!resetting && password.text.isEmpty)) throw const ApiFailure(0, 'Enter your email and password.');
        final result = resetting
            ? await widget.api.sendReset(email.text)
            : await widget.api.login(email.text, password.text);
        setState(() { challenge = '${result['challenge_id']}'; workspace = '${result['workspace']}'; });
      } else if (resetting) {
        if (password.text.length < 14 || password.text != repeat.text) throw const ApiFailure(0, 'Use matching passwords of at least 14 characters.');
        await widget.api.finishReset(workspace!, challenge!, otp.text, password.text);
        setState(() { resetting = false; challenge = null; otp.clear(); password.clear(); repeat.clear(); });
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Password reset. Sign in again.')));
      } else {
        final user = await widget.api.verify(workspace!, challenge!, otp.text);
        widget.onSignedIn(user);
      }
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => busy = false); }
  }

  @override
  Widget build(BuildContext context) {
    final title = widget.platform ? 'Super Admin' : 'Client Admin';
    return Scaffold(body: Center(child: SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 460), child: Card(
        child: Padding(padding: const EdgeInsets.all(28), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          AdminBrandMark(platform: widget.platform, size: 56),
          const SizedBox(height: 22),
          const Text('GM SMARTBUS', style: TextStyle(color: brand, fontWeight: FontWeight.w800, letterSpacing: 2)),
          const SizedBox(height: 5),
          Text(resetting ? 'Reset your password' : '$title console', style: const TextStyle(fontSize: 26, fontWeight: FontWeight.bold, color: ink)),
          const SizedBox(height: 8),
          Text(challenge == null ? 'Secure access for your transport operations.' : 'Enter the code sent to your email.', style: const TextStyle(color: Colors.black54)),
          const SizedBox(height: 24),
          if (error != null || widget.initialError != null) Padding(padding: const EdgeInsets.only(bottom: 16), child: Text(error ?? widget.initialError!, style: const TextStyle(color: Colors.red))),
          if (challenge == null) TextField(controller: email, keyboardType: TextInputType.emailAddress, decoration: const InputDecoration(labelText: 'Work email')),
          if (challenge == null && !resetting) ...[
            const SizedBox(height: 14),
            TextField(controller: password, obscureText: true, decoration: const InputDecoration(labelText: 'Password')),
          ],
          if (challenge != null) ...[
            TextField(controller: otp, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Email verification code')),
            if (resetting) ...[
              const SizedBox(height: 14),
              TextField(controller: password, obscureText: true, decoration: const InputDecoration(labelText: 'New password')),
              const SizedBox(height: 14),
              TextField(controller: repeat, obscureText: true, decoration: const InputDecoration(labelText: 'Repeat password')),
            ],
          ],
          const SizedBox(height: 22),
          SizedBox(width: double.infinity, height: 48, child: FilledButton(onPressed: busy ? null : _submit,
            child: busy ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : Text(challenge == null ? (resetting ? 'Send reset code' : 'Continue') : (resetting ? 'Reset password' : 'Open dashboard')))),
          const SizedBox(height: 8),
          TextButton(onPressed: busy ? null : () => setState(() { resetting = !resetting; challenge = null; error = null; otp.clear(); password.clear(); }),
            child: Text(resetting ? 'Back to sign in' : 'Forgot password?')),
        ])),
      )),
    )));
  }
}

class PageSpec {
  final String key, title, group, permission;
  final IconData icon;
  const PageSpec(this.key, this.title, this.group, this.permission, this.icon);
}

const clientPages = <PageSpec>[
  PageSpec('overview', 'Overview', 'Workspace', 'dashboard.read', Icons.dashboard_rounded),
  PageSpec('setup', 'Complete setup', 'Fleet', 'fleet.write', Icons.add_box_rounded),
  PageSpec('buses', 'Buses', 'Fleet', 'fleet.read', Icons.directions_bus_rounded),
  PageSpec('drivers', 'Drivers', 'Fleet', 'fleet.read', Icons.badge_rounded),
  PageSpec('devices', 'Devices', 'Fleet', 'fleet.read', Icons.sensors_rounded),
  PageSpec('device-history', 'Removed devices', 'Fleet', 'fleet.read', Icons.history_rounded),
  PageSpec('routes', 'Routes', 'Operations', 'routes.read', Icons.alt_route_rounded),
  PageSpec('stops', 'Stops', 'Operations', 'routes.read', Icons.place_rounded),
  PageSpec('live', 'Live tracking', 'Operations', 'tracking.read', Icons.map_rounded),
  PageSpec('users', 'Users', 'People & access', 'users.read', Icons.group_rounded),
  PageSpec('roles', 'Roles', 'People & access', 'roles.read', Icons.shield_rounded),
  PageSpec('announcements', 'Announcements', 'Insights & settings', 'announcements.read', Icons.campaign_rounded),
  PageSpec('reports', 'Reports', 'Insights & settings', 'reports.read', Icons.assessment_rounded),
  PageSpec('trips', 'Trips', 'Insights & settings', 'reports.read', Icons.route_rounded),
  PageSpec('gps', 'GPS history', 'Insights & settings', 'reports.read', Icons.location_history_rounded),
  PageSpec('licence', 'Licence', 'Insights & settings', 'licences.read', Icons.verified_rounded),
  PageSpec('downloads', 'Downloads', 'Insights & settings', 'fleet.read', Icons.download_rounded),
  PageSpec('branding', 'Branding', 'Insights & settings', 'settings.write', Icons.palette_rounded),
  PageSpec('smtp', 'SMTP', 'Insights & settings', 'settings.write', Icons.mail_outline_rounded),
  PageSpec('notifications', 'Notifications', 'Insights & settings', 'dashboard.read', Icons.notifications_rounded),
  PageSpec('device-security', 'Device security', 'Insights & settings', 'settings.write', Icons.lock_rounded),
  PageSpec('sessions', 'Sessions', 'Insights & settings', 'dashboard.read', Icons.key_rounded),
  PageSpec('audit', 'Audit logs', 'Insights & settings', 'audit.read', Icons.receipt_long_rounded),
];

const platformPages = <PageSpec>[
  PageSpec('overview', 'Overview', 'Platform', 'dashboard.read', Icons.dashboard_rounded),
  PageSpec('clients', 'Companies', 'Platform', 'clients.read', Icons.business_rounded),
  PageSpec('applications', 'Applications', 'Platform', 'clients.read', Icons.inbox_rounded),
  PageSpec('users', 'Users', 'People & access', 'users.read', Icons.group_rounded),
  PageSpec('roles', 'Roles', 'People & access', 'roles.read', Icons.shield_rounded),
  PageSpec('setup', 'Complete setup', 'Company operations', 'fleet.write', Icons.add_box_rounded),
  PageSpec('buses', 'Buses', 'Company operations', 'fleet.read', Icons.directions_bus_rounded),
  PageSpec('drivers', 'Drivers', 'Company operations', 'fleet.read', Icons.badge_rounded),
  PageSpec('devices', 'Devices', 'Company operations', 'fleet.read', Icons.sensors_rounded),
  PageSpec('routes', 'Routes', 'Company operations', 'routes.read', Icons.alt_route_rounded),
  PageSpec('stops', 'Stops', 'Company operations', 'routes.read', Icons.place_rounded),
  PageSpec('live', 'Live tracking', 'Company operations', 'tracking.read', Icons.map_rounded),
  PageSpec('reports', 'Reports', 'Company operations', 'reports.read', Icons.assessment_rounded),
  PageSpec('announcements', 'Announcements', 'Company operations', 'announcements.read', Icons.campaign_rounded),
  PageSpec('licence', 'Licences', 'Platform settings', 'licences.read', Icons.verified_rounded),
  PageSpec('downloads', 'Downloads', 'Platform settings', 'fleet.read', Icons.download_rounded),
  PageSpec('mail', 'Email delivery', 'Platform settings', 'settings.write', Icons.outbox_rounded),
  PageSpec('branding', 'Branding', 'Platform settings', 'settings.write', Icons.palette_rounded),
  PageSpec('smtp', 'Platform SMTP', 'Platform settings', 'settings.write', Icons.mail_outline_rounded),
  PageSpec('notifications', 'Notifications', 'Platform settings', 'dashboard.read', Icons.notifications_rounded),
  PageSpec('device-security', 'Device security', 'Platform settings', 'settings.write', Icons.lock_rounded),
  PageSpec('sessions', 'Sessions', 'Platform settings', 'dashboard.read', Icons.key_rounded),
  PageSpec('audit', 'Audit logs', 'Platform settings', 'audit.read', Icons.receipt_long_rounded),
];

class DashboardShell extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic> profile;
  final bool platform;
  final VoidCallback onSignedOut;
  const DashboardShell({super.key, required this.api, required this.profile, required this.platform, required this.onSignedOut});
  @override
  State<DashboardShell> createState() => _DashboardShellState();
}

class _DashboardShellState extends State<DashboardShell> {
  String page = 'overview';
  List<Map<String, dynamic>> companies = [];
  bool signingOut = false;
  late final List<PageSpec> pages;

  @override
  void initState() {
    super.initState();
    final permissions = (widget.profile['permissions'] as List? ?? []).map((e) => '$e').toSet();
    pages = (widget.platform ? platformPages : clientPages).where((p) => permissions.contains(p.permission)).toList();
    if (widget.platform) _loadCompanies();
  }

  Future<void> _loadCompanies() async {
    try {
      final rows = await widget.api.request('/clients?limit=100');
      if (mounted) setState(() => companies = (rows as List).map((e) => Map<String, dynamic>.from(e as Map)).toList());
    } catch (_) {}
  }

  Future<void> _logout() async {
    setState(() => signingOut = true);
    await widget.api.logout();
    widget.onSignedOut();
  }

  void _selectWorkspace(String? code) {
    setState(() {
      widget.api.workspace = code ?? '';
      page = 'overview';
    });
  }

  Future<void> _search() async {
    final target = await showDialog<String>(context: context,
      builder: (context) => ConsoleSearch(api: widget.api, allowedPages: pages.map((e) => e.key).toSet()));
    if (target != null && mounted) setState(() => page = target);
  }

  Widget _menu(bool drawer) {
    String? group;
    return ListView(padding: const EdgeInsets.fromLTRB(12, 22, 12, 20), children: [
      Row(children: [
        AdminBrandMark(platform: widget.platform, size: 42),
        const SizedBox(width: 12),
        const Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('GM SMARTBUS', style: TextStyle(fontWeight: FontWeight.w800, letterSpacing: 1.3, color: ink)),
          Text('Enterprise console', style: TextStyle(fontSize: 11, color: Colors.black54)),
        ])),
      ]),
      const SizedBox(height: 25),
      if (widget.platform && companies.isNotEmpty) Padding(padding: const EdgeInsets.only(bottom: 16), child: DropdownButtonFormField<String>(
        key: ValueKey('workspace:${widget.api.workspace}'),
        initialValue: companies.any((e) => e['status'] == 'active' && e['code'] == widget.api.workspace)
            ? widget.api.workspace : '',
        isExpanded: true,
        decoration: const InputDecoration(labelText: 'Viewing workspace', isDense: true),
        items: [const DropdownMenuItem(value: '', child: Text('Platform • Super Admin')),
          ...companies.where((e) => e['status'] == 'active').map((e) => DropdownMenuItem(value: '${e['code']}', child: Text('${e['name']}', overflow: TextOverflow.ellipsis)))],
        onChanged: _selectWorkspace,
      )),
      if (widget.platform && widget.api.workspace.isNotEmpty) Padding(padding: const EdgeInsets.only(bottom: 8),
        child: OutlinedButton.icon(onPressed: () => _selectWorkspace(''),
          icon: const Icon(Icons.arrow_back, size: 18), label: const Text('Back to platform settings'))),
      ...pages.expand((item) {
        final result = <Widget>[];
        if (group != item.group) {
          group = item.group;
          result.add(Padding(padding: const EdgeInsets.fromLTRB(12, 16, 0, 8), child: Text(group!.toUpperCase(), style: const TextStyle(fontSize: 11, letterSpacing: 1.1, fontWeight: FontWeight.w800, color: Colors.black45))));
        }
        result.add(Padding(padding: const EdgeInsets.symmetric(vertical: 2), child: ListTile(
          dense: true, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          selected: page == item.key, selectedTileColor: const Color(0xFFE2F3EE),
          leading: Icon(item.icon, size: 21), title: Text(item.title),
          onTap: () { setState(() => page = item.key); if (drawer) Navigator.pop(context); },
        )));
        return result;
      }),
      const Divider(height: 30),
      ListTile(leading: const Icon(Icons.logout_rounded), title: Text(signingOut ? 'Signing out…' : 'Sign out'), onTap: signingOut ? null : _logout),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final current = pages.where((p) => p.key == page).firstOrNull ?? pages.firstOrNull;
    final width = MediaQuery.sizeOf(context).width;
    final wide = width >= 950;
    return Scaffold(
      drawer: wide ? null : Drawer(width: 290, child: _menu(true)),
      body: Row(children: [
        if (wide) SizedBox(width: 274, child: Material(color: Colors.white, child: SafeArea(child: _menu(false)))),
        Expanded(child: Column(children: [
          Container(height: 70, color: Colors.white, padding: const EdgeInsets.symmetric(horizontal: 22), child: Row(children: [
            if (!wide) Builder(builder: (context) => IconButton(onPressed: () => Scaffold.of(context).openDrawer(), icon: const Icon(Icons.menu_rounded))),
            const SizedBox(width: 8),
            Expanded(child: Text(current?.title ?? 'Overview', style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w700, color: ink))),
            if (widget.platform && widget.api.workspace.isNotEmpty)
              wide ? ActionChip(
                avatar: const Icon(Icons.close, size: 16),
                label: Text('Close ${companies.where((e) => e['code'] == widget.api.workspace).firstOrNull?['name'] ?? 'workspace'}'),
                onPressed: () => _selectWorkspace(''),
              ) : IconButton(tooltip: 'Back to platform', onPressed: () => _selectWorkspace(''),
                icon: const Icon(Icons.business_center_outlined)),
            IconButton(tooltip: 'Search records', onPressed: _search, icon: const Icon(Icons.search_rounded)),
            if (wide) Text('${widget.profile['email'] ?? ''}', style: const TextStyle(color: Colors.black54)),
            const SizedBox(width: 12),
            CircleAvatar(backgroundColor: const Color(0xFFE2F3EE), child: Text('${widget.profile['name'] ?? 'A'}'.substring(0, 1).toUpperCase(), style: const TextStyle(color: brand, fontWeight: FontWeight.bold))),
          ])),
          Expanded(child: KeyedSubtree(key: ValueKey('$page:${widget.api.workspace}'),
            child: ConsolePageView(api: widget.api, platform: widget.platform, page: page,
              selectedCompany: companies.where((e) => e['code'] == widget.api.workspace).firstOrNull))),
        ])),
      ]),
    );
  }
}

class ConsoleSearch extends StatefulWidget {
  final SmartBusApi api;
  final Set<String> allowedPages;
  const ConsoleSearch({super.key, required this.api, required this.allowedPages});
  @override
  State<ConsoleSearch> createState() => _ConsoleSearchState();
}

class _ConsoleSearchState extends State<ConsoleSearch> {
  final controller = TextEditingController();
  Timer? debounce;
  List<Map<String, dynamic>> rows = [];
  bool busy = false;
  String? error;
  static const targetMap = {
    'Clients': 'clients', 'Users': 'users', 'Roles': 'roles',
    'Buses': 'buses', 'Drivers': 'drivers', 'Devices': 'devices',
    'Routes & stops': 'routes',
  };
  @override
  void dispose() { debounce?.cancel(); controller.dispose(); super.dispose(); }
  void _changed(String value) {
    debounce?.cancel();
    if (value.trim().length < 2) { setState(() { rows = []; error = null; busy = false; }); return; }
    debounce = Timer(const Duration(milliseconds: 280), () => _lookup(value.trim()));
  }
  Future<void> _lookup(String query) async {
    setState(() { busy = true; error = null; });
    try {
      final result = await widget.api.request('/search?q=${Uri.encodeQueryComponent(query)}');
      if (mounted && controller.text.trim() == query) setState(() {
        rows = (result as List).map((e) => Map<String, dynamic>.from(e as Map)).where((row) =>
          widget.allowedPages.contains(targetMap['${row['page']}'])).toList();
      });
    } catch (e) { if (mounted) setState(() => error = '$e'); }
    finally { if (mounted) setState(() => busy = false); }
  }
  @override
  Widget build(BuildContext context) => Dialog(child: ConstrainedBox(
    constraints: const BoxConstraints(maxWidth: 560, maxHeight: 580),
    child: Padding(padding: const EdgeInsets.all(20), child: Column(mainAxisSize: MainAxisSize.min, children: [
      TextField(controller: controller, autofocus: true, onChanged: _changed,
        decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search people, fleet, stops…')),
      if (busy) const LinearProgressIndicator(),
      if (error != null) Padding(padding: const EdgeInsets.all(12), child: Text(error!, style: const TextStyle(color: Colors.red))),
      Flexible(child: ListView(shrinkWrap: true, children: rows.map((row) => ListTile(
        title: Text('${row['title']}'), subtitle: Text('${row['page']} · ${row['detail'] ?? ''}'),
        trailing: const Icon(Icons.arrow_forward_ios, size: 15),
        onTap: () => Navigator.pop(context, targetMap['${row['page']}']),
      )).toList())),
      if (!busy && rows.isEmpty && controller.text.trim().length >= 2 && error == null)
        const Padding(padding: EdgeInsets.all(15), child: Text('No matching records.')),
    ])),
  ));
}

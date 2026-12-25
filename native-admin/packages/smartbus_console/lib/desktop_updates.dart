import 'dart:io';
import 'package:flutter/material.dart';
import 'api.dart';

// Keep this in step with the desktop pubspec and Debian package version.
const desktopAppVersion = '0.1.5';

bool newerVersion(String published, String installed) {
  final pattern = RegExp(r'^(\d+)\.(\d+)\.(\d+)$');
  final next = pattern.firstMatch(published);
  final now = pattern.firstMatch(installed);
  if (next == null || now == null) return false;
  for (var i = 1; i <= 3; i++) {
    final a = int.parse(next.group(i)!);
    final b = int.parse(now.group(i)!);
    if (a != b) return a > b;
  }
  return false;
}

Future<String> installedDesktopVersion(bool platform) async {
  try {
    final name = platform ? 'gm-smartbus-super-admin' : 'gm-smartbus-client-admin';
    final result = await Process.run('dpkg-query', ['-W', r'-f=${Version}', name]);
    final value = '${result.stdout}'.trim();
    if (result.exitCode == 0 && RegExp(r'^\d+\.\d+\.\d+$').hasMatch(value)) return value;
  } catch (_) {}
  return desktopAppVersion;
}

Future<void> checkForDesktopUpdate(BuildContext context, SmartBusApi api,
    bool platform, {bool showUpToDate = false}) async {
  if (!Platform.isLinux) {
    if (showUpToDate && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Automatic update checks are currently available for Ubuntu PC.')));
    }
    return;
  }
  try {
    final installed = await installedDesktopVersion(platform);
    final feed = Map<String, dynamic>.from(await api.request('/deployment/admin-releases'));
    final item = feed[platform ? 'linux_platform' : 'linux_client'];
    if (item is! Map) throw const FormatException('No PC release is published.');
    final release = Map<String, dynamic>.from(item);
    final version = '${release['version'] ?? ''}';
    final url = Uri.tryParse('${release['url'] ?? ''}');
    final sha = '${release['sha256'] ?? ''}';
    if (url == null || url.scheme != 'https' || url.host != 'smartbus.example.com' ||
        !url.path.endsWith('.deb') || !RegExp(r'^[a-fA-F0-9]{64}$').hasMatch(sha)) {
      throw const FormatException('Published PC release details are invalid.');
    }
    if (!context.mounted) return;
    if (!newerVersion(version, installed)) {
      if (showUpToDate) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Up to date · version $installed')));
      return;
    }
    final download = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
      icon: const Icon(Icons.system_update_alt_rounded, size: 30),
      title: Text(release['action'] == 'rollback' ? 'Stable update available' : 'Update available'),
      content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Version $version is ready. Installed: $installed.'),
        const SizedBox(height: 10),
        const Text('Download the verified Ubuntu installer, install it, then restart this app.'),
      ]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Later')),
        FilledButton.icon(onPressed: () => Navigator.pop(dialogContext, true),
          icon: const Icon(Icons.download), label: const Text('Download update')),
      ],
    ));
    if (download == true) {
      final process = await Process.run('xdg-open', [url.toString()]);
      if (process.exitCode != 0 && context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not open the download link. Use Downloads in the app.')));
      }
    }
  } catch (_) {
    if (showUpToDate && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not check for updates. Try again when online.')));
    }
  }
}

class DesktopUpdatePrompt extends StatefulWidget {
  final SmartBusApi api;
  final bool platform;
  final bool enabled;
  final Widget child;
  const DesktopUpdatePrompt({super.key, required this.api, required this.platform, required this.child, this.enabled = true});
  @override
  State<DesktopUpdatePrompt> createState() => _DesktopUpdatePromptState();
}

class _DesktopUpdatePromptState extends State<DesktopUpdatePrompt> {
  bool checked = false;
  void _schedule() {
    if (!widget.enabled || checked) return;
    checked = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) checkForDesktopUpdate(context, widget.api, widget.platform);
    });
  }
  @override
  void initState() {
    super.initState();
    _schedule();
  }
  @override
  void didUpdateWidget(covariant DesktopUpdatePrompt oldWidget) { super.didUpdateWidget(oldWidget); _schedule(); }
  @override
  Widget build(BuildContext context) => widget.child;
}

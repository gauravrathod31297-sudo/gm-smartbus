import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:geolocator/geolocator.dart';
import 'package:latlong2/latlong.dart';
import 'api.dart';

class StopEditor extends StatefulWidget {
  final SmartBusApi api;
  final Map<String, dynamic>? existing;
  final bool pickOnly;
  final String initialMode;
  final bool Function(Map<String, dynamic>)? onAddSearchResult;
  const StopEditor({super.key, required this.api, this.existing, this.pickOnly = false, this.initialMode = 'manual', this.onAddSearchResult});
  @override
  State<StopEditor> createState() => _StopEditorState();
}

class _StopEditorState extends State<StopEditor> {
  late final name = TextEditingController(text: '${widget.existing?['name'] ?? ''}');
  late final latitude = TextEditingController(text: '${widget.existing?['latitude'] ?? ''}');
  late final longitude = TextEditingController(text: '${widget.existing?['longitude'] ?? ''}');
  late final address = TextEditingController(text: '${widget.existing?['address'] ?? ''}');
  late final hindi = TextEditingController(text: '${widget.existing?['name_hi'] ?? ''}');
  late final marathi = TextEditingController(text: '${widget.existing?['name_mr'] ?? ''}');
  late final gujarati = TextEditingController(text: '${widget.existing?['name_gu'] ?? ''}');
  final search = TextEditingController();
  final link = TextEditingController();
  final map = MapController();
  List<Map<String, dynamic>> results = [];
  String mode = 'manual';
  String? error;
  String? notice;
  bool busy = false;
  bool active = true;

  @override
  void initState() { super.initState(); active = widget.existing?['active'] != false; mode = widget.initialMode; }
  @override
  void dispose() {
    for (final c in [name, latitude, longitude, address, hindi, marathi, gujarati, search, link]) { c.dispose(); }
    map.dispose(); super.dispose();
  }
  LatLng? get pin {
    final lat = double.tryParse(latitude.text.trim()), lon = double.tryParse(longitude.text.trim());
    if (lat == null || lon == null || lat.abs() > 90 || lon.abs() > 180) return null;
    return LatLng(lat, lon);
  }
  void _use(double lat, double lon, {String? title, String? subtitle, bool replaceDetails = false}) {
    setState(() {
      latitude.text = lat.toStringAsFixed(8);
      longitude.text = lon.toStringAsFixed(8);
      if (replaceDetails) {
        name.text = title?.trim() ?? '';
        address.text = subtitle?.trim() ?? '';
      } else {
        if (name.text.isEmpty && title != null) name.text = title;
        if (address.text.isEmpty && subtitle != null) address.text = subtitle;
      }
      error = null;
    });
    // Search results can push the map below the lazily built list viewport.
    // Coordinates still update even when the map has not attached yet.
    try { map.move(LatLng(lat, lon), 16); } catch (_) {}
  }

  Map<String, dynamic> _stopData(LatLng coordinates) => {
    'name': name.text.trim(), 'latitude': coordinates.latitude, 'longitude': coordinates.longitude,
    'name_hi': hindi.text.trim().isEmpty ? null : hindi.text.trim(),
    'name_mr': marathi.text.trim().isEmpty ? null : marathi.text.trim(),
    'name_gu': gujarati.text.trim().isEmpty ? null : gujarati.text.trim(),
    'address': address.text.trim(), 'landmark': '', 'active': active,
  };

  Future<void> _suggestNames() async {
    final value = name.text.trim();
    if (value.length < 2) return;
    final suggestion = Map<String, dynamic>.from(await widget.api.request('/stops/name-suggestions?name=${Uri.encodeQueryComponent(value)}'));
    if (!mounted) return;
    setState(() {
      hindi.text = '${suggestion['name_hi'] ?? ''}';
      marathi.text = '${suggestion['name_mr'] ?? ''}';
      gujarati.text = '${suggestion['name_gu'] ?? ''}';
    });
  }
  Future<void> _selectSearchResult(Map<String, dynamic> result) async {
    if (busy) return;
    final lat = (result['latitude'] as num).toDouble();
    final lon = (result['longitude'] as num).toDouble();
    final selectedAddress = '${result['address'] ?? ''}'.trim();
    final selectedName = '${result['name'] ?? ''}'.trim().isNotEmpty
        ? '${result['name']}'.trim() : selectedAddress.split(',').first.trim();
    if (selectedName.length < 2 || lat.abs() > 90 || lon.abs() > 180) {
      setState(() => error = 'This search result has no usable stop name or location.');
      return;
    }
    _use(lat, lon, title: selectedName, subtitle: selectedAddress, replaceDetails: true);
    setState(() { busy = true; notice = null; });
    try {
      await _suggestNames();
    } catch (e) {
      if (mounted) setState(() => error = 'Names could not be suggested. You can enter them manually: $e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
    if (!mounted) return;
    final data = _stopData(LatLng(lat, lon));
    if (widget.onAddSearchResult != null) {
      final added = widget.onAddSearchResult!(data);
      setState(() => notice = added ? 'Added $selectedName. Search again or tap Done.' : 'This stop is already added, or the 100-stop limit was reached.');
    } else if (widget.pickOnly) {
      Navigator.pop(context, data);
    }
  }
  Future<void> _search() async {
    setState(() { busy = true; error = null; });
    try {
      final value = await widget.api.request('/stops/map-search?q=${Uri.encodeQueryComponent(search.text.trim())}');
      if (mounted) setState(() => results = (value as List).map((e) => Map<String, dynamic>.from(e as Map)).toList());
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => busy = false); }
  }
  Future<void> _link() async {
    setState(() { busy = true; error = null; });
    try {
      final value = Map<String, dynamic>.from(await widget.api.request('/stops/resolve-link?link=${Uri.encodeQueryComponent(link.text.trim())}'));
      _use((value['latitude'] as num).toDouble(), (value['longitude'] as num).toDouble(),
        title: value['name']?.toString(), subtitle: value['address']?.toString(), replaceDetails: true);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => busy = false); }
  }
  Future<void> _locate() async {
    setState(() { busy = true; error = null; });
    try {
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
      if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
        throw const ApiFailure(0, 'Location permission was denied. Use map search or enter coordinates.');
      }
      final position = await Geolocator.getCurrentPosition(locationSettings: const LocationSettings(accuracy: LocationAccuracy.high, timeLimit: Duration(seconds: 20)));
      _use(position.latitude, position.longitude);
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => busy = false); }
  }
  Future<void> _save() async {
    setState(() { busy = true; error = null; });
    try {
      final coordinates = pin;
      if (name.text.trim().length < 2 || coordinates == null) throw const ApiFailure(0, 'Enter a stop name and valid coordinates.');
      final data = _stopData(coordinates);
      if (widget.pickOnly) {
        if (mounted) Navigator.pop(context, data);
      } else {
        await widget.api.request(widget.existing == null ? '/stops' : '/stops/${widget.existing!['id']}',
          method: widget.existing == null ? 'POST' : 'PUT', data: data);
        if (mounted) Navigator.pop(context, true);
      }
    } catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => busy = false); }
  }

  @override
  Widget build(BuildContext context) => Material(color: Colors.white, child: Padding(padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: SizedBox(height: MediaQuery.sizeOf(context).height * .91, child: ListView(padding: const EdgeInsets.all(22), children: [
      Row(children: [Expanded(child: Text(widget.pickOnly ? 'Choose stop location' : widget.existing == null ? 'Add stop' : 'Edit stop', style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800))),
        if (widget.onAddSearchResult != null) TextButton(onPressed: () => Navigator.pop(context), child: const Text('Done'))]),
      const SizedBox(height: 15),
      SingleChildScrollView(scrollDirection: Axis.horizontal, child: SegmentedButton<String>(segments: const [
        ButtonSegment(value: 'manual', label: Text('Manual'), icon: Icon(Icons.edit_location)),
        ButtonSegment(value: 'search', label: Text('Search'), icon: Icon(Icons.search)),
        ButtonSegment(value: 'link', label: Text('Maps link'), icon: Icon(Icons.link)),
        ButtonSegment(value: 'my', label: Text('My location'), icon: Icon(Icons.my_location)),
      ], selected: {mode}, onSelectionChanged: (v) => setState(() => mode = v.first), showSelectedIcon: false)),
      const SizedBox(height: 15),
      if (mode == 'search') ...[
        Row(children: [Expanded(child: TextField(controller: search, decoration: const InputDecoration(labelText: 'Search a place'), onSubmitted: (_) => _search())),
          IconButton(tooltip: 'Search places', onPressed: busy ? null : _search, icon: const Icon(Icons.search))]),
        ...results.map((r) => Card(child: ListTile(title: Text('${r['name']}'), subtitle: Text('${r['address']}'),
          trailing: IconButton(tooltip: widget.pickOnly ? 'Add this stop' : 'Use this location',
            icon: const Icon(Icons.add_circle_rounded, color: Color(0xFF087C69), size: 30),
            onPressed: () => _selectSearchResult(r)),
          onTap: () => _selectSearchResult(r)))),
      ],
      if (notice != null) Padding(padding: const EdgeInsets.only(top: 8), child: Text(notice!, style: const TextStyle(color: Color(0xFF087C69)))),
      if (mode == 'link') ...[
        TextField(controller: link, decoration: const InputDecoration(labelText: 'HTTPS Google Maps share link')),
        TextButton(onPressed: busy ? null : _link, child: const Text('Use coordinates from link')),
      ],
      if (mode == 'my') OutlinedButton.icon(onPressed: busy ? null : _locate, icon: const Icon(Icons.my_location), label: const Text('Use current location')),
      const SizedBox(height: 12),
      SizedBox(height: 245, child: ClipRRect(borderRadius: BorderRadius.circular(14), child: FlutterMap(
        mapController: map,
        options: MapOptions(initialCenter: pin ?? const LatLng(20.5937, 78.9629), initialZoom: pin == null ? 5 : 15,
          onTap: (_, location) => _use(location.latitude, location.longitude)),
        children: [
          TileLayer(urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', userAgentPackageName: 'in.gauravmedia.smartbus.nativeadmin'),
          if (pin != null) MarkerLayer(markers: [Marker(point: pin!, width: 45, height: 45, child: const Icon(Icons.location_pin, color: Colors.red, size: 38))]),
          const RichAttributionWidget(attributions: [TextSourceAttribution('© OpenStreetMap contributors')]),
        ],
      ))),
      const SizedBox(height: 8), const Text('Tap the map to place the stop pin.', style: TextStyle(fontSize: 12, color: Colors.black54)),
      const SizedBox(height: 14),
      TextField(controller: name, decoration: const InputDecoration(labelText: 'Stop name')),
      const SizedBox(height: 12),
      Row(children: [Expanded(child: TextField(controller: latitude, keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
        decoration: const InputDecoration(labelText: 'Latitude'), onChanged: (_) => setState(() {}))),
        const SizedBox(width: 10),
        Expanded(child: TextField(controller: longitude, keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
          decoration: const InputDecoration(labelText: 'Longitude'), onChanged: (_) => setState(() {})))]),
      const SizedBox(height: 12), TextField(controller: address, decoration: const InputDecoration(labelText: 'Address')),
      const SizedBox(height: 10), OutlinedButton.icon(onPressed: busy ? null : () async {
        setState(() { busy = true; error = null; });
        try { await _suggestNames(); } catch (e) { if (mounted) setState(() => error = e.toString()); }
        finally { if (mounted) setState(() => busy = false); }
      }, icon: const Icon(Icons.translate), label: const Text('Suggest Hindi, Marathi & Gujarati names')),
      const Text('Phonetic drafts—review pronunciation before announcements. You can edit every name.', style: TextStyle(fontSize: 12, color: Colors.black54)),
      const SizedBox(height: 12), TextField(controller: hindi, decoration: const InputDecoration(labelText: 'Hindi name')),
      const SizedBox(height: 12), TextField(controller: marathi, decoration: const InputDecoration(labelText: 'Marathi name')),
      const SizedBox(height: 12), TextField(controller: gujarati, decoration: const InputDecoration(labelText: 'Gujarati name')),
      SwitchListTile(title: const Text('Active'), value: active, onChanged: (v) => setState(() => active = v)),
      if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
      const SizedBox(height: 13), FilledButton(onPressed: busy ? null : _save, child: Text(busy ? 'Saving…' : widget.pickOnly ? 'Use this location' : 'Save stop')),
      const SizedBox(height: 20),
    ]))));
}

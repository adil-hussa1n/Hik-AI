import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:media_kit/media_kit.dart';
import 'package:media_kit_video/media_kit_video.dart';
import 'package:shared_preferences/shared_preferences.dart';

class StandaloneScreen extends StatefulWidget {
  final VoidCallback onBackToServer;
  const StandaloneScreen({super.key, required this.onBackToServer});

  @override
  State<StandaloneScreen> createState() => _StandaloneScreenState();
}

class _StandaloneScreenState extends State<StandaloneScreen> {
  static const _storageKey = 'hik_standalone_cams';
  List<Map<String, String>> _cams = [];
  final Map<int, Player> _players = {};
  final Map<int, VideoController> _controllers = {};

  @override
  void initState() {
    super.initState();
    _loadCams();
  }

  @override
  void dispose() {
    for (final p in _players.values) {
      p.dispose();
    }
    super.dispose();
  }

  Future<void> _loadCams() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_storageKey);
    if (raw != null) {
      final list = (jsonDecode(raw) as List).cast<Map<String, dynamic>>();
      setState(() {
        _cams = list.map((e) => e.map((k, v) => MapEntry(k, v.toString()))).toList();
      });
      _initPlayers();
    }
  }

  Future<void> _saveCams() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_storageKey, jsonEncode(_cams));
  }

  void _initPlayers() {
    for (final p in _players.values) {
      p.dispose();
    }
    _players.clear();
    _controllers.clear();
    for (var i = 0; i < _cams.length; i++) {
      final cam = _cams[i];
      final p = Player();
      final c = VideoController(p);
      final user = Uri.encodeComponent(cam['user'] ?? 'admin');
      final pass = Uri.encodeComponent(cam['pass'] ?? '');
      final ip = cam['ip'] ?? '';
      final ch = int.tryParse(cam['channel'] ?? '1') ?? 1;
      final streamCode = ch * 100 + 2;
      final url = 'rtsp://$user:$pass@$ip:554/Streaming/Channels/$streamCode';
      p.open(Media(url));
      _players[i] = p;
      _controllers[i] = c;
    }
    if (mounted) setState(() {});
  }

  void _showAddDialog() {
    final nameCtrl = TextEditingController(text: 'Gate Camera');
    final ipCtrl = TextEditingController(text: '192.168.0.171');
    final chCtrl = TextEditingController(text: '1');
    final userCtrl = TextEditingController(text: 'admin');
    final passCtrl = TextEditingController();

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF09090B),
        title: const Text('Add Direct RTSP Camera'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Name')),
              TextField(controller: ipCtrl, decoration: const InputDecoration(labelText: 'DVR / Camera IP')),
              TextField(controller: chCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Channel (1, 2, ...)')),
              TextField(controller: userCtrl, decoration: const InputDecoration(labelText: 'Username')),
              TextField(controller: passCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Password')),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              _cams.add({
                'name': nameCtrl.text.trim(),
                'ip': ipCtrl.text.trim(),
                'channel': chCtrl.text.trim(),
                'user': userCtrl.text.trim(),
                'pass': passCtrl.text,
              });
              await _saveCams();
              _initPlayers();
              if (ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: const Color(0xFF09090B),
        title: const Text('Hik-AI Standalone (Direct RTSP)', style: TextStyle(fontSize: 15)),
        actions: [
          IconButton(icon: const Icon(Icons.add), onPressed: _showAddDialog),
          IconButton(icon: const Icon(Icons.dns_outlined), onPressed: widget.onBackToServer, tooltip: 'Server Mode'),
        ],
      ),
      body: _cams.isEmpty
          ? Center(
              child: ElevatedButton.icon(
                onPressed: _showAddDialog,
                icon: const Icon(Icons.add),
                label: const Text('Add Hikvision Camera'),
              ),
            )
          : ListView.builder(
              padding: const EdgeInsets.all(12),
              itemCount: _cams.length,
              itemBuilder: (_, idx) {
                final cam = _cams[idx];
                final ctrl = _controllers[idx];
                return Card(
                  margin: const EdgeInsets.only(bottom: 12),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: const BorderSide(color: Color(0xFF27272A))),
                  child: Column(
                    children: [
                      ListTile(
                        dense: true,
                        title: Text(cam['name'] ?? 'Camera'),
                        subtitle: Text('${cam['ip']} • Ch ${cam['channel']}'),
                        trailing: IconButton(
                          icon: const Icon(Icons.delete_outline, color: Colors.redAccent),
                          onPressed: () async {
                            _cams.removeAt(idx);
                            await _saveCams();
                            _initPlayers();
                          },
                        ),
                      ),
                      if (ctrl != null)
                        AspectRatio(
                          aspectRatio: 16 / 9,
                          child: Video(controller: ctrl),
                        ),
                    ],
                  ),
                );
              },
            ),
    );
  }
}

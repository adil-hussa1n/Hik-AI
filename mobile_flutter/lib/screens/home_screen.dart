import 'dart:async';
import 'package:flutter/material.dart';
import '../services/api_service.dart';

class HomeScreen extends StatefulWidget {
  final HikApiService api;
  final VoidCallback onLoggedOut;
  const HomeScreen({super.key, required this.api, required this.onLoggedOut});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  List<dynamic> _cameras = [];
  List<dynamic> _events = [];
  Timer? _refreshTimer;
  int _tick = 0;

  @override
  void initState() {
    super.initState();
    _loadData();
    _refreshTimer = Timer.periodic(const Duration(seconds: 2), (_) {
      if (mounted) {
        setState(() => _tick++);
        if (_tick % 5 == 0) _loadData();
      }
    });
  }

  @override
  void dispose() {
    _refreshTimer?.cancel();
    super.dispose();
  }

  Future<void> _loadData() async {
    try {
      final cams = await widget.api.getCameras();
      final evs = await widget.api.getEvents();
      if (mounted) {
        setState(() {
          _cameras = cams;
          _events = evs;
        });
      }
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: const Color(0xFF09090B),
        title: const Text('Hik-AI Command Center', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadData),
          IconButton(
            icon: const Icon(Icons.logout),
            onPressed: () async {
              await widget.api.logout();
              widget.onLoggedOut();
            },
          ),
        ],
      ),
      body: _tab == 0 ? _buildCamerasGrid() : _buildEventsList(),
      bottomNavigationBar: BottomNavigationBar(
        backgroundColor: const Color(0xFF09090B),
        selectedItemColor: const Color(0xFF10B981),
        currentIndex: _tab,
        onTap: (i) => setState(() => _tab = i),
        items: const [
          BottomNavigationBarItem(icon: Icon(Icons.videocam), label: 'Live Cameras'),
          BottomNavigationBarItem(icon: Icon(Icons.notifications_active), label: 'Events'),
        ],
      ),
    );
  }

  Widget _buildCamerasGrid() {
    if (_cameras.isEmpty) {
      return const Center(child: Text('No cameras configured.', style: TextStyle(color: Colors.grey)));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(12),
      itemCount: _cameras.length,
      itemBuilder: (_, idx) {
        final cam = _cameras[idx] as Map<String, dynamic>;
        final id = cam['id'] as int;
        final snapUrl = '${widget.api.snapshotUrl(id)}&t=$_tick';
        return Card(
          margin: const EdgeInsets.only(bottom: 12),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: const BorderSide(color: Color(0xFF27272A))),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(cam['name'] ?? 'Camera', style: const TextStyle(fontWeight: FontWeight.w600)),
                    Text(cam['status'] ?? 'offline', style: const TextStyle(fontSize: 12, color: Color(0xFF10B981))),
                  ],
                ),
              ),
              AspectRatio(
                aspectRatio: 4 / 3,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    Image.network(
                      snapUrl,
                      fit: BoxFit.fill,
                      gaplessPlayback: true,
                      errorBuilder: (_, __, ___) => const Center(child: Icon(Icons.videocam_off, color: Colors.grey)),
                    ),
                    CustomPaint(
                      painter: _TrackBoxPainter(
                        ((cam['runtime'] as Map<String, dynamic>?)?['tracks'] as List<dynamic>?) ?? [],
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildEventsList() {
    if (_events.isEmpty) {
      return const Center(child: Text('No security events yet.', style: TextStyle(color: Colors.grey)));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(12),
      itemCount: _events.length,
      itemBuilder: (_, idx) {
        final ev = _events[idx] as Map<String, dynamic>;
        final evList = (ev['evidence'] as List<dynamic>?) ?? [];
        final thumb = evList.cast<Map<String, dynamic>>().firstWhere(
              (e) => e['evidence_type'] == 'snapshot_annotated',
              orElse: () => evList.isNotEmpty ? evList.first as Map<String, dynamic> : <String, dynamic>{},
            );
        final thumbUrl = thumb['url'] != null ? widget.api.evidenceUrl(thumb['url'] as String) : null;
        return Card(
          margin: const EdgeInsets.only(bottom: 10),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10), side: const BorderSide(color: Color(0xFF27272A))),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (thumbUrl != null)
                ClipRRect(
                  borderRadius: const BorderRadius.vertical(top: Radius.circular(10)),
                  child: AspectRatio(
                    aspectRatio: 16 / 9,
                    child: Image.network(
                      thumbUrl,
                      fit: BoxFit.cover,
                      errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                    ),
                  ),
                ),
              ListTile(
                title: Text('${ev['event_type']} (${((ev['confidence'] ?? 0) * 100).round()}%)'),
                subtitle: Text('${ev['camera_name']} • ${ev['zone_name'] ?? 'Area'}\n${ev['occurred_at']}'),
                trailing: Chip(label: Text('${ev['severity']}', style: const TextStyle(fontSize: 11))),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _TrackBoxPainter extends CustomPainter {
  final List<dynamic> tracks;
  _TrackBoxPainter(this.tracks);

  @override
  void paint(Canvas canvas, Size size) {
    for (final raw in tracks) {
      final t = raw as Map<String, dynamic>;
      final box = (t['bbox_xyxy'] as List<dynamic>?)?.map((e) => (e as num).toDouble()).toList();
      if (box == null || box.length < 4) continue;
      final isPerson = t['class_name'] == 'person';
      final color = isPerson ? const Color(0xFF22C55E) : const Color(0xFF38BDF8);
      final paint = Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.0;
      final rect = Rect.fromLTRB(box[0] * size.width, box[1] * size.height, box[2] * size.width, box[3] * size.height);
      canvas.drawRect(rect, paint);
      final conf = (((t['confidence'] as num?) ?? 0) * 100).round();
      final tp = TextPainter(
        text: TextSpan(
          text: '${t['class_name']} ${t['track_id']} $conf%',
          style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.bold, backgroundColor: Colors.black54),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(rect.left, (rect.top - 14).clamp(0.0, size.height - 14)));
    }
  }

  @override
  bool shouldRepaint(covariant _TrackBoxPainter oldDelegate) => true;
}

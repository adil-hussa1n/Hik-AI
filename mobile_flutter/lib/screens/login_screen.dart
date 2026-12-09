import 'package:flutter/material.dart';
import '../services/api_service.dart';

class LoginScreen extends StatefulWidget {
  final HikApiService api;
  final VoidCallback onLoggedIn;
  final VoidCallback onStandalone;
  const LoginScreen({
    super.key,
    required this.api,
    required this.onLoggedIn,
    required this.onStandalone,
  });

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  late final TextEditingController _urlCtrl;
  final _userCtrl = TextEditingController(text: 'admin');
  final _passCtrl = TextEditingController();
  bool _loading = false;
  String _error = '';

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: widget.api.baseUrl);
  }

  Future<void> _submit() async {
    setState(() {
      _loading = true;
      _error = '';
    });
    try {
      await widget.api.login(_urlCtrl.text, _userCtrl.text.trim(), _passCtrl.text);
      widget.onLoggedIn();
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 400),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Icon(Icons.shield_outlined, size: 48, color: Color(0xFF10B981)),
                const SizedBox(height: 12),
                const Text('Hik-AI Mobile', textAlign: TextAlign.center, style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold)),
                const SizedBox(height: 24),
                TextField(controller: _urlCtrl, decoration: const InputDecoration(labelText: 'Server URL (e.g. http://192.168.0.121:8000)', border: OutlineInputBorder())),
                const SizedBox(height: 12),
                TextField(controller: _userCtrl, decoration: const InputDecoration(labelText: 'Username', border: OutlineInputBorder())),
                const SizedBox(height: 12),
                TextField(controller: _passCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Password', border: OutlineInputBorder())),
                if (_error.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text(_error, style: const TextStyle(color: Colors.redAccent, fontSize: 12)),
                ],
                const SizedBox(height: 20),
                ElevatedButton(
                  onPressed: _loading ? null : _submit,
                  style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF10B981), foregroundColor: Colors.black, padding: const EdgeInsets.symmetric(vertical: 14)),
                  child: Text(_loading ? 'Connecting...' : 'Sign In to Server'),
                ),
                const SizedBox(height: 12),
                OutlinedButton(
                  onPressed: widget.onStandalone,
                  style: OutlinedButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
                  child: const Text('Standalone Mode (Direct DVR / No Laptop)'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

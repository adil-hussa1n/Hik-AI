import 'package:flutter/material.dart';
import 'package:media_kit/media_kit.dart';
import 'services/api_service.dart';
import 'screens/login_screen.dart';
import 'screens/home_screen.dart';
import 'screens/standalone_screen.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  MediaKit.ensureInitialized();
  final api = HikApiService();
  await api.loadSaved();
  runApp(HikAiApp(api: api));
}

class HikAiApp extends StatefulWidget {
  final HikApiService api;
  const HikAiApp({super.key, required this.api});

  @override
  State<HikAiApp> createState() => _HikAiAppState();
}

class _HikAiAppState extends State<HikAiApp> {
  bool _standaloneMode = false;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Hik-AI',
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark().copyWith(
        scaffoldBackgroundColor: Colors.black,
        colorScheme: const ColorScheme.dark(
          primary: Color(0xFF10B981),
          surface: Color(0xFF09090B),
        ),
        cardColor: const Color(0xFF09090B),
      ),
      home: _standaloneMode
          ? StandaloneScreen(onBackToServer: () => setState(() => _standaloneMode = false))
          : widget.api.token == null
              ? LoginScreen(
                  api: widget.api,
                  onLoggedIn: () => setState(() {}),
                  onStandalone: () => setState(() => _standaloneMode = true),
                )
              : HomeScreen(
                  api: widget.api,
                  onLoggedOut: () => setState(() {}),
                ),
    );
  }
}

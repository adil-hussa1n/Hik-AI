# Hik-AI Mobile (Flutter)

Android/iOS client for **Hik-AI** (`mobile_flutter/`).

## Modes
- **Server Mode**: Connects to your **Hik-AI** backend (`http://<LAN_IP>:8000`) to display live camera feeds, AI bounding-box overlays, and security event snapshots.
- **Standalone Mode (Direct DVR / No Laptop)**: Connects directly to your Hikvision DVR/NVR or IP camera via `media_kit` RTSP playback without requiring the laptop server.

## Build & Install on Android

1. Install the [Flutter SDK](https://docs.flutter.dev/get-started/install) and Android SDK / Android Studio.
2. Connect your Android device via USB (with **USB Debugging** enabled).
3. Run:
   ```powershell
   cd mobile_flutter
   flutter pub get
   flutter build apk --release
   flutter install
   ```

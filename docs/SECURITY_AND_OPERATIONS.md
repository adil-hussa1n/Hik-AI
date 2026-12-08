# HIK-AI â€” Security, Privacy & Continuous Operations Guide

## 1. Security Architecture

- **Password Storage**: Administrator passwords are hashed with **Argon2id** (`argon2-cffi`).
- **Camera Credentials**: Stored exclusively in **Windows Credential Manager** via `keyring` (with Fernet encrypted local vault fallback only on headless Linux/Docker). Plaintext camera passwords are **never** written to SQLite, logs, error messages, or API responses.
- **Secret Redaction**: All logs (`storage/logs/hik_ai.log`) and error strings pass through `redact_sensitive_text()`, stripping `rtsp://user:pass@`, Telegram bot tokens, and Bearer tokens.
- **Localhost Binding**: FastAPI binds to `127.0.0.1:8000` and Vite binds to `127.0.0.1:5173` by default.
- **No Port Forwarding**: Never expose RTSP (`554`) or HIK-AI directly to the public internet. For remote access from your phone, use **WireGuard** or **Tailscale** VPN on your home network alongside **Telegram alerts**.
- **No Biometrics / Facial Recognition**: HIK-AI performs general person/vehicle/animal detection and short-lived within-camera tracking (`T-1`, `T-2`) only. Clothing, masks, or helmets never classify anyone as a criminal.

## 2. Telegram Alert Setup

1. Message `@BotFather` on Telegram -> `/newbot` -> copy the Bot Token.
2. Message your new bot once, then check `https://api.telegram.org/bot<TOKEN>/getUpdates` (or use `@userinfobot`) to find your `chat_id`.
3. In HIK-AI **Notifications**, add/enable **Telegram**, enter your `chat_id` and Bot Token (stored in Windows Credential Manager).
4. Leave **Send Snapshots** disabled if you do not want private CCTV images sent to Telegram servers, or enable it only for confirmed high-severity intrusion alerts.

## 3. Windows Power Management for 24/7 Monitoring

Monitoring stops if the laptop sleeps, hibernates, shuts down, or loses Wi-Fi/LAN connectivity. Meanwhile, your **Hikvision DVR/NVR continues recording independently**.

To run continuously on your HP Spectre x360:
1. Keep the laptop plugged into AC power.
2. Open **Windows Settings -> System -> Power & battery -> Screen, sleep, & hibernate timeouts**:
   - Set **Plugged in -> Put my device to sleep after** to **Never**.
   - Keep **Turn off screen after** at 5â€“10 minutes to save power and OLED/panel life.
3. Under **Control Panel -> Hardware and Sound -> Power Options -> Choose what closing the lid does**, set **When I close the lid (Plugged in)** to **Do nothing** only if you ensure adequate ventilation.
4. Connect the laptop via Ethernet (USB-C adapter) to the **TP-Link Archer C6 V4** if possible for rock-solid zero-drop RTSP streaming.

## 4. Backup & Recovery

Run:
```powershell
.\scripts\backup.ps1
```
This creates an online atomic SQLite backup in `storage/exports/`.

# HIK-AI â€” Known Limitations & Acceptance Checklist

## 1. Known Limitations & Operational Constraints

1. **Laptop Power & Network Dependency**: Monitoring stops when the HP Spectre x360 sleeps, hibernates, shuts down, or disconnects from Wi-Fi/LAN. Your existing Hikvision DVR/NVR remains completely independent and continues recording.
2. **No Live Hikvision Stream Connected Yet**: Real RTSP stream testing (`test-camera.ps1` / Add Camera Wizard) and live multi-camera field testing (daytime, nighttime, rain, insects) require entering your local Hikvision DVR/NVR IP, channel, and credentials directly into the local app or CLI.
3. **Detection Accuracy Cannot Be 100% Guaranteed**: Extremely heavy fog, total IR whiteout, complete occlusion, or tiny distant targets may lower confidence; uncertain person detections are routed to the `uncertain` review queue rather than silently discarded.
4. **System-Level FFmpeg**: Global `ffmpeg` is not installed on Windows `PATH`. HIK-AI uses bundled `av` (PyAV) and `imageio-ffmpeg` inside `.venv` so zero global OS modifications were needed.
5. **Ultralytics AGPL-3.0 Licensing**: Using Ultralytics YOLO26 models requires AGPL-3.0 compliance for open-source/personal use or an Ultralytics Enterprise License for closed-source commercial redistribution.

## 2. Acceptance & Verification Status

| Area | Status | Evidence |
| :--- | :--- | :--- |
| Hardware & environment inspection | **Verified** | `docs/ENVIRONMENT_INSPECTION.md` |
| Monorepo, `.env.example`, `LICENSE`, docs | **Verified** | `README.md`, `docs/*.md` |
| Python 3.12 `.venv` & OpenVINO `CPU`/`GPU` | **Verified** | `OpenVINO 2026.5.0`, `Ultralytics 8.4.230`, `PyTorch 2.15.0+cpu` |
| Hikvision RTSP builder, URL encoding, redaction & vault | **Verified** | `backend/tests/test_rtsp_and_credentials.py` |
| Tracker, false-alarm suppression, zones, line crossing, loitering | **Verified** | `backend/tests/test_tracking_and_rules.py` |
| Evidence snapshots, SHA-256, MP4 clips, notifications | **Verified** | `backend/tests/test_notifications_and_evidence.py` |
| Dataset extraction, dHash dedup, YOLO/CVAT export | **Verified** | `backend/tests/test_datasets.py` |
| FastAPI auth, RBAC, camera/zone API & SQLite WAL | **Verified** | `backend/tests/test_api_and_auth.py` (16/16 pytest passed, Ruff 0 errors) |
| React + TypeScript dashboard & Vitest + Vite build | **Verified** | `npm test` (6/6 passed), `npm run build` succeeded |
| Real hardware YOLO26 OpenVINO benchmark | **Verified** | `storage/exports/benchmark_latest.json` |
| Live Hikvision DVR/NVR RTSP stream & field tests | **Pending User Camera Input** | Ready via UI **Cameras -> Add Camera** or `.\scripts\test-camera.ps1` |

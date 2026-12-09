# Hik-AI — Local-First AI Surveillance for Hikvision CCTV

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![OpenVINO](https://img.shields.io/badge/Intel%20OpenVINO-2026.5-0071C5?logo=intel&logoColor=white)
![YOLO26](https://img.shields.io/badge/Ultralytics-YOLO26-111827)
![License](https://img.shields.io/badge/License-AGPL--3.0-green)

I built **Hik-AI** to upgrade my home **Hikvision DVR/NVR CCTV system** with real-time AI detection—without replacing existing cameras or interrupting the DVR's own continuous recording.

Traditional DVR motion detection constantly triggers false alarms from insects, spider webs, rain, moving trees, pets, shadows, and IR glare. **Hik-AI** consumes read-only RTSP streams locally, runs **Ultralytics YOLO26** accelerated with **Intel OpenVINO**, tracks objects across frames, enforces custom intrusion/line-crossing/loitering rules, preserves SHA-256-verified evidence, and sends instant Telegram alerts.

---

## Key Features

- **Universal RTSP & ONVIF Support (Hikvision-Ready)**: Works with **any ONVIF or RTSP-compatible camera, DVR, or NVR** (Hikvision, Dahua, Reolink, TP-Link Tapo, Ezviz, Imou, Uniview, etc.) with automatic Hikvision channel (`101`/`102`/`201`/`202`) mapping and custom RTSP path support, keeping DVR/NVR recording independent.
- **Intel OpenVINO Acceleration**: Runs **YOLO26** (`yolo26n`, `yolo26s`, `yolo26m`, `yolo26l`, `yolo26x`) on **Intel Iris Xe (`intel:gpu`)** and **Intel CPU (`intel:cpu`)**, with ONNX Runtime and PyTorch fallbacks.
- **False-Alarm Suppression**: Multi-frame temporal persistence, lens-obstruction filtering, exclusion zones, privacy masks, and an uncertain-event review queue.
- **Smart Security & Threat Rules**: Polygon intrusion zones, directional virtual line crossing (`A->B`, `B->A`, `both`), loitering dwell detection, sharp/blunt object detection (`knife`, `baseball_bat`, `scissors`), rapid-approach & altercation motion heuristics, person-fall alerts, unattended bag/package detection, lightweight fire/smoke flicker & plume heuristics, daytime/nighttime schedules, and camera health monitoring.
- **Security & Privacy First**:
  - Camera passwords stored in **Windows Credential Manager** (`keyring`), never in SQLite or logs.
  - Argon2id authentication, RBAC, login rate limiting, and automatic secret redaction.
  - **No facial recognition or biometric tracking**—short-lived within-camera track IDs only.
- **Evidence & Alerts**: Original + AI-annotated snapshots, bounded pre/post-event MP4 clips with SHA-256 hashes, Telegram Bot alerts (opt-in snapshot toggle), Windows desktop toast, browser notifications, MQTT, and SMTP.

---

## Hardware Benchmarks (HP Spectre x360 — i7-1195G7 + Intel Iris Xe)

Measured at `640px` input (`imgsz=640`) on Windows 11 with 16 GB RAM:

| Model | Backend | Device | Avg Latency | P95 Latency | Throughput | Host CPU |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `yolo26n` | OpenVINO | `intel:gpu` (Iris Xe) | **38.11 ms** | 84.95 ms | **26.24 FPS** | 25.0% |
| `yolo26s` | OpenVINO | `intel:gpu` (Iris Xe) | **157.80 ms** | 285.71 ms | **6.34 FPS** | **20.8%** |
| `yolo26s` | PyTorch | `cpu` | 142.82 ms | 190.82 ms | 7.00 FPS | 97.9% |

---

## Setup Guide (Windows)

### Prerequisites
- **Windows 10/11** (64-bit)
- **Python 3.12** (`py -3.12 --version`)
- **Node.js 20+** (`node --version`)
- **Hikvision DVR/NVR or IP Camera** on the same local network with **RTSP enabled** (port `554`)

### Step 1: Clone the Repository
```powershell
git clone https://github.com/<your-username>/Hik-Ai.git
cd Hik-Ai
```

### Step 2: Run Hardware & Environment Check
```powershell
.\scripts\check-hardware.ps1
```

### Step 3: Run Automated Setup
This creates `.venv`, installs Python & Node dependencies, generates `.env` with a fresh JWT secret, initializes the SQLite WAL database, and exports `yolo26s` to OpenVINO:
```powershell
.\scripts\setup.ps1
```

### Step 4: Start Hik-AI
```powershell
.\scripts\start.ps1
```
- **Dashboard**: `http://127.0.0.1:5173`
- **API & Swagger Docs**: `http://127.0.0.1:8000/docs`

### Step 5: Add Your Hikvision Camera
1. Open `http://127.0.0.1:5173` and create your local administrator account.
2. Go to **Cameras → Scan Local Network** (or click **Add Camera**).
3. Enter your DVR/NVR IP (e.g. `192.168.0.171`), channel (`1`, `2`, ...), username, and password (stored in Windows Credential Manager).
4. Click **Test Connection & Live Preview**, then **Save Camera**.

### Optional: Android Mobile App (`mobile_flutter/`)
See [mobile_flutter/README.md](mobile_flutter/README.md) to build and install the Flutter Android client (supports both **Server Mode** with live AI overlays/event snapshots and **Standalone Direct-RTSP Mode**).

### Optional: Docker Deployment
```powershell
cp .env.example .env
docker compose up -d --build
```

---

## Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Hardware & Environment Inspection](docs/ENVIRONMENT_INSPECTION.md)
- [Performance Benchmark Report](docs/PERFORMANCE_BENCHMARK_REPORT.md)
- [Hikvision Camera & RTSP Guide](docs/HIKVISION_GUIDE.md)
- [Security & Operations Guide](docs/SECURITY_AND_OPERATIONS.md)
- [Dataset, Training & Evaluation Guide](docs/MODEL_TRAINING_AND_DATASETS.md)
- [API Reference](docs/API_REFERENCE.md)
- [Known Limitations & Acceptance](docs/KNOWN_LIMITATIONS_AND_ACCEPTANCE.md)

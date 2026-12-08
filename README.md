# Hik-AI — Local-First AI Surveillance & Security Platform for Hikvision CCTV

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![OpenVINO](https://img.shields.io/badge/Intel%20OpenVINO-2026.5-0071C5?logo=intel&logoColor=white)
![YOLO26](https://img.shields.io/badge/Ultralytics-YOLO26-111827)
![License](https://img.shields.io/badge/License-AGPL--3.0-green)

**Hik-AI** is a local-first, production-oriented AI home security and CCTV analytics platform built to upgrade existing **Hikvision DVR/NVR and IP camera** setups without replacing hardware or interrupting existing DVR/NVR recording.

Traditional DVR motion detection triggers constant false alarms from insects, spider webs, rain, moving trees, pets, shadows, and IR glare. **Hik-AI** solves this by running real-time **YOLO26** object detection, **ByteTrack-style temporal tracking**, and **rule-based zone intelligence** locally on standard Intel hardware.

---

## Key Features

- **Non-Invasive Hikvision Integration**: Consumes read-only RTSP streams (TCP/UDP, auto-channel `101`/`102`/`201`/`202` mapping, custom paths) and ONVIF WS-Discovery, keeping your Hikvision DVR/NVR completely independent.
- **Intel OpenVINO Acceleration**: Runs **Ultralytics YOLO26** (`yolo26n`, `yolo26s`, `yolo26m`, `yolo26l`, `yolo26x`) on **Intel Iris Xe (`intel:gpu`)** and **Intel CPU (`intel:cpu`)**, with ONNX Runtime and PyTorch fallbacks.
- **False-Alarm Suppression**: Multi-frame temporal persistence, lens-obstruction filtering, exclusion zones, privacy masks, and an uncertain-event review queue.
- **Smart Security Rules**: Polygon intrusion zones, directional virtual line crossing (`A→B`, `B→A`, `both`), loitering dwell detection, daytime/nighttime schedules, and camera health monitoring.
- **Security & Privacy First**:
  - Camera passwords stored in **Windows Credential Manager** (`keyring`), never in SQLite or logs.
  - Argon2id authentication, RBAC, login rate limiting, and automatic secret redaction.
  - **No facial recognition or biometric tracking**—short-lived within-camera track IDs only.
- **Evidence & Real-Time Alerts**: Original + AI-annotated snapshots, bounded pre/post-event MP4 clips with SHA-256 hashes, Telegram Bot alerts (opt-in snapshot toggle), Windows desktop toast, browser notifications, MQTT, and SMTP.
- **Continuous Improvement**: Local video frame extraction, 64-bit `dHash` deduplication, session-based splits (leakage prevention), CVAT/YOLO export, and fine-tuning/evaluation tools.

---

## Real Hardware Benchmarks (HP Spectre x360 — i7-1195G7 + Intel Iris Xe)

Measured at `640px` input (`imgsz=640`) on Windows 11 with 16 GB RAM:

| Model | Backend | Device | Avg Latency | P95 Latency | Throughput | Host CPU |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `yolo26n` | OpenVINO | `intel:gpu` (Iris Xe) | **38.11 ms** | 84.95 ms | **26.24 FPS** | 25.0% |
| `yolo26s` | OpenVINO | `intel:gpu` (Iris Xe) | **157.80 ms** | 285.71 ms | **6.34 FPS** | **20.8%** |
| `yolo26s` | PyTorch | `cpu` | 142.82 ms | 190.82 ms | 7.00 FPS | 97.9% |

---

## Quick Start (Windows)

```powershell
# 1. Inspect hardware & verify prerequisites
.\scripts\check-hardware.ps1

# 2. Create venv, install dependencies, init SQLite WAL DB, export YOLO26s OpenVINO
.\scripts\setup.ps1

# 3. Start FastAPI backend (127.0.0.1:8000) + React dashboard (127.0.0.1:5173)
.\scripts\start.ps1
```

Open `http://127.0.0.1:5173` in your browser (API docs at `http://127.0.0.1:8000/docs`).

## Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Hardware & Environment Inspection](docs/ENVIRONMENT_INSPECTION.md)
- [Performance Benchmark Report](docs/PERFORMANCE_BENCHMARK_REPORT.md)
- [Hikvision Camera & RTSP Guide](docs/HIKVISION_GUIDE.md)
- [Security & Operations Guide](docs/SECURITY_AND_OPERATIONS.md)
- [Dataset, Training & Evaluation Guide](docs/MODEL_TRAINING_AND_DATASETS.md)
- [API Reference](docs/API_REFERENCE.md)
- [Known Limitations & Acceptance](docs/KNOWN_LIMITATIONS_AND_ACCEPTANCE.md)

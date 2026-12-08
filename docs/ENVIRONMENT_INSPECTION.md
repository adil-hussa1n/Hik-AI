# HIK-AI â€” Environment & Hardware Inspection Report

Inspected on: `2026-12-07`
Workspace: `f:\GITHUB\Hik-Ai`

## 1. Host Hardware & OS

| Component | Measured Value | Engineering Implication |
| :--- | :--- | :--- |
| **Operating System** | Microsoft Windows 11 Home (Build 10.0.26200, 64-bit) | Native Windows deployment primary; Windows Credential Manager (`keyring` / WinVault) supported for encrypted camera credentials. |
| **CPU** | 11th Gen Intel(R) Core(TM) i7-1195G7 @ 2.90GHz (4 cores / 8 threads) | Supports AVX2 / VNNI; OpenVINO CPU inference performs well with FP32/INT8; limit concurrent decoding threads per camera. |
| **GPU** | Intel(R) Iris(R) Xe Graphics (Driver `32.0.101.7088`, ~2 GB reported adapter RAM / shared system memory) | No NVIDIA CUDA GPU present. Use **Intel OpenVINO** (`intel:gpu` / `AUTO`) and benchmark `intel:gpu` (FP16) vs `intel:cpu` (FP32) on real footage. |
| **System RAM** | 16,408,060 KB (~15.65 GB total; ~1.60 GB free at inspection time) | RAM is shared with Iris Xe iGPU and active apps. Strict bounded frame queues (max 2 frames, drop oldest), substream inference (`640px`, 3â€“5 FPS), and explicit GC/memory limits are mandatory. |
| **Storage (`C:`)** | 187.44 GB used / **11.30 GB free** | **CRITICAL:** Do NOT place Python venvs, pip/npm caches, model weights, datasets, or video evidence on `C:`. |
| **Storage (`F:`)** | 89.17 GB used / **161.77 GB free** | Workspace lives on `F:\GITHUB\Hik-Ai`. All venvs, caches (`.cache/`), models (`ai/models/`), datasets (`datasets/`), and evidence (`storage/`) must reside on `F:`. |

## 2. Network Interfaces

| Interface | IPv4 Address | Subnet | Notes |
| :--- | :--- | :--- | :--- |
| **Wi-Fi** | `192.168.0.121` | `192.168.0.0/24` | Local LAN hosting TP-Link Archer C6 V4 / Cudy WR1200 V2 and Hikvision DVR/NVR. |
| **vEthernet (WSL)** | `172.22.144.1` | `172.22.144.0/20` | Internal Hyper-V/WSL bridge; exclude from camera discovery by default. |

## 3. Software & Tooling

| Tool | Status | Notes |
| :--- | :--- | :--- |
| **Python 3.12.10** | Installed (`py -3.12`) | Selected runtime for HIK-AI backend & AI pipeline (broadest wheel compatibility for PyTorch, OpenVINO, ONNX Runtime, Ultralytics, PyAV). |
| **Python 3.13.9** | Installed (Anaconda base) | Available on `PATH`; avoided for primary venv to prevent conda/system conflicts. |
| **Node.js / npm** | `v26.3.0` / `11.16.0` | Ready for Vite + React + TypeScript frontend. |
| **Git** | `2.52.0.windows.1` | Installed. |
| **Docker** | `29.2.0` | Installed for optional containerized deployment. |
| **FFmpeg / FFprobe** | **Not found on `PATH`** | Bundled `av` (PyAV) + `imageio-ffmpeg` (`ffmpeg.exe` inside `.venv`) provide self-contained decoding/clip muxing without altering system settings; system FFmpeg (`winget install Gyan.FFmpeg`) optional upon user approval. |

## 4. Official AI Model Verification

- **Ultralytics YOLO26** (`yolo26n`, `yolo26s`, `yolo26m`, `yolo26l`, `yolo26x`) is officially released and supported in `ultralytics` with native end-to-end (NMS-free) inference, DFL removal, STAL (Small-Target-Aware Label Assignment), and native export to **OpenVINO** (`.xml`/`.bin`) and **ONNX**.
- **License**: Ultralytics YOLO models and library are licensed under **AGPL-3.0** (free for open-source / personal AGPL-3.0 compliant deployment; commercial closed-source requires Ultralytics Enterprise License).
- **Initial Runtime Strategy**:
  1. Benchmark `yolo26n` and `yolo26s` across PyTorch CPU, ONNX Runtime CPU, OpenVINO `CPU`, and OpenVINO `GPU` (Intel Iris Xe FP16) on this exact laptop.
  2. Use Hikvision substream (e.g., `102`) for continuous 3â€“5 FPS detection at `640px`, reserving main stream (`101`) / ROI crops for secondary verification (`yolo26m`) and high-resolution evidence capture.

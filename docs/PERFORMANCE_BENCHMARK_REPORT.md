# HIK-AI â€” Hardware Benchmark & Performance Report

Measured on: **HP Spectre x360 14** (`11th Gen Intel Core i7-1195G7 @ 2.90GHz`, 4C/8T, `Intel Iris Xe Graphics`, `16 GB RAM`, `Windows 11 Home`, `OpenVINO 2026.5.0`, `Ultralytics 8.4.230`).
Source artifact: `storage/exports/benchmark_latest.json` (`imgsz=640`, `20` frames per run after warmup).

## 1. Real Measured Inference Benchmarks

| Model | Backend | Device | Avg Latency (ms) | P95 Latency (ms) | Throughput (FPS) | Host CPU (%) | Process RAM (MB) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `yolo26n` | PyTorch | `cpu` | 72.12 | 89.42 | 13.87 | 87.7% | 455.0 |
| `yolo26n` | ONNX Runtime | `cpu` | 73.00 | 89.88 | 13.70 | 76.8% | 631.4 |
| `yolo26n` | OpenVINO | `intel:cpu` | 61.99 | 88.93 | 16.13 | 31.2% | 685.9 |
| **`yolo26n`** | **OpenVINO** | **`intel:gpu`** | **38.11** | **84.95** | **26.24** | **25.0%** | **859.8** |
| `yolo26s` | PyTorch | `cpu` | 142.82 | 190.82 | 7.00 | 97.9% | 832.0 |
| `yolo26s` | ONNX Runtime | `cpu` | 225.22 | 253.81 | 4.44 | 80.0% | 1093.2 |
| `yolo26s` | OpenVINO | `intel:cpu` | 177.57 | 197.15 | 5.63 | 37.5% | 946.0 |
| **`yolo26s`** | **OpenVINO** | **`intel:gpu`** | **157.80** | **285.71** | **6.34** | **20.8%** | **1020.7** |

## 2. Engineering Conclusions

1. **Intel Iris Xe (`intel:gpu`) via OpenVINO is decisively superior for continuous monitoring**:
   - On `yolo26s`, switching from PyTorch CPU to OpenVINO `intel:gpu` reduces CPU load from **97.9% to 20.8%**, leaving CPU headroom for Hikvision RTSP stream decoding, MP4 evidence encoding, and the web dashboard.
   - `yolo26s` OpenVINO `intel:gpu` sustains **6.34 FPS**, meeting the 3â€“5 detection FPS target for 1â€“2 continuous cameras.
2. **Multi-Camera Scaling Guidance**:
   - **1â€“2 Cameras**: `yolo26s` (`intel:gpu`, 3â€“4 detection FPS per camera).
   - **3â€“6 Cameras**: `yolo26n` (`intel:gpu`, **26.24 FPS** capacity at 38.11 ms avg latency, 25% CPU) with optional asynchronous `yolo26m` ROI verification for uncertain events.
3. **INT8 Quantization Note**:
   - Currently using OpenVINO FP16/FP32. Do not enable INT8 quantization without validating small/distant and nighttime human recall on local Hikvision recordings first.

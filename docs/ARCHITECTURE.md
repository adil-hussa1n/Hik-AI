# HIK-AI â€” System Architecture

HIK-AI is a local-first, modular AI surveillance platform built to augment existing Hikvision CCTV systems without modifying or interrupting DVR/NVR recording.

## 1. High-Level Architecture

```mermaid
flowchart LR
    subgraph LAN["Local Home Network (192.168.0.0/24)"]
        CAM["Hikvision DVR/NVR & IP Cameras\n(RTSP / ONVIF / ISAPI)"]
    end

    subgraph INGEST["Video Ingestion & Buffering"]
        DISC["Discovery Service\n(ONVIF WS-Discovery & LAN Probe)"]
        CFG["Camera Config & WinVault\n(OS Keyring Credential Store)"]
        RTSP["RTSP Stream Manager\n(Substream + Mainstream, Auto-Reconnect)"]
        DEC["Video Decoder (PyAV / OpenCV-FFmpeg)\nBounded Ring Buffer (Pre/Post Event)"]
    end

    subgraph AI["AI & Security Intelligence Pipeline"]
        INF["Hybrid Inference Engine\n(OpenVINO GPU/CPU, ONNX, PyTorch)\nYOLO26s Primary + YOLO26m Verifier"]
        TRK["Object Tracker\n(ByteTrack / IoU Temporal Tracker)"]
        VER["False-Alarm Reduction\n(Multi-frame, Size/Perspective, Zone Masks)"]
        RULE["Security Rule Engine\n(Presence, Intrusion, Line Crossing, Loitering, Health)"]
    end

    subgraph DATA["Persistence, Evidence & Alerts"]
        DB["SQLite (WAL Mode) / PostgreSQL\nSQLAlchemy ORM + Alembic"]
        EVD["Evidence Service\n(Original + Annotated Snapshots, MP4 Clips, SHA-256)"]
        NOTIF["Notification Service\n(Telegram Bot, Web Push, Windows Toast, MQTT/Email)"]
        ML["Dataset, Training & Evaluation\n(CVAT/YOLO Export, Hard-Negative Mining, Rollback)"]
    end

    subgraph UI["Frontend Command Center (React + TypeScript)"]
        WEB["Dashboard, Live Grid (1-9), Zone Editor,\nEvents, AI Models, Datasets, System Health"]
    end

    CAM -->|RTSP TCP| RTSP
    CAM <-->|WS-Discovery| DISC
    CFG --> RTSP
    RTSP --> DEC
    DEC -->|Latest Frame 3-5 FPS| INF
    DEC -->|Pre/Post Ring Buffer| EVD
    INF --> TRK --> VER --> RULE
    RULE --> DB
    RULE --> EVD
    RULE --> NOTIF
    EVD --> DB
    DB --> ML
    WEB <-->|REST /api/v1 & WebSocket| RULE
    WEB <-->|MJPEG / WebRTC / HLS Auth Streams| DEC
```

## 2. Core Design Principles

1. **Non-Invasive Hikvision Integration**: HIK-AI acts strictly as a read-only RTSP consumer (plus optional authorized ONVIF/ISAPI read queries). Existing DVR/NVR continuous recording remains untouched.
2. **Zero Plaintext Credentials in DB/Logs**: Camera passwords and RTSP credentials are stored in Windows Credential Manager via `keyring` (with Fernet fallback only if OS vault is unavailable in headless Docker) and redacted from every log, API response, and error message.
3. **Resource-Aware Bounded Pipeline**:
   - Continuous AI runs on the camera substream (e.g., channel `102`) at configurable 3â€“5 FPS.
   - Bounded latest-frame queues prevent memory growth or stale-frame lag on the 16 GB laptop.
   - Secondary verification (`yolo26m` / main stream ROI) runs asynchronously only for uncertain detections when CPU/RAM headroom allows, never blocking high-confidence alerts.
4. **False-Alarm Suppression Without Blind Spots**:
   - Never relies on raw pixel motion alone.
   - Combines class filtering (`person`, `car`, `motorcycle`, `bicycle`, `cat`, `dog`, `bird`), multi-frame temporal persistence, track velocity/displacement, normalized polygon zones, exclusion masks, and hard-negative review queues.
   - Uncertain detections are queued for human review instead of silently discarded.
5. **Privacy & Ethics**:
   - No facial recognition, biometric identification, or cross-camera persistent tracking.
   - Privacy masks obscure neighboring properties before evidence storage or UI display.
   - Optional Telegram snapshot toggle prevents unintended external image transmission.

## 3. Monorepo Module Map

- `backend/app/auth`: Argon2id hashing, JWT/HTTPOnly session cookies, RBAC (`admin`, `operator`, `viewer`), login rate limiting, audit log middleware.
- `backend/app/cameras`: ONVIF WS-Discovery, subnet port probing (authorized local ranges only), Hikvision RTSP URL builder (`101`/`102`/`201`/`202`...), connection diagnostics, OS keyring credential store.
- `backend/app/streaming`: PyAV/OpenCV RTSP worker threads with exponential backoff reconnection, frozen-frame detector, pre-event circular frame buffer, authenticated low-latency MJPEG/WebSocket/HLS frame delivery.
- `backend/app/inference`: Unified model loader (`OpenVINO`, `ONNX Runtime`, `PyTorch`), warmup, device selector (`intel:gpu`, `intel:cpu`, `cpu`), primary + secondary verification.
- `backend/app/tracking`: ByteTrack-style Kalman/IoU within-camera short-lived track IDs (`T-001`, reset on stream loss).
- `backend/app/rules`: Polygon intrusion, virtual line crossing (A->B, B->A, both), loitering dwell timer, daytime/nighttime schedules, camera health alerts.
- `backend/app/events` & `backend/app/evidence`: Deduplication, severity scoring, unmodified + annotated snapshot capture, pre/post-event H.264/MP4 clip writing, SHA-256 hashing, retention pruning.
- `backend/app/notifications`: Telegram Bot API (optional photo), cooldown & retry queue, Windows desktop notifications, WebSocket live alerts, email/MQTT hooks.
- `backend/app/datasets`, `training`, `evaluation`: Frame extraction with perceptual dedup, CVAT/YOLO export, session-based splits (leakage prevention), benchmark & evaluation metrics.
- `frontend/src`: React 19 + TypeScript + Vite + Tailwind CSS + shadcn-style components + Zustand + TanStack Query + interactive SVG/Canvas zone editor.

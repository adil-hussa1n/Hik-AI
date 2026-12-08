# HIK-AI â€” Architectural Decision Log

## ADR-001: Keep All Venvs, Caches, Models, and Storage on `F:` Drive
- **Context**: Hardware inspection showed `C:` has only 11.30 GB free while `F:` has 161.77 GB free.
- **Decision**: Place `.venv`, `.cache/pip`, `.cache/npm`, `ai/models`, `datasets`, and `storage` under `f:\GITHUB\Hik-Ai\`. Startup/setup scripts explicitly set `PIP_CACHE_DIR`, `npm_config_cache`, and `TORCH_HOME` / `YOLO_CONFIG_DIR` inside `F:\GITHUB\Hik-Ai\.cache\`.
- **Consequence**: Prevents OS disk exhaustion during PyTorch/OpenVINO/Ultralytics installation and long-term evidence recording.

## ADR-002: Use Python 3.12.10 for Backend & AI Runtime
- **Context**: Both Python 3.12.10 (`py -3.12`) and Python 3.13.9 (Anaconda) exist on the host.
- **Decision**: Standardize `.venv` on Python 3.12.10.
- **Consequence**: Avoids Anaconda base pollution and guarantees prebuilt binary wheels for `torch`, `openvino`, `onnxruntime`, `ultralytics`, `av` (PyAV), and `argon2-cffi`.

## ADR-003: Self-Contained Video Pipeline via PyAV (`av`) + OpenCV + `imageio-ffmpeg`
- **Context**: `ffmpeg` and `ffprobe` are not installed globally on `PATH`, and system-level software installs require administrator approval.
- **Decision**: Bundle `av` (PyAV, ships FFmpeg shared libs inside Python wheel), `opencv-python`, and `imageio-ffmpeg` (ships a standalone `ffmpeg.exe` inside `.venv`) for RTSP decoding, probing, H.264 MP4 evidence clip encoding, and HLS/MJPEG streaming, with automatic detection of system `ffmpeg` if the user later installs it.
- **Consequence**: Zero global OS changes required; works out-of-the-box on Windows while retaining full FFmpeg/RTSP TCP support.

## ADR-004: Ultralytics YOLO26 (`yolo26n`, `yolo26s`, `yolo26m`) + OpenVINO Primary Backend
- **Context**: Verified official Ultralytics YOLO26 release supports NMS-free end-to-end detection, STAL (improved small-object detection), and native OpenVINO IR export.
- **Decision**: Use `yolo26s` (OpenVINO FP16/FP32) as the primary continuous inference candidate on substreams (`640px`, 3â€“5 FPS), `yolo26n` as low-resource fallback, and `yolo26m` as asynchronous secondary verifier. Note AGPL-3.0 licensing in `LICENSE`.
- **Consequence**: Eliminates NMS post-processing overhead on CPU/Iris Xe and improves small/distant human detection without GPU lock-in.

## ADR-005: SQLite WAL Mode with Normalized Schema + OS Keyring Credentials
- **Context**: Single-laptop local-first deployment requires zero external DB setup while supporting concurrent asyncio reads and writes, plus future PostgreSQL migration.
- **Decision**: Use SQLAlchemy 2.0 + Alembic with SQLite (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`), keeping all tables portable to PostgreSQL. Store camera secrets in Windows Credential Manager via `keyring` (reference key stored in DB, never plaintext passwords).
- **Consequence**: High concurrency, atomic crash recovery, and zero plaintext passwords at rest.

## ADR-006: Browser Live Streaming via Authenticated Low-Latency MJPEG/WebSocket + Optional HLS/WebRTC
- **Context**: Modern browsers cannot play raw RTSP directly. WebRTC (`aiortc`) adds heavy native dependency complexity on Windows, whereas authenticated MJPEG-over-HTTP + WebSocket JSON detection telemetry delivers <150ms glass-to-glass latency in every browser for 1â€“9 cameras, with optional `ffmpeg` HLS fallback.
- **Decision**: Implement authenticated per-camera MJPEG live streams (`/api/v1/streams/{camera_id}/mjpeg`) paired with WebSocket detection/zone metadata (`/api/v1/ws/live`), plus optional HLS segmenting.
- **Consequence**: Reliable real-time video with crisp vector/canvas bounding boxes and zero codec negotiation failures on Windows.

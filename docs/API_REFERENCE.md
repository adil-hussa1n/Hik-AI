# HIK-AI â€” REST & WebSocket API Reference

Interactive OpenAPI documentation is automatically served at `http://127.0.0.1:8000/docs` when the backend is running.

## Endpoint Groups

| Prefix | Purpose |
| :--- | :--- |
| `/api/v1/auth` | Setup status, initial admin setup, Argon2id login, current user, audit logs |
| `/api/v1/discovery` | Local network interfaces, ONVIF WS-Discovery, authorized subnet scan |
| `/api/v1/devices` | Parent DVR/NVR/IP camera hosts |
| `/api/v1/cameras` | Camera CRUD, test connection & preview, enable/disable, restart, health history |
| `/api/v1/streams` | Authenticated MJPEG live feeds, snapshot capture, runtime states |
| `/api/v1/zones` | Normalized polygon, rectangle, line, exclusion & privacy mask zones |
| `/api/v1/rules` | Human presence, intrusion, line crossing, loitering & schedule rules |
| `/api/v1/events` | Filtered security events, stats, reviews, deletion |
| `/api/v1/evidence` | Authenticated snapshot & MP4 clip downloads, retention enforcement |
| `/api/v1/notifications` | Telegram/Toast/MQTT/SMTP configs, test delivery, delivery history |
| `/api/v1/models` | YOLO26 candidate registry, OpenVINO device detection, model switch & rollback |
| `/api/v1/benchmarks` | On-device hardware benchmark execution & historical results |
| `/api/v1/datasets` | Local video extraction, dHash dedup, annotation saving, YOLO/CVAT export |
| `/api/v1/training` | Fine-tuning run history |
| `/api/v1/evaluation` | Precision, recall, F1, mAP50, mAP50-95, FP/camera-hour reports |
| `/api/v1/system` | Live CPU/RAM/disk/database health, SQLite backup |
| `/api/v1/settings` | Timezone, retention, inference & evidence settings |
| `/api/v1/ws/live` | Token-authenticated WebSocket for live detections, security alerts & stream state |

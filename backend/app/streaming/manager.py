"""Real-time RTSP / local-video stream workers, bounded ring buffers, AI pipeline & WebSocket hub."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import av
import cv2
import numpy as np

from app.core.config import get_settings
from app.core.logging_config import redact_sensitive_text
from app.database.models import (
    Camera,
    CameraHealthRecord,
    EventEvidence,
    NotificationConfig,
    NotificationDelivery,
    SecurityEvent,
)
from app.database.session import AsyncSessionLocal
from app.evidence.recorder import save_event_snapshots, write_mp4_clip
from app.inference.engine import inference_registry
from app.notifications.service import format_security_alert_message, notification_dispatcher
from app.rules.engine import RuleTrigger, SecurityRuleEvaluator
from app.rules.false_alarm import apply_privacy_masks, detect_fire_smoke_heuristic
from app.tracking.tracker import CameraTracker

logger = logging.getLogger("hik_ai.streaming")


class WebSocketHub:
    """Broadcasts real-time detection metadata, events, and system health to connected UI clients."""

    def __init__(self) -> None:
        self._connections: set[Any] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: Any) -> None:
        await ws.accept()
        async with self._lock:
            self._connections.add(ws)

    async def disconnect(self, ws: Any) -> None:
        async with self._lock:
            self._connections.discard(ws)

    async def broadcast(self, message: dict) -> None:
        async with self._lock:
            targets = list(self._connections)
        dead: list[Any] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.discard(ws)


ws_hub = WebSocketHub()


@dataclass
class CameraRuntimeConfig:
    camera_id: int
    name: str
    stream_url: str
    transport: str = "tcp"
    is_test_source: bool = False
    detection_fps: float = 4.0
    model_name: str = "yolo26s"
    confidence_threshold: float = 0.40
    min_box_area_ratio: float = 0.0008
    zones: list[dict] = field(default_factory=list)
    rules: list[dict] = field(default_factory=list)
    main_stream_url: str | None = field(default=None, repr=False)


class CameraStreamWorker:
    """Dedicated camera worker: decodes frames, buffers pre-event clip, runs AI + rules."""

    def __init__(self, cfg: CameraRuntimeConfig, loop: asyncio.AbstractEventLoop) -> None:
        self.cfg = cfg
        self._loop = loop
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._frame_lock = threading.Lock()
        self._ai_lock = threading.Lock()
        self._pending_ai_frame: np.ndarray | None = None
        self._ai_thread: threading.Thread | None = None
        self._main_frame: tuple[float, np.ndarray] | None = None

        self.latest_jpeg: bytes | None = None
        self.latest_frame_bgr: np.ndarray | None = None
        self.latest_tracks: list[dict] = []
        self.status: str = "connecting"
        self.error_message: str = ""
        self.fps_actual: float = 0.0
        self.inference_latency_ms: float = 0.0
        self.dropped_frames: int = 0
        self.reconnect_count: int = 0
        self.frozen_detected: bool = False
        self.degradation_score: float = 0.0
        self.active_person_count: int = 0
        self.started_at: float = time.monotonic()

        # Bounded circular pre-event buffer (~40 frames = ~5s at 8fps sampled)
        self._ring_buffer: deque[np.ndarray] = deque(maxlen=40)
        self._tracker = CameraTracker(
            high_conf_thresh=0.22,
            low_conf_thresh=0.15,
        )
        self._rule_eval = SecurityRuleEvaluator(timezone=get_settings().timezone)
        self._last_gray_small: np.ndarray | None = None
        self._frozen_since: float | None = None
        self._fs_prev_gray: np.ndarray | None = None
        self._fire_hits: int = 0
        self._smoke_hits: int = 0
        self._last_fs_alert_ts: float = 0.0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name=f"cam-worker-{self.cfg.camera_id}",
            daemon=True,
        )
        self._ai_thread = threading.Thread(
            target=self._ai_loop,
            name=f"cam-ai-{self.cfg.camera_id}",
            daemon=True,
        )
        self._thread.start()
        self._ai_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=4.0)
        if self._ai_thread and self._ai_thread.is_alive():
            self._ai_thread.join(timeout=4.0)

    def get_snapshot_state(self) -> dict:
        return {
            "camera_id": self.cfg.camera_id,
            "name": self.cfg.name,
            "is_test_source": self.cfg.is_test_source,
            "status": self.status,
            "error_message": self.error_message,
            "fps_actual": round(self.fps_actual, 2),
            "inference_latency_ms": round(self.inference_latency_ms, 2),
            "dropped_frames": self.dropped_frames,
            "reconnect_count": self.reconnect_count,
            "frozen_detected": self.frozen_detected,
            "degradation_score": round(self.degradation_score, 3),
            "active_person_count": self.active_person_count,
            "uptime_seconds": int(time.monotonic() - self.started_at),
            "tracks": self.latest_tracks,
        }

    def offer_main_frame(self, frame: np.ndarray) -> None:
        with self._frame_lock:
            self._main_frame = (time.monotonic(), frame)

    def _inference_frame(self, substream: np.ndarray) -> np.ndarray:
        with self._frame_lock:
            candidate = self._main_frame
            self._main_frame = None
        if candidate is not None:
            received, frame = candidate
            if time.monotonic() - received <= 0.5 and frame.size > substream.size:
                return frame
        return substream

    def _update_jpeg(self, frame_bgr: np.ndarray) -> None:
        privacy_zones = [z for z in self.cfg.zones if z.get("zone_type") == "privacy_mask"]
        safe_frame = apply_privacy_masks(frame_bgr, privacy_zones)
        ok, buf = cv2.imencode(".jpg", safe_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        if ok:
            with self._frame_lock:
                self.latest_jpeg = buf.tobytes()
                self.latest_frame_bgr = safe_frame

    def _check_frozen_and_degraded(self, frame_bgr: np.ndarray, now_ts: float) -> None:
        small = cv2.cvtColor(cv2.resize(frame_bgr, (96, 54)), cv2.COLOR_BGR2GRAY)
        stddev = float(np.std(small))
        # Severe image degradation (e.g., total blackness/whiteout/lens smear), never claiming tampering
        self.degradation_score = round(max(0.0, 1.0 - min(stddev / 25.0, 1.0)), 3)

        if self._last_gray_small is not None and not self.cfg.is_test_source:
            diff = float(np.mean(np.abs(small.astype(np.float32) - self._last_gray_small.astype(np.float32))))
            if diff < 0.25:
                if self._frozen_since is None:
                    self._frozen_since = now_ts
                elif now_ts - self._frozen_since > 20.0:
                    self.frozen_detected = True
            else:
                self._frozen_since = None
                self.frozen_detected = False
        self._last_gray_small = small

    def _run_loop(self) -> None:
        settings = get_settings()
        backoff = 2.0
        while not self._stop_event.is_set():
            container = None
            try:
                self.status = "connecting"
                self.error_message = ""
                if self.cfg.is_test_source:
                    container = av.open(self.cfg.stream_url)
                else:
                    container = av.open(
                        self.cfg.stream_url,
                        options={
                            "stimeout": "8000000",
                            "rtsp_transport": self.cfg.transport,
                            "fflags": "nobuffer",
                            "flags": "low_delay",
                        },
                        timeout=8.0,
                    )

                self.status = "online"
                backoff = 2.0
                self._tracker.reset()

                last_infer_ts = 0.0
                last_ring_ts = 0.0
                last_health_ts = 0.0
                frame_counter = 0
                fps_window_start = time.monotonic()
                infer_interval = 1.0 / max(0.5, self.cfg.detection_fps)

                runner = inference_registry.get_or_create(
                    model_name=self.cfg.model_name,
                    backend=settings.default_inference_backend,  # type: ignore[arg-type]
                    device=settings.default_device,
                    imgsz=settings.default_imgsz,
                    load_now=True,
                )

                for frame in container.decode(video=0):
                    if self._stop_event.is_set():
                        break
                    now_mono = time.monotonic()
                    frame_counter += 1
                    elapsed_fps = now_mono - fps_window_start
                    if elapsed_fps >= 2.0:
                        self.fps_actual = frame_counter / elapsed_fps
                        frame_counter = 0
                        fps_window_start = now_mono

                    frame_bgr = frame.to_ndarray(format="bgr24")
                    self._update_jpeg(frame_bgr)

                    if now_mono - last_ring_ts >= 0.125:
                        self._ring_buffer.append(frame_bgr)
                        last_ring_ts = now_mono

                    if now_mono - last_infer_ts >= infer_interval:
                        last_infer_ts = now_mono
                        self._check_frozen_and_degraded(frame_bgr, time.time())

                        out = runner.predict(
                            self._inference_frame(frame_bgr),
                            conf_threshold=max(0.18, self.cfg.confidence_threshold - 0.16),
                        )
                        self.inference_latency_ms = out.latency_ms
                        tracks = self._tracker.update(out.detections, now_ts=time.time())
                        self.active_person_count = sum(1 for t in tracks if t.class_name == "person")
                        self.latest_tracks = [
                            {
                                "track_id": t.track_id,
                                "class_name": t.class_name,
                                "confidence": round(t.confidence, 3),
                                "bbox_xyxy": [round(v, 4) for v in t.bbox_xyxy],
                                "hits": t.hits,
                                "age_seconds": round(t.age_seconds, 1),
                            }
                            for t in tracks
                            if (t.class_name == "person" and t.confidence >= self.cfg.confidence_threshold)
                            or (t.class_name != "person" and t.confidence >= 0.22)
                        ]

                        triggers = self._rule_eval.evaluate(
                            camera_id=self.cfg.camera_id,
                            tracks=tracks,
                            zones=self.cfg.zones,
                            rules=self.cfg.rules,
                            camera_conf=self.cfg.confidence_threshold,
                            min_box_area_ratio=self.cfg.min_box_area_ratio,
                            now_ts=time.time(),
                        )
                        fire_hit, smoke_hit, self._fs_prev_gray = detect_fire_smoke_heuristic(
                            frame_bgr, self._fs_prev_gray
                        )
                        self._fire_hits = self._fire_hits + 1 if fire_hit else 0
                        self._smoke_hits = self._smoke_hits + 1 if smoke_hit else 0
                        now_fs = time.time()
                        if self._fire_hits >= 3 and (now_fs - self._last_fs_alert_ts) >= 60.0:
                            self._last_fs_alert_ts = now_fs
                            triggers.append(
                                RuleTrigger(
                                    event_type="fire_detected",
                                    severity="critical",
                                    zone_id=None,
                                    zone_name="Monitored Area",
                                    track_id="FS-FIRE",
                                    object_class="fire",
                                    confidence=0.80,
                                    duration_seconds=0.0,
                                    is_uncertain=False,
                                    metadata={"note": "Sustained flame-flicker heuristic triggered"},
                                )
                            )
                        elif self._smoke_hits >= 4 and (now_fs - self._last_fs_alert_ts) >= 60.0:
                            self._last_fs_alert_ts = now_fs
                            triggers.append(
                                RuleTrigger(
                                    event_type="smoke_detected",
                                    severity="high",
                                    zone_id=None,
                                    zone_name="Monitored Area",
                                    track_id="FS-SMOKE",
                                    object_class="smoke",
                                    confidence=0.75,
                                    duration_seconds=0.0,
                                    is_uncertain=False,
                                    metadata={"note": "Expanding smoke-plume heuristic triggered"},
                                )
                            )
                        if triggers:
                            clip_frames = list(self._ring_buffer)
                            asyncio.run_coroutine_threadsafe(
                                self._persist_triggers(
                                    triggers=triggers,
                                    frame_bgr=frame_bgr,
                                    tracks_payload=self.latest_tracks,
                                    clip_frames=clip_frames,
                                    model_version=f"{out.model_name}:{out.backend}:{out.device}",
                                ),
                                self._loop,
                            )

                        asyncio.run_coroutine_threadsafe(
                            ws_hub.broadcast({"type": "detections", "data": self.get_snapshot_state()}),
                            self._loop,
                        )

                    if now_mono - last_health_ts >= 30.0:
                        last_health_ts = now_mono
                        asyncio.run_coroutine_threadsafe(self._record_health(), self._loop)

                # Loop local test video cleanly if test source
                if self.cfg.is_test_source and not self._stop_event.is_set():
                    time.sleep(0.5)
                    continue
            except Exception as exc:
                self.status = "offline"
                self.reconnect_count += 1
                self.error_message = redact_sensitive_text(str(exc))
                logger.warning("Camera %s (%s) stream error: %s", self.cfg.camera_id, self.cfg.name, self.error_message)
                asyncio.run_coroutine_threadsafe(self._record_health(), self._loop)
            finally:
                if container is not None:
                    try:
                        container.close()
                    except Exception:
                        pass

            if not self._stop_event.is_set():
                self._stop_event.wait(backoff)
                backoff = min(30.0, backoff * 1.5)

        self.status = "stopped"

    def _ai_loop(self) -> None:
        """Run AI inference asynchronously on latest frame without blocking RTSP decoding."""
        settings = get_settings()
        runner = inference_registry.get_or_create(
            model_name=self.cfg.model_name,
            backend=settings.default_inference_backend,  # type: ignore[arg-type]
            device=settings.default_device,
            imgsz=settings.default_imgsz,
            load_now=True,
        )
        while not self._stop_event.is_set():
            frame_bgr: np.ndarray | None = None
            with self._ai_lock:
                if self._pending_ai_frame is not None:
                    frame_bgr = self._pending_ai_frame
                    self._pending_ai_frame = None
            if frame_bgr is None:
                self._stop_event.wait(0.03)
                continue

            try:
                self._check_frozen_and_degraded(frame_bgr, time.time())
                out = runner.predict(
                    frame_bgr,
                    conf_threshold=max(0.18, self.cfg.confidence_threshold - 0.16),
                )
                self.inference_latency_ms = out.latency_ms
                tracks = self._tracker.update(out.detections, now_ts=time.time())
                self.active_person_count = sum(1 for t in tracks if t.class_name == "person")
                self.latest_tracks = [
                    {
                        "track_id": t.track_id,
                        "class_name": t.class_name,
                        "confidence": round(t.confidence, 3),
                        "bbox_xyxy": [round(v, 4) for v in t.bbox_xyxy],
                        "hits": t.hits,
                        "age_seconds": round(t.age_seconds, 1),
                    }
                    for t in tracks
                    if (t.class_name == "person" and t.confidence >= self.cfg.confidence_threshold)
                    or (t.class_name != "person" and t.confidence >= 0.22)
                ]

                triggers = self._rule_eval.evaluate(
                    camera_id=self.cfg.camera_id,
                    tracks=tracks,
                    zones=self.cfg.zones,
                    rules=self.cfg.rules,
                    camera_conf=self.cfg.confidence_threshold,
                    min_box_area_ratio=self.cfg.min_box_area_ratio,
                    now_ts=time.time(),
                )
                fire_hit, smoke_hit, self._fs_prev_gray = detect_fire_smoke_heuristic(
                    frame_bgr, self._fs_prev_gray
                )
                self._fire_hits = self._fire_hits + 1 if fire_hit else 0
                self._smoke_hits = self._smoke_hits + 1 if smoke_hit else 0
                now_fs = time.time()
                if self._fire_hits >= 3 and (now_fs - self._last_fs_alert_ts) >= 60.0:
                    self._last_fs_alert_ts = now_fs
                    triggers.append(
                        RuleTrigger(
                            event_type="fire_detected",
                            severity="critical",
                            zone_id=None,
                            zone_name="Monitored Area",
                            track_id="FS-FIRE",
                            object_class="fire",
                            confidence=0.80,
                            duration_seconds=0.0,
                            is_uncertain=False,
                            metadata={"note": "Sustained flame-flicker heuristic triggered"},
                        )
                    )
                elif self._smoke_hits >= 4 and (now_fs - self._last_fs_alert_ts) >= 60.0:
                    self._last_fs_alert_ts = now_fs
                    triggers.append(
                        RuleTrigger(
                            event_type="smoke_detected",
                            severity="high",
                            zone_id=None,
                            zone_name="Monitored Area",
                            track_id="FS-SMOKE",
                            object_class="smoke",
                            confidence=0.75,
                            duration_seconds=0.0,
                            is_uncertain=False,
                            metadata={"note": "Expanding smoke-plume heuristic triggered"},
                        )
                    )
                if triggers:
                    clip_frames = list(self._ring_buffer)
                    asyncio.run_coroutine_threadsafe(
                        self._persist_triggers(
                            triggers=triggers,
                            frame_bgr=frame_bgr,
                            tracks_payload=self.latest_tracks,
                            clip_frames=clip_frames,
                            model_version=f"{out.model_name}:{out.backend}:{out.device}",
                        ),
                        self._loop,
                    )

                asyncio.run_coroutine_threadsafe(
                    ws_hub.broadcast({"type": "detections", "data": self.get_snapshot_state()}),
                    self._loop,
                )
            except Exception as exc:
                logger.debug("AI loop error on cam %s: %s", self.cfg.camera_id, exc)

    async def _record_health(self) -> None:
        try:
            async with AsyncSessionLocal() as session:
                cam = await session.get(Camera, self.cfg.camera_id)
                if cam:
                    cam.status = self.status
                session.add(
                    CameraHealthRecord(
                        camera_id=self.cfg.camera_id,
                        status=self.status,
                        fps_actual=self.fps_actual,
                        inference_latency_ms=self.inference_latency_ms,
                        dropped_frames=self.dropped_frames,
                        reconnect_count=self.reconnect_count,
                        frozen_detected=self.frozen_detected,
                        degradation_score=self.degradation_score,
                        message=self.error_message[:250],
                    )
                )
                await session.commit()
        except Exception as exc:
            logger.debug("Health persist skipped: %s", exc)

    async def _persist_triggers(
        self,
        triggers: list,
        frame_bgr: np.ndarray,
        tracks_payload: list[dict],
        clip_frames: list[np.ndarray],
        model_version: str,
    ) -> None:
        settings = get_settings()
        privacy_zones = [z for z in self.cfg.zones if z.get("zone_type") == "privacy_mask"]

        for trig in triggers:
            event_uid = f"evt_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            occurred_at = datetime.now(UTC)

            snap_items = await asyncio.to_thread(
                save_event_snapshots,
                event_uid,
                self.cfg.camera_id,
                self.cfg.name,
                frame_bgr,
                tracks_payload,
                self.cfg.zones,
                settings.timezone,
                True,
            )
            clip_item = await asyncio.to_thread(
                write_mp4_clip,
                event_uid,
                self.cfg.camera_id,
                clip_frames,
                8.0,
                privacy_zones,
                settings.timezone,
                True,
            )

            ann_path = next((s.file_path for s in snap_items if s.evidence_type == "snapshot_annotated"), None)

            async with AsyncSessionLocal() as session:
                ev = SecurityEvent(
                    event_uid=event_uid,
                    camera_id=self.cfg.camera_id,
                    camera_name=self.cfg.name,
                    zone_name=trig.zone_name,
                    event_type=trig.event_type,
                    severity=trig.severity,
                    confidence=round(trig.confidence, 4),
                    model_version=model_version,
                    track_id=trig.track_id,
                    duration_seconds=trig.duration_seconds,
                    object_class=trig.object_class,
                    is_uncertain=trig.is_uncertain,
                    alert_status="pending",
                    review_status="uncertain" if trig.is_uncertain else "unreviewed",
                    metadata_json=trig.metadata,
                    occurred_at=occurred_at,
                )
                session.add(ev)
                await session.flush()

                for item in snap_items + ([clip_item] if clip_item else []):
                    session.add(
                        EventEvidence(
                            event_id=ev.id,
                            evidence_type=item.evidence_type,
                            file_path=item.file_path,
                            file_size_bytes=item.file_size_bytes,
                            sha256_hash=item.sha256_hash,
                        )
                    )

                from sqlalchemy import select

                from app.cameras.credentials import get_credential_store

                cred_store = get_credential_store()
                cfgs = (await session.scalars(select(NotificationConfig))).all()
                cfg_dicts = []
                for c in cfgs:
                    secret_token = ""
                    if c.secret_ref:
                        sec = cred_store.get_secret(c.secret_ref)
                        secret_token = sec.password if sec else ""
                    cfg_dicts.append(
                        {
                            "channel": c.channel,
                            "is_enabled": c.is_enabled,
                            "send_snapshots": c.send_snapshots,
                            "cooldown_seconds": c.cooldown_seconds,
                            "min_severity": c.min_severity,
                            "event_types": c.event_types,
                            "camera_ids": c.camera_ids,
                            "settings_json": c.settings_json,
                            "secret_token": secret_token,
                        }
                    )
                msg_text = format_security_alert_message(
                    event_type=trig.event_type,
                    camera_name=self.cfg.name,
                    zone_name=trig.zone_name,
                    confidence=trig.confidence,
                    occurred_at=occurred_at,
                    timezone=settings.timezone,
                    duration_seconds=trig.duration_seconds,
                )
                deliveries = await notification_dispatcher.dispatch_event_notifications(
                    configs=cfg_dicts,
                    camera_id=self.cfg.camera_id,
                    event_type=trig.event_type,
                    severity=trig.severity,
                    message_text=msg_text,
                    snapshot_path=ann_path,
                )
                for d in deliveries:
                    session.add(
                        NotificationDelivery(
                            event_id=ev.id,
                            channel=d.channel,
                            recipient=d.recipient,
                            status=d.status,
                            attempts=d.attempts,
                            latency_ms=d.latency_ms,
                            error_message=d.error_message[:250],
                        )
                    )
                ev.alert_status = "sent" if any(d.status == "sent" for d in deliveries) else "logged"
                await session.commit()

                await ws_hub.broadcast(
                    {
                        "type": "security_event",
                        "data": {
                            "id": ev.id,
                            "event_uid": ev.event_uid,
                            "camera_id": ev.camera_id,
                            "camera_name": ev.camera_name,
                            "zone_name": ev.zone_name,
                            "event_type": ev.event_type,
                            "severity": ev.severity,
                            "confidence": ev.confidence,
                            "occurred_at": occurred_at.isoformat(),
                            "is_uncertain": ev.is_uncertain,
                        },
                    }
                )


class StreamManager:
    """Manages all active camera stream workers."""

    def __init__(self) -> None:
        self._workers: dict[int, CameraStreamWorker] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def start_camera(self, cfg: CameraRuntimeConfig) -> None:
        if self._loop is None:
            self._loop = asyncio.get_running_loop()
        self.stop_camera(cfg.camera_id)
        worker = CameraStreamWorker(cfg, self._loop)
        self._workers[cfg.camera_id] = worker
        worker.start()

    def stop_camera(self, camera_id: int) -> None:
        worker = self._workers.pop(camera_id, None)
        if worker:
            worker.stop()

    def stop_all(self) -> None:
        for cid in list(self._workers.keys()):
            self.stop_camera(cid)

    def get_worker(self, camera_id: int) -> CameraStreamWorker | None:
        return self._workers.get(camera_id)

    def list_states(self) -> list[dict]:
        return [w.get_snapshot_state() for w in self._workers.values()]


stream_manager = StreamManager()

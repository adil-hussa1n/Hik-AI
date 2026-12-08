"""Evidence capture: original/annotated snapshots, pre/post-event MP4 clips, SHA-256 & retention."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np

from app.core.config import get_settings
from app.rules.false_alarm import apply_privacy_masks

logger = logging.getLogger("hik_ai.evidence")


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def annotate_frame(
    frame_bgr: np.ndarray,
    tracks_payload: list[dict],
    zones: list[dict],
    banner_text: str,
) -> np.ndarray:
    """Render bounding boxes, confidence, track IDs, and zones onto a copy of frame."""
    canvas = frame_bgr.copy()
    h, w = canvas.shape[:2]

    for zone in zones:
        if not zone.get("is_enabled", True) or zone.get("zone_type") == "privacy_mask":
            continue
        pts = zone.get("points") or []
        if len(pts) >= 2:
            poly = np.array([[int(p["x"] * w), int(p["y"] * h)] for p in pts], dtype=np.int32)
            color = (0, 165, 255) if zone.get("zone_type") == "line" else (68, 68, 239)
            if len(pts) == 2:
                cv2.line(canvas, tuple(poly[0]), tuple(poly[1]), color, 2)
            else:
                cv2.polylines(canvas, [poly], isClosed=True, color=color, thickness=2)

    for trk in tracks_payload:
        x1, y1, x2, y2 = trk["bbox_xyxy"]
        px1, py1, px2, py2 = int(x1 * w), int(y1 * h), int(x2 * w), int(y2 * h)
        is_person = trk["class_name"] == "person"
        box_color = (56, 189, 248) if not is_person else (34, 197, 94)
        cv2.rectangle(canvas, (px1, py1), (px2, py2), box_color, 2)
        label = f"{trk['class_name']} {trk['track_id']} {int(trk['confidence'] * 100)}%"
        cv2.rectangle(canvas, (px1, max(0, py1 - 22)), (min(w, px1 + 210), py1), box_color, -1)
        cv2.putText(canvas, label, (px1 + 4, max(14, py1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (10, 10, 10), 1, cv2.LINE_AA)

    cv2.rectangle(canvas, (0, 0), (w, 28), (15, 23, 42), -1)
    cv2.putText(canvas, banner_text, (10, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (248, 250, 252), 1, cv2.LINE_AA)
    return canvas


@dataclass(slots=True)
class SavedEvidenceItem:
    evidence_type: str
    file_path: str
    file_size_bytes: int
    sha256_hash: str


def save_event_snapshots(
    event_uid: str,
    camera_id: int,
    camera_name: str,
    frame_bgr: np.ndarray,
    tracks_payload: list[dict],
    zones: list[dict],
    timezone: str = "Asia/Dhaka",
    compute_hash: bool = True,
) -> list[SavedEvidenceItem]:
    """Save privacy-masked original snapshot and AI-annotated snapshot."""
    settings = get_settings()
    local_dt = datetime.now(ZoneInfo(timezone))
    day_dir = settings.snapshots_dir / f"cam_{camera_id}" / local_dt.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)

    privacy_zones = [z for z in zones if z.get("zone_type") == "privacy_mask"]
    clean_frame = apply_privacy_masks(frame_bgr, privacy_zones)

    orig_path = day_dir / f"{event_uid}_orig.jpg"
    ann_path = day_dir / f"{event_uid}_ann.jpg"

    cv2.imwrite(str(orig_path), clean_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])

    banner = f"HIK-AI | {camera_name} | {local_dt.strftime('%Y-%m-%d %H:%M:%S %Z')}"
    annotated = annotate_frame(clean_frame, tracks_payload, zones, banner)
    cv2.imwrite(str(ann_path), annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

    items: list[SavedEvidenceItem] = []
    for ev_type, path in (("snapshot_original", orig_path), ("snapshot_annotated", ann_path)):
        items.append(
            SavedEvidenceItem(
                evidence_type=ev_type,
                file_path=str(path),
                file_size_bytes=path.stat().st_size,
                sha256_hash=compute_sha256(path) if compute_hash else "",
            )
        )
    return items


def write_mp4_clip(
    event_uid: str,
    camera_id: int,
    frames_bgr: list[np.ndarray],
    fps: float = 8.0,
    privacy_zones: list[dict] | None = None,
    timezone: str = "Asia/Dhaka",
    compute_hash: bool = True,
) -> SavedEvidenceItem | None:
    """Write buffered pre/post-event frames into a browser-compatible MP4 clip."""
    if not frames_bgr:
        return None
    settings = get_settings()
    local_dt = datetime.now(ZoneInfo(timezone))
    day_dir = settings.recordings_dir / f"cam_{camera_id}" / local_dt.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    out_path = day_dir / f"{event_uid}.mp4"

    h, w = frames_bgr[0].shape[:2]
    safe_fps = max(2.0, min(30.0, float(fps)))

    try:
        import av

        container = av.open(str(out_path), mode="w")
        stream = container.add_stream("libx264", rate=int(round(safe_fps)))
        stream.width = w - (w % 2)
        stream.height = h - (h % 2)
        stream.pix_fmt = "yuv420p"
        stream.options = {"preset": "ultrafast", "crf": "25"}

        for raw in frames_bgr:
            masked = apply_privacy_masks(raw, privacy_zones or [])
            if masked.shape[1] != stream.width or masked.shape[0] != stream.height:
                masked = cv2.resize(masked, (stream.width, stream.height))
            rgb = cv2.cvtColor(masked, cv2.COLOR_BGR2RGB)
            av_frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
            for packet in stream.encode(av_frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
        container.close()
    except Exception as exc:
        logger.warning("PyAV H.264 clip encode failed (%s); using OpenCV mp4v fallback", exc)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out_path), fourcc, safe_fps, (w, h))
        for raw in frames_bgr:
            masked = apply_privacy_masks(raw, privacy_zones or [])
            writer.write(masked)
        writer.release()

    if not out_path.exists() or out_path.stat().st_size == 0:
        return None

    return SavedEvidenceItem(
        evidence_type="video_clip",
        file_path=str(out_path),
        file_size_bytes=out_path.stat().st_size,
        sha256_hash=compute_sha256(out_path) if compute_hash else "",
    )


def enforce_retention_policy(retention_days: int = 30, max_storage_gb: float = 50.0) -> dict:
    """Prune expired evidence files and keep storage below configured quota."""
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(days=max(1, retention_days))
    deleted_files = 0
    reclaimed_bytes = 0

    all_files: list[tuple[float, int, Path]] = []
    for root in (settings.snapshots_dir, settings.recordings_dir):
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file() or p.name == ".gitkeep":
                continue
            stat = p.stat()
            mtime = datetime.fromtimestamp(stat.st_mtime, tz=UTC)
            if mtime < cutoff:
                try:
                    p.unlink()
                    deleted_files += 1
                    reclaimed_bytes += stat.st_size
                except OSError:
                    pass
            else:
                all_files.append((stat.st_mtime, stat.st_size, p))

    max_bytes = int(max_storage_gb * 1024 * 1024 * 1024)
    total_bytes = sum(item[1] for item in all_files)
    if total_bytes > max_bytes:
        all_files.sort(key=lambda x: x[0])  # Oldest first
        for _, size, path in all_files:
            if total_bytes <= max_bytes:
                break
            try:
                path.unlink()
                total_bytes -= size
                deleted_files += 1
                reclaimed_bytes += size
            except OSError:
                pass

    return {
        "deleted_files": deleted_files,
        "reclaimed_mb": round(reclaimed_bytes / (1024 * 1024), 2),
        "remaining_mb": round(total_bytes / (1024 * 1024), 2),
    }

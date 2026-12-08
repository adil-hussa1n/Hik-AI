"""Within-camera short-lived object tracker (ByteTrack-inspired two-stage IoU matching).

Provides temporary track IDs (T-1, T-2, ...) for temporal consistency,
line-crossing trajectory checks, and loitering timers.
Never performs biometric, facial, or cross-camera identity tracking.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.inference.engine import RawDetection


def _iou(box_a: tuple[float, float, float, float], box_b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


@dataclass(slots=True)
class TrackedObject:
    track_id: str
    class_name: str
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float
    max_confidence: float
    first_seen_ts: float
    last_seen_ts: float
    hits: int = 1
    consecutive_hits: int = 1
    missed_frames: int = 0
    centroid_history: deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=30))
    zone_enter_ts: dict[int, float] = field(default_factory=dict)

    @property
    def centroid(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox_xyxy
        return ((x1 + x2) * 0.5, (y1 + y2) * 0.5)

    @property
    def footpoint(self) -> tuple[float, float]:
        """Bottom-center anchor used for accurate ground-plane zone membership."""
        x1, y1, x2, y2 = self.bbox_xyxy
        return ((x1 + x2) * 0.5, y2)

    @property
    def age_seconds(self) -> float:
        return max(0.0, self.last_seen_ts - self.first_seen_ts)


class CameraTracker:
    """Two-stage ByteTrack-style tracker scoped strictly to a single camera session."""

    def __init__(
        self,
        high_conf_thresh: float = 0.35,
        low_conf_thresh: float = 0.18,
        iou_thresh: float = 0.25,
        max_missed_frames: int = 8,
    ) -> None:
        self.high_conf_thresh = high_conf_thresh
        self.low_conf_thresh = low_conf_thresh
        self.iou_thresh = iou_thresh
        self.max_missed_frames = max_missed_frames
        self._next_id = 1
        self._pending_motorcycles: list[RawDetection] = []
        self._tracks: dict[str, TrackedObject] = {}

    def reset(self) -> None:
        self._tracks.clear()
        self._pending_motorcycles.clear()

    def _match(
        self,
        track_ids: list[str],
        dets: list[RawDetection],
    ) -> tuple[list[tuple[str, RawDetection]], list[str], list[RawDetection]]:
        if not track_ids or not dets:
            return [], track_ids, dets

        cost = np.ones((len(track_ids), len(dets)), dtype=np.float32)
        for ti, tid in enumerate(track_ids):
            trk = self._tracks[tid]
            for di, det in enumerate(dets):
                if trk.class_name != det.class_name:
                    continue
                iou_val = _iou(trk.bbox_xyxy, det.bbox_xyxy)
                if iou_val >= self.iou_thresh:
                    cost[ti, di] = 1.0 - iou_val

        row_ind, col_ind = linear_sum_assignment(cost)
        matched_tids: set[str] = set()
        matched_didxs: set[int] = set()
        matches: list[tuple[str, RawDetection]] = []

        for r, c in zip(row_ind, col_ind, strict=False):
            if cost[r, c] < (1.0 - self.iou_thresh + 1e-6):
                tid = track_ids[r]
                matches.append((tid, dets[c]))
                matched_tids.add(tid)
                matched_didxs.add(c)

        unmatched_tids = [tid for tid in track_ids if tid not in matched_tids]
        unmatched_dets = [d for i, d in enumerate(dets) if i not in matched_didxs]
        return matches, unmatched_tids, unmatched_dets

    def update(self, detections: list[RawDetection], now_ts: float | None = None) -> list[TrackedObject]:
        ts = now_ts if now_ts is not None else time.time()
        high_dets = [d for d in detections if d.confidence >= self.high_conf_thresh]
        low_dets = [d for d in detections if self.low_conf_thresh <= d.confidence < self.high_conf_thresh]

        active_ids = list(self._tracks.keys())
        # Stage 1: match high-confidence detections
        matches_1, unmatched_ids_1, unmatched_high = self._match(active_ids, high_dets)
        # Stage 2 (ByteTrack): match remaining tracks with low-confidence detections
        matches_2, unmatched_ids_2, unmatched_low = self._match(unmatched_ids_1, low_dets)

        for tid, det in matches_1 + matches_2:
            trk = self._tracks[tid]
            trk.bbox_xyxy = det.bbox_xyxy
            trk.confidence = det.confidence
            trk.max_confidence = max(trk.max_confidence, det.confidence)
            trk.last_seen_ts = ts
            trk.hits += 1
            trk.consecutive_hits += 1
            trk.missed_frames = 0
            trk.centroid_history.append(trk.centroid)

        for tid in unmatched_ids_2:
            trk = self._tracks[tid]
            trk.missed_frames += 1
            trk.consecutive_hits = 0
            if trk.missed_frames > self.max_missed_frames:
                del self._tracks[tid]

        # Two consecutive overlapping observations can confirm a weak motorcycle.
        pending = self._pending_motorcycles
        self._pending_motorcycles = []
        confirmed = list(unmatched_high)
        for det in unmatched_low:
            if det.class_name != "motorcycle":
                continue
            match = next((i for i, prev in enumerate(pending)
                          if _iou(prev.bbox_xyxy, det.bbox_xyxy) >= self.iou_thresh), None)
            if match is None:
                self._pending_motorcycles.append(det)
            else:
                pending.pop(match)
                confirmed.append(det)
        for det in confirmed:
            tid = f"T-{self._next_id}"
            self._next_id += 1
            trk = TrackedObject(
                track_id=tid,
                class_name=det.class_name,
                bbox_xyxy=det.bbox_xyxy,
                confidence=det.confidence,
                max_confidence=det.confidence,
                first_seen_ts=ts,
                last_seen_ts=ts,
            )
            trk.centroid_history.append(trk.centroid)
            self._tracks[tid] = trk

        return [t for t in self._tracks.values() if t.missed_frames == 0]

"""False-alarm reduction and privacy masking filters."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.tracking.tracker import TrackedObject


def point_in_polygon(pt: tuple[float, float], polygon: list[dict[str, float]]) -> bool:
    """Ray-casting point-in-polygon check on normalized [0..1] coordinates."""
    if len(polygon) < 3:
        return False
    x, y = pt
    inside = False
    n = len(polygon)
    p1x, p1y = polygon[0]["x"], polygon[0]["y"]
    for i in range(1, n + 1):
        p2x, p2y = polygon[i % n]["x"], polygon[i % n]["y"]
        if y > min(p1y, p2y):
            if y <= max(p1y, p2y):
                if x <= max(p1x, p2x):
                    if p1y != p2y:
                        xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                    else:
                        xinters = p1x
                    if p1x == p2x or x <= xinters:
                        inside = not inside
        p1x, p1y = p2x, p2y
    return inside


def apply_privacy_masks(frame_bgr: np.ndarray, privacy_zones: list[dict]) -> np.ndarray:
    """Black out configured privacy mask polygons so neighbors/public areas are obscured."""
    if not privacy_zones:
        return frame_bgr
    masked = frame_bgr.copy()
    h, w = masked.shape[:2]
    for zone in privacy_zones:
        if not zone.get("is_enabled", True):
            continue
        pts = zone.get("points") or []
        if len(pts) < 3:
            continue
        poly = np.array([[int(p["x"] * w), int(p["y"] * h)] for p in pts], dtype=np.int32)
        cv2.fillPoly(masked, [poly], (0, 0, 0))
    return masked


@dataclass(slots=True)
class FilterDecision:
    accepted: bool
    is_uncertain: bool
    reason: str


def evaluate_false_alarm_filters(
    track: TrackedObject,
    confidence_threshold: float,
    min_box_area_ratio: float,
    min_frames_persist: int,
    exclusion_zones: list[dict],
) -> FilterDecision:
    """Filter insects, IR lens artifacts, single-frame spikes, and excluded areas.

    Never discards small distant humans solely for being small unless below extreme
    noise floor; routes borderline detections to the uncertain review queue.
    """
    x1, y1, x2, y2 = track.bbox_xyxy
    area = max(0.0, x2 - x1) * max(0.0, y2 - y1)

    # 1. Exclusion zones (e.g., swaying tree outside property)
    anchor = track.footpoint
    for ez in exclusion_zones:
        if ez.get("is_enabled", True) and point_in_polygon(anchor, ez.get("points") or []):
            return FilterDecision(accepted=False, is_uncertain=False, reason="inside_exclusion_zone")

    # 2. Lens-proximity insect / spider-web glare filter (>82% of entire frame)
    if area > 0.82:
        return FilterDecision(accepted=False, is_uncertain=False, reason="lens_obstruction_oversized")

    # 3. Noise floor (sub-pixel flicker)
    if area < min_box_area_ratio * 0.25:
        return FilterDecision(accepted=False, is_uncertain=False, reason="below_noise_floor")

    # 4. Multi-frame temporal verification (eliminates single-frame mosquitoes, rain streaks, IR flash)
    if track.hits < min_frames_persist:
        return FilterDecision(accepted=False, is_uncertain=False, reason="awaiting_temporal_persistence")

    # 5. Confidence check with uncertain review preservation
    if track.confidence >= confidence_threshold:
        if area < min_box_area_ratio:
            return FilterDecision(accepted=True, is_uncertain=True, reason="small_distant_candidate")
        return FilterDecision(accepted=True, is_uncertain=False, reason="verified")

    # Uncertain band: preserve for review queue instead of losing potentially masked/low-light person
    uncertain_floor = max(0.18, confidence_threshold - 0.16)
    if track.class_name == "person" and track.confidence >= uncertain_floor and track.hits >= min_frames_persist + 1:
        return FilterDecision(accepted=True, is_uncertain=True, reason="uncertain_person_queue")

    return FilterDecision(accepted=False, is_uncertain=False, reason="below_confidence_threshold")


def detect_fire_smoke_heuristic(
    frame_bgr: np.ndarray,
    prev_gray_small: np.ndarray | None,
) -> tuple[bool, bool, np.ndarray]:
    """Lightweight HSV + flicker/motion heuristic for fire and smoke (<0.5ms on 160x90)."""
    small = cv2.resize(frame_bgr, (160, 90), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    if prev_gray_small is None or prev_gray_small.shape != gray.shape:
        return False, False, gray

    motion = cv2.absdiff(gray, prev_gray_small) > 14
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Flame: bright saturated red/orange/yellow + active flicker
    flame_mask = ((h <= 22) | (h >= 170)) & (s >= 150) & (v >= 200) & motion
    fire_ratio = float(np.mean(flame_mask))

    # Smoke: moving low-saturation gray/white plume
    smoke_mask = (s <= 45) & (v >= 110) & (v <= 225) & motion
    smoke_ratio = float(np.mean(smoke_mask))

    return fire_ratio >= 0.008, smoke_ratio >= 0.045, gray

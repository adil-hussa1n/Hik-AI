"""Model evaluation & hardware benchmarking utilities."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import psutil

from app.inference.engine import SharedModelRunner


def benchmark_model_on_frames(
    model_name: str,
    backend: str,
    device: str,
    imgsz: int,
    frames_bgr: list[np.ndarray],
) -> dict:
    """Measure real avg/P95 inference latency, FPS, CPU %, and process RAM on host hardware."""
    runner = SharedModelRunner(
        model_name=model_name,
        backend=backend,  # type: ignore[arg-type]
        device=device,
        imgsz=imgsz,
    )
    runner.load()

    if not frames_bgr:
        frames_bgr = [np.random.randint(0, 255, (360, 640, 3), dtype=np.uint8) for _ in range(20)]

    proc = psutil.Process()
    psutil.cpu_percent(interval=None)
    latencies: list[float] = []
    det_counts: list[int] = []

    for frame in frames_bgr:
        out = runner.predict(frame, conf_threshold=0.35)
        latencies.append(out.latency_ms)
        det_counts.append(len(out.detections))

    cpu_pct = psutil.cpu_percent(interval=0.1)
    ram_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
    arr = np.array(latencies, dtype=np.float64)
    avg_ms = round(float(np.mean(arr)), 2)
    p95_ms = round(float(np.percentile(arr, 95)), 2)
    fps = round(1000.0 / avg_ms, 2) if avg_ms > 0 else 0.0

    return {
        "model_name": model_name,
        "backend": backend,
        "device": runner.loaded_info["device"],
        "imgsz": imgsz,
        "sample_count": len(frames_bgr),
        "avg_latency_ms": avg_ms,
        "p95_latency_ms": p95_ms,
        "fps": fps,
        "cpu_percent": round(cpu_pct, 1),
        "ram_mb": ram_mb,
        "avg_detections_per_frame": round(float(np.mean(det_counts)), 2),
    }


def evaluate_yolo_dataset(weights_path: Path, data_yaml: Path, split: str = "val", imgsz: int = 640) -> dict:
    """Run Ultralytics validation metrics (precision, recall, F1, mAP50, mAP50-95) on unseen split."""
    from ultralytics import YOLO

    model = YOLO(str(weights_path))
    val_res = model.val(data=str(data_yaml), split=split, imgsz=imgsz, verbose=False)
    box = val_res.box
    precision = float(box.mp)
    recall = float(box.mr)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "map50": round(float(box.map50), 4),
        "map50_95": round(float(box.map), 4),
    }

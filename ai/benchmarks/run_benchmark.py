"""CLI & utility to benchmark YOLO26n/s/m across OpenVINO CPU, OpenVINO Intel GPU, ONNX & PyTorch."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.evaluation.evaluator import benchmark_model_on_frames  # noqa: E402
from app.inference.engine import detect_available_devices  # noqa: E402


def load_frames_from_video(video_path: Path | None, count: int = 25) -> list[np.ndarray]:
    if video_path and video_path.exists():
        cap = cv2.VideoCapture(str(video_path))
        frames: list[np.ndarray] = []
        while len(frames) < count:
            ok, frame = cap.read()
            if not ok:
                break
            frames.append(frame)
        cap.release()
        if frames:
            return frames
    return [np.random.randint(0, 255, (360, 640, 3), dtype=np.uint8) for _ in range(count)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark HIK-AI YOLO26 candidates on local hardware.")
    parser.add_argument("--models", nargs="+", default=["yolo26n", "yolo26s"], help="YOLO26 variants to test")
    parser.add_argument("--video", type=str, default="", help="Optional representative CCTV video clip")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--samples", type=int, default=25)
    parser.add_argument("--out", type=str, default="", help="Optional JSON report path")
    args = parser.parse_args()

    hw = detect_available_devices()
    print("Detected hardware capabilities:", json.dumps(hw, indent=2))
    frames = load_frames_from_video(Path(args.video) if args.video else None, count=args.samples)

    configs: list[tuple[str, str]] = [("pytorch", "cpu"), ("onnx", "cpu")]
    if hw["openvino_available"]:
        for dev in hw["openvino_devices"]:
            configs.append(("openvino", f"intel:{dev.lower()}"))

    results = []
    for model_name in args.models:
        for backend, device in configs:
            print(f"\nBenchmarking {model_name} | backend={backend} | device={device} | imgsz={args.imgsz} ...")
            try:
                res = benchmark_model_on_frames(model_name, backend, device, args.imgsz, frames)
                results.append(res)
                print(json.dumps(res, indent=2))
            except Exception as exc:
                print(f"Skipped/Failed {model_name} ({backend}/{device}): {exc}")

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"hardware": hw, "results": results}, indent=2), encoding="utf-8")
        print(f"\nSaved benchmark report to {out_path}")


if __name__ == "__main__":
    main()

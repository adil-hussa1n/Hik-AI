"""Export official YOLO26 weights to OpenVINO and ONNX formats."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.inference.engine import SharedModelRunner  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and export YOLO26 weights.")
    parser.add_argument("--model", default="yolo26s", help="yolo26n | yolo26s | yolo26m | yolo26l | yolo26x")
    parser.add_argument("--backend", default="openvino", choices=["openvino", "onnx", "pytorch"])
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    runner = SharedModelRunner(model_name=args.model, backend=args.backend, imgsz=args.imgsz)
    runner.load()
    print("Exported & verified:", runner.loaded_info)


if __name__ == "__main__":
    main()

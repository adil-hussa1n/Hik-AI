"""CLI wrapper to evaluate YOLO26 weights on an unseen validation/test split."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.evaluation.evaluator import evaluate_yolo_dataset  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate YOLO model on unseen dataset split.")
    parser.add_argument("--weights", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--split", default="val", choices=["val", "test"])
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    res = evaluate_yolo_dataset(Path(args.weights), Path(args.data), split=args.split, imgsz=args.imgsz)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()

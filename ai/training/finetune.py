"""CLI wrapper for fine-tuning YOLO26 on curated local CCTV datasets."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.training.trainer import run_yolo_finetune  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune YOLO26 on curated HIK-AI dataset.")
    parser.add_argument("--data", required=True, help="Path to exported YOLO data.yaml")
    parser.add_argument("--model", default="yolo26s.pt")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    res = run_yolo_finetune(
        data_yaml=Path(args.data),
        base_model=args.model,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch_size=args.batch,
        learning_rate=args.lr,
        resume=args.resume,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()

"""Configurable YOLO26 transfer-learning & OpenVINO/ONNX export pipeline."""

from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings


def run_yolo_finetune(
    data_yaml: Path,
    base_model: str = "yolo26s.pt",
    epochs: int = 30,
    imgsz: int = 640,
    batch_size: int = 8,
    learning_rate: float = 0.001,
    patience: int = 10,
    resume: bool = False,
    export_openvino: bool = True,
    export_onnx: bool = True,
) -> dict:
    """Execute transfer learning on curated CCTV dataset with realistic CCTV augmentations."""
    from ultralytics import YOLO

    settings = get_settings()
    runs_dir = settings.models_root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    model = YOLO(base_model)
    results = model.train(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch_size,
        lr0=learning_rate,
        patience=patience,
        resume=resume,
        project=str(runs_dir),
        name="hik_ai_finetune",
        # Realistic CCTV brightness, contrast, blur & occlusion augmentations
        hsv_h=0.01,
        hsv_s=0.4,
        hsv_v=0.45,
        scale=0.35,
        fliplr=0.5,
        mosaic=0.6,
        erasing=0.25,
        verbose=True,
    )

    save_dir = Path(results.save_dir)
    best_pt = save_dir / "weights" / "best.pt"
    exported_paths: dict[str, str] = {"pytorch": str(best_pt)}

    if best_pt.exists():
        best_model = YOLO(str(best_pt))
        if export_openvino:
            exported_paths["openvino"] = str(best_model.export(format="openvino", imgsz=imgsz, half=True))
        if export_onnx:
            exported_paths["onnx"] = str(best_model.export(format="onnx", imgsz=imgsz, simplify=True))

    metrics = {}
    if hasattr(results, "results_dict"):
        metrics = {k: float(v) for k, v in results.results_dict.items()}

    return {
        "save_dir": str(save_dir),
        "weights": exported_paths,
        "metrics": metrics,
    }

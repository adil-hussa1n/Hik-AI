"""Hybrid AI inference engine supporting Ultralytics YOLO26 + OpenVINO / ONNX / PyTorch."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np

from app.core.config import get_settings

logger = logging.getLogger("hik_ai.inference")

# COCO class IDs relevant to home security & false-alarm classification
SECURITY_CLASS_MAP: dict[int, str] = {
    0: "person",
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
    14: "bird",
    15: "cat",
    16: "dog",
    24: "backpack",
    26: "handbag",
    28: "suitcase",
    34: "baseball_bat",
    43: "knife",
    76: "scissors",
}

BackendType = Literal["openvino", "onnx", "pytorch"]


@dataclass(slots=True)
class RawDetection:
    class_id: int
    class_name: str
    confidence: float
    bbox_xyxy: tuple[float, float, float, float]  # normalized [0..1]
    bbox_px: tuple[int, int, int, int]


@dataclass(slots=True)
class InferenceOutput:
    detections: list[RawDetection]
    latency_ms: float
    model_name: str
    backend: str
    device: str


def detect_available_devices() -> dict:
    """Inspect real available OpenVINO and PyTorch inference devices."""
    devices: list[str] = ["cpu"]
    openvino_devices: list[str] = []
    openvino_available = False
    onnx_providers: list[str] = []
    torch_version = "unavailable"

    try:
        import torch

        torch_version = torch.__version__
    except Exception:
        pass

    try:
        from openvino import Core

        core = Core()
        openvino_devices = list(core.available_devices)
        openvino_available = True
        for dev in openvino_devices:
            tag = f"intel:{dev.lower()}"
            if tag not in devices:
                devices.append(tag)
    except Exception as exc:
        logger.warning("OpenVINO probe failed: %s", exc)

    try:
        import onnxruntime as ort

        onnx_providers = ort.get_available_providers()
    except Exception:
        pass

    return {
        "torch_version": torch_version,
        "openvino_available": openvino_available,
        "openvino_devices": openvino_devices,
        "onnx_providers": onnx_providers,
        "recommended_backend": "openvino" if openvino_available else "onnx",
        "recommended_device": "intel:gpu" if "GPU" in openvino_devices else ("intel:cpu" if openvino_available else "cpu"),
        "devices": devices,
    }


class SharedModelRunner:
    """Thread-safe shared YOLO model wrapper with OpenVINO/ONNX export & warmup."""

    def __init__(
        self,
        model_name: str = "yolo26s",
        backend: BackendType = "openvino",
        device: str = "AUTO",
        imgsz: int = 640,
        half: bool = True,
    ) -> None:
        self.model_name = model_name
        self.backend = backend
        self.device = device
        self.imgsz = imgsz
        self.half = half
        self._lock = threading.Lock()
        self._model = None
        self._resolved_device = "cpu"
        self._loaded_path = ""
        self._warmed_up = False

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def loaded_info(self) -> dict:
        return {
            "model_name": self.model_name,
            "backend": self.backend,
            "device": self._resolved_device,
            "imgsz": self.imgsz,
            "loaded": self.is_loaded,
            "warmed_up": self._warmed_up,
            "path": self._loaded_path,
        }

    def _resolve_weights_path(self) -> Path:
        settings = get_settings()
        models_dir = settings.models_root
        models_dir.mkdir(parents=True, exist_ok=True)
        candidate = Path(self.model_name)
        if candidate.exists():
            return candidate
        pt_name = self.model_name if self.model_name.endswith(".pt") else f"{self.model_name}.pt"
        local_pt = models_dir / pt_name
        if local_pt.exists():
            return local_pt
        return local_pt  # Ultralytics will download into working dir or cache if missing

    def load(self) -> None:
        """Load and optionally export model to OpenVINO/ONNX, then warm up."""
        from ultralytics import YOLO

        settings = get_settings()
        with self._lock:
            pt_path = self._resolve_weights_path()
            base_stem = pt_path.stem

            if not pt_path.exists():
                logger.info("Downloading official Ultralytics weights %s...", pt_path.name)
                tmp = YOLO(pt_path.name)
                downloaded = Path(pt_path.name)
                if downloaded.exists() and downloaded.resolve() != pt_path.resolve():
                    downloaded.replace(pt_path)
                del tmp

            target_path = pt_path
            if self.backend == "openvino":
                ov_dir = settings.models_root / f"{base_stem}_openvino_model"
                if not ov_dir.exists():
                    logger.info("Exporting %s to OpenVINO IR (imgsz=%d, half=%s)...", pt_path.name, self.imgsz, self.half)
                    pt_model = YOLO(str(pt_path))
                    exported = Path(pt_model.export(format="openvino", imgsz=self.imgsz, half=self.half))
                    if exported.exists() and exported.resolve() != ov_dir.resolve():
                        if ov_dir.exists():
                            import shutil

                            shutil.rmtree(ov_dir, ignore_errors=True)
                        exported.rename(ov_dir)
                target_path = ov_dir
                hw = detect_available_devices()
                if self.device.upper() == "AUTO":
                    self._resolved_device = "intel:gpu" if "GPU" in hw["openvino_devices"] else "intel:cpu"
                else:
                    self._resolved_device = self.device
            elif self.backend == "onnx":
                onnx_path = settings.models_root / f"{base_stem}.onnx"
                if not onnx_path.exists():
                    logger.info("Exporting %s to ONNX...", pt_path.name)
                    pt_model = YOLO(str(pt_path))
                    exported = Path(pt_model.export(format="onnx", imgsz=self.imgsz, simplify=True))
                    if exported.exists() and exported.resolve() != onnx_path.resolve():
                        exported.replace(onnx_path)
                target_path = onnx_path
                self._resolved_device = "cpu"
            else:
                self._resolved_device = "cpu"

            self._model = YOLO(str(target_path), task="detect")
            self._loaded_path = str(target_path)
            self._warmup_locked()

    def _warmup_locked(self) -> None:
        if self._model is None:
            return
        dummy = np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8)
        try:
            predict_kwargs: dict = {"imgsz": self.imgsz, "conf": 0.5, "verbose": False}
            if self.backend == "openvino" and self._resolved_device.startswith("intel:"):
                predict_kwargs["device"] = self._resolved_device
            self._model.predict(dummy, **predict_kwargs)
            self._warmed_up = True
            logger.info(
                "Model %s warmed up on backend=%s device=%s",
                self.model_name,
                self.backend,
                self._resolved_device,
            )
        except Exception as exc:
            if self._resolved_device == "intel:gpu":
                logger.warning("Intel GPU warmup failed (%s); falling back to intel:cpu", exc)
                self._resolved_device = "intel:cpu"
                self._model.predict(dummy, imgsz=self.imgsz, conf=0.5, verbose=False, device="intel:cpu")
                self._warmed_up = True
            else:
                raise

    def predict(
        self,
        frame_bgr: np.ndarray,
        conf_threshold: float = 0.25,
        classes: list[int] | None = None,
    ) -> InferenceOutput:
        """Run thread-safe object detection on a BGR frame."""
        if self._model is None:
            self.load()

        h, w = frame_bgr.shape[:2]
        target_classes = classes if classes is not None else list(SECURITY_CLASS_MAP.keys())

        with self._lock:
            t0 = time.perf_counter()
            kwargs: dict = {
                "imgsz": self.imgsz,
                "conf": conf_threshold,
                "classes": target_classes,
                "verbose": False,
            }
            if self.backend == "openvino" and self._resolved_device.startswith("intel:"):
                kwargs["device"] = self._resolved_device
            results = self._model.predict(frame_bgr, **kwargs)
            latency_ms = (time.perf_counter() - t0) * 1000.0

        detections: list[RawDetection] = []
        if results and results[0].boxes is not None:
            boxes = results[0].boxes
            xyxy_arr = boxes.xyxy.cpu().numpy()
            conf_arr = boxes.conf.cpu().numpy()
            cls_arr = boxes.cls.cpu().numpy().astype(int)

            for (x1, y1, x2, y2), conf, cls_id in zip(xyxy_arr, conf_arr, cls_arr, strict=False):
                cls_name = SECURITY_CLASS_MAP.get(int(cls_id), f"class_{int(cls_id)}")
                detections.append(
                    RawDetection(
                        class_id=int(cls_id),
                        class_name=cls_name,
                        confidence=float(conf),
                        bbox_xyxy=(
                            max(0.0, min(1.0, float(x1) / w)),
                            max(0.0, min(1.0, float(y1) / h)),
                            max(0.0, min(1.0, float(x2) / w)),
                            max(0.0, min(1.0, float(y2) / h)),
                        ),
                        bbox_px=(int(x1), int(y1), int(x2), int(y2)),
                    )
                )

        return InferenceOutput(
            detections=detections,
            latency_ms=round(latency_ms, 2),
            model_name=self.model_name,
            backend=self.backend,
            device=self._resolved_device,
        )


class InferenceRegistry:
    """Manages shared primary and secondary verification model runners."""

    def __init__(self) -> None:
        self._runners: dict[str, SharedModelRunner] = {}
        self._lock = threading.Lock()
        self.active_primary_key: str = ""
        self.previous_primary_key: str = ""

    def get_or_create(
        self,
        model_name: str,
        backend: BackendType = "openvino",
        device: str = "AUTO",
        imgsz: int = 640,
        load_now: bool = False,
    ) -> SharedModelRunner:
        key = f"{model_name}:{backend}:{device}:{imgsz}"
        with self._lock:
            if key not in self._runners:
                self._runners[key] = SharedModelRunner(
                    model_name=model_name,
                    backend=backend,
                    device=device,
                    imgsz=imgsz,
                )
            runner = self._runners[key]
            if not self.active_primary_key:
                self.active_primary_key = key
        if load_now and not runner.is_loaded:
            runner.load()
        return runner

    def switch_primary(
        self,
        model_name: str,
        backend: BackendType = "openvino",
        device: str = "AUTO",
        imgsz: int = 640,
    ) -> SharedModelRunner:
        runner = self.get_or_create(model_name, backend, device, imgsz, load_now=True)
        key = f"{model_name}:{backend}:{device}:{imgsz}"
        with self._lock:
            if self.active_primary_key and self.active_primary_key != key:
                self.previous_primary_key = self.active_primary_key
            self.active_primary_key = key
        return runner

    def rollback_primary(self) -> SharedModelRunner | None:
        with self._lock:
            if not self.previous_primary_key or self.previous_primary_key not in self._runners:
                return None
            self.active_primary_key, self.previous_primary_key = (
                self.previous_primary_key,
                self.active_primary_key,
            )
            return self._runners[self.active_primary_key]

    def list_loaded(self) -> list[dict]:
        with self._lock:
            return [r.loaded_info for r in self._runners.values()]


inference_registry = InferenceRegistry()

"""Custom CCTV dataset management: frame extraction, dHash dedup, session splits, YOLO & CVAT import/export."""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import cv2
import numpy as np


def compute_dhash(image_bgr: np.ndarray, hash_size: int = 8) -> str:
    """Compute 64-bit difference hash (dHash) for near-duplicate frame filtering."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    bits = "".join("1" if v else "0" for v in diff.flatten())
    return f"{int(bits, 2):016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    if not h1 or not h2:
        return 64
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def extract_representative_frames(
    video_path: Path,
    output_dir: Path,
    interval_seconds: float = 2.0,
    dedup_hamming_threshold: int = 5,
    max_frames: int = 500,
    session_id: str | None = None,
) -> dict:
    """Extract frames from a local CCTV recording and drop near-duplicates via dHash."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Unable to open video file: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step_frames = max(1, int(round(fps * interval_seconds)))
    sess = session_id or video_path.stem

    kept: list[dict] = []
    seen_hashes: list[str] = []
    frame_idx = 0
    duplicates_skipped = 0

    try:
        while len(kept) < max_frames:
            ret, frame = cap.read()
            if not ret:
                break
            if frame_idx % step_frames == 0:
                phash = compute_dhash(frame)
                if any(hamming_distance_hex(phash, prev) <= dedup_hamming_threshold for prev in seen_hashes[-30:]):
                    duplicates_skipped += 1
                else:
                    seen_hashes.append(phash)
                    out_file = output_dir / f"{sess}_f{frame_idx:06d}.jpg"
                    cv2.imwrite(str(out_file), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
                    h, w = frame.shape[:2]
                    kept.append(
                        {
                            "file_path": str(out_file),
                            "session_id": sess,
                            "width": w,
                            "height": h,
                            "phash": phash,
                        }
                    )
            frame_idx += 1
    finally:
        cap.release()

    return {
        "session_id": sess,
        "total_frames_scanned": frame_idx,
        "extracted_count": len(kept),
        "duplicates_skipped": duplicates_skipped,
        "images": kept,
    }


def assign_session_split(session_id: str, train_ratio: float = 0.7, val_ratio: float = 0.2) -> str:
    """Deterministic session-level split assignment to prevent adjacent-frame data leakage."""
    digest = hashlib.sha256(session_id.encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) / 0xFFFFFFFF
    if bucket < train_ratio:
        return "train"
    if bucket < train_ratio + val_ratio:
        return "val"
    return "test"


def export_yolo_dataset(
    dataset_name: str,
    export_root: Path,
    class_names: list[str],
    images: list[dict],
) -> Path:
    """Export dataset images & labels into standard Ultralytics YOLO directory layout."""
    import shutil

    export_root.mkdir(parents=True, exist_ok=True)
    for split in ("train", "val", "test"):
        (export_root / "images" / split).mkdir(parents=True, exist_ok=True)
        (export_root / "labels" / split).mkdir(parents=True, exist_ok=True)

    for img in images:
        src = Path(img["file_path"])
        if not src.exists():
            continue
        split = img.get("split", "train")
        dst_img = export_root / "images" / split / src.name
        shutil.copy2(src, dst_img)

        label_path = export_root / "labels" / split / f"{src.stem}.txt"
        lines: list[str] = []
        if not img.get("is_negative", False):
            for ann in img.get("annotations", []):
                lines.append(
                    f"{int(ann['class_id'])} {ann['x_center']:.6f} {ann['y_center']:.6f} "
                    f"{ann['width']:.6f} {ann['height']:.6f}"
                )
        label_path.write_text("\n".join(lines), encoding="utf-8")

    yaml_lines = [
        f"path: {export_root.as_posix()}",
        "train: images/train",
        "val: images/val",
        "test: images/test",
        f"nc: {len(class_names)}",
        "names:",
    ]
    for idx, name in enumerate(class_names):
        yaml_lines.append(f"  {idx}: {name}")

    yaml_path = export_root / f"{dataset_name}.yaml"
    yaml_path.write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")
    return yaml_path


def export_cvat_xml(dataset_name: str, images: list[dict], out_path: Path) -> Path:
    """Export dataset bounding boxes to CVAT 1.1 XML format."""
    root = ET.Element("annotations")
    ET.SubElement(root, "version").text = "1.1"
    meta = ET.SubElement(root, "meta")
    task = ET.SubElement(meta, "task")
    ET.SubElement(task, "name").text = dataset_name

    for idx, img in enumerate(images):
        w = max(1, int(img.get("width", 1280)))
        h = max(1, int(img.get("height", 720)))
        img_el = ET.SubElement(
            root,
            "image",
            id=str(idx),
            name=Path(img["file_path"]).name,
            width=str(w),
            height=str(h),
        )
        for ann in img.get("annotations", []):
            xc, yc, bw, bh = ann["x_center"] * w, ann["y_center"] * h, ann["width"] * w, ann["height"] * h
            ET.SubElement(
                img_el,
                "box",
                label=ann["class_name"],
                xtl=f"{xc - bw / 2:.2f}",
                ytl=f"{yc - bh / 2:.2f}",
                xbr=f"{xc + bw / 2:.2f}",
                ybr=f"{yc + bh / 2:.2f}",
            )

    tree = ET.ElementTree(root)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(str(out_path), encoding="utf-8", xml_declaration=True)
    return out_path


def import_cvat_xml(xml_path: Path, class_names: list[str]) -> dict[str, list[dict]]:
    """Parse CVAT 1.1 XML annotations into normalized YOLO boxes keyed by filename."""
    tree = ET.parse(str(xml_path))
    root = tree.getroot()
    name_to_id = {name: i for i, name in enumerate(class_names)}
    parsed: dict[str, list[dict]] = {}

    for img_el in root.findall("image"):
        fname = img_el.attrib.get("name", "")
        w = max(1.0, float(img_el.attrib.get("width", 1)))
        h = max(1.0, float(img_el.attrib.get("height", 1)))
        boxes: list[dict] = []
        for box in img_el.findall("box"):
            label = box.attrib.get("label", "person")
            cid = name_to_id.get(label, 0)
            xtl = float(box.attrib["xtl"])
            ytl = float(box.attrib["ytl"])
            xbr = float(box.attrib["xbr"])
            ybr = float(box.attrib["ybr"])
            boxes.append(
                {
                    "class_id": cid,
                    "class_name": label,
                    "x_center": max(0.0, min(1.0, ((xtl + xbr) * 0.5) / w)),
                    "y_center": max(0.0, min(1.0, ((ytl + ybr) * 0.5) / h)),
                    "width": max(0.0, min(1.0, (xbr - xtl) / w)),
                    "height": max(0.0, min(1.0, (ybr - ytl) / h)),
                }
            )
        parsed[fname] = boxes
    return parsed


def build_dataset_quality_report(images: list[dict]) -> dict:
    """Validate dataset integrity, split balance, negative ratio, and class distribution."""
    split_counts = Counter(img.get("split", "train") for img in images)
    class_counts: Counter[str] = Counter()
    negatives = 0
    unreviewed = 0
    missing_files = 0
    leakage_sessions: dict[str, set[str]] = {}

    for img in images:
        if not Path(img["file_path"]).exists():
            missing_files += 1
        if img.get("is_negative"):
            negatives += 1
        if not img.get("reviewed"):
            unreviewed += 1
        sess = img.get("session_id", "default")
        leakage_sessions.setdefault(sess, set()).add(img.get("split", "train"))
        for ann in img.get("annotations", []):
            class_counts[ann["class_name"]] += 1

    leaking = [s for s, splits in leakage_sessions.items() if len(splits) > 1]
    return {
        "total_images": len(images),
        "split_counts": dict(split_counts),
        "class_distribution": dict(class_counts),
        "negative_images": negatives,
        "unreviewed_images": unreviewed,
        "missing_files": missing_files,
        "session_leakage_detected": len(leaking) > 0,
        "leaking_sessions": leaking,
    }

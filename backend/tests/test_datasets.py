"""Tests for dataset frame extraction, dHash dedup, session-based splits, CVAT & YOLO export."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from app.datasets.manager import (
    assign_session_split,
    build_dataset_quality_report,
    export_cvat_xml,
    export_yolo_dataset,
    extract_representative_frames,
    import_cvat_xml,
)


def test_extract_dedup_and_exports(tmp_path: Path):
    # Create a tiny synthetic 15-frame video: 10 identical frames + 5 distinct frames
    vid_path = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(str(vid_path), cv2.VideoWriter_fourcc(*"mp4v"), 5.0, (320, 240))
    static_frame = np.full((240, 320, 3), 40, dtype=np.uint8)
    for _ in range(10):
        writer.write(static_frame)
    moving_frame = static_frame.copy()
    cv2.rectangle(moving_frame, (80, 40), (180, 220), (200, 220, 240), -1)
    for _ in range(5):
        writer.write(moving_frame)
    writer.release()

    res = extract_representative_frames(
        video_path=vid_path,
        output_dir=tmp_path / "frames",
        interval_seconds=0.2,
        dedup_hamming_threshold=3,
        session_id="cam1_20261207_night",
    )
    assert res["extracted_count"] == 2
    assert res["duplicates_skipped"] >= 10

    split = assign_session_split("cam1_20261207_night")
    assert split in ("train", "val", "test")

    imgs = [
        {
            "file_path": res["images"][0]["file_path"],
            "session_id": "cam1_20261207_night",
            "split": split,
            "width": 320,
            "height": 240,
            "is_negative": True,
            "reviewed": True,
            "annotations": [],
        },
        {
            "file_path": res["images"][1]["file_path"],
            "session_id": "cam1_20261207_night",
            "split": split,
            "width": 320,
            "height": 240,
            "is_negative": False,
            "reviewed": True,
            "annotations": [
                {
                    "class_id": 0,
                    "class_name": "person",
                    "x_center": 0.4,
                    "y_center": 0.5,
                    "width": 0.3,
                    "height": 0.7,
                }
            ],
        },
    ]

    report = build_dataset_quality_report(imgs)
    assert report["total_images"] == 2
    assert report["negative_images"] == 1
    assert not report["session_leakage_detected"]

    yaml_path = export_yolo_dataset("gate_v1", tmp_path / "yolo_export", ["person", "car"], imgs)
    assert yaml_path.exists()

    cvat_path = export_cvat_xml("gate_v1", imgs, tmp_path / "gate_cvat.xml")
    parsed = import_cvat_xml(cvat_path, ["person", "car"])
    fname = Path(res["images"][1]["file_path"]).name
    assert len(parsed[fname]) == 1
    assert parsed[fname][0]["class_name"] == "person"

# HIK-AI â€” Dataset Preparation, Training & Evaluation Guide

## 1. Official Reference Datasets

Before downloading any public dataset, verify its license and intended use:

| Dataset | Purpose | Official Source |
| :--- | :--- | :--- |
| **MS COCO** | General person, vehicle, animal baseline | https://cocodataset.org/ |
| **NightOwls** | Nighttime pedestrian & low-illumination scenes | https://www.nightowls-dataset.org/ |
| **ExDark** | Very low-light object detection | https://github.com/cs-chan/Exclusively-Dark-Image-Dataset |
| **WiderPerson** | Partially occluded & crowded pedestrians | https://github.com/zhangzhengxin/WiderPerson |

## 2. Environment-Specific CCTV Fine-Tuning Workflow

1. **Collect Real Failures First**: Run pretrained `yolo26s` (OpenVINO) on your actual Hikvision cameras. Review false positives (insects, spider webs, rain, trees, pets, IR reflections) and missed/uncertain detections in **Security Events**.
2. **Extract Frames Without Leakage**:
   - Use **Dataset Management -> Extract Video** (or `POST /api/v1/datasets/{id}/extract-video`) on local CCTV recordings.
   - HIK-AI applies 64-bit `dHash` deduplication so static background frames are dropped, and assigns `train`/`val`/`test` splits **by recording session ID** (`assign_session_split`) so adjacent frames from the same event never leak into validation/test sets.
3. **Hard-Negative Samples**:
   - Mark frames with insects, spider webs, rain, fog, moving trees, shadows, or IR glare (containing **zero** people) as `is_negative=True`.
   - Never mark a frame containing an actual person as negative.
4. **Train Off-Laptop or Overnight**:
   - Export YOLO dataset (`data.yaml`) or CVAT XML 1.1.
   - Run `python ai/training/finetune.py --data <path/to/data.yaml> --model yolo26s.pt --epochs 30`.
   - Or run on Google Colab / dedicated GPU only if you explicitly approve uploading anonymized/non-sensitive frames.
5. **Evaluate & Rollback Safely**:
   - Evaluate with `python ai/evaluation/evaluate_model.py --weights best.pt --data <data.yaml> --split test`.
   - Compare Precision, Recall, F1, mAP50, false positives per camera-hour, and P95 latency against the active model before promoting. Roll back immediately in **AI Models** if regression occurs.

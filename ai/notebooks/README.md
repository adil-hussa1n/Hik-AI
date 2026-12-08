# Hik-AI — Training & Fine-Tuning Guide

## Local-First Privacy Rule

Never upload private home CCTV footage to Google Colab or external cloud services without explicit approval.

1. Collect and review false positives or missed detections locally in **Hik-AI → Security Events**.
2. Extract & deduplicate training frames locally via **Dataset Management** (`dHash` dedup + session-based split).
3. Run local fine-tuning on curated datasets:
   ```powershell
   .\.venv\Scripts\python.exe ai\training\finetune.py --data datasets\<name>\data.yaml --model yolo26s.pt --epochs 30
   ```
4. Export the resulting `best.pt` to OpenVINO FP16 (`ai/exporters/export_models.py`) and evaluate against an unseen local test split before promoting to production.

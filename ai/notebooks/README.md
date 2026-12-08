# HIK-AI â€” Training Notebooks & Optional Cloud Fine-Tuning

## Local-First Privacy Rule

**Never upload private home CCTV footage to Google Colab or external cloud services without explicit administrator approval.**

1. Collect and review false positives / missed detections locally in **HIK-AI -> Security Events**.
2. Extract & deduplicate training frames locally via **Dataset Management** (`dHash` dedup + session-based split).
3. Only upload anonymized or consenting test footage if you choose to train externally on a GPU runtime.
4. Prefer local fine-tuning for small curated datasets using:
   ```powershell
   .\.venv\Scripts\python.exe ai\training\finetune.py --data datasets\<name>\data.yaml --model yolo26s.pt --epochs 30
   ```
5. Export the resulting `best.pt` to OpenVINO FP16 (`ai/exporters/export_models.py`) and evaluate against an unseen local test split before promoting to production.

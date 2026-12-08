"""AI models, benchmarks, datasets, training, and evaluation REST endpoints."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user, require_role, write_audit_log
from app.core.config import get_settings
from app.database.models import (
    AIModel,
    Dataset,
    DatasetAnnotation,
    DatasetImage,
    EvaluationResult,
    ModelBenchmark,
    ModelVersion,
    TrainingRun,
    User,
)
from app.database.session import get_db
from app.datasets.manager import (
    assign_session_split,
    build_dataset_quality_report,
    export_cvat_xml,
    export_yolo_dataset,
    extract_representative_frames,
)
from app.evaluation.evaluator import benchmark_model_on_frames
from app.inference.engine import detect_available_devices, inference_registry
from app.schemas.api import (
    BenchmarkRunRequest,
    DatasetCreateRequest,
    ExtractVideoRequest,
    ModelSwitchRequest,
    SaveAnnotationsRequest,
)

router = APIRouter(tags=["ai"])


@router.get("/api/v1/models")
async def list_models(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.scalars(select(AIModel).options(selectinload(AIModel.versions)).order_by(AIModel.id.asc()))).all()
    return {
        "hardware": detect_available_devices(),
        "loaded_runners": inference_registry.list_loaded(),
        "models": [
            {
                "id": m.id,
                "name": m.name,
                "family": m.family,
                "role": m.role,
                "license": m.license,
                "description": m.description,
                "is_active": m.is_active,
                "versions": [
                    {
                        "id": v.id,
                        "version_tag": v.version_tag,
                        "backend": v.backend,
                        "precision": v.precision,
                        "imgsz": v.imgsz,
                        "is_production": v.is_production,
                    }
                    for v in m.versions
                ],
            }
            for m in rows
        ],
    }


@router.post("/api/v1/models/switch")
async def switch_active_model(
    body: ModelSwitchRequest,
    request: Request,
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    runner = await asyncio.to_thread(
        inference_registry.switch_primary,
        body.model_name,
        body.backend,
        body.device,
        body.imgsz,
    )
    models = (await db.scalars(select(AIModel))).all()
    for m in models:
        m.is_active = m.name == body.model_name
    await write_audit_log(db, user.id, "switch_model", body.model_name, request, runner.loaded_info)
    await db.commit()
    return runner.loaded_info


@router.post("/api/v1/models/rollback")
async def rollback_model(
    request: Request,
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    runner = inference_registry.rollback_primary()
    if not runner:
        raise HTTPException(status_code=400, detail="No previous loaded model available for rollback.")
    models = (await db.scalars(select(AIModel))).all()
    for m in models:
        m.is_active = m.name == runner.model_name
    await write_audit_log(db, user.id, "rollback_model", runner.model_name, request)
    await db.commit()
    return runner.loaded_info


@router.get("/api/v1/benchmarks")
async def list_benchmarks(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (
        await db.scalars(
            select(ModelBenchmark)
            .options(selectinload(ModelBenchmark.model_version).selectinload(ModelVersion.model))
            .order_by(ModelBenchmark.benchmarked_at.desc())
            .limit(50)
        )
    ).all()
    return [
        {
            "id": b.id,
            "model_name": b.model_version.model.name if b.model_version and b.model_version.model else "unknown",
            "backend": b.model_version.backend if b.model_version else "unknown",
            "device": b.device,
            "avg_latency_ms": b.avg_latency_ms,
            "p95_latency_ms": b.p95_latency_ms,
            "fps": b.fps,
            "cpu_percent": b.cpu_percent,
            "ram_mb": b.ram_mb,
            "sample_count": b.sample_count,
            "notes": b.notes,
            "benchmarked_at": b.benchmarked_at.isoformat(),
        }
        for b in rows
    ]


@router.post("/api/v1/benchmarks/run")
async def run_benchmark(
    body: BenchmarkRunRequest,
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    import numpy as np

    frames = [np.random.randint(0, 255, (360, 640, 3), dtype=np.uint8) for _ in range(body.sample_count)]
    result = await asyncio.to_thread(
        benchmark_model_on_frames,
        body.model_name,
        body.backend,
        body.device,
        body.imgsz,
        frames,
    )

    model_row = await db.scalar(select(AIModel).where(AIModel.name == body.model_name))
    if not model_row:
        model_row = AIModel(name=body.model_name, family="yolo26", role="candidate", license="AGPL-3.0")
        db.add(model_row)
        await db.flush()

    vtag = f"{body.backend}_{body.imgsz}"
    mv = await db.scalar(
        select(ModelVersion).where(ModelVersion.model_id == model_row.id, ModelVersion.version_tag == vtag)
    )
    if not mv:
        mv = ModelVersion(
            model_id=model_row.id,
            version_tag=vtag,
            backend=body.backend,
            precision="fp16" if body.backend == "openvino" else "fp32",
            weights_path=str(get_settings().models_root / f"{body.model_name}.pt"),
            imgsz=body.imgsz,
        )
        db.add(mv)
        await db.flush()

    db.add(
        ModelBenchmark(
            model_version_id=mv.id,
            device=result["device"],
            avg_latency_ms=result["avg_latency_ms"],
            p95_latency_ms=result["p95_latency_ms"],
            fps=result["fps"],
            cpu_percent=result["cpu_percent"],
            ram_mb=result["ram_mb"],
            sample_count=result["sample_count"],
            notes="On-device HIK-AI benchmark",
        )
    )
    await db.commit()
    return result


# ---------------------------------------------------------------------------
# Datasets, Training & Evaluation
# ---------------------------------------------------------------------------


@router.get("/api/v1/datasets")
async def list_datasets(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.scalars(select(Dataset).options(selectinload(Dataset.images).selectinload(DatasetImage.annotations)))).all()
    out = []
    for ds in rows:
        imgs = [
            {
                "file_path": i.file_path,
                "split": i.split,
                "session_id": i.session_id,
                "is_negative": i.is_negative,
                "reviewed": i.reviewed,
                "annotations": [{"class_name": a.class_name} for a in i.annotations],
            }
            for i in ds.images
        ]
        out.append(
            {
                "id": ds.id,
                "name": ds.name,
                "version": ds.version,
                "source_type": ds.source_type,
                "root_path": ds.root_path,
                "description": ds.description,
                "class_names": ds.class_names,
                "quality": build_dataset_quality_report(imgs),
                "created_at": ds.created_at.isoformat(),
            }
        )
    return out


@router.post("/api/v1/datasets", status_code=status.HTTP_201_CREATED)
async def create_dataset(
    body: DatasetCreateRequest,
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ds_root = get_settings().datasets_root / body.name.strip().replace(" ", "_")
    ds_root.mkdir(parents=True, exist_ok=True)
    ds = Dataset(
        name=body.name.strip(),
        source_type=body.source_type,
        root_path=str(ds_root),
        description=body.description,
        class_names=body.class_names,
    )
    db.add(ds)
    await db.commit()
    return {"id": ds.id, "name": ds.name, "root_path": ds.root_path}


@router.post("/api/v1/datasets/{dataset_id}/extract-video")
async def extract_video_into_dataset(
    dataset_id: int,
    body: ExtractVideoRequest,
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ds = await db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    frames_dir = Path(ds.root_path) / "frames"
    try:
        res = await asyncio.to_thread(
            extract_representative_frames,
            Path(body.video_path),
            frames_dir,
            body.interval_seconds,
            body.dedup_hamming_threshold,
            body.max_frames,
            body.session_id,
        )
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    split = assign_session_split(res["session_id"])
    for img in res["images"]:
        db.add(
            DatasetImage(
                dataset_id=ds.id,
                file_path=img["file_path"],
                session_id=img["session_id"],
                split=split,
                width=img["width"],
                height=img["height"],
                phash=img["phash"],
                scenario_tag=body.scenario_tag,
            )
        )
    await db.commit()
    return {
        "dataset_id": ds.id,
        "split": split,
        "extracted_count": res["extracted_count"],
        "duplicates_skipped": res["duplicates_skipped"],
    }


@router.get("/api/v1/datasets/{dataset_id}/images")
async def list_dataset_images(
    dataset_id: int,
    limit: int = 100,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    imgs = (
        await db.scalars(
            select(DatasetImage)
            .options(selectinload(DatasetImage.annotations))
            .where(DatasetImage.dataset_id == dataset_id)
            .order_by(DatasetImage.id.desc())
            .limit(limit)
        )
    ).all()
    return [
        {
            "id": i.id,
            "file_path": i.file_path,
            "session_id": i.session_id,
            "split": i.split,
            "width": i.width,
            "height": i.height,
            "is_negative": i.is_negative,
            "scenario_tag": i.scenario_tag,
            "reviewed": i.reviewed,
            "annotations": [
                {
                    "id": a.id,
                    "class_id": a.class_id,
                    "class_name": a.class_name,
                    "x_center": a.x_center,
                    "y_center": a.y_center,
                    "width": a.width,
                    "height": a.height,
                }
                for a in i.annotations
            ],
        }
        for i in imgs
    ]


@router.put("/api/v1/datasets/images/{image_id}/annotations")
async def save_image_annotations(
    image_id: int,
    body: SaveAnnotationsRequest,
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    img = await db.scalar(select(DatasetImage).options(selectinload(DatasetImage.annotations)).where(DatasetImage.id == image_id))
    if not img:
        raise HTTPException(status_code=404, detail="Dataset image not found.")
    img.is_negative = body.is_negative
    img.reviewed = body.reviewed
    img.annotations.clear()
    for a in body.annotations:
        img.annotations.append(
            DatasetAnnotation(
                class_id=a.class_id,
                class_name=a.class_name,
                x_center=a.x_center,
                y_center=a.y_center,
                width=a.width,
                height=a.height,
            )
        )
    await db.commit()
    return {"image_id": img.id, "annotation_count": len(body.annotations)}


@router.post("/api/v1/datasets/{dataset_id}/export")
async def export_dataset_bundle(
    dataset_id: int,
    format: str = "yolo",
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ds = await db.scalar(
        select(Dataset).options(selectinload(Dataset.images).selectinload(DatasetImage.annotations)).where(Dataset.id == dataset_id)
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    imgs = [
        {
            "file_path": i.file_path,
            "split": i.split,
            "width": i.width,
            "height": i.height,
            "is_negative": i.is_negative,
            "annotations": [
                {
                    "class_id": a.class_id,
                    "class_name": a.class_name,
                    "x_center": a.x_center,
                    "y_center": a.y_center,
                    "width": a.width,
                    "height": a.height,
                }
                for a in i.annotations
            ],
        }
        for i in ds.images
    ]
    export_dir = get_settings().exports_dir / f"dataset_{ds.name}_{ds.version}"
    if format == "cvat":
        out = export_cvat_xml(ds.name, imgs, export_dir / f"{ds.name}_cvat.xml")
    else:
        out = export_yolo_dataset(ds.name, export_dir, ds.class_names, imgs)
    return {"format": format, "path": str(out)}


@router.get("/api/v1/training")
async def list_training_runs(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.scalars(select(TrainingRun).order_by(TrainingRun.started_at.desc()).limit(30))).all()
    return [
        {
            "id": r.id,
            "dataset_id": r.dataset_id,
            "base_model": r.base_model,
            "status": r.status,
            "epochs": r.epochs,
            "imgsz": r.imgsz,
            "batch_size": r.batch_size,
            "metrics": r.metrics_json,
            "output_weights_path": r.output_weights_path,
            "started_at": r.started_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/api/v1/evaluation")
async def list_evaluation_results(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.scalars(select(EvaluationResult).order_by(EvaluationResult.evaluated_at.desc()).limit(30))).all()
    return [
        {
            "id": r.id,
            "precision": r.precision,
            "recall": r.recall,
            "f1_score": r.f1_score,
            "map50": r.map50,
            "map50_95": r.map50_95,
            "fp_per_camera_hour": r.fp_per_camera_hour,
            "avg_latency_ms": r.avg_latency_ms,
            "p95_latency_ms": r.p95_latency_ms,
            "breakdown": r.breakdown_json,
            "evaluated_at": r.evaluated_at.isoformat(),
        }
        for r in rows
    ]

"""FastAPI application entry point for HIK-AI."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.v1 import ai_routes, auth_routes, camera_routes, security_routes, system_routes
from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.database import session as db_session
from app.database.init_db import init_db
from app.database.models import Camera
from app.streaming.manager import stream_manager

settings = get_settings()
logger = configure_logging(settings.logs_dir)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting HIK-AI backend (timezone=%s)...", settings.timezone)
    await init_db()
    stream_manager.set_loop(asyncio.get_running_loop())

    # Auto-start enabled cameras
    async with db_session.AsyncSessionLocal() as session:
        cams = (
            await session.scalars(
                select(Camera)
                .options(selectinload(Camera.zones), selectinload(Camera.rules))
                .where(Camera.is_enabled.is_(True))
            )
        ).all()
        for cam in cams:
            cfg = await camera_routes.build_runtime_config(cam)
            stream_manager.start_camera(cfg)
            logger.info("Started camera worker id=%s name=%s", cam.id, cam.name)

    yield

    logger.info("Shutting down HIK-AI stream workers...")
    stream_manager.stop_all()


app = FastAPI(
    title="HIK-AI API",
    version="0.1.0",
    description="Local-first AI-powered Hikvision CCTV surveillance & security operations API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router)
app.include_router(camera_routes.router)
app.include_router(security_routes.router)
app.include_router(ai_routes.router)
app.include_router(system_routes.router)


@app.get("/health")
async def root_health() -> dict:
    return {"status": "ok", "service": "HIK-AI"}

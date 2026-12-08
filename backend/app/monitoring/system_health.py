"""Real system hardware & resource health monitoring."""

from __future__ import annotations

import os
import platform
import time

import psutil

from app.core.config import get_settings
from app.inference.engine import detect_available_devices

_START_TIME = time.monotonic()


def get_system_health_snapshot(active_streams: list[dict] | None = None) -> dict:
    """Gather real CPU, RAM, disk, temperature (if available), and workload health metrics."""
    settings = get_settings()
    vm = psutil.virtual_memory()
    cpu_pct = psutil.cpu_percent(interval=0.1)

    storage_path = str(settings.storage_root)
    disk = psutil.disk_usage(storage_path)

    process = psutil.Process(os.getpid())
    proc_mem_mb = round(process.memory_info().rss / (1024 * 1024), 1)

    temps: dict | None = None
    try:
        if hasattr(psutil, "sensors_temperatures"):
            raw_t = psutil.sensors_temperatures()
            if raw_t:
                temps = {k: [entry.current for entry in v] for k, v in raw_t.items()}
    except Exception:
        temps = None

    streams = active_streams or []
    latencies = [s["inference_latency_ms"] for s in streams if s.get("inference_latency_ms", 0) > 0]
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    # Detect degraded monitoring conditions transparently
    warnings: list[str] = []
    if vm.percent > 90.0:
        warnings.append(f"High system RAM usage ({vm.percent:.1f}%): consider lowering detection FPS or camera count.")
    if cpu_pct > 90.0:
        warnings.append(f"High CPU utilization ({cpu_pct:.1f}%): inference backlog may increase alert latency.")
    if disk.free < 5 * 1024 * 1024 * 1024:
        warnings.append(f"Low storage disk space on {storage_path}: only {disk.free / (1024**3):.2f} GB free.")

    ai_hw = detect_available_devices()

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_model": platform.processor(),
        "cpu_cores_logical": psutil.cpu_count(logical=True),
        "cpu_percent": round(cpu_pct, 1),
        "ram_total_gb": round(vm.total / (1024**3), 2),
        "ram_used_gb": round(vm.used / (1024**3), 2),
        "ram_percent": round(vm.percent, 1),
        "process_ram_mb": proc_mem_mb,
        "disk_path": storage_path,
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "disk_used_gb": round(disk.used / (1024**3), 2),
        "disk_free_gb": round(disk.free / (1024**3), 2),
        "disk_percent": round(disk.percent, 1),
        "uptime_seconds": int(time.monotonic() - _START_TIME),
        "avg_inference_latency_ms": avg_latency,
        "cpu_temperatures": temps,
        "ai_devices": ai_hw,
        "degraded": len(warnings) > 0,
        "warnings": warnings,
    }

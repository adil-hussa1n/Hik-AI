"""Real RTSP camera connection tester with credential-safe diagnostics."""

from __future__ import annotations

import base64
import io
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import av
from PIL import Image

from app.cameras.rtsp import TransportMode, redact_rtsp_url
from app.core.logging_config import redact_sensitive_text


@dataclass(slots=True)
class CameraTestResult:
    success: bool
    redacted_url: str
    reachable: bool
    rtsp_port_open: bool
    authenticated: bool
    stream_decoded: bool
    error_code: str | None = None
    error_message: str | None = None
    width: int | None = None
    height: int | None = None
    codec: str | None = None
    fps: float | None = None
    connect_latency_ms: float | None = None
    time_to_first_frame_ms: float | None = None
    preview_jpeg_base64: str | None = None


def _classify_rtsp_exception(exc: Exception) -> tuple[str, str]:
    msg = redact_sensitive_text(str(exc))
    lower = msg.lower()
    if "401" in lower or "unauthorized" in lower or "auth" in lower:
        return "AUTH_FAILED", "Authentication failed: incorrect camera username or password."
    if "404" in lower or "454" in lower or "not found" in lower or "session not found" in lower:
        return "INVALID_CHANNEL", "Stream path or camera channel not found (RTSP 404/454). Verify channel number (e.g. 101/102)."
    if "415" in lower or "unsupported" in lower or "codec" in lower or "decoder" in lower:
        return "UNSUPPORTED_CODEC", f"Unsupported video codec or stream format: {msg}"
    if "timed out" in lower or "timeout" in lower:
        return "CONNECTION_TIMEOUT", "RTSP stream timed out waiting for media packets."
    if "refused" in lower:
        return "RTSP_DISABLED", "Connection refused on RTSP port. Verify RTSP service is enabled on the camera/DVR."
    return "STREAM_ERROR", f"Unable to open RTSP stream: {msg}"


def test_rtsp_connection(
    rtsp_url: str,
    transport: TransportMode = "tcp",
    timeout_seconds: float = 8.0,
) -> CameraTestResult:
    """Perform a full multi-stage real RTSP connection and frame decode test."""
    redacted = redact_rtsp_url(rtsp_url)
    parsed = urlparse(rtsp_url)
    host = parsed.hostname
    port = parsed.port or 554

    if not host:
        return CameraTestResult(
            success=False,
            redacted_url=redacted,
            reachable=False,
            rtsp_port_open=False,
            authenticated=False,
            stream_decoded=False,
            error_code="INVALID_ADDRESS",
            error_message="Invalid camera IP address or hostname.",
        )

    # 1. TCP Reachability & RTSP port check
    t_start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=min(timeout_seconds, 4.0)):
            pass
    except TimeoutError:
        return CameraTestResult(
            success=False,
            redacted_url=redacted,
            reachable=False,
            rtsp_port_open=False,
            authenticated=False,
            stream_decoded=False,
            error_code="DEVICE_UNREACHABLE",
            error_message=f"Device at {host}:{port} did not respond (connection timed out). Check IP and local network.",
        )
    except ConnectionRefusedError:
        return CameraTestResult(
            success=False,
            redacted_url=redacted,
            reachable=True,
            rtsp_port_open=False,
            authenticated=False,
            stream_decoded=False,
            error_code="RTSP_PORT_CLOSED",
            error_message=f"Host {host} is reachable, but RTSP port {port} refused the connection. Check port or enable RTSP.",
        )
    except OSError as exc:
        return CameraTestResult(
            success=False,
            redacted_url=redacted,
            reachable=False,
            rtsp_port_open=False,
            authenticated=False,
            stream_decoded=False,
            error_code="NETWORK_ERROR",
            error_message=f"Network error reaching {host}:{port}: {redact_sensitive_text(str(exc))}",
        )

    connect_latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    # 2. RTSP handshake + decode first video frame using PyAV (FFmpeg)
    av_options: dict[str, str] = {
        "stimeout": str(int(timeout_seconds * 1_000_000)),
        "rtsp_transport": transport,
        "fflags": "nobuffer",
        "flags": "low_delay",
    }
    container = None
    try:
        container = av.open(rtsp_url, options=av_options, timeout=timeout_seconds)
        video_streams = [s for s in container.streams if s.type == "video"]
        if not video_streams:
            return CameraTestResult(
                success=False,
                redacted_url=redacted,
                reachable=True,
                rtsp_port_open=True,
                authenticated=True,
                stream_decoded=False,
                connect_latency_ms=connect_latency_ms,
                error_code="NO_VIDEO_STREAM",
                error_message="Connected to RTSP server, but no video stream was found on this channel.",
            )

        vstream = video_streams[0]
        codec_name = vstream.codec_context.name if vstream.codec_context else "unknown"
        fps_val: float | None = None
        if vstream.average_rate:
            fps_val = round(float(vstream.average_rate), 2)

        for frame in container.decode(video=0):
            ttff_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
            img = frame.to_image()
            width, height = img.size
            # Create JPEG preview
            buf = io.BytesIO()
            preview_img = img.copy()
            preview_img.thumbnail((960, 540), Image.Resampling.LANCZOS)
            preview_img.save(buf, format="JPEG", quality=82)
            b64_preview = base64.b64encode(buf.getvalue()).decode("ascii")

            return CameraTestResult(
                success=True,
                redacted_url=redacted,
                reachable=True,
                rtsp_port_open=True,
                authenticated=True,
                stream_decoded=True,
                width=width,
                height=height,
                codec=codec_name,
                fps=fps_val,
                connect_latency_ms=connect_latency_ms,
                time_to_first_frame_ms=ttff_ms,
                preview_jpeg_base64=b64_preview,
            )

        return CameraTestResult(
            success=False,
            redacted_url=redacted,
            reachable=True,
            rtsp_port_open=True,
            authenticated=True,
            stream_decoded=False,
            connect_latency_ms=connect_latency_ms,
            error_code="NO_FRAMES_DECODED",
            error_message="RTSP stream opened, but no decodable video frames were received.",
        )
    except Exception as exc:
        code, msg = _classify_rtsp_exception(exc)
        return CameraTestResult(
            success=False,
            redacted_url=redacted,
            reachable=True,
            rtsp_port_open=True,
            authenticated=(code != "AUTH_FAILED"),
            stream_decoded=False,
            connect_latency_ms=connect_latency_ms,
            error_code=code,
            error_message=msg,
        )
    finally:
        if container is not None:
            try:
                container.close()
            except Exception:
                pass

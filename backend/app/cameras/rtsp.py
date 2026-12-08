"""Hikvision RTSP URL builder, parser, and credential redactor."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote, urlparse, urlunparse

StreamKind = Literal["main", "sub"]
TransportMode = Literal["tcp", "udp"]


def build_hikvision_channel_code(camera_channel: int, stream_type: StreamKind = "sub") -> int:
    """Return standard Hikvision RTSP channel code (e.g., ch 1 main=101, sub=102)."""
    if camera_channel < 1 or camera_channel > 256:
        raise ValueError(f"Camera channel must be between 1 and 256, got {camera_channel}.")
    stream_suffix = 1 if stream_type == "main" else 2
    return camera_channel * 100 + stream_suffix


def build_hikvision_rtsp_url(
    ip_address: str,
    rtsp_port: int = 554,
    username: str = "",
    password: str = "",
    camera_channel: int = 1,
    stream_type: StreamKind = "sub",
    custom_path: str | None = None,
) -> str:
    """Build an RFC-encoded RTSP URL for Hikvision DVR/NVR or IP cameras."""
    host = ip_address.strip()
    if not host:
        raise ValueError("IP address or hostname cannot be empty.")
    if rtsp_port < 1 or rtsp_port > 65535:
        raise ValueError(f"Invalid RTSP port: {rtsp_port}.")

    if custom_path and custom_path.strip():
        path = custom_path.strip()
        if not path.startswith("/"):
            path = "/" + path
    else:
        channel_code = build_hikvision_channel_code(camera_channel, stream_type)
        path = f"/Streaming/Channels/{channel_code}"

    auth_prefix = ""
    if username:
        encoded_user = quote(username, safe="")
        encoded_pass = quote(password, safe="")
        auth_prefix = f"{encoded_user}:{encoded_pass}@" if password else f"{encoded_user}@"

    # Support IPv6 bracket formatting if needed
    host_part = f"[{host}]" if ":" in host and not host.startswith("[") else host
    return f"rtsp://{auth_prefix}{host_part}:{rtsp_port}{path}"


def redact_rtsp_url(url: str | None) -> str:
    """Strip password (and mask credentials) from an RTSP/HTTP URL for safe display/logging."""
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return url
        if parsed.password is not None or parsed.username is not None:
            host = parsed.hostname or ""
            if ":" in host:
                host = f"[{host}]"
            port_part = f":{parsed.port}" if parsed.port else ""
            user_part = parsed.username or "***"
            netloc = f"{user_part}:***@{host}{port_part}"
            return urlunparse(
                (parsed.scheme, netloc, parsed.path, parsed.params, parsed.query, parsed.fragment)
            )
        return url
    except Exception:
        return "[REDACTED_URL]"


@dataclass(slots=True)
class HikvisionStreamPair:
    """Main and substream URLs for a camera channel."""

    main_url: str
    sub_url: str
    main_redacted: str
    sub_redacted: str


def build_stream_pair(
    ip_address: str,
    rtsp_port: int = 554,
    username: str = "",
    password: str = "",
    camera_channel: int = 1,
    custom_main_path: str | None = None,
    custom_sub_path: str | None = None,
) -> HikvisionStreamPair:
    """Build both main and substream URLs plus redacted display forms."""
    main_url = build_hikvision_rtsp_url(
        ip_address=ip_address,
        rtsp_port=rtsp_port,
        username=username,
        password=password,
        camera_channel=camera_channel,
        stream_type="main",
        custom_path=custom_main_path,
    )
    sub_url = build_hikvision_rtsp_url(
        ip_address=ip_address,
        rtsp_port=rtsp_port,
        username=username,
        password=password,
        camera_channel=camera_channel,
        stream_type="sub",
        custom_path=custom_sub_path,
    )
    return HikvisionStreamPair(
        main_url=main_url,
        sub_url=sub_url,
        main_redacted=redact_rtsp_url(main_url),
        sub_redacted=redact_rtsp_url(sub_url),
    )

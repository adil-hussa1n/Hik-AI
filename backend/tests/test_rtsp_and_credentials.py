"""Tests for Hikvision RTSP URL building, credential encoding, redaction, and encrypted vault."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.cameras.credentials import CredentialStore
from app.cameras.rtsp import build_hikvision_channel_code, build_hikvision_rtsp_url, redact_rtsp_url
from app.core.logging_config import redact_sensitive_text


def test_hikvision_channel_codes():
    assert build_hikvision_channel_code(1, "main") == 101
    assert build_hikvision_channel_code(1, "sub") == 102
    assert build_hikvision_channel_code(2, "main") == 201
    assert build_hikvision_channel_code(2, "sub") == 202
    assert build_hikvision_channel_code(3, "main") == 301
    assert build_hikvision_channel_code(3, "sub") == 302
    with pytest.raises(ValueError):
        build_hikvision_channel_code(0, "main")


def test_rtsp_url_encoding_and_redaction():
    url = build_hikvision_rtsp_url(
        ip_address="192.168.0.100",
        rtsp_port=554,
        username="admin",
        password="P@ss:w/rd#123%",
        camera_channel=2,
        stream_type="sub",
    )
    assert url == "rtsp://admin:P%40ss%3Aw%2Frd%23123%25@192.168.0.100:554/Streaming/Channels/202"

    redacted = redact_rtsp_url(url)
    assert "P%40ss" not in redacted
    assert "123" not in redacted
    assert redacted == "rtsp://admin:***@192.168.0.100:554/Streaming/Channels/202"


def test_custom_rtsp_path():
    url = build_hikvision_rtsp_url(
        ip_address="192.168.0.50",
        rtsp_port=8554,
        username="viewer",
        password="secret",
        custom_path="h264/ch1/sub/av_stream",
    )
    assert url == "rtsp://viewer:secret@192.168.0.50:8554/h264/ch1/sub/av_stream"


def test_log_secret_redaction():
    msg = "Failed rtsp://admin:SuperSecret!@192.168.0.10:554/Streaming/Channels/101 and bot1234567:AAbbCCddEEffGGhhIIjjKKllMMnnOOpp"
    cleaned = redact_sensitive_text(msg)
    assert "SuperSecret!" not in cleaned
    assert "AAbbCCddEEffGGhhIIjjKKllMMnnOOpp" not in cleaned
    assert "rtsp://admin:***@" in cleaned
    assert "bot***:***" in cleaned


def test_fernet_fallback_credential_store(tmp_path: Path):
    store = CredentialStore(vault_dir=tmp_path / "vault")
    data = {"username": "hik_ai_view", "password": "MySecretPassword!"}
    store._write_fallback_map({"cam_1": data})
    loaded = store._read_fallback_map()
    assert loaded["cam_1"] == data
    raw_file = (tmp_path / "vault" / "credentials.enc").read_bytes()
    assert b"MySecretPassword!" not in raw_file

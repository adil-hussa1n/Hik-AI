"""Secure camera and integration credential storage.

Uses Windows Credential Manager (via `keyring`) as primary encrypted backend,
with an authenticated Fernet encrypted local vault fallback for headless/Docker hosts.
Never stores plaintext credentials in SQLite or logs.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import keyring
from cryptography.fernet import Fernet, InvalidToken
from keyring.errors import KeyringError

from app.core.config import get_settings

logger = logging.getLogger("hik_ai.credentials")

SERVICE_NAME = "HikAI.Cameras"


@dataclass(slots=True)
class CameraSecret:
    username: str
    password: str


class CredentialStore:
    """Encrypted credential manager backed by OS keyring with Fernet fallback."""

    def __init__(self, vault_dir: Path | None = None, fallback_key: str = "") -> None:
        settings = get_settings()
        self._vault_dir = vault_dir or (settings.storage_root / ".vault")
        self._vault_file = self._vault_dir / "credentials.enc"
        self._key_file = self._vault_dir / "vault.key"
        self._fallback_key = fallback_key or settings.credential_fallback_key

    def _get_fernet(self) -> Fernet:
        self._vault_dir.mkdir(parents=True, exist_ok=True)
        key_str = self._fallback_key
        if not key_str:
            if self._key_file.exists():
                key_str = self._key_file.read_text(encoding="utf-8").strip()
            else:
                key_bytes = Fernet.generate_key()
                key_str = key_bytes.decode("ascii")
                self._key_file.write_text(key_str, encoding="utf-8")
        return Fernet(key_str.encode("ascii"))

    def _read_fallback_map(self) -> dict[str, dict[str, str]]:
        if not self._vault_file.exists():
            return {}
        try:
            raw = self._vault_file.read_bytes()
            decrypted = self._get_fernet().decrypt(raw)
            data = json.loads(decrypted.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except (InvalidToken, json.JSONDecodeError, OSError):
            logger.warning("Encrypted fallback vault could not be decrypted; ignoring stale entry.")
            return {}

    def _write_fallback_map(self, data: dict[str, dict[str, str]]) -> None:
        self._vault_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data).encode("utf-8")
        encrypted = self._get_fernet().encrypt(payload)
        self._vault_file.write_bytes(encrypted)

    def save_secret(self, ref_key: str, username: str, password: str) -> str:
        """Persist camera username and password securely and return backend used."""
        payload = json.dumps({"username": username, "password": password})
        try:
            keyring.set_password(SERVICE_NAME, ref_key, payload)
            return "os_keyring"
        except KeyringError:
            data = self._read_fallback_map()
            data[ref_key] = {"username": username, "password": password}
            self._write_fallback_map(data)
            return "fernet_vault"

    def get_secret(self, ref_key: str) -> CameraSecret | None:
        """Retrieve camera credentials by reference key."""
        try:
            raw = keyring.get_password(SERVICE_NAME, ref_key)
            if raw:
                parsed = json.loads(raw)
                return CameraSecret(
                    username=parsed.get("username", ""),
                    password=parsed.get("password", ""),
                )
        except (KeyringError, json.JSONDecodeError):
            pass

        data = self._read_fallback_map()
        entry = data.get(ref_key)
        if entry:
            return CameraSecret(
                username=entry.get("username", ""),
                password=entry.get("password", ""),
            )
        return None

    def delete_secret(self, ref_key: str) -> None:
        """Remove stored credentials for a camera."""
        try:
            if keyring.get_password(SERVICE_NAME, ref_key) is not None:
                keyring.delete_password(SERVICE_NAME, ref_key)
        except KeyringError:
            pass

        data = self._read_fallback_map()
        if ref_key in data:
            del data[ref_key]
            self._write_fallback_map(data)


_default_store: CredentialStore | None = None


def get_credential_store() -> CredentialStore:
    global _default_store
    if _default_store is None:
        _default_store = CredentialStore()
    return _default_store

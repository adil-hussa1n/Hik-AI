"""Authentication, Argon2id password hashing, JWT sessions, RBAC, and login rate limiting."""

from __future__ import annotations

import secrets
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

_ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    """Hash a password using Argon2id."""
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def create_access_token(
    subject: str,
    role: str,
    user_id: int,
    expires_minutes: int | None = None,
) -> tuple[str, datetime]:
    """Generate a signed JWT access token."""
    settings = get_settings()
    ttl = expires_minutes or settings.access_token_expire_minutes
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=ttl)
    payload = {
        "sub": subject,
        "uid": user_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": secrets.token_hex(12),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
    return token, exp


def decode_access_token(token: str) -> dict:
    """Validate and decode a JWT access token."""
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])


class LoginRateLimiter:
    """Sliding-window in-memory login rate limiter per client IP/username."""

    def __init__(self, max_attempts: int = 8, window_seconds: int = 300) -> None:
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def is_blocked(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        q = self._attempts[key]
        while q and now - q[0] > self._window_seconds:
            q.popleft()
        if len(q) >= self._max_attempts:
            retry_after = max(1, int(self._window_seconds - (now - q[0])))
            return True, retry_after
        return False, 0

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        q = self._attempts[key]
        while q and now - q[0] > self._window_seconds:
            q.popleft()
        q.append(now)

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)


login_rate_limiter = LoginRateLimiter()

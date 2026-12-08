"""FastAPI authentication, RBAC role guards, and audit logging helpers."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.security import decode_access_token
from app.database.models import AuditLog, User
from app.database.session import get_db

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    token_query: str | None = Query(default=None, alias="token"),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve authenticated user from Authorization Bearer header or stream ?token= query."""
    raw_token = creds.credentials if creds else token_query
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    try:
        payload = decode_access_token(raw_token)
        uid = int(payload["uid"])
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session token.") from exc

    user = await db.scalar(select(User).options(selectinload(User.role)).where(User.id == uid))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or not found.")
    return user


def require_role(*allowed_roles: str):
    async def _guard(user: User = Depends(get_current_user)) -> User:
        role_name = user.role.name if user.role else "viewer"
        if role_name not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions.")
        return user

    return _guard


async def write_audit_log(
    db: AsyncSession,
    user_id: int | None,
    action: str,
    resource: str,
    request: Request | None = None,
    details: dict | None = None,
) -> None:
    ip = request.client.host if request and request.client else ""
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            resource=resource,
            client_ip=ip,
            details_json=details or {},
        )
    )

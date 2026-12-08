"""Authentication, initial admin setup, and audit log endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user, require_role, write_audit_log
from app.auth.security import (
    create_access_token,
    hash_password,
    login_rate_limiter,
    verify_password,
)
from app.database.models import AuditLog, Role, User
from app.database.session import get_db
from app.schemas.api import LoginRequest, SetupAdminRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role.name if user.role else "viewer",
        is_active=user.is_active,
        last_login_at=user.last_login_at,
    )


@router.get("/status")
async def auth_status(db: AsyncSession = Depends(get_db)) -> dict:
    user_count = await db.scalar(select(func.count(User.id)))
    return {"needs_setup": (user_count or 0) == 0}


@router.post("/setup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def setup_initial_admin(
    body: SetupAdminRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    existing_count = await db.scalar(select(func.count(User.id)))
    if (existing_count or 0) > 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Initial administrator already configured.")

    admin_role = await db.scalar(select(Role).where(Role.name == "admin"))
    if not admin_role:
        admin_role = Role(name="admin", description="Full system administrator", permissions={"*": True})
        db.add(admin_role)
        await db.flush()

    user = User(
        username=body.username.strip(),
        email=body.email,
        password_hash=hash_password(body.password),
        role_id=admin_role.id,
        is_active=True,
        last_login_at=datetime.now(UTC),
    )
    db.add(user)
    await db.flush()
    user.role = admin_role

    await write_audit_log(db, user.id, "setup_admin", f"user:{user.username}", request)
    token, exp = create_access_token(user.username, "admin", user.id)
    return TokenResponse(access_token=token, expires_at=exp, user=_user_out(user))


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{client_ip}:{body.username.strip().lower()}"
    blocked, retry_after = login_rate_limiter.is_blocked(rate_key)
    if blocked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {retry_after} seconds.",
        )

    user = await db.scalar(
        select(User).options(selectinload(User.role)).where(User.username == body.username.strip())
    )
    if not user or not verify_password(body.password, user.password_hash):
        login_rate_limiter.record_failure(rate_key)
        await write_audit_log(db, None, "login_failed", f"user:{body.username}", request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled.")

    login_rate_limiter.reset(rate_key)
    user.last_login_at = datetime.now(UTC)
    role_name = user.role.name if user.role else "viewer"
    await write_audit_log(db, user.id, "login_success", f"user:{user.username}", request)
    token, exp = create_access_token(user.username, role_name, user.id)
    return TokenResponse(access_token=token, expires_at=exp, user=_user_out(user))


@router.get("/me", response_model=UserOut)
async def get_me(user: User = Depends(get_current_user)) -> UserOut:
    return _user_out(user)


@router.get("/audit-logs")
async def list_audit_logs(
    limit: int = 100,
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (await db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500)))).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "action": r.action,
            "resource": r.resource,
            "client_ip": r.client_ip,
            "details": r.details_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]

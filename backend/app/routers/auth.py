import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.user import User, UserRole
from app.models.admin import AdminActivityLog, PasswordResetToken, SystemSetting
from app.schemas.auth import (
    UserCreate,
    UserLogin,
    UserResponse,
    UserUpdate,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    PreferencesUpdateRequest,
    Token,
)
from app.utils.security import (
    hash_password,
    verify_password,
    hash_reset_token,
    create_access_token,
    get_current_user,
    require_admin,
    check_login_lockout,
    record_failed_login,
    reset_login_attempts,
)

router = APIRouter()

RESET_TOKEN_EXPIRE_MINUTES = 30


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


async def _commit_safely(db: AsyncSession) -> None:
    commit = getattr(db, "commit", None)
    if callable(commit):
        await commit()


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    """Register a new user account (always assigned USER role)."""
    # Check system setting registration_enabled if row exists
    sys_res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
    sys_setting = sys_res.scalar_one_or_none()
    if isinstance(sys_setting, SystemSetting) and not sys_setting.registration_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is currently disabled by administrator.",
        )

    result = await db.execute(select(User).where(User.email == user_in.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    user = User(
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
        full_name=user_in.full_name,
        role=UserRole.USER.value,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return user


@router.post("/login", response_model=Token)
async def login(user_in: UserLogin, db: AsyncSession = Depends(get_db)):
    """Login and receive a JWT access token."""
    result = await db.execute(select(User).where(User.email == user_in.email))
    user = result.scalar_one_or_none()

    if user is not None:
        check_login_lockout(user)

    if not user or not verify_password(user_in.password, user.hashed_password):
        if user is not None:
            record_failed_login(user)
            await db.flush()
            await _commit_safely(db)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    reset_login_attempts(user)
    await db.flush()

    role = getattr(user, "role", None) or UserRole.USER.value
    token = create_access_token(data={"sub": str(user.id), "role": role})
    return Token(access_token=token)


@router.post("/admin/login", response_model=Token)
async def admin_login(
    user_in: UserLogin,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Dedicated admin authentication endpoint enforcing ADMIN role and audit logging."""
    ip = _client_ip(request)
    result = await db.execute(select(User).where(User.email == user_in.email))
    user = result.scalar_one_or_none()

    if user is not None:
        try:
            check_login_lockout(user)
        except HTTPException:
            db.add(AdminActivityLog(
                admin_id=user.id,
                admin_email=user.email,
                action="admin_login",
                target_type="auth",
                target_id=str(user.id),
                details={"reason": "account_locked"},
                status="failure",
                ip_address=ip,
            ))
            await db.flush()
            await _commit_safely(db)
            raise

    if not user or not verify_password(user_in.password, user.hashed_password):
        if user is not None:
            record_failed_login(user)
        db.add(AdminActivityLog(
            admin_id=user.id if user else None,
            admin_email=user_in.email,
            action="admin_login",
            target_type="auth",
            target_id=str(user.id) if user else user_in.email,
            details={"reason": "invalid_credentials"},
            status="failure",
            ip_address=ip,
        ))
        await db.flush()
        await _commit_safely(db)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if getattr(user, "role", UserRole.USER.value) != UserRole.ADMIN.value:
        db.add(AdminActivityLog(
            admin_id=user.id,
            admin_email=user.email,
            action="admin_login",
            target_type="auth",
            target_id=str(user.id),
            details={"reason": "non_admin_denied", "role": getattr(user, "role", "USER")},
            status="failure",
            ip_address=ip,
        ))
        await db.flush()
        await _commit_safely(db)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )

    if not user.is_active:
        db.add(AdminActivityLog(
            admin_id=user.id,
            admin_email=user.email,
            action="admin_login",
            target_type="auth",
            target_id=str(user.id),
            details={"reason": "inactive_account"},
            status="failure",
            ip_address=ip,
        ))
        await db.flush()
        await _commit_safely(db)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    reset_login_attempts(user)
    db.add(AdminActivityLog(
        admin_id=user.id,
        admin_email=user.email,
        action="admin_login",
        target_type="auth",
        target_id=str(user.id),
        details={"role": user.role},
        status="success",
        ip_address=ip,
    ))
    await db.flush()

    token = create_access_token(data={"sub": str(user.id), "role": user.role})
    return Token(access_token=token)


@router.post("/admin/logout")
async def admin_logout(
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Log out an admin session and record an audit log entry."""
    db.add(AdminActivityLog(
        admin_id=admin.id,
        admin_email=admin.email,
        action="admin_logout",
        target_type="auth",
        target_id=str(admin.id),
        status="success",
        ip_address=_client_ip(request),
    ))
    await db.flush()
    return {"message": "Admin logged out successfully"}


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Generate a single-use 30-minute password reset token stored as SHA-256 hash."""
    res = await db.execute(select(User).where(User.email == body.email))
    user = res.scalar_one_or_none()

    if user and user.is_active:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_reset_token(raw_token)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=RESET_TOKEN_EXPIRE_MINUTES)
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        ))
        await db.flush()

    return {
        "message": "If an account with that email exists, password reset instructions have been generated."
    }


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Verify a single-use password reset token and update the user's password."""
    token_hash = hash_reset_token(body.token)
    now = datetime.now(timezone.utc)

    res = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
        )
    )
    reset_row = res.scalar_one_or_none()
    if not reset_row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    exp = reset_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    user_res = await db.execute(select(User).where(User.id == reset_row.user_id))
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    user.hashed_password = hash_password(body.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    reset_row.used_at = now
    await db.flush()

    return {"message": "Password has been reset successfully"}


@router.get("/me", response_model=UserResponse)
async def read_current_user(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_current_user(
    user_in: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update the authenticated user's full_name and/or email."""
    if user_in.email is not None and user_in.email != current_user.email:
        existing = await db.execute(
            select(User).where(User.email == user_in.email, User.id != current_user.id)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )
        current_user.email = user_in.email

    if user_in.full_name is not None:
        current_user.full_name = user_in.full_name

    await db.flush()
    await db.refresh(current_user)
    return current_user


@router.put("/preferences", response_model=UserResponse)
async def update_user_preferences(
    body: PreferencesUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Persist custom theme/UI preferences for the authenticated user."""
    current_user.preferences = body.preferences
    await db.flush()
    await db.refresh(current_user)
    return current_user


@router.post("/change-password")
async def change_password(
    body: ChangePasswordRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Verify current password and update to a new password."""
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    current_user.hashed_password = hash_password(body.new_password)
    await db.flush()
    return {"message": "Password updated successfully"}


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_current_user(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete the currently authenticated user account."""
    await db.delete(current_user)
    await db.flush()
    return None


@router.post("/logout")
async def logout(current_user: User = Depends(get_current_user)):
    """Acknowledge client logout (JWT is stateless; client discards token)."""
    return {"message": "Logged out successfully"}

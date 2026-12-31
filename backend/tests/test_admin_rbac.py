import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.config import settings
from app.database import get_db
from app.models.user import User, UserRole
from app.models.project import Project, ProjectStatus
from app.models.admin import (
    AdminActivityLog,
    ApiTelemetryLog,
    PasswordResetToken,
    SupportTicket,
    SystemSetting,
    Theme,
)
from app.utils.security import (
    get_current_user,
    hash_password,
    hash_reset_token,
    verify_password,
)


def _user(role: str = "USER", email: str = "user@example.com", is_active: bool = True) -> User:
    return User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("secretpass123"),
        full_name="Regular User" if role == "USER" else "Admin User",
        role=role,
        is_active=is_active,
        failed_login_attempts=0,
        locked_until=None,
        last_login_at=None,
        preferences=None,
        created_at=datetime.now(timezone.utc),
    )


def _scalar_res(val):
    res = MagicMock()
    res.scalar_one_or_none.return_value = val
    res.scalar_one.return_value = val
    return res


def _list_res(vals):
    res = MagicMock()
    res.scalars.return_value.all.return_value = vals
    return res


@pytest.mark.asyncio
async def test_public_registration_forces_user_role_and_respects_toggle():
    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.refresh = AsyncMock()
    added = []

    def _add(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if getattr(obj, "is_active", None) is None:
            obj.is_active = True
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(timezone.utc)
        added.append(obj)

    mock_db.add = MagicMock(side_effect=_add)
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Registration enabled: extra role="ADMIN" in body is ignored -> forced USER
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(None),  # SystemSetting
                _scalar_res(None),  # User email check
            ])
            resp = await client.post(
                "/auth/register",
                json={
                    "email": "newbie@example.com",
                    "password": "password123",
                    "full_name": "New User",
                    "role": "ADMIN",
                },
            )
            assert resp.status_code == 201
            assert resp.json()["role"] == "USER"
            assert added[0].role == "USER"

            # 2. Registration disabled -> 403
            disabled_setting = SystemSetting(id=1, registration_enabled=False)
            mock_db.execute = AsyncMock(return_value=_scalar_res(disabled_setting))
            blocked = await client.post(
                "/auth/register",
                json={
                    "email": "blocked@example.com",
                    "password": "password123",
                    "full_name": "Blocked User",
                },
            )
            assert blocked.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_login_rbac_and_lockout():
    admin_user = _user(role="ADMIN", email="admin@example.com")
    regular_user = _user(role="USER", email="normie@example.com")

    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()
    logs: list[AdminActivityLog] = []

    def _add(obj):
        if isinstance(obj, AdminActivityLog):
            logs.append(obj)

    mock_db.add = MagicMock(side_effect=_add)
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Non-admin rejected with 403 on /auth/admin/login + failure logged
            mock_db.execute = AsyncMock(return_value=_scalar_res(regular_user))
            non_admin_resp = await client.post(
                "/auth/admin/login",
                json={"email": "normie@example.com", "password": "secretpass123"},
            )
            assert non_admin_resp.status_code == 403
            assert any(l.action == "admin_login" and l.status == "failure" for l in logs)

            # 2. Valid admin login succeeds on /admin/login
            mock_db.execute = AsyncMock(return_value=_scalar_res(admin_user))
            ok_resp = await client.post(
                "/admin/login",
                json={"email": "admin@example.com", "password": "secretpass123"},
            )
            assert ok_resp.status_code == 200
            assert "access_token" in ok_resp.json()
            assert any(l.action == "admin_login" and l.status == "success" for l in logs)

            # 3. 5 failed login attempts lock the account -> 6th returns 429
            for _ in range(5):
                mock_db.execute = AsyncMock(return_value=_scalar_res(regular_user))
                bad = await client.post(
                    "/auth/login",
                    json={"email": "normie@example.com", "password": "wrongpassword"},
                )
                assert bad.status_code == 401

            assert regular_user.failed_login_attempts == 5
            assert regular_user.locked_until is not None

            mock_db.execute = AsyncMock(return_value=_scalar_res(regular_user))
            locked = await client.post(
                "/auth/login",
                json={"email": "normie@example.com", "password": "secretpass123"},
            )
            assert locked.status_code == 429
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_endpoints_reject_unauth_and_non_admin():
    regular_user = _user(role="USER")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Unauthenticated -> 401
        for path in ("/admin/stats", "/admin/users", "/admin/settings", "/admin/themes"):
            r = await client.get(path)
            assert r.status_code == 401

    app.dependency_overrides[get_current_user] = lambda: regular_user
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for path in ("/admin/stats", "/admin/users", "/admin/settings", "/admin/themes"):
                r = await client.get(path)
                assert r.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_last_admin_and_self_protection():
    admin = _user(role="ADMIN", email="soleadmin@example.com")
    other_admin = _user(role="ADMIN", email="otheradmin@example.com")
    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.delete = AsyncMock()
    mock_db.add = MagicMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: admin

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Self-deactivation blocked -> 400
            mock_db.execute = AsyncMock(return_value=_scalar_res(admin))
            r1 = await client.patch(f"/admin/users/{admin.id}", json={"is_active": False})
            assert r1.status_code == 400

            # Self-demotion blocked -> 400
            mock_db.execute = AsyncMock(return_value=_scalar_res(admin))
            r2 = await client.patch(f"/admin/users/{admin.id}", json={"role": "USER"})
            assert r2.status_code == 400

            # Self-delete blocked -> 400
            mock_db.execute = AsyncMock(return_value=_scalar_res(admin))
            r3 = await client.delete(f"/admin/users/{admin.id}")
            assert r3.status_code == 400

            # Last admin protection when demoting another admin and count == 1 -> 400
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(other_admin),
                _scalar_res(1),
            ])
            r4 = await client.patch(f"/admin/users/{other_admin.id}", json={"role": "USER"})
            assert r4.status_code == 400

            # Succeeds when >= 2 active admins exist
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(other_admin),
                _scalar_res(2),
                _scalar_res(0),  # projects count
            ])
            r5 = await client.patch(f"/admin/users/{other_admin.id}", json={"role": "USER"})
            assert r5.status_code == 200
            assert r5.json()["role"] == "USER"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_themes_settings_health_websites_monitoring_and_support():
    admin = _user(role="ADMIN", email="admin@example.com")
    user = _user(role="USER", email="user@example.com")
    now = datetime.now(timezone.utc)

    system_theme = Theme(
        id=uuid.uuid4(),
        name="Neon Cyber",
        description="System preset",
        palette={"bg_main": "#080B14", "primary": "#2979FF"},
        fonts={"heading": "Space Grotesk", "body": "Inter", "mono": "JetBrains Mono"},
        is_default=True,
        is_system=True,
        created_at=now,
        updated_at=now,
    )
    custom_theme = Theme(
        id=uuid.uuid4(),
        name="Oceanic Pulse",
        description="Custom theme",
        palette={"bg_main": "#080B14", "primary": "#00F5FF"},
        fonts={"heading": "Space Grotesk", "body": "Inter", "mono": "JetBrains Mono"},
        is_default=False,
        is_system=False,
        created_at=now,
        updated_at=now,
    )
    sys_setting = SystemSetting(
        id=1,
        app_name="WebsiteForge",
        maintenance_mode=False,
        registration_enabled=True,
        ai_model="gemini-1.5-flash",
        api_rate_limit_per_hour=100,
        max_projects_per_user=25,
        max_upload_mb=10,
        default_theme_id=system_theme.id,
        ai_alert_threshold_pct=15,
        updated_at=now,
    )
    proj = Project(
        id=uuid.uuid4(),
        owner_id=user.id,
        name="Sample Project",
        status=ProjectStatus.active,
        is_archived=False,
        created_at=now,
        updated_at=now,
    )
    ticket = SupportTicket(
        id=uuid.uuid4(),
        user_id=user.id,
        subject="Need help",
        message="Unable to export project.",
        category="export",
        priority="high",
        status="open",
        created_at=now,
        updated_at=now,
    )
    telemetry = ApiTelemetryLog(
        id=uuid.uuid4(),
        operation="brief_analysis",
        model="gemini-1.5-flash",
        status="success",
        response_time_ms=250,
        prompt_tokens=100,
        completion_tokens=200,
        created_at=now,
    )

    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.delete = AsyncMock()
    mock_db.add = MagicMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: admin

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. System theme cannot be deleted
            mock_db.execute = AsyncMock(return_value=_scalar_res(system_theme))
            del_sys = await client.delete(f"/admin/themes/{system_theme.id}")
            assert del_sys.status_code == 400

            # 2. Set custom theme as default
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(custom_theme),
                _list_res([system_theme, custom_theme]),
                _scalar_res(sys_setting),
            ])
            def_resp = await client.post(f"/admin/themes/{custom_theme.id}/default")
            assert def_resp.status_code == 200
            assert def_resp.json()["is_default"] is True
            assert sys_setting.default_theme_id == custom_theme.id

            # 3. Settings never expose secrets
            mock_db.execute = AsyncMock(return_value=_scalar_res(sys_setting))
            set_resp = await client.get("/admin/settings")
            assert set_resp.status_code == 200
            set_json = set_resp.json()
            assert "GEMINI_API_KEY" not in set_json
            assert "SECRET_KEY" not in set_json
            assert "DATABASE_URL" not in set_json
            assert set_json["app_name"] == "WebsiteForge"

            # 4. System health checks SELECT 1
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(1),
                _scalar_res(sys_setting),
            ])
            health_resp = await client.get("/admin/system-health")
            assert health_resp.status_code == 200
            assert health_resp.json()["db_connected"] is True
            assert "gemini_key_configured" in health_resp.json()

            # 5. Archive website
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(proj),
                _scalar_res(user),
                _scalar_res(3),
            ])
            arch_resp = await client.patch(
                f"/admin/websites/{proj.id}",
                json={"is_archived": True},
            )
            assert arch_resp.status_code == 200
            assert arch_resp.json()["is_archived"] is True

            # 6. AI Monitoring
            mock_db.execute = AsyncMock(side_effect=[
                _list_res([telemetry]),
                _scalar_res(sys_setting),
            ])
            ai_resp = await client.get("/admin/ai-monitoring")
            assert ai_resp.status_code == 200
            assert ai_resp.json()["total_requests"] == 1
            assert ai_resp.json()["total_tokens"] == 300

            # 7. Admin support ticket update
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(ticket),
                _scalar_res(user),
            ])
            t_resp = await client.patch(
                f"/admin/support/{ticket.id}",
                json={"status": "resolved", "admin_notes": "Fixed"},
            )
            assert t_resp.status_code == 200
            assert t_resp.json()["status"] == "resolved"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_forgot_reset_password_and_user_preferences_and_support():
    user = _user(role="USER", email="resetme@example.com")
    raw_token = "unit-test-reset-token-1234567890"
    token_row = PasswordResetToken(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_reset_token(raw_token),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        used_at=None,
        created_at=datetime.now(timezone.utc),
    )

    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.refresh = AsyncMock()
    added = []
    mock_db.add = MagicMock(side_effect=lambda obj: added.append(obj))

    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Forgot password stores hashed token
            mock_db.execute = AsyncMock(return_value=_scalar_res(user))
            fg_resp = await client.post(
                "/auth/forgot-password",
                json={"email": "resetme@example.com"},
            )
            assert fg_resp.status_code == 200
            assert len(added) == 1
            assert isinstance(added[0], PasswordResetToken)
            assert len(added[0].token_hash) == 64

            # 2. Reset password succeeds once, marks used_at
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(token_row),
                _scalar_res(user),
            ])
            rst_resp = await client.post(
                "/auth/reset-password",
                json={"token": raw_token, "new_password": "brandnewpassword123"},
            )
            assert rst_resp.status_code == 200
            assert verify_password("brandnewpassword123", user.hashed_password)
            assert token_row.used_at is not None

            # 3. Reusing token fails with 400
            mock_db.execute = AsyncMock(return_value=_scalar_res(None))
            reused = await client.post(
                "/auth/reset-password",
                json={"token": raw_token, "new_password": "anotherpassword123"},
            )
            assert reused.status_code == 400

            # 4. Authenticated user updates preferences + submits support ticket
            app.dependency_overrides[get_current_user] = lambda: user
            pref_resp = await client.put(
                "/auth/preferences",
                json={"preferences": {"preset": "Neon Cyber", "glow_intensity": 0.6}},
            )
            assert pref_resp.status_code == 200
            assert pref_resp.json()["preferences"]["preset"] == "Neon Cyber"

            def _add_ticket(obj):
                if getattr(obj, "id", None) is None:
                    obj.id = uuid.uuid4()
                if getattr(obj, "created_at", None) is None:
                    obj.created_at = datetime.now(timezone.utc)
                if getattr(obj, "updated_at", None) is None:
                    obj.updated_at = datetime.now(timezone.utc)

            mock_db.add = MagicMock(side_effect=_add_ticket)
            sup_resp = await client.post(
                "/support",
                json={
                    "subject": "Question",
                    "message": "How do I publish my website?",
                    "category": "general",
                    "priority": "low",
                },
            )
            assert sup_resp.status_code == 201
            assert sup_resp.json()["status"] == "open"
    finally:
        app.dependency_overrides.clear()

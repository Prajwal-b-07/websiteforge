import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import get_db
from app.models.user import User
from app.models.project import Project, ProjectStatus
from app.models.page import Page
from app.models.audit import AuditHistory
from app.utils.security import get_current_user, hash_password, verify_password


def _make_user(email: str = "user@example.com", password: str = "oldpass123") -> User:
    return User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password(password),
        full_name="Test User",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )


def _scalar_res(value):
    res = MagicMock()
    res.scalar_one_or_none.return_value = value
    return res


def _list_res(values):
    res = MagicMock()
    res.scalars.return_value.all.return_value = values
    return res


@pytest.mark.asyncio
async def test_update_profile_success_and_duplicate_email():
    user = _make_user()
    other_user = _make_user(email="taken@example.com")
    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Update full_name and unused email
            mock_db.execute = AsyncMock(return_value=_scalar_res(None))
            resp = await client.put(
                "/auth/me",
                json={"full_name": "Updated Name", "email": "new@example.com"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["full_name"] == "Updated Name"
            assert data["email"] == "new@example.com"

            # Reject duplicate email belonging to another user
            mock_db.execute = AsyncMock(return_value=_scalar_res(other_user))
            dup_resp = await client.put(
                "/auth/me",
                json={"email": "taken@example.com"},
            )
            assert dup_resp.status_code == 400
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_change_password_and_delete_account():
    user = _make_user(password="currentpass123")
    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.delete = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Wrong current password -> 400
            bad_resp = await client.post(
                "/auth/change-password",
                json={"current_password": "wrongpass", "new_password": "newstrongpass123"},
            )
            assert bad_resp.status_code == 400

            # Correct current password -> 200 and hash updated
            ok_resp = await client.post(
                "/auth/change-password",
                json={"current_password": "currentpass123", "new_password": "newstrongpass123"},
            )
            assert ok_resp.status_code == 200
            assert verify_password("newstrongpass123", user.hashed_password)

            # Delete account -> 204
            del_resp = await client.delete("/auth/me")
            assert del_resp.status_code == 204
            mock_db.delete.assert_awaited_once_with(user)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_project_audit_history_and_publish():
    user = _make_user()
    now = datetime.now(timezone.utc)
    project_id = uuid.uuid4()

    project = Project(
        id=project_id,
        owner_id=user.id,
        name="Audit Site",
        status=ProjectStatus.active,
        created_at=now,
        updated_at=now,
    )
    page = Page(
        id=uuid.uuid4(),
        project_id=project_id,
        slug="home",
        title="Home",
        html_content="<h1>Hello</h1>",
        version_number=1,
        created_at=now,
        updated_at=now,
    )
    audit_entry = AuditHistory(
        id=uuid.uuid4(),
        project_id=project_id,
        user_id=user.id,
        action="website_generated",
        entity_type="project",
        entity_id=str(project_id),
        new_value={"pages_created": ["home"]},
        created_at=now,
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # GET /projects/{id}/audit
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(project),
                _list_res([audit_entry]),
            ])
            audit_resp = await client.get(f"/projects/{project_id}/audit")
            assert audit_resp.status_code == 200
            logs = audit_resp.json()
            assert len(logs) == 1
            assert logs[0]["action"] == "website_generated"

            # POST /projects/{id}/publish without pages -> 422
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(project),
                _list_res([]),
            ])
            fail_pub = await client.post(f"/projects/{project_id}/publish")
            assert fail_pub.status_code == 422

            # POST /projects/{id}/publish with pages -> 200 + status=published
            mock_db.execute = AsyncMock(side_effect=[
                _scalar_res(project),
                _list_res([page]),
            ])
            ok_pub = await client.post(f"/projects/{project_id}/publish")
            assert ok_pub.status_code == 200
            assert ok_pub.json()["status"] == "published"
            assert mock_db.add.called
    finally:
        app.dependency_overrides.clear()

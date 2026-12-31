import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import get_db
from app.models.project import Project, ProjectStatus
from app.models.user import User
from app.utils.security import get_current_user


def _fake_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="owner@example.com",
        hashed_password="hashed",
        full_name="Project Owner",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_create_and_list_projects():
    user = _fake_user()
    now = datetime.now(timezone.utc)
    stored_project = Project(
        id=uuid.uuid4(),
        owner_id=user.id,
        name="Bakery Site",
        description="Local artisan bakery",
        status=ProjectStatus.draft,
        created_at=now,
        updated_at=now,
    )

    mock_db = AsyncMock()
    list_res = MagicMock()
    list_res.scalars.return_value.all.return_value = [stored_project]
    mock_db.execute = AsyncMock(return_value=list_res)

    def _add(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if getattr(obj, "status", None) is None:
            obj.status = ProjectStatus.draft
        if getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if getattr(obj, "updated_at", None) is None:
            obj.updated_at = now

    mock_db.add = MagicMock(side_effect=_add)
    mock_db.flush = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            create_resp = await client.post(
                "/projects",
                json={"name": "Bakery Site", "description": "Local artisan bakery"},
            )
            assert create_resp.status_code == 201
            created = create_resp.json()
            assert created["name"] == "Bakery Site"
            assert created["status"] == "draft"

            list_resp = await client.get("/projects")
            assert list_resp.status_code == 200
            listed = list_resp.json()
            assert listed["total"] == 1
            assert listed["projects"][0]["name"] == "Bakery Site"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_projects_require_authentication():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/projects")
    assert resp.status_code == 401

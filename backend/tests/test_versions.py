import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import get_db
from app.models.project import Project, ProjectStatus
from app.models.page import Page
from app.models.version import PageVersion
from app.models.user import User
from app.utils.security import get_current_user


def _fake_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="editor@example.com",
        hashed_password="hashed",
        full_name="Page Editor",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_update_list_compare_and_restore_page_versions():
    user = _fake_user()
    now = datetime.now(timezone.utc)
    project_id = uuid.uuid4()
    page_id = uuid.uuid4()
    v1_id = uuid.uuid4()

    project = Project(
        id=project_id,
        owner_id=user.id,
        name="Versioned Site",
        status=ProjectStatus.active,
        created_at=now,
        updated_at=now,
    )
    page = Page(
        id=page_id,
        project_id=project_id,
        slug="home",
        title="Home | Versioned Site",
        html_content="<html><body><h1>Version 1</h1></body></html>",
        css_content="",
        meta_title="Home v1",
        meta_description="Initial description",
        keywords=["home"],
        version_number=1,
        created_at=now,
        updated_at=now,
    )
    saved_versions: list[PageVersion] = []

    def _make_scalar_result(val):
        res = MagicMock()
        res.scalar_one_or_none.return_value = val
        return res

    def _make_list_result(vals):
        res = MagicMock()
        res.scalars.return_value.all.return_value = vals
        return res

    # Track calls cleanly across endpoints
    mock_db = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.refresh = AsyncMock()

    def _add(obj):
        if isinstance(obj, PageVersion):
            if getattr(obj, "id", None) is None:
                obj.id = v1_id if not saved_versions else uuid.uuid4()
            if getattr(obj, "created_at", None) is None:
                obj.created_at = now
            saved_versions.append(obj)

    mock_db.add = MagicMock(side_effect=_add)

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: user

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. PUT /pages/home -> creates v1 snapshot and updates page to v2
            mock_db.execute = AsyncMock(side_effect=[
                _make_scalar_result(project),
                _make_scalar_result(page),
            ])
            update_resp = await client.put(
                f"/projects/{project_id}/pages/home",
                json={
                    "html_content": "<html><body><h1>Version 2</h1></body></html>",
                    "meta_title": "Home v2",
                    "change_description": "Updated heading",
                },
            )
            assert update_resp.status_code == 200
            assert update_resp.json()["version_number"] == 2
            assert len(saved_versions) == 1
            assert saved_versions[0].version_number == 1

            # 2. GET /pages/home/versions
            mock_db.execute = AsyncMock(side_effect=[
                _make_scalar_result(project),
                _make_scalar_result(page),
                _make_list_result(list(reversed(saved_versions))),
            ])
            list_resp = await client.get(f"/projects/{project_id}/pages/home/versions")
            assert list_resp.status_code == 200
            versions_json = list_resp.json()
            assert len(versions_json) == 1
            assert versions_json[0]["version_number"] == 1

            # 3. GET /pages/home/versions/compare?v1=1&v2=2
            mock_db.execute = AsyncMock(side_effect=[
                _make_scalar_result(project),
                _make_scalar_result(page),
                _make_list_result(saved_versions),
            ])
            cmp_resp = await client.get(
                f"/projects/{project_id}/pages/home/versions/compare?v1=1&v2=2"
            )
            assert cmp_resp.status_code == 200
            cmp_data = cmp_resp.json()
            assert cmp_data["has_changes"] is True
            assert "-<html><body><h1>Version 1</h1></body></html>" in cmp_data["html_diff"]
            assert "+<html><body><h1>Version 2</h1></body></html>" in cmp_data["html_diff"]

            # 4. POST /pages/home/versions/{version_id}/restore
            mock_db.execute = AsyncMock(side_effect=[
                _make_scalar_result(project),
                _make_scalar_result(page),
                _make_scalar_result(saved_versions[0]),
            ])
            restore_resp = await client.post(
                f"/projects/{project_id}/pages/home/versions/{v1_id}/restore"
            )
            assert restore_resp.status_code == 200
            restored = restore_resp.json()
            assert restored["version_number"] == 3
            assert "Version 1" in restored["html_content"]
    finally:
        app.dependency_overrides.clear()

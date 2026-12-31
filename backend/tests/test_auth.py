import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import get_db
from app.models.user import User
from app.utils.security import hash_password


def _make_mock_db(existing_user=None):
    db = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = existing_user
    db.execute = AsyncMock(return_value=result)

    def _add(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if getattr(obj, "is_active", None) is None:
            obj.is_active = True
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(timezone.utc)

    db.add = MagicMock(side_effect=_add)
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    return db


@pytest.mark.asyncio
async def test_register_success():
    mock_db = _make_mock_db(existing_user=None)
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/auth/register",
                json={
                    "email": "alice@example.com",
                    "password": "strongpassword123",
                    "full_name": "Alice Smith",
                },
            )
        assert resp.status_code == 201
        data = resp.json()
        assert data["email"] == "alice@example.com"
        assert data["full_name"] == "Alice Smith"
        assert "hashed_password" not in data
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_login_success_and_invalid_password():
    user = User(
        id=uuid.uuid4(),
        email="bob@example.com",
        hashed_password=hash_password("correctpass123"),
        full_name="Bob Builder",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    mock_db = _make_mock_db(existing_user=user)
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ok_resp = await client.post(
                "/auth/login",
                json={"email": "bob@example.com", "password": "correctpass123"},
            )
            assert ok_resp.status_code == 200
            token_data = ok_resp.json()
            assert "access_token" in token_data
            assert token_data["token_type"] == "bearer"

            bad_resp = await client.post(
                "/auth/login",
                json={"email": "bob@example.com", "password": "wrongpassword"},
            )
            assert bad_resp.status_code == 401
    finally:
        app.dependency_overrides.clear()

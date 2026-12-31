"""
Comprehensive tests for WebsiteForge Unified AI Infrastructure:
- AES-256-GCM encryption, decryption, master-key rotation, and masking
- Gemini Multi-Key Manager & Project-Level Quota Grouping
- Structured error classification & automatic failover (Project A -> Project B -> Ollama)
- Budget Controller (actual token accounting, threshold alerts, hard limits, emergency switch)
- Admin RBAC, normal-user denial, and zero secret leakage
- Redis-backed shared cooldowns
"""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import get_db
from app.main import app
from app.models.ai_infrastructure import AiBudgetConfig, GeminiApiKey, GeminiProject
from app.models.user import User
from app.services.ai_service import AIService, GeminiProvider
from app.services.budget_controller import BudgetController
from app.services.gemini_key_manager import GeminiKeyManager, classify_gemini_error
from app.services.ollama_provider import OllamaProvider
from app.services.redis_client import set_redis_client_for_tests
from app.utils.secret_crypto import (
    SecretEncryptionError,
    decrypt_secret,
    encrypt_secret,
    mask_api_key,
    rotate_ciphertext,
)
from app.utils.security import get_current_user, hash_password


def _make_user(role: str = "USER", email: str = "u@example.com") -> User:
    return User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("secretpass123"),
        full_name="Test User",
        role=role,
        is_active=True,
        failed_login_attempts=0,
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


def test_aes256_encryption_decryption_rotation_and_masking():
    raw_key = "AIzaSyTestSecretKey1234567890"
    masked = mask_api_key(raw_key)
    assert masked == "AIza••••7890"
    assert "TestSecretKey" not in masked

    ct, ver = encrypt_secret(raw_key)
    assert ver == settings.AI_ENCRYPTION_KEY_VERSION
    assert raw_key not in ct
    assert decrypt_secret(ct) == raw_key

    # Test master key rotation
    orig_master = settings.AI_ENCRYPTION_MASTER_KEY
    orig_prev = settings.AI_ENCRYPTION_PREVIOUS_KEY
    try:
        settings.AI_ENCRYPTION_MASTER_KEY = "old-master-secret-key-at-least-32-chars"
        ct_old, _ = encrypt_secret(raw_key, key_version="v1")
        settings.AI_ENCRYPTION_PREVIOUS_KEY = "old-master-secret-key-at-least-32-chars"
        settings.AI_ENCRYPTION_MASTER_KEY = "new-master-secret-key-at-least-32-chars"
        assert decrypt_secret(ct_old) == raw_key
        ct_new, new_ver = rotate_ciphertext(ct_old, new_version="v2")
        assert new_ver == "v2"
        settings.AI_ENCRYPTION_PREVIOUS_KEY = ""
        assert decrypt_secret(ct_new) == raw_key
    finally:
        settings.AI_ENCRYPTION_MASTER_KEY = orig_master
        settings.AI_ENCRYPTION_PREVIOUS_KEY = orig_prev


def test_error_classification_covers_all_provider_failures():
    assert classify_gemini_error(RuntimeError("429 RESOURCE_EXHAUSTED PerDay FreeTier"))[0] == "quota_exhausted"
    assert classify_gemini_error(RuntimeError("429 requests per minute exceeded retryDelay: 12s"))[0] == "rate_limit_rpm"
    assert classify_gemini_error(RuntimeError("429 tokens per minute limit"))[0] == "rate_limit_tpm"
    assert classify_gemini_error(RuntimeError("401 API_KEY_INVALID"))[0] == "auth_error"
    assert classify_gemini_error(RuntimeError("403 billing disabled on project"))[0] == "billing_restricted"
    assert classify_gemini_error(RuntimeError("503 UNAVAILABLE"))[0] == "provider_5xx"
    assert classify_gemini_error(RuntimeError("DNS name resolution failed"))[0] == "dns_error"
    assert classify_gemini_error(RuntimeError("Connection reset by network"))[0] == "network_error"
    assert classify_gemini_error(TimeoutError("timed out"))[0] == "timeout"


@pytest.mark.asyncio
async def test_project_level_quota_grouping_and_redis_cooldown():
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    set_redis_client_for_tests(fake_redis)
    try:
        mgr = GeminiKeyManager()
        ct1, _ = encrypt_secret("AIzaSyProjectAKeyOne1111")
        ct2, _ = encrypt_secret("AIzaSyProjectAKeyTwo2222")
        ct3, _ = encrypt_secret("AIzaSyProjectBKeyOne3333")

        proj_a = GeminiProject(
            id=uuid.uuid4(),
            project_identifier="gcp-project-a",
            display_name="Project A",
            priority=1,
            is_enabled=True,
            health_status="healthy",
            preferred_model="gemini-1.5-flash",
            observed_requests=5,
        )
        proj_a.keys = [
            GeminiApiKey(
                id=uuid.uuid4(),
                project_id=proj_a.id,
                label="A-1",
                encrypted_key=ct1,
                key_version="v1",
                masked_key="AIza••••1111",
                priority=1,
                is_enabled=True,
            ),
            GeminiApiKey(
                id=uuid.uuid4(),
                project_id=proj_a.id,
                label="A-2",
                encrypted_key=ct2,
                key_version="v1",
                masked_key="AIza••••2222",
                priority=2,
                is_enabled=True,
            ),
        ]

        proj_b = GeminiProject(
            id=uuid.uuid4(),
            project_identifier="gcp-project-b",
            display_name="Project B",
            priority=2,
            is_enabled=True,
            health_status="healthy",
            preferred_model="gemini-1.5-flash",
            observed_requests=0,
        )
        proj_b.keys = [
            GeminiApiKey(
                id=uuid.uuid4(),
                project_id=proj_b.id,
                label="B-1",
                encrypted_key=ct3,
                key_version="v1",
                masked_key="AIza••••3333",
                priority=1,
                is_enabled=True,
            )
        ]

        db = AsyncMock()
        db.execute = AsyncMock(return_value=_list_res([proj_a, proj_b]))
        eligible = await mgr.get_eligible_project_candidates(db)
        assert [c["project_identifier"] for c in eligible] == ["gcp-project-a", "gcp-project-b"]

        # Put Project A into shared Redis cooldown -> BOTH keys A-1 and A-2 are skipped!
        await mgr._set_project_redis_cooldown("gcp-project-a", 120)
        db.execute = AsyncMock(return_value=_list_res([proj_a, proj_b]))
        eligible_after = await mgr.get_eligible_project_candidates(db)
        assert [c["project_identifier"] for c in eligible_after] == ["gcp-project-b"]
    finally:
        set_redis_client_for_tests(None)
        await fake_redis.aclose()


@pytest.mark.asyncio
async def test_budget_controller_thresholds_hard_limit_and_cost():
    ctrl = BudgetController()
    cfg = AiBudgetConfig(
        id=1,
        daily_token_target=1000,
        monthly_token_target=10000,
        daily_monetary_budget_usd=1.0,
        monthly_monetary_budget_usd=10.0,
        is_free_tier=False,
        normal_threshold_pct=50,
        warning_threshold_pct=75,
        critical_threshold_pct=90,
        hard_limit_enabled=True,
        emergency_disable_gemini=False,
        max_gemini_calls_per_generation=3,
        max_gemini_calls_per_user_daily=25,
    )

    assert ctrl.calculate_cost_usd("gemini-1.5-flash", 1_000_000, 1_000_000, None, is_free_tier=True) == 0.0
    assert ctrl.calculate_cost_usd("gemini-1.5-flash", None, None, None, is_free_tier=False) is None
    paid_cost = ctrl.calculate_cost_usd("gemini-1.5-flash", 1_000_000, 1_000_000, None, is_free_tier=False)
    assert paid_cost == pytest.approx(0.375, rel=1e-4)

    assert ctrl.evaluate_threshold_level(cfg, {"daily_total_tokens": 400, "monthly_total_tokens": 400, "daily_cost_usd": 0.1, "monthly_cost_usd": 0.1})[0] == "normal"
    assert ctrl.evaluate_threshold_level(cfg, {"daily_total_tokens": 800, "monthly_total_tokens": 800, "daily_cost_usd": 0.1, "monthly_cost_usd": 0.1})[0] == "warning"
    assert ctrl.evaluate_threshold_level(cfg, {"daily_total_tokens": 950, "monthly_total_tokens": 950, "daily_cost_usd": 0.1, "monthly_cost_usd": 0.1})[0] == "critical"
    assert ctrl.evaluate_threshold_level(cfg, {"daily_total_tokens": 1100, "monthly_total_tokens": 1100, "daily_cost_usd": 0.1, "monthly_cost_usd": 0.1})[0] == "exhausted"


@pytest.mark.asyncio
async def test_gemini_project_failover_and_ollama_fallback():
    ollama = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    gemini = GeminiProvider(api_key="AIzaSyDummyKey123456789")
    service = AIService(ollama_provider=ollama, gemini_provider=gemini)

    candidates = [
        {"project_id": None, "project_identifier": "proj-a", "key_id": None, "api_key": "AIzaKeyA", "model": "gemini-1.5-flash"},
        {"project_id": None, "project_identifier": "proj-b", "key_id": None, "api_key": "AIzaKeyB", "model": "gemini-1.5-flash"},
    ]

    call_log = []

    async def mock_gen_usage(prompt, model_name, **kwargs):
        call_log.append(kwargs.get("api_key_override"))
        if kwargs.get("api_key_override") == "AIzaKeyA":
            raise RuntimeError("429 RESOURCE_EXHAUSTED PerDay FreeTier")
        return {
            "text": '{"plan": "ok_from_proj_b"}',
            "prompt_tokens": 120,
            "completion_tokens": 30,
            "thinking_tokens": 10,
            "cached_tokens": 0,
            "total_tokens": 160,
        }

    with (
        patch.object(
            service,
            "_get_gemini_candidates_and_budget",
            AsyncMock(return_value=(True, None, candidates, {"pricing": None, "is_free_tier": True})),
        ),
        patch.object(service, "_record_gemini_outcome", AsyncMock()),
        patch.object(service, "_log_failover", AsyncMock()),
        patch.object(gemini, "generate_with_usage", side_effect=mock_gen_usage),
    ):
        res = await service.generate_json("Plan site", task="complex_planning", operation="agent_planning", use_cache=False)
        assert res["plan"] == "ok_from_proj_b"
        assert call_log == ["AIzaKeyA", "AIzaKeyB"]
        assert service.last_meta["gemini_project"] == "proj-b"
        assert service.last_meta["thinking_tokens"] == 10
        assert service.last_meta["fallback_used"] is True

    # Now if budget blocks Gemini, it seamlessly routes to Ollama!
    with (
        patch.object(
            service,
            "_get_gemini_candidates_and_budget",
            AsyncMock(return_value=(False, "Hard budget reached", [], None)),
        ),
        patch.object(ollama, "generate_content", AsyncMock(return_value=('{"plan": "from_ollama_after_budget"}', 50, 20))),
    ):
        res2 = await service.generate_json("Plan site", task="complex_planning", operation="agent_planning", use_cache=False)
        assert res2["plan"] == "from_ollama_after_budget"
        assert service.last_meta["provider"] == "ollama"


@pytest.mark.asyncio
async def test_admin_ai_infrastructure_rbac_and_key_masking():
    regular_user = _make_user(role="USER", email="user@example.com")
    admin_user = _make_user(role="ADMIN", email="admin@example.com")

    mock_db = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.add = MagicMock()

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_db
    try:
        app.dependency_overrides[get_current_user] = lambda: regular_user
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r1 = await client.get("/admin/ai-infrastructure/keys")
            assert r1.status_code == 403
            r2 = await client.get("/admin/ai-infrastructure/budget")
            assert r2.status_code == 403

        app.dependency_overrides[get_current_user] = lambda: admin_user
        ct, _ = encrypt_secret("AIzaSyVerySecretAdminKey9876")
        proj = GeminiProject(
            id=uuid.uuid4(),
            project_identifier="gcp-1",
            display_name="GCP 1",
            priority=1,
            is_enabled=True,
            health_status="healthy",
            preferred_model="gemini-1.5-flash",
        )
        key_row = GeminiApiKey(
            id=uuid.uuid4(),
            project_id=proj.id,
            label="Key 1",
            encrypted_key=ct,
            key_version="v1",
            masked_key="AIza••••9876",
            priority=1,
            is_enabled=True,
            created_at=datetime.now(timezone.utc),
        )
        key_row.project = proj
        mock_db.execute = AsyncMock(return_value=_list_res([key_row]))

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r3 = await client.get("/admin/ai-infrastructure/keys")
            assert r3.status_code == 200
            body = r3.json()
            assert body["items"][0]["masked_key"] == "AIza••••9876"
            assert "AIzaSyVerySecretAdminKey9876" not in str(body)
            assert "encrypted_key" not in body["items"][0]
    finally:
        app.dependency_overrides.clear()


def test_production_encryption_fails_closed_without_master_key():
    orig_env = settings.ENVIRONMENT
    orig_master = settings.AI_ENCRYPTION_MASTER_KEY
    try:
        settings.ENVIRONMENT = "production"
        settings.AI_ENCRYPTION_MASTER_KEY = ""
        with pytest.raises(SecretEncryptionError):
            encrypt_secret("AIzaSyProdKeyShouldFailClosed")
    finally:
        settings.ENVIRONMENT = orig_env
        settings.AI_ENCRYPTION_MASTER_KEY = orig_master


@pytest.mark.asyncio
async def test_missing_token_metadata_stays_none_and_user_daily_cap_enforced():
    ctrl = BudgetController()
    cfg = AiBudgetConfig(
        id=1,
        daily_token_target=100000,
        monthly_token_target=1000000,
        daily_monetary_budget_usd=0.0,
        monthly_monetary_budget_usd=0.0,
        is_free_tier=True,
        normal_threshold_pct=50,
        warning_threshold_pct=75,
        critical_threshold_pct=90,
        hard_limit_enabled=True,
        emergency_disable_gemini=False,
        max_gemini_calls_per_generation=3,
        max_gemini_calls_per_user_daily=2,
    )
    uid = uuid.uuid4()
    db = AsyncMock()
    db.add = MagicMock()
    with (
        patch.object(ctrl, "get_or_create_config", AsyncMock(return_value=cfg)),
        patch.object(
            ctrl,
            "get_usage_totals",
            AsyncMock(return_value={"daily_total_tokens": 0, "monthly_total_tokens": 0, "daily_cost_usd": 0.0, "monthly_cost_usd": 0.0}),
        ),
        patch.object(ctrl, "_get_user_daily_gemini_calls", AsyncMock(return_value=2)),
    ):
        allowed, reason, _ = await ctrl.check_gemini_allowed(db, user_id=uid, generation_gemini_calls=0)
        assert allowed is False
        assert "daily Gemini call limit" in (reason or "")

    # Missing token metadata never fabricated
    ollama = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    svc = AIService(ollama_provider=ollama, gemini_provider=GeminiProvider(api_key=""))
    with patch.object(ollama, "generate_content", AsyncMock(return_value=('{"ok": true}', None, None))):
        res = await svc.generate_json("Return ok", task="html_css_generation", use_cache=False)
        assert res["ok"] is True
        assert svc.last_meta["prompt_tokens"] is None
        assert svc.last_meta["completion_tokens"] is None
        assert svc.last_meta["total_tokens"] is None

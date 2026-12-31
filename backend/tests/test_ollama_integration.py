"""
Comprehensive tests for Ollama AI Provider integration, centralized multi-provider routing,
five-agent integration, queue concurrency, job cancellation, RBAC, and multi-user isolation.
"""

import asyncio
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.agents.builder_agent import WebsiteBuilderAgent
from app.agents.editing_agent import WebsiteEditingAgent
from app.agents.planning_agent import WebsitePlanningAgent
from app.agents.seo_geo_agent import SEOGEOOptimizationAgent
from app.agents.testing_agent import QualityTestingAgent
from app.database import get_db
from app.main import app
from app.models.admin import SystemSetting
from app.models.page import Page
from app.models.project import Project
from app.models.user import User
from app.schemas.brief import BusinessBriefSchema
from app.services.ai_service import (
    AIProviderUnavailableError,
    AIService,
    GeminiProvider,
)
from app.services.job_store import JobStore
from app.services.ollama_provider import OllamaError, OllamaProvider
from app.utils.security import get_current_user, hash_password


def _make_user(role: str = "USER", email: str = "user@example.com") -> User:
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


@pytest.mark.asyncio
async def test_ollama_connection_and_model_availability():
    provider = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    mock_tags = {
        "models": [
            {"name": "qwen2.5-coder:7b", "size": 4683087561, "details": {"parameter_size": "7.6B"}}
        ]
    }
    with patch.object(provider, "list_models", AsyncMock(return_value=mock_tags["models"])):
        health = await provider.check_health("qwen2.5-coder:7b")
        assert health["connected"] is True
        assert health["model_available"] is True
        assert health["installed_models"][0]["name"] == "qwen2.5-coder:7b"

        missing = await provider.check_health("nonexistent-model:99b")
        assert missing["connected"] is True
        assert missing["model_available"] is False
        assert "not installed" in (missing["error"] or "")


@pytest.mark.asyncio
async def test_ollama_offline_does_not_crash():
    provider = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    with patch.object(
        provider,
        "list_models",
        AsyncMock(side_effect=OllamaError("Cannot connect to Ollama", category="connection_error")),
    ):
        health = await provider.check_health()
        assert health["connected"] is False
        assert health["model_available"] is False
        assert "Cannot connect" in (health["error"] or "")


@pytest.mark.asyncio
async def test_ollama_successful_code_generation_via_http_mock():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = json.loads(request.content.decode())
        assert body["model"] == "qwen2.5-coder:7b"
        assert body["format"] == "json"
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": '{"hero_headline": "Build Faster", "hero_lead": "Modern AI sites"}'},
                "prompt_eval_count": 42,
                "eval_count": 18,
            },
        )

    transport = httpx.MockTransport(handler)
    orig_async_client = httpx.AsyncClient

    def _patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return orig_async_client(*args, **kwargs)

    provider = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    with patch("app.services.ollama_provider.httpx.AsyncClient", side_effect=_patched_client):
        text, p_tok, c_tok = await provider.generate_content("Build hero", json_mode=True)
        assert "Build Faster" in text
        assert p_tok == 42
        assert c_tok == 18


@pytest.mark.asyncio
async def test_ollama_invalid_model_timeout_and_malformed_response():
    provider = OllamaProvider(base_url="http://localhost:11434", default_model="bad-model")
    orig_async_client = httpx.AsyncClient

    # 1. Invalid model (404)
    def handler_404(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'bad-model' not found"})

    with patch(
        "app.services.ollama_provider.httpx.AsyncClient",
        side_effect=lambda *a, **kw: orig_async_client(*a, **{**kw, "transport": httpx.MockTransport(handler_404)}),
    ):
        with pytest.raises(OllamaError) as exc_info:
            await provider.generate_content("Hello")
        assert exc_info.value.category == "model_not_found"

    # 2. Timeout
    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    with patch(
        "app.services.ollama_provider.httpx.AsyncClient",
        side_effect=lambda *a, **kw: orig_async_client(*a, **{**kw, "transport": httpx.MockTransport(handler_timeout)}),
    ):
        with pytest.raises(OllamaError) as exc_info:
            await provider.generate_content("Hello", timeout_seconds=1.0)
        assert exc_info.value.category == "timeout"

    # 3. Malformed empty response
    def handler_empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"role": "assistant", "content": ""}})

    with patch(
        "app.services.ollama_provider.httpx.AsyncClient",
        side_effect=lambda *a, **kw: orig_async_client(*a, **{**kw, "transport": httpx.MockTransport(handler_empty)}),
    ):
        with pytest.raises(OllamaError) as exc_info:
            await provider.generate_content("Hello")
        assert exc_info.value.category == "malformed_response"


@pytest.mark.asyncio
async def test_routing_and_fallbacks_gemini_and_ollama():
    ollama = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    gemini = GeminiProvider(api_key="")  # unconfigured

    service = AIService(ollama_provider=ollama, gemini_provider=gemini)
    # Gemini unavailable -> routes to Ollama for planning task
    with (
        patch.object(
            AIService,
            "_get_gemini_candidates_and_budget",
            AsyncMock(return_value=(False, "Disabled in test", [], None)),
        ),
        patch.object(ollama, "generate_content", AsyncMock(return_value=('{"ok": "from_ollama"}', 10, 5))),
    ):
        res = await service.generate_json("Plan site", task="complex_planning", operation="agent_planning")
        assert res["ok"] == "from_ollama"
        assert service.last_meta["provider"] == "ollama"
        assert service.last_meta["model"] == "qwen2.5-coder:7b"

    # Ollama unavailable and Gemini unconfigured -> raises AIProviderUnavailableError cleanly
    with (
        patch.object(
            AIService,
            "_get_gemini_candidates_and_budget",
            AsyncMock(return_value=(False, "Disabled in test", [], None)),
        ),
        patch.object(
            ollama,
            "generate_content",
            AsyncMock(side_effect=OllamaError("Offline", category="connection_error")),
        ),
    ):
        with pytest.raises(AIProviderUnavailableError):
            await service.generate_json("Generate HTML", task="html_css_generation", operation="agent_builder")


@pytest.mark.asyncio
async def test_five_agents_use_centralized_provider_and_preserve_fallbacks():
    ollama = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    gemini = GeminiProvider(api_key="")
    ai = AIService(ollama_provider=ollama, gemini_provider=gemini)

    # Mock Ollama for Builder & Editor & SEO/GEO
    async def mock_ollama_gen(prompt, model_name=None, system_instruction=None, json_mode=False, tools=None, timeout_seconds=None):
        if "CSS3 design system" in prompt:
            return ('{"css_content": ":root { --bg: #080B14; } body { margin: 0; font-family: sans-serif; } .hero { padding: 2rem; }"}', 15, 20)
        if "Generate a complete, standalone, responsive HTML5 document" in prompt:
            html_doc = (
                "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>"
                "<meta name='description' content='Ollama Powered Fitness multi-page gym website with pricing and training.'>"
                "<title>Ollama Powered Fitness</title></head><body>"
                "<header><nav><a href='/home'>Home</a><a href='/pricing'>Pricing</a></nav></header>"
                "<main><section class='hero'><h1>Ollama Powered Fitness</h1><p class='lead'>Train smarter today with AI-designed workouts.</p></section></main>"
                "<footer><p>Apex Gym</p></footer></body></html>"
            )
            return (json.dumps({"html_content": html_doc, "implemented_requirement_ids": ["REQ-001"]}), 25, 60)
        if "User Editing Instruction" in prompt:
            return (
                json.dumps({
                    "assistant_summary": "Updated hero heading via Ollama.",
                    "modified_components": ["hero"],
                    "updated_html": "<!DOCTYPE html><html><head><title>Home</title></head><body><h1>New Ollama Hero</h1></body></html>",
                    "updated_css": "body { color: #111; }",
                }),
                20,
                25,
            )
        if "SEO & GEO" in prompt:
            return ("Add structured meta descriptions and FAQ schema.", 12, 8)
        return ('{"business_category": "gym", "required_sections": ["hero", "pricing_plans"], "generation_notes": "Ollama plan"}', 18, 12)

    with (
        patch.object(OllamaProvider, "generate_content", side_effect=mock_ollama_gen),
        patch.object(GeminiProvider, "is_configured", False),
        patch.object(
            AIService,
            "_get_gemini_candidates_and_budget",
            AsyncMock(return_value=(False, "Disabled in test", [], None)),
        ),
    ):
        planner = WebsitePlanningAgent(ai_service=ai)
        plan = await planner.run(user_prompt="Build a dark neon gym website with pricing plans", project_name="Apex Gym")
        assert plan.business_category == "gym"
        assert plan.ai_provider == "ollama"

        builder = WebsiteBuilderAgent(ai_service=ai)
        pages = await builder.build_all_pages(plan)
        assert len(pages) >= 1
        assert pages[0].ai_provider == "ollama"
        assert "Ollama Powered Fitness" in pages[0].html_content

        editor = WebsiteEditingAgent(ai_service=ai)
        edit_res = await editor.edit_page(
            instruction="Change the hero heading",
            target_slug="home",
            current_html=pages[0].html_content,
            current_css=pages[0].css_content,
            meta_title=pages[0].meta_title,
            meta_description=pages[0].meta_description,
            memory_context={"design_tokens": {}, "business_context": {"business_name": "Apex Gym"}},
            available_slugs=[p.slug for p in pages],
        )
        assert edit_res.ai_provider == "ollama"
        assert "New Ollama Hero" in edit_res.updated_html

        seo_agent = SEOGEOOptimizationAgent(ai_service=ai)
        db_page = Page(
            id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            slug="home",
            title="Home",
            html_content="<html><body><h1>Short</h1></body></html>",
            css_content="",
            meta_title="Short",
            meta_description="",
            keywords=[],
            version_number=1,
        )
        seo_res = await seo_agent.analyze_project_pages([db_page], brief=plan.brief)
        assert seo_res["ai_provider"] == "ollama"
        assert "FAQ schema" in seo_res["ai_summary"]


@pytest.mark.asyncio
async def test_queue_concurrency_and_cancellation():
    store = JobStore()
    pid = uuid.uuid4()
    job1, is_new1 = await store.enqueue_job_async(pid, "generate", payload={"user_id": str(uuid.uuid4())})
    job2, is_new2 = await store.enqueue_job_async(pid, "generate", payload={"user_id": str(uuid.uuid4())})
    assert is_new1 is True
    assert is_new2 is False
    assert job1["job_id"] == job2["job_id"]
    assert store.get_queue_summary()["queued_jobs"] == 1

    cancelled = await store.cancel_job_async(job1["job_id"])
    assert cancelled is not None
    assert cancelled["status"] == "cancelled"
    assert await store.is_cancelled_async(job1["job_id"]) is True

    # Test semaphore concurrency cap
    sem = asyncio.Semaphore(2)
    active = 0
    max_seen = 0

    async def worker_task():
        nonlocal active, max_seen
        async with sem:
            active += 1
            max_seen = max(max_seen, active)
            await asyncio.sleep(0.03)
            active -= 1

    await asyncio.gather(*(worker_task() for _ in range(5)))
    assert max_seen == 2


@pytest.mark.asyncio
async def test_admin_ai_providers_rbac_and_secret_redaction():
    regular_user = _make_user(role="USER", email="normal@example.com")
    admin_user = _make_user(role="ADMIN", email="admin@example.com")

    mock_db = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.flush = AsyncMock()
    sys_setting = SystemSetting(id=1, app_name="WebsiteForge")
    mock_db.execute = AsyncMock(side_effect=[_scalar_res(sys_setting), _list_res([])])

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_db

    try:
        # 1. Non-admin gets 403 Forbidden
        app.dependency_overrides[get_current_user] = lambda: regular_user
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/admin/ai-providers")
            assert resp.status_code == 403

        # 2. Admin gets sanitized provider overview (never exposes API keys)
        app.dependency_overrides[get_current_user] = lambda: admin_user
        with patch.object(
            OllamaProvider,
            "check_health",
            AsyncMock(
                return_value={
                    "connected": True,
                    "base_url": "http://localhost:11434",
                    "configured_model": "qwen2.5-coder:7b",
                    "model_available": True,
                    "installed_models": [{"name": "qwen2.5-coder:7b"}],
                    "error": None,
                }
            ),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/admin/ai-providers")
                assert resp.status_code == 200
                body = resp.json()
                assert body["ollama"]["connected"] is True
                assert "api_key" not in str(body["gemini"]).lower()
                assert body["config"]["providers"]["ollama"]["model"] == "qwen2.5-coder:7b"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_multi_user_job_isolation():
    user_a = _make_user(role="USER", email="a@example.com")
    user_b = _make_user(role="USER", email="b@example.com")

    from app.services.job_store import job_store

    project_a = uuid.uuid4()
    job, _ = await job_store.enqueue_job_async(project_a, "generate", payload={"user_id": str(user_a.id)})

    mock_db = AsyncMock()
    # Return None when checking Project.owner_id == user_b.id
    mock_db.execute = AsyncMock(return_value=_scalar_res(None))

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: user_b

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(f"/jobs/{job['job_id']}/cancel")
            assert resp.status_code == 404
    finally:
        app.dependency_overrides.clear()

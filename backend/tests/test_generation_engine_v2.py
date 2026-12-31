"""
Tests for WebsiteForge AI Website Generation Engine v2:
- Requirement-driven Planning Agent (REQ-001.., custom pages, acceptance criteria)
- Real AI code-generating Builder Agent + truncation rejection + safe paths + manifest
- Checkpoint/resume without regenerating completed pages
- Strict Completion Gate (missing pages, invalid routes, Playwright failure/disabled)
- Frontend premature navigation check & multi-user isolation
"""

import json
import pathlib
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.agents.builder_agent import (
    WebsiteBuilderAgent,
    validate_generated_css,
    validate_generated_html,
    validate_safe_path,
)
from app.agents.orchestrator import AgentOrchestrator
from app.agents.planning_agent import WebsitePlanningAgent
from app.agents.schemas import BuiltPageSpec, QualityTestIssue, QualityTestReport
from app.database import get_db
from app.main import app
from app.models.user import User
from app.services.ai_service import AIService, GeminiProvider
from app.services.ollama_provider import OllamaError, OllamaProvider
from app.utils.security import get_current_user, hash_password


def _valid_ai_html(title: str, slugs: list[str]) -> str:
    links = "".join(f'<a href="/{s}">{s.title()}</a>' for s in slugs)
    return (
        f"<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>"
        f"<meta name='description' content='Complete AI generated business page for {title} with services and contact details.'>"
        f"<title>{title}</title></head><body>"
        f"<header><nav class='nav-wrap'>{links}</nav></header>"
        f"<main><section class='hero'><h1>{title}</h1>"
        f"<p class='lead'>Modern AI-generated responsive web application tailored to user requirements.</p>"
        f"<form class='form-grid'><label for='email'>Email</label><input id='email' type='email' required /></form>"
        f"</section></main><footer><p>Copyright 2026</p></footer></body></html>"
    )


@pytest.mark.asyncio
async def test_requirement_driven_planning_custom_pages_and_ids():
    ollama = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    ai = AIService(ollama_provider=ollama, gemini_provider=GeminiProvider(api_key=""))

    ai_plan_payload = {
        "business_category": "saas",
        "architecture_summary": "SaaS platform with pricing calculator and interactive booking",
        "pages": [
            {"slug": "home", "title": "Home | CloudPulse", "goal": "Hero & overview", "sections": ["hero", "features"]},
            {"slug": "pricing", "title": "Pricing | CloudPulse", "goal": "Plans", "sections": ["pricing_tiers"]},
            {"slug": "booking", "title": "Demo Booking | CloudPulse", "goal": "Book demo", "sections": ["booking_form"]},
        ],
        "components": [
            {"name": "PricingCalculator", "purpose": "Interactive tier switch", "target_pages": ["pricing"], "interactive": True}
        ],
        "requirements": [
            {"id": "REQ-001", "category": "page", "description": "Pricing tiers page", "page_slug": "pricing", "critical": True},
            {"id": "REQ-002", "category": "functional", "description": "Demo booking form", "page_slug": "booking", "critical": True},
        ],
        "acceptance_criteria": [
            {"id": "AC-001", "description": "All 3 routes accessible", "page_slug": None}
        ],
        "required_sections": ["hero", "pricing_tiers", "booking_form"],
    }

    with (
        patch.object(ai, "_get_gemini_candidates_and_budget", AsyncMock(return_value=(False, "Disabled", [], None))),
        patch.object(ollama, "generate_content", AsyncMock(return_value=(json.dumps(ai_plan_payload), 40, 60))),
    ):
        planner = WebsitePlanningAgent(ai_service=ai)
        plan = await planner.run(
            user_prompt="Build a SaaS website with custom pricing tiers and demo booking form",
            project_name="CloudPulse",
        )
        slugs = [p.slug for p in plan.sitemap.pages]
        assert slugs == ["home", "pricing", "booking"]
        assert len(plan.requirements) == 2
        assert plan.requirements[0].id == "REQ-001"
        assert plan.requirements[0].status == "PLANNED"
        assert plan.component_inventory[0].name == "PricingCalculator"
        assert len(plan.acceptance_criteria) == 1


@pytest.mark.asyncio
async def test_builder_real_ai_code_generation_and_checkpoint_resume():
    ollama = OllamaProvider(base_url="http://localhost:11434", default_model="qwen2.5-coder:7b")
    ai = AIService(ollama_provider=ollama, gemini_provider=GeminiProvider(api_key=""))

    with (
        patch.object(AIService, "_get_gemini_candidates_and_budget", AsyncMock(return_value=(False, "Disabled", [], None))),
        patch.object(OllamaProvider, "generate_content", AsyncMock(side_effect=OllamaError("Offline", category="connection_error"))),
    ):
        planner = WebsitePlanningAgent(ai_service=ai)
        plan = await planner.run(user_prompt="Build a consulting website with pricing", project_name="Apex Co")

    slugs = [p.slug for p in plan.sitemap.pages]
    calls: list[str] = []

    async def mock_ai_builder(prompt, **kwargs):
        if "CSS3 design system" in prompt:
            return (json.dumps({"css_content": ":root { --bg: #080B14; } body { margin: 0; font-family: sans-serif; } .hero { padding: 2rem; }"}), 20, 30)
        for s in slugs:
            if f"'/{s}' page" in prompt:
                calls.append(s)
                return (json.dumps({"html_content": _valid_ai_html(f"{s.title()} Page", slugs), "implemented_requirement_ids": ["REQ-001"]}), 30, 80)
        return ('{"ok": true}', 10, 10)

    builder = WebsiteBuilderAgent(ai_service=ai)
    checkpoint_saved: list[str] = []

    async def on_page(bp: BuiltPageSpec):
        checkpoint_saved.append(bp.slug)

    with (
        patch.object(AIService, "_get_gemini_candidates_and_budget", AsyncMock(return_value=(False, "Disabled", [], None))),
        patch.object(ollama, "generate_content", side_effect=mock_ai_builder),
    ):
        # Resume with 'home' already completed -> 'home' must NOT be regenerated!
        pre_built_home = BuiltPageSpec(
            slug="home",
            title="Home | Apex Co",
            html_content=_valid_ai_html("Home | Apex Co", slugs),
            css_content="body { margin: 0; }",
            meta_title="Home | Apex Co",
            meta_description="Resumed home page description with full details and links.",
            ai_generated=True,
            ai_provider="ollama",
        )
        pages = await builder.build_all_pages(
            plan,
            completed_pages={"home": pre_built_home},
            on_page_built=on_page,
        )
        assert "home" not in calls
        assert len(pages) == len(slugs)
        assert len(checkpoint_saved) == len(slugs) - 1
        non_home = [p for p in pages if p.slug != "home"]
        assert all(p.ai_generated is True and p.ai_provider == "ollama" for p in non_home)
        assert all(len(p.manifest_entries) == 2 for p in non_home)


def test_truncation_unsafe_paths_and_invalid_routes_rejected():
    # 1. Path traversal / unsafe extensions
    with pytest.raises(ValueError):
        validate_safe_path("../../etc/passwd")
    with pytest.raises(ValueError):
        validate_safe_path("C:/windows/system32/cmd.exe")
    with pytest.raises(ValueError):
        validate_safe_path("pages/evil.exe")
    assert validate_safe_path("pages/home.html") == "pages/home.html"

    # 2. Truncated HTML / CSS rejected
    ok_trunc, _, errs_trunc = validate_generated_html("<html><body><h1>Partial")
    assert ok_trunc is False
    assert any("Incomplete" in e or "truncated" in e for e in errs_trunc)

    ok_css, css_errs = validate_generated_css(":root { --bg: #000;")
    assert ok_css is False
    assert len(css_errs) == 1

    # 3. Invalid internal route detected
    bad_route_html = _valid_ai_html("Home", ["home"]) + "<a href='/missing-route'>Broken</a>"
    bad_route_html = bad_route_html.replace("</body>", " <a href='/missing-route'>Broken</a></body>")
    ok_route, _, route_errs = validate_generated_html(bad_route_html, valid_slugs={"home", "about"})
    assert ok_route is False
    assert any("/missing-route" in e for e in route_errs)


@pytest.mark.asyncio
async def test_strict_completion_gate_rules():
    orch = AgentOrchestrator()
    ai = AIService(ollama_provider=OllamaProvider(), gemini_provider=GeminiProvider(api_key=""))
    with (
        patch.object(AIService, "_get_gemini_candidates_and_budget", AsyncMock(return_value=(False, "Disabled", [], None))),
        patch.object(OllamaProvider, "generate_content", AsyncMock(side_effect=OllamaError("Offline"))),
    ):
        planner = WebsitePlanningAgent(ai_service=ai)
        plan = await planner.run(user_prompt="Build a 3-page site", project_name="TestSite")

    slugs = [p.slug for p in plan.sitemap.pages]
    built = [
        BuiltPageSpec(
            slug=s,
            title=s.title(),
            html_content=_valid_ai_html(s.title(), slugs),
            css_content="body { margin: 0; color: #fff; background: #000; padding: 1rem; font-family: sans-serif; }",
            meta_title=f"{s.title()} | TestSite",
            meta_description="Valid meta description for SEO testing and compliance validation.",
            ai_generated=True,
            ai_provider="ollama",
        )
        for s in slugs
    ]

    # 1. Disabled tester -> never qa_passed
    gate_disabled = orch.evaluate_completion_gate(
        plan, built, QualityTestReport(actually_executed=False, passed=True), tester_enabled=False
    )
    assert gate_disabled.qa_passed is False
    assert gate_disabled.status == "partially_complete"

    # 2. Playwright failed with high issue -> blocking reason
    gate_fail = orch.evaluate_completion_gate(
        plan,
        built,
        QualityTestReport(
            actually_executed=True,
            passed=False,
            total_issues=1,
            high_issues=1,
            issues=[QualityTestIssue(page_slug=slugs[0], category="responsive", severity="high", description="Overflow")],
        ),
        tester_enabled=True,
    )
    assert gate_fail.qa_passed is False
    assert len(gate_fail.blocking_reasons) >= 1

    # 3. Missing page -> failed and requirement marked FAILED
    gate_missing = orch.evaluate_completion_gate(
        plan, built[:-1], QualityTestReport(actually_executed=True, passed=True), tester_enabled=True
    )
    assert gate_missing.all_pages_generated is False
    assert gate_missing.status == "failed"
    assert any(r.status == "FAILED" and r.unmet_reason for r in plan.requirements)

    # 4. All pages + AI generated + Playwright passed -> qa_passed
    gate_ok = orch.evaluate_completion_gate(
        plan, built, QualityTestReport(actually_executed=True, passed=True), tester_enabled=True
    )
    assert gate_ok.status == "qa_passed"
    assert gate_ok.qa_passed is True


def test_frontend_no_premature_navigation_after_fixed_30s_loop():
    plan_tsx = pathlib.Path(
        r"C:\Users\prajw\.gemini\antigravity\scratch\websiteforge\frontend\src\app\(dashboard)\projects\[id]\plan\page.tsx"
    ).read_text(encoding="utf-8")
    assert "for (let i = 0; i < 20; i++)" not in plan_tsx
    assert "pollJobUntilTerminal" in plan_tsx
    assert "jobOutcome === 'still_running'" in plan_tsx
    assert "Resume from Checkpoint" in plan_tsx


@pytest.mark.asyncio
async def test_resume_endpoint_multi_user_isolation():
    user_b = User(
        id=uuid.uuid4(),
        email="b@example.com",
        hashed_password=hash_password("secret123"),
        full_name="User B",
        role="USER",
        is_active=True,
        failed_login_attempts=0,
        created_at=datetime.now(timezone.utc),
    )
    mock_db = AsyncMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = None
    mock_db.execute = AsyncMock(return_value=res)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: user_b
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(f"/projects/{uuid.uuid4()}/generate/resume")
            assert resp.status_code == 404
    finally:
        app.dependency_overrides.clear()

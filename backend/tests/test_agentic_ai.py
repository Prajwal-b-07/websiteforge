"""
Tests for WebsiteForge Agentic AI Transformation:
- Agent 1: Planning Agent (category detection, design tokens, preserving existing brief)
- Agent 2: Builder Agent (responsive category-tailored HTML/CSS, SEO/GEO compliance)
- Agent 3: Natural-Language Editing Agent (chat edit, version preservation, new page creation)
- Agent 5: Quality Testing Agent (real Playwright execution)
- UsageLimitService: daily 1/day generation limit, separate AI edit limit, Asia/Kolkata reset
- Admin Agentic Monitoring & Config RBAC
"""

import uuid
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi import HTTPException
from httpx import AsyncClient, ASGITransport

from app.agents.builder_agent import WebsiteBuilderAgent
from app.agents.editing_agent import WebsiteEditingAgent
from app.agents.planning_agent import WebsitePlanningAgent
from app.agents.testing_agent import QualityTestingAgent
from app.database import get_db
from app.main import app
from app.models.admin import SystemSetting
from app.models.agentic import DailyUsageRecord
from app.models.user import User, UserRole
from app.schemas.brief import BusinessBriefSchema
from app.services.usage_service import UsageLimitService, current_ist_date
from app.utils.security import create_access_token, get_current_user, hash_password


class _OfflineAIStub:
    async def call_gemini(self, *args, **kwargs):
        raise RuntimeError("Offline test stub")

    async def call_text(self, *args, **kwargs):
        return "Offline summary"


@pytest.mark.asyncio
async def test_planning_and_builder_agents_gym_prompt():
    stub = _OfflineAIStub()
    planner = WebsitePlanningAgent(ai_service=stub)
    planner._brief_analyzer._ai = stub
    planner._content_planner._ai = stub
    prompt = (
        "Create a premium gym website with a dark black and neon-green theme, "
        "3D animations, membership plans, trainer profiles, testimonials and a contact page."
    )
    plan = await planner.run(user_prompt=prompt, project_name="Apex Iron Gym")
    assert plan.business_category == "gym"
    assert plan.design_spec.theme_mode == "dark"
    assert plan.design_spec.enable_3d is True
    assert plan.design_spec.accent_color.lower() == "#39ff88"
    assert len(plan.sitemap.pages) >= 5

    builder = WebsiteBuilderAgent(ai_service=stub)
    pages = await builder.build_all_pages(plan)
    assert len(pages) >= 5
    home = next(p for p in pages if p.slug == "home")
    assert "Apex Iron Gym" in home.html_content
    assert 'id="pricing"' in home.html_content
    assert "application/ld+json" in home.html_content


@pytest.mark.asyncio
async def test_planning_agent_preserves_existing_brief():
    stub = _OfflineAIStub()
    planner = WebsitePlanningAgent(ai_service=stub)
    planner._brief_analyzer._ai = stub
    planner._content_planner._ai = stub
    existing = BusinessBriefSchema(
        business_name="GreenLeaf Clinic",
        niche="Dental Clinic",
        target_audience="Families",
        location="Pune, India",
        services=["Implants", "Whitening"],
        brand_tone="Calm & Trustworthy",
        goals=["Book appointments"],
    )
    plan = await planner.run(existing_brief=existing, project_name="GreenLeaf Clinic")
    assert plan.brief.business_name == "GreenLeaf Clinic"
    assert plan.business_category == "clinic"


@pytest.mark.asyncio
async def test_playwright_quality_testing_agent_real_execution():
    stub = _OfflineAIStub()
    planner = WebsitePlanningAgent(ai_service=stub)
    planner._brief_analyzer._ai = stub
    planner._content_planner._ai = stub
    plan = await planner.run(
        user_prompt="Create a modern AI startup website with dark neon theme and FAQ",
        project_name="NovaAI",
    )
    builder = WebsiteBuilderAgent(ai_service=stub)
    pages = await builder.build_all_pages(plan)

    tester = QualityTestingAgent()
    report = await tester.run_tests([pages[0]], known_slugs=[p.slug for p in pages])
    assert report.actually_executed is True
    assert report.pages_tested == 1
    assert report.passed is True
    assert report.total_issues == 0


@pytest.mark.asyncio
async def test_editing_agent_targeted_patch_and_new_page():
    editor = WebsiteEditingAgent(ai_service=_OfflineAIStub())
    sample_html = "<!DOCTYPE html><html><head><title>Test</title></head><body><main><h1>Hello</h1></main></body></html>"
    sample_css = ":root { --primary: #2563EB; --accent: #22D3EE; }"

    res = await editor.edit_page(
        instruction="Add a pricing section and change to neon-green",
        target_slug="home",
        current_html=sample_html,
        current_css=sample_css,
        meta_title="Test | Home",
        meta_description="Test description",
        memory_context={},
        available_slugs=["home", "about", "services", "contact", "faq"],
    )
    assert 'id="pricing"' in res.updated_html
    assert "#39FF88" in res.updated_css
    assert res.create_new_page is False

    new_page_res = await editor.edit_page(
        instruction="Add a new Careers page",
        target_slug="home",
        current_html=sample_html,
        current_css=sample_css,
        meta_title="Test | Home",
        meta_description="Test description",
        memory_context={"business_context": {"business_name": "NovaAI"}},
        available_slugs=["home", "about", "services", "contact", "faq"],
    )
    assert new_page_res.create_new_page is True
    assert new_page_res.target_slug == "careers"
    assert "NovaAI" in new_page_res.updated_html


@pytest.mark.asyncio
async def test_usage_limits_and_admin_agents_rbac():
    user_id = uuid.uuid4()
    usage_row = DailyUsageRecord(
        user_id=user_id,
        usage_date=current_ist_date(),
        generations_used=0,
        edits_used=0,
    )
    sys_setting = SystemSetting(id=1, daily_generation_limit=1, daily_edit_limit=50)

    def _make_result(obj):
        r = MagicMock()
        r.scalar_one_or_none.return_value = obj
        r.scalar_one.return_value = obj
        r.scalar.return_value = 0
        r.scalars.return_value.all.return_value = []
        r.all.return_value = []
        return r

    mock_db = AsyncMock()
    mock_db.bind = None
    mock_db.add = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _make_result(sys_setting),  # get_limits in consume_edit_slot
            _make_result(usage_row),    # _ensure_and_lock_row in consume_edit_slot
            _make_result(sys_setting),  # get_limits in reserve_generation_slot (1st)
            _make_result(usage_row),    # _ensure_and_lock_row in reserve_generation_slot (1st)
            _make_result(sys_setting),  # get_limits in reserve_generation_slot (2nd)
            _make_result(usage_row),    # _ensure_and_lock_row in reserve_generation_slot (2nd)
        ]
    )

    svc = UsageLimitService()
    # 1. Editing does NOT consume generation allowance
    await svc.consume_edit_slot(mock_db, user_id)
    assert usage_row.edits_used == 1
    assert usage_row.generations_used == 0

    # 2. First generation succeeds, second in same IST day raises 429
    await svc.reserve_generation_slot(mock_db, user_id)
    assert usage_row.generations_used == 1
    with pytest.raises(HTTPException) as exc_info:
        await svc.reserve_generation_slot(mock_db, user_id)
    assert exc_info.value.status_code == 429

    # 3. RBAC check on /admin/agents
    normal_user = User(
        id=user_id,
        email="creator@test.com",
        hashed_password=hash_password("Pass123!"),
        full_name="Creator",
        role=UserRole.USER.value,
        is_active=True,
    )
    admin_user = User(
        id=uuid.uuid4(),
        email="admin@test.com",
        hashed_password=hash_password("AdminPass123!"),
        full_name="Admin",
        role=UserRole.ADMIN.value,
        is_active=True,
    )

    rbac_db = AsyncMock()
    rbac_db.execute = AsyncMock(return_value=_make_result(sys_setting))

    app.dependency_overrides[get_db] = lambda: rbac_db
    app.dependency_overrides[get_current_user] = lambda: normal_user
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        forbidden = await client.get("/admin/agents")
        assert forbidden.status_code == 403

        app.dependency_overrides[get_current_user] = lambda: admin_user
        allowed = await client.get("/admin/agents")
        assert allowed.status_code == 200
        assert "agent_configs" in allowed.json()
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_midnight_ist_reset_concurrent_and_failed_refund(monkeypatch):
    import asyncio
    from datetime import date
    import app.services.usage_service as usage_mod

    user_id = uuid.uuid4()
    sys_setting = SystemSetting(id=1, daily_generation_limit=1, daily_edit_limit=50)
    records: dict[date, DailyUsageRecord] = {}
    lock = asyncio.Lock()

    class _ConcurrentMockDB:
        bind = None

        def add(self, obj):
            if isinstance(obj, DailyUsageRecord):
                records[obj.usage_date] = obj

        async def flush(self):
            return None

        async def execute(self, stmt):
            # Determine if querying SystemSetting or DailyUsageRecord
            sql_str = str(stmt)
            r = MagicMock()
            if "system_settings" in sql_str:
                r.scalar_one_or_none.return_value = sys_setting
                return r
            day = usage_mod.current_ist_date()
            row = records.get(day)
            r.scalar_one_or_none.return_value = row
            r.scalar_one.return_value = row
            return r

    svc = UsageLimitService()
    db = _ConcurrentMockDB()

    # Day 1: concurrent requests under lock — only 1 succeeds, 2nd raises 429
    monkeypatch.setattr(usage_mod, "current_ist_date", lambda: date(2026, 11, 28))

    async def _attempt():
        async with lock:
            await svc.reserve_generation_slot(db, user_id)

    results = await asyncio.gather(_attempt(), _attempt(), return_exceptions=True)
    successes = [x for x in results if x is None]
    errors = [x for x in results if isinstance(x, HTTPException) and x.status_code == 429]
    assert len(successes) == 1
    assert len(errors) == 1

    # Failed generation refunds slot
    await svc.release_generation_slot(db, user_id)
    assert records[date(2026, 11, 28)].generations_used == 0

    # Consume Day 1 again, then advance to Day 2 (12:00 AM Asia/Kolkata reset)
    await svc.reserve_generation_slot(db, user_id)
    assert records[date(2026, 11, 28)].generations_used == 1
    monkeypatch.setattr(usage_mod, "current_ist_date", lambda: date(2026, 11, 29))
    await svc.reserve_generation_slot(db, user_id)
    assert records[date(2026, 11, 29)].generations_used == 1


@pytest.mark.asyncio
async def test_security_sanitization_ownership_and_export_sitemap():
    from app.models.page import Page
    from app.models.project import Project
    from app.services.export_service import ExportService
    import io, zipfile

    # 1. EditingAgent HTML sanitization & delete_page
    editor = WebsiteEditingAgent(ai_service=_OfflineAIStub())
    dirty = '<div onclick="alert(1)"><a href="javascript:evil()">x</a><iframe src="x"></iframe></div>'
    cleaned = editor._sanitize_ai_html(dirty)
    assert "onclick" not in cleaned.lower()
    assert "javascript:" not in cleaned.lower()
    assert "<iframe" not in cleaned.lower()

    del_res = await editor.edit_page(
        instruction="Delete the careers page",
        target_slug="home",
        current_html="<html><body><h1>Home</h1></body></html>",
        current_css="",
        meta_title="Home",
        meta_description="Desc",
        memory_context={},
        available_slugs=["home", "about", "careers"],
    )
    assert del_res.delete_page is True
    assert del_res.target_slug == "careers"

    # 2. ExportService includes sitemap.xml, robots.txt, and style.css link
    proj = Project(id=uuid.uuid4(), owner_id=uuid.uuid4(), name="Apex Gym")
    pg = Page(
        id=uuid.uuid4(),
        project_id=proj.id,
        slug="home",
        title="Home | Apex Gym",
        html_content="<!DOCTYPE html><html><head><title>Home</title></head><body><h1>Hi</h1></body></html>",
        css_content="body { background: #000; }",
    )
    zip_bytes = ExportService().export(proj, [pg])
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = set(zf.namelist())
        assert "sitemap.xml" in names
        assert "robots.txt" in names
        assert "style.css" in names
        assert 'href="style.css"' in zf.read("home.html").decode()

    # 3. Unauthenticated & cross-user ownership rejection
    empty_db = AsyncMock()
    empty_res = MagicMock()
    empty_res.scalar_one_or_none.return_value = None
    empty_db.execute = AsyncMock(return_value=empty_res)

    other_user = User(
        id=uuid.uuid4(),
        email="other@test.com",
        hashed_password=hash_password("Pass123!"),
        full_name="Other",
        role=UserRole.USER.value,
        is_active=True,
    )
    app.dependency_overrides[get_db] = lambda: empty_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        unauth = await client.get("/usage/me")
        assert unauth.status_code == 401

        app.dependency_overrides[get_current_user] = lambda: other_user
        pid = str(uuid.uuid4())
        r1 = await client.post(f"/projects/{pid}/ai-edit", json={"instruction": "Change theme"})
        r2 = await client.post(f"/projects/{pid}/test")
        assert r1.status_code == 404
        assert r2.status_code == 404
    app.dependency_overrides.clear()

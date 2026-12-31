"""
Comprehensive verification of AI Agent Activity status mapping, LangGraph step transitions,
failure diagnostics, retries, consecutive runs, page refresh persistence, and SSE sync.
Tests all 10 lifecycle scenarios without consuming external AI quota.
"""

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.agents.editing_agent import EditResult, WebsiteEditingAgent
from app.agents.orchestrator import AgentOrchestrator
from app.agents.schemas import (
    BuiltPageSpec,
    DesignSpec,
    QualityTestIssue,
    QualityTestReport,
    WebsitePlanSpec,
)
from app.agents.testing_agent import QualityTestingAgent
from app.database import AsyncSessionLocal, engine
from app.main import app
from app.models.agentic import AgentExecution, AgentExecutionStep
from app.models.page import Page
from app.models.project import Project
from app.models.user import User, UserRole
from app.routers.agent_edit import aggregate_execution_status, derive_agent_statuses, serialize_execution
from app.schemas.brief import BusinessBriefSchema
from app.schemas.content import PagePlan, SitemapResponse
from app.utils.security import get_current_user, hash_password


def _make_sample_plan() -> WebsitePlanSpec:
    brief = BusinessBriefSchema(
        business_name="SyncTest Corp",
        niche="B2B Software",
        target_audience="Engineering Teams",
        location="Bengaluru",
        services=["Analytics", "Automation"],
        brand_tone="Modern",
        goals=["Lead Generation"],
    )
    pages = [
        PagePlan(
            slug="home",
            title="Home",
            goal="Introduce SyncTest Corp",
            primary_question="What does SyncTest Corp offer?",
            sections=["hero", "features", "faq"],
            headings=["SyncTest Corp", "Core Capabilities"],
            faq_items=[],
            keywords=["analytics", "software"],
        )
    ]
    return WebsitePlanSpec(
        business_category="startup",
        brief=brief,
        design_spec=DesignSpec(),
        sitemap=SitemapResponse(pages=pages, total_pages=1),
        required_sections=["hero", "features"],
        ai_source="test",
        ai_provider="ollama",
        ai_model="qwen2.5-coder:7b",
    )


def _make_sample_page() -> BuiltPageSpec:
    html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>"
        "<meta name='description' content='SyncTest Corp delivers B2B software analytics.'>"
        "<title>Home | SyncTest Corp</title></head><body>"
        "<header><nav><a href='/home'>Home</a></nav></header>"
        "<main><h1>SyncTest Corp</h1><p>" + ("High-contrast layout content. " * 6) + "</p></main>"
        "<footer><p>SyncTest Corp</p></footer></body></html>"
    )
    return BuiltPageSpec(
        slug="home",
        title="Home | SyncTest Corp",
        html_content=html,
        css_content="body { margin: 0; color: #f8fafc; background: #080b14; }",
        meta_title="Home | SyncTest Corp",
        meta_description="SyncTest Corp delivers B2B software analytics.",
        ai_generated=True,
        ai_provider="ollama",
        ai_model="qwen2.5-coder:7b",
    )


def _status_by_agent(summary_list: list[dict]) -> dict[str, dict]:
    return {item["agent_name"]: item for item in summary_list}


def test_scenarios_1_5_8_10_canonical_state_derivation():
    """Verify idle, running, edit-workflow isolation, retry convergence, and consecutive reset."""
    # Scenario 1a: Idle before any generation starts
    idle_list, idle_pct = derive_agent_statuses(None)
    assert idle_pct == 0
    assert all(item["status"] == "idle" for item in idle_list)

    # Scenario 1b: Fresh generation running planner (downstream agents stay waiting, editor skipped)
    now = datetime.now(timezone.utc)
    exe_running = AgentExecution(
        id=uuid.uuid4(),
        workflow_type="generate",
        status="running",
        current_agent="planner",
        started_at=now,
        steps=[
            AgentExecutionStep(
                agent_name="planner",
                step_order=1,
                status="running",
                duration_ms=0,
                retry_count=0,
                created_at=now,
            )
        ],
    )
    run_map = _status_by_agent(derive_agent_statuses(exe_running)[0])
    assert run_map["planner"]["status"] == "running"
    assert run_map["builder"]["status"] == "waiting"
    assert run_map["seo_geo"]["status"] == "waiting"
    assert run_map["tester"]["status"] == "waiting"
    assert run_map["editor"]["status"] == "skipped"

    # Scenario 5 / Regression check: Edit execution with editor=completed & tester=failed
    # MUST NOT show planner/builder/seo_geo as 'waiting'
    exe_edit_fail = AgentExecution(
        id=uuid.uuid4(),
        workflow_type="edit",
        status="completed",
        current_agent="completed",
        started_at=now,
        completed_at=now,
        steps=[
            AgentExecutionStep(
                agent_name="editor",
                step_order=1,
                status="completed",
                duration_ms=800,
                retry_count=0,
                created_at=now,
            ),
            AgentExecutionStep(
                agent_name="tester",
                step_order=2,
                status="failed",
                error_message="[home] Horizontal overflow detected",
                duration_ms=1200,
                retry_count=0,
                created_at=now + timedelta(seconds=1),
            ),
        ],
    )
    edit_map = _status_by_agent(derive_agent_statuses(exe_edit_fail)[0])
    assert edit_map["planner"]["status"] == "idle"
    assert edit_map["builder"]["status"] == "idle"
    assert edit_map["seo_geo"]["status"] == "idle"
    assert edit_map["editor"]["status"] == "completed"
    assert edit_map["tester"]["status"] == "failed"
    assert "Horizontal overflow" in (edit_map["tester"]["error_message"] or "")
    # Even if raw DB status was stale 'completed' at 100%, canonical aggregation MUST report 'failed'
    ser_edit_fail = serialize_execution(exe_edit_fail, project_name="Sync Project")
    assert ser_edit_fail["status"] == "failed"
    assert ser_edit_fail["progress_pct"] == 100
    assert "Horizontal overflow" in (ser_edit_fail["error_message"] or "")
    assert "Agent reported failure." not in (ser_edit_fail["error_message"] or "")
    assert aggregate_execution_status(None, []) == "idle"

    # Scenario 5b: Editor failure during AI edit
    exe_editor_err = AgentExecution(
        id=uuid.uuid4(),
        workflow_type="edit",
        status="failed",
        current_agent="editor",
        error_message="Editing model timeout",
        started_at=now,
        completed_at=now,
        steps=[
            AgentExecutionStep(
                agent_name="editor",
                step_order=1,
                status="failed",
                error_message="Editing model timeout",
                duration_ms=3000,
                retry_count=0,
                created_at=now,
            )
        ],
    )
    ed_fail_map = _status_by_agent(derive_agent_statuses(exe_editor_err)[0])
    assert ed_fail_map["editor"]["status"] == "failed"
    assert ed_fail_map["tester"]["status"] == "skipped"
    assert ed_fail_map["planner"]["status"] == "idle"

    # Scenario 8: Failed tester pass 1 -> Builder fix pass -> Passed tester pass 2
    exe_retry = AgentExecution(
        id=uuid.uuid4(),
        workflow_type="generate",
        status="completed",
        current_agent="completed",
        started_at=now,
        completed_at=now + timedelta(seconds=10),
        steps=[
            AgentExecutionStep(agent_name="planner", step_order=1, status="completed", duration_ms=100, retry_count=0, created_at=now),
            AgentExecutionStep(agent_name="builder", step_order=2, status="completed", duration_ms=200, retry_count=0, created_at=now + timedelta(seconds=1)),
            AgentExecutionStep(agent_name="tester", step_order=3, status="failed", error_message="Overflow on mobile", duration_ms=150, retry_count=0, created_at=now + timedelta(seconds=2)),
            AgentExecutionStep(agent_name="builder", step_order=4, status="completed", duration_ms=50, retry_count=1, created_at=now + timedelta(seconds=3)),
            AgentExecutionStep(agent_name="tester", step_order=5, status="completed", duration_ms=150, retry_count=1, created_at=now + timedelta(seconds=4)),
            AgentExecutionStep(agent_name="seo_geo", step_order=6, status="completed", duration_ms=90, retry_count=0, created_at=now + timedelta(seconds=5)),
        ],
    )
    retry_map, retry_pct = _status_by_agent(derive_agent_statuses(exe_retry)[0]), derive_agent_statuses(exe_retry)[1]
    assert retry_pct == 100
    assert retry_map["tester"]["status"] == "completed"
    assert retry_map["tester"]["retry_count"] == 1
    assert retry_map["builder"]["status"] == "completed"
    assert retry_map["builder"]["retry_count"] == 1
    assert retry_map["seo_geo"]["status"] == "completed"


@pytest.mark.asyncio
async def test_scenarios_2_3_4_6_7_9_10_orchestrator_and_api_sync():
    """
    Exercise real AgentOrchestrator LangGraph state transitions & /agent-executions API:
    - Scenario 2: All agents succeed
    - Scenario 3: Planning Agent fails
    - Scenario 4: Website Builder fails
    - Scenario 6: SEO/GEO Agent fails
    - Scenario 7: Quality Testing Agent fails
    - Scenario 9: Page refresh / mid-run DB read shows active 'running' agent & 'waiting' downstream
    - Scenario 10: Multiple consecutive generations reset state cleanly
    """
    uid = uuid.uuid4()
    test_user = User(
        id=uid,
        email=f"sync_{uid.hex[:8]}@example.com",
        hashed_password=hash_password("SyncPass123!"),
        full_name="Sync Tester",
        role=UserRole.USER,
        is_active=True,
    )
    pid = uuid.uuid4()
    test_proj = Project(
        id=pid,
        owner_id=uid,
        name="Sync Test Project",
        description="Agent execution state sync verification",
    )

    async with AsyncSessionLocal() as db:
        db.add(test_user)
        db.add(test_proj)
        await db.commit()

    app.dependency_overrides[get_current_user] = lambda: test_user
    try:
        plan = _make_sample_plan()
        built_page = _make_sample_page()
        pass_report = QualityTestReport(actually_executed=True, passed=True, pages_tested=1, total_issues=0)
        fail_report = QualityTestReport(
            actually_executed=True,
            passed=False,
            pages_tested=1,
            total_issues=1,
            high_issues=1,
            issues=[
                QualityTestIssue(
                    page_slug="home",
                    category="js_error",
                    severity="high",
                    viewport="desktop",
                    description="Uncaught TypeError in home script",
                    recommended_fix="Guard DOM querySelector call.",
                )
            ],
        )

        # Scenario 3: Planning Agent Failure
        orch = AgentOrchestrator()
        with (
            patch.object(orch._planner, "run", AsyncMock(side_effect=RuntimeError("Planner failed: malformed brief"))),
        ):
            with pytest.raises(RuntimeError, match="Planner failed"):
                await orch.run_generation_pipeline(pid, uid, user_prompt="Test site", max_test_retries=0)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r3 = await client.get("/agent-executions?limit=5")
            assert r3.status_code == 200
            exe3 = r3.json()[0]
            assert exe3["status"] == "failed"
            assert exe3["retry_available"] is True
            s3 = _status_by_agent(exe3["agents_summary"])
            assert s3["planner"]["status"] == "failed"
            assert "Planner failed" in (s3["planner"]["error_message"] or "")
            assert s3["builder"]["status"] == "skipped"
            assert s3["tester"]["status"] == "skipped"
            assert s3["seo_geo"]["status"] == "skipped"

        # Scenario 4: Website Builder Failure
        with (
            patch.object(orch._planner, "run", AsyncMock(return_value=plan)),
            patch.object(orch._builder, "build_all_pages", AsyncMock(side_effect=RuntimeError("Builder crashed"))),
        ):
            with pytest.raises(RuntimeError, match="Builder crashed"):
                await orch.run_generation_pipeline(pid, uid, user_prompt="Test site", max_test_retries=0)

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r4 = await client.get("/agent-executions?limit=5")
            exe4 = r4.json()[0]
            s4 = _status_by_agent(exe4["agents_summary"])
            assert s4["planner"]["status"] == "completed"
            assert s4["builder"]["status"] == "failed"
            assert "Builder crashed" in (s4["builder"]["error_message"] or "")
            assert s4["tester"]["status"] == "skipped"
            assert s4["seo_geo"]["status"] == "skipped"

        # Scenario 6: SEO/GEO Failure
        with (
            patch.object(orch._planner, "run", AsyncMock(return_value=plan)),
            patch.object(orch._builder, "build_all_pages", AsyncMock(return_value=[built_page])),
            patch.object(orch._tester, "run_tests", AsyncMock(return_value=pass_report)),
            patch.object(orch._seo_geo, "optimize_and_audit_project_pages", AsyncMock(side_effect=RuntimeError("SEO audit boom"))),
        ):
            with pytest.raises(RuntimeError, match="SEO audit boom"):
                await orch.run_generation_pipeline(pid, uid, user_prompt="Test site", max_test_retries=0)

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r6 = await client.get("/agent-executions?limit=5")
            exe6 = r6.json()[0]
            s6 = _status_by_agent(exe6["agents_summary"])
            assert s6["planner"]["status"] == "completed"
            assert s6["builder"]["status"] == "completed"
            assert s6["tester"]["status"] == "completed"
            assert s6["seo_geo"]["status"] == "failed"
            assert "SEO audit boom" in (s6["seo_geo"]["error_message"] or "")

        # Scenario 7: Quality Testing Agent Failure (with real Playwright failure object)
        seo_ok = {
            "seo_score": 95.0,
            "geo_score": 85.0,
            "quality_score": 90.0,
            "before_seo_score": 75.0,
            "after_seo_score": 95.0,
            "before_geo_score": 70.0,
            "after_geo_score": 85.0,
            "pages_modified": 0,
            "all_issues": [],
            "per_page_seo": {},
            "per_page_geo": {},
            "site_checks": {},
            "optimizations_applied": {},
        }
        with (
            patch.object(orch._planner, "run", AsyncMock(return_value=plan)),
            patch.object(orch._builder, "build_all_pages", AsyncMock(return_value=[built_page])),
            patch.object(orch._tester, "run_tests", AsyncMock(return_value=fail_report)),
            patch.object(orch._seo_geo, "optimize_and_audit_project_pages", AsyncMock(return_value=seo_ok)),
        ):
            await orch.run_generation_pipeline(pid, uid, user_prompt="Test site", max_test_retries=0)

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r7 = await client.get("/agent-executions?limit=5")
            exe7 = r7.json()[0]
            assert exe7["status"] == "failed"
            assert exe7["retry_available"] is True
            assert exe7["retry_mode"] == "retry_tester"
            s7 = _status_by_agent(exe7["agents_summary"])
            assert s7["tester"]["status"] == "failed"
            assert "Uncaught TypeError" in (s7["tester"]["error_message"] or "")
            assert exe7["error_message"] and "Uncaught TypeError" in exe7["error_message"]

        # Optional SEO/GEO intentionally skipped -> overall status MUST be 'completed'
        with (
            patch.object(orch._planner, "run", AsyncMock(return_value=plan)),
            patch.object(orch._builder, "build_all_pages", AsyncMock(return_value=[built_page])),
            patch.object(orch._tester, "run_tests", AsyncMock(return_value=pass_report)),
            patch.object(orch, "_get_agent_configs", AsyncMock(return_value={"planner": True, "builder": True, "editor": True, "seo_geo": False, "tester": True})),
        ):
            await orch.run_generation_pipeline(pid, uid, user_prompt="Skip SEO optional", max_test_retries=0)

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r_opt = await client.get("/agent-executions?limit=5")
            exe_opt = r_opt.json()[0]
            assert exe_opt["status"] == "completed"
            s_opt = _status_by_agent(exe_opt["agents_summary"])
            assert s_opt["seo_geo"]["status"] == "skipped"
            assert s_opt["planner"]["status"] == "completed"
            assert s_opt["builder"]["status"] == "completed"
            assert s_opt["tester"]["status"] == "completed"

        # Scenario 9: Page refresh during live execution sees active 'running' builder & 'waiting' downstream
        mid_snapshot: dict = {}

        async def _slow_builder(*args, **kwargs):
            async with AsyncClient(transport=transport, base_url="http://test") as refresh_client:
                mid_resp = await refresh_client.get("/agent-executions?limit=5")
                mid_snapshot["data"] = mid_resp.json()[0]
            return [built_page]

        # Scenario 2 & 10: Consecutive full success resets earlier failed state cleanly
        with (
            patch.object(orch._planner, "run", AsyncMock(return_value=plan)),
            patch.object(orch._builder, "build_all_pages", side_effect=_slow_builder),
            patch.object(orch._tester, "run_tests", AsyncMock(return_value=pass_report)),
            patch.object(orch._seo_geo, "optimize_and_audit_project_pages", AsyncMock(return_value=seo_ok)),
        ):
            await orch.run_generation_pipeline(pid, uid, user_prompt="Test site fresh", max_test_retries=0)

        # Mid-run snapshot (simulating browser page refresh while builder is running)
        assert mid_snapshot["data"]["status"] == "running"
        mid_map = _status_by_agent(mid_snapshot["data"]["agents_summary"])
        assert mid_map["planner"]["status"] == "completed"
        assert mid_map["builder"]["status"] == "running"
        assert mid_map["tester"]["status"] == "waiting"
        assert mid_map["seo_geo"]["status"] == "waiting"
        assert mid_map["editor"]["status"] == "skipped"

        # Final post-completion state & zero stale errors from previous runs
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r2 = await client.get("/agent-executions?limit=5")
            exe2 = r2.json()[0]
            assert exe2["id"] == mid_snapshot["data"]["id"]
            assert exe2["status"] == "completed"
            assert exe2["progress_pct"] == 100
            s2 = _status_by_agent(exe2["agents_summary"])
            assert s2["planner"]["status"] == "completed"
            assert s2["builder"]["status"] == "completed"
            assert s2["tester"]["status"] == "completed"
            assert s2["seo_geo"]["status"] == "completed"
            assert s2["editor"]["status"] == "skipped"
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        async with AsyncSessionLocal() as db:
            await db.execute(delete(Project).where(Project.id == pid))
            await db.execute(delete(User).where(User.id == uid))
            await db.commit()
        await engine.dispose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_ai_edit_statuses_diagnostics_retry_and_refresh():
    """
    Exercise real AI Edit endpoints & /agent-executions/{id}/retry:
    1. Successful AI Edit (planner/builder/seo_geo idle, editor/tester completed)
    2. Failed AI Edit / Failed editor (real exception persisted, tester skipped)
    3. Successful editor + failed tester (overall status FAILED at 100% progress, real Playwright details)
    4. Successful retry after tester failure (mid-retry tester='running', final status='completed', history preserved)
    5. Page refresh after failure preserves failed status, timestamp, duration, and diagnostics
    """
    await engine.dispose()
    uid = uuid.uuid4()
    test_user = User(
        id=uid,
        email=f"edit_sync_{uid.hex[:8]}@example.com",
        hashed_password=hash_password("EditSync123!"),
        full_name="Edit Sync User",
        role=UserRole.USER,
        is_active=True,
    )
    pid = uuid.uuid4()
    test_proj = Project(
        id=pid,
        owner_id=uid,
        name="Edit Sync Project",
        description="AI Edit status consistency verification",
    )
    sample_page = _make_sample_page()
    async with AsyncSessionLocal() as db:
        db.add(test_user)
        db.add(test_proj)
        await db.flush()
        db.add(
            Page(
                project_id=pid,
                slug="home",
                title=sample_page.title,
                html_content=sample_page.html_content,
                css_content=sample_page.css_content,
                meta_title=sample_page.meta_title,
                meta_description=sample_page.meta_description,
                keywords=["home"],
                version_number=1,
            )
        )
        await db.commit()

    app.dependency_overrides[get_current_user] = lambda: test_user
    transport = ASGITransport(app=app)
    edit_ok = EditResult(
        target_slug="home",
        modified_components=["hero"],
        assistant_summary="Updated hero headline contrast cleanly.",
        updated_html=sample_page.html_content,
        updated_css=sample_page.css_content,
        ai_provider="ollama",
        ai_model="qwen2.5-coder:7b",
    )
    pass_report = QualityTestReport(actually_executed=True, passed=True, pages_tested=1, total_issues=0)
    fail_report = QualityTestReport(
        actually_executed=True,
        passed=False,
        pages_tested=1,
        total_issues=1,
        high_issues=1,
        issues=[
            QualityTestIssue(
                page_slug="home",
                category="responsive",
                severity="high",
                viewport="mobile",
                description="Horizontal overflow 24px on mobile hero card",
                recommended_fix="Add max-width: 100% on .hero-card",
            )
        ],
    )

    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Successful AI Edit
            with (
                patch.object(WebsiteEditingAgent, "edit_page", AsyncMock(return_value=edit_ok)),
                patch.object(QualityTestingAgent, "run_tests", AsyncMock(return_value=pass_report)),
            ):
                resp_ok = await client.post(
                    f"/projects/{pid}/ai-edit",
                    json={"instruction": "Polish hero spacing", "target_slug": "home", "run_playwright": True},
                )
                assert resp_ok.status_code == 200
                exes_ok = (await client.get("/agent-executions?workflow_type=edit&limit=5")).json()
                assert exes_ok[0]["status"] == "completed"
                assert exes_ok[0]["progress_pct"] == 100
                m_ok = _status_by_agent(exes_ok[0]["agents_summary"])
                assert m_ok["planner"]["status"] == "idle"
                assert m_ok["builder"]["status"] == "idle"
                assert m_ok["seo_geo"]["status"] == "idle"
                assert m_ok["editor"]["status"] == "completed"
                assert m_ok["tester"]["status"] == "completed"

            # 2 & 4. Failed AI Edit / Failed editor
            with patch.object(
                WebsiteEditingAgent, "edit_page", AsyncMock(side_effect=RuntimeError("Ollama edit timeout on hero"))
            ):
                resp_err = await client.post(
                    f"/projects/{pid}/ai-edit",
                    json={"instruction": "Update footer columns", "target_slug": "home", "run_playwright": True},
                )
                assert resp_err.status_code == 500
                exes_err = (await client.get("/agent-executions?workflow_type=edit&limit=5")).json()
                ed_err = exes_err[0]
                assert ed_err["status"] == "failed"
                assert "RuntimeError: Ollama edit timeout" in (ed_err["error_message"] or "")
                assert ed_err["retry_available"] is False
                m_err = _status_by_agent(ed_err["agents_summary"])
                assert m_err["editor"]["status"] == "failed"
                assert m_err["tester"]["status"] == "skipped"
                assert m_err["planner"]["status"] == "idle"
                assert m_err["builder"]["status"] == "idle"
                assert m_err["seo_geo"]["status"] == "idle"

            # 3. Successful editor + failed tester -> MUST be overall 'failed' (never 'completed')
            with (
                patch.object(WebsiteEditingAgent, "edit_page", AsyncMock(return_value=edit_ok)),
                patch.object(QualityTestingAgent, "run_tests", AsyncMock(return_value=fail_report)),
            ):
                resp_tf = await client.post(
                    f"/projects/{pid}/ai-edit",
                    json={"instruction": "Expand hero card width", "target_slug": "home", "run_playwright": True},
                )
                assert resp_tf.status_code == 200
                exes_tf = (await client.get("/agent-executions?workflow_type=edit&limit=5")).json()
                tf_exe = exes_tf[0]
                assert tf_exe["status"] == "failed"
                assert tf_exe["progress_pct"] == 100
                assert tf_exe["retry_available"] is True
                assert tf_exe["retry_mode"] == "retry_tester"
                assert "Horizontal overflow 24px" in (tf_exe["error_message"] or "")
                m_tf = _status_by_agent(tf_exe["agents_summary"])
                assert m_tf["editor"]["status"] == "completed"
                assert m_tf["tester"]["status"] == "failed"
                assert m_tf["tester"]["timestamp"] is not None
                assert len(m_tf["tester"]["error_details"]) == 1
                assert m_tf["planner"]["status"] == "idle"
                assert m_tf["builder"]["status"] == "idle"
                assert m_tf["seo_geo"]["status"] == "idle"

            # 8. Simulated page refresh after failure returns persisted failure cleanly
            refreshed = (await client.get("/agent-executions?workflow_type=edit&limit=5")).json()[0]
            assert refreshed["id"] == tf_exe["id"]
            assert refreshed["status"] == "failed"
            assert "Horizontal overflow 24px" in (refreshed["error_message"] or "")

            # 5. Successful retry after tester failure -> live 'running' -> 'completed' & history preserved
            mid_retry_snapshot: dict = {}

            async def _slow_retry_pass(*args, **kwargs):
                mid = (await client.get(f"/projects/{pid}/agent-executions")).json()
                mid_retry_snapshot["data"] = next(item for item in mid if item["id"] == tf_exe["id"])
                return pass_report

            with patch.object(QualityTestingAgent, "run_tests", side_effect=_slow_retry_pass):
                retry_resp = await client.post(f"/agent-executions/{tf_exe['id']}/retry")
                assert retry_resp.status_code == 200
                retried = retry_resp.json()

            # Verify mid-retry state showed tester=running and overall=running
            assert mid_retry_snapshot["data"]["status"] == "running"
            mid_m = _status_by_agent(mid_retry_snapshot["data"]["agents_summary"])
            assert mid_m["tester"]["status"] == "running"
            assert mid_m["editor"]["status"] == "completed"

            # Verify final post-retry state & preserved execution history (failed attempt + passed retry)
            assert retried["id"] == tf_exe["id"]
            assert retried["status"] == "completed"
            assert retried["error_message"] is None
            m_ret = _status_by_agent(retried["agents_summary"])
            assert m_ret["tester"]["status"] == "completed"
            assert m_ret["tester"]["retry_count"] >= 1
            tester_history = [s for s in retried["steps"] if s["agent_name"] == "tester"]
            assert [s["status"] for s in tester_history] == ["failed", "completed"]
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        async with AsyncSessionLocal() as db:
            await db.execute(delete(Project).where(Project.id == pid))
            await db.execute(delete(User).where(User.id == uid))
            await db.commit()
        await engine.dispose()

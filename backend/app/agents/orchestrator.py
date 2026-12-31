"""
Central Agent Orchestrator powered by LangGraph.
Coordinates Planning -> Builder -> Quality Testing -> Targeted Fix Loop -> SEO/GEO -> Memory.
Logs every execution and step to PostgreSQL (`agent_executions`, `agent_execution_steps`).
"""

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.builder_agent import WebsiteBuilderAgent, validate_generated_css, validate_generated_html
from app.agents.planning_agent import WebsitePlanningAgent, normalize_requirement_page_slug
from app.agents.schemas import (
    BuiltPageSpec,
    CompletionGateResult,
    QualityTestReport,
    RequirementItem,
    WebsitePlanSpec,
)
from app.agents.seo_geo_agent import SEOGEOOptimizationAgent
from app.agents.testing_agent import QualityTestingAgent
from app.database import AsyncSessionLocal
from app.models.admin import SystemSetting
from app.models.agentic import AgentExecution, AgentExecutionStep
from app.models.analysis import AnalysisReport, Issue, IssueSeverity, ReportType
from app.models.audit import AuditHistory
from app.models.brief import BusinessBrief
from app.models.page import Page
from app.models.project import Project, ProjectStatus
from app.models.version import PageVersion
from app.schemas.brief import BusinessBriefSchema
from app.schemas.content import SitemapResponse
from app.services.ai_service import AIService, reset_generation_gemini_counter, set_telemetry_context
from app.services.job_store import job_store
from app.services.memory_service import WebsiteMemoryService

logger = logging.getLogger(__name__)

_semaphore_limit: int = 0
_generation_semaphore: Optional[asyncio.Semaphore] = None


async def _get_generation_semaphore() -> asyncio.Semaphore:
    """Return a shared asyncio.Semaphore sized to admin-configured max_concurrent_generations."""
    global _semaphore_limit, _generation_semaphore
    cfg = await AIService().get_runtime_config()
    limit = max(1, int(cfg.get("max_concurrent_generations", 2)))
    if _generation_semaphore is None or limit != _semaphore_limit:
        _semaphore_limit = limit
        _generation_semaphore = asyncio.Semaphore(limit)
    return _generation_semaphore


class GenerationGraphState(TypedDict, total=False):
    execution_id: str
    job_id: Optional[str]
    project_id: str
    user_id: str
    user_prompt: Optional[str]
    project_name: str
    existing_brief: Optional[BusinessBriefSchema]
    existing_sitemap: Optional[SitemapResponse]
    agent_configs: dict[str, bool]
    plan: Optional[WebsitePlanSpec]
    built_pages: list[BuiltPageSpec]
    test_report: Optional[QualityTestReport]
    test_retries: int
    max_test_retries: int
    step_order: int
    resumed_pages: dict[str, BuiltPageSpec]
    seo_score: float
    geo_score: float
    quality_score: float
    error: Optional[str]


class AgentOrchestrator:
    """LangGraph-based central orchestrator for WebsiteForge."""

    def __init__(self):
        self._planner = WebsitePlanningAgent()
        self._builder = WebsiteBuilderAgent()
        self._tester = QualityTestingAgent()
        self._seo_geo = SEOGEOOptimizationAgent()
        self._memory = WebsiteMemoryService()

    async def _get_agent_configs(self, db: AsyncSession) -> dict[str, bool]:
        defaults = {
            "planner": True,
            "builder": True,
            "editor": True,
            "seo_geo": True,
            "tester": True,
        }
        res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
        setting = res.scalar_one_or_none()
        if setting and isinstance(setting.agent_configs, dict):
            defaults.update({k: bool(v) for k, v in setting.agent_configs.items()})
        return defaults

    async def _start_step(
        self,
        execution_id: uuid.UUID,
        agent_name: str,
        step_order: int,
        input_summary: str = "",
        retry_count: int = 0,
    ) -> None:
        """Persist a 'running' AgentExecutionStep and update current_agent immediately on node start."""
        try:
            async with AsyncSessionLocal() as db:
                res_step = await db.execute(
                    select(AgentExecutionStep).where(
                        AgentExecutionStep.execution_id == execution_id,
                        AgentExecutionStep.step_order == step_order,
                        AgentExecutionStep.agent_name == agent_name,
                    )
                )
                step_row = res_step.scalar_one_or_none()
                if step_row is None:
                    db.add(
                        AgentExecutionStep(
                            execution_id=execution_id,
                            agent_name=agent_name,
                            step_order=step_order,
                            status="running",
                            input_summary=input_summary[:500],
                            retry_count=retry_count,
                        )
                    )
                else:
                    step_row.status = "running"
                    step_row.input_summary = input_summary[:500]
                    step_row.retry_count = retry_count
                    step_row.error_message = None
                res = await db.execute(select(AgentExecution).where(AgentExecution.id == execution_id))
                exe = res.scalar_one_or_none()
                if exe:
                    exe.current_agent = agent_name
                await db.commit()
        except Exception as exc:
            logger.warning("Failed to start agent step %s: %s", agent_name, exc)

    async def _record_step(
        self,
        execution_id: uuid.UUID,
        agent_name: str,
        step_order: int,
        status: str,
        duration_ms: int,
        input_summary: str = "",
        output_summary: str = "",
        retry_count: int = 0,
        error_message: Optional[str] = None,
        logs: Optional[dict[str, Any]] = None,
    ) -> None:
        try:
            async with AsyncSessionLocal() as db:
                res_step = await db.execute(
                    select(AgentExecutionStep).where(
                        AgentExecutionStep.execution_id == execution_id,
                        AgentExecutionStep.step_order == step_order,
                        AgentExecutionStep.agent_name == agent_name,
                    )
                )
                step_row = res_step.scalar_one_or_none()
                if step_row is not None:
                    step_row.status = status
                    if input_summary:
                        step_row.input_summary = input_summary[:500]
                    step_row.output_summary = output_summary[:500]
                    step_row.duration_ms = duration_ms
                    step_row.retry_count = retry_count
                    step_row.error_message = error_message[:500] if error_message else None
                    step_row.logs = logs
                else:
                    db.add(
                        AgentExecutionStep(
                            execution_id=execution_id,
                            agent_name=agent_name,
                            step_order=step_order,
                            status=status,
                            input_summary=input_summary[:500],
                            output_summary=output_summary[:500],
                            duration_ms=duration_ms,
                            retry_count=retry_count,
                            error_message=error_message[:500] if error_message else None,
                            logs=logs,
                        )
                    )
                res = await db.execute(select(AgentExecution).where(AgentExecution.id == execution_id))
                exe = res.scalar_one_or_none()
                if exe:
                    exe.current_agent = agent_name
                await db.commit()
        except Exception as exc:
            logger.warning("Failed to record agent step %s: %s", agent_name, exc)

    def evaluate_completion_gate(
        self,
        plan: WebsitePlanSpec,
        built_pages: list[BuiltPageSpec],
        test_report: Optional[QualityTestReport],
        tester_enabled: bool = True,
    ) -> CompletionGateResult:
        """
        Strict completion gate verifying pages, routes, build validity, requirements, and Playwright QA.
        Never reports qa_passed unless Playwright actually executed and passed.
        """
        planned_slugs = {p.slug for p in plan.sitemap.pages}
        extracted_slugs = set((plan.planning_diagnostics or {}).get("extracted_pages") or [])
        built_by_slug = {p.slug: p for p in built_pages}
        missing_slugs = sorted((planned_slugs | extracted_slugs) - set(built_by_slug.keys()))

        blocking: list[str] = []
        warnings: list[str] = []
        if missing_slugs:
            blocking.append(f"Missing planned pages: {', '.join(missing_slugs)}")

        all_routes_valid = True
        build_ok = len(built_pages) > 0 and not missing_slugs
        for bp in built_pages:
            ok_html, _, html_errs = validate_generated_html(bp.html_content, valid_slugs=planned_slugs)
            ok_css, css_errs = validate_generated_css(bp.css_content or "body { margin: 0; }")
            if not ok_html:
                if any("Route" in e for e in html_errs):
                    all_routes_valid = False
                blocking.extend([f"{bp.slug}: {e}" for e in html_errs])
                build_ok = False
            if not ok_css:
                warnings.extend([f"{bp.slug}: {e}" for e in css_errs])

        qa_executed = bool(test_report and test_report.actually_executed)
        qa_passed = bool(tester_enabled and qa_executed and test_report and test_report.passed)
        if not tester_enabled:
            warnings.append("Quality Testing Agent was disabled; Playwright QA was not executed.")
        elif not qa_executed:
            warnings.append("Playwright QA did not execute; cannot certify runtime browser pass.")
        elif test_report and not test_report.passed:
            if test_report.high_issues > 0:
                blocking.append(f"Playwright QA reported {test_report.high_issues} high-severity issue(s).")
            else:
                warnings.append(f"Playwright QA reported {test_report.total_issues} non-critical issue(s).")

        # Update requirement statuses individually
        for req in plan.requirements:
            norm_slug = normalize_requirement_page_slug(req.page_slug)
            if norm_slug != req.page_slug:
                req.page_slug = norm_slug
            if norm_slug and norm_slug not in built_by_slug:
                req.status = "FAILED"
                req.ai_generated = False
                req.unmet_reason = f"Target page '/{norm_slug}' was not generated."
            elif norm_slug in built_by_slug:
                bp = built_by_slug[norm_slug]
                req.ai_generated = bp.ai_generated
                if not bp.ai_generated:
                    req.unmet_reason = req.unmet_reason or f"Page '/{norm_slug}' used deterministic_fallback."
                req.status = "VALIDATED" if qa_passed else "IMPLEMENTED"
            else:
                req.status = "VALIDATED" if (build_ok and qa_passed) else ("IMPLEMENTED" if build_ok else "FAILED")

        critical_met = all(r.status in ("IMPLEMENTED", "VALIDATED") for r in plan.requirements if r.critical)
        ai_pages_count = sum(1 for bp in built_pages if bp.ai_generated)
        fallback_pages = [bp.slug for bp in built_pages if not bp.ai_generated]
        ai_code_generated = ai_pages_count > 0
        if not ai_code_generated:
            warnings.append("All pages used deterministic fallback because AI code providers were unavailable.")
        elif fallback_pages:
            warnings.append(f"Fallback-generated pages ({len(fallback_pages)}/{len(built_pages)}): {', '.join(fallback_pages)}")

        gen_quality_score = round(
            (
                (40.0 * (ai_pages_count / max(1, len(built_pages))))
                + (30.0 if build_ok else 0.0)
                + (30.0 if qa_passed else 0.0)
            ),
            2,
        )
        generation_quality = {
            "score": gen_quality_score,
            "ai_pages": ai_pages_count,
            "total_pages": len(built_pages),
            "all_pages_generated": not missing_slugs,
            "all_routes_valid": all_routes_valid,
            "playwright_executed": qa_executed,
            "playwright_passed": qa_passed,
            "js_errors": sum(1 for i in (test_report.issues if test_report else []) if i.category == "js_error"),
            "label": "complete" if (qa_passed and ai_code_generated and not missing_slugs) else ("partial" if build_ok else "failed"),
        }

        if blocking:
            status = "partially_complete" if (len(built_pages) > 0 and not missing_slugs) else "failed"
        elif qa_passed:
            status = "qa_passed" if ai_code_generated else "partially_complete"
        elif build_ok:
            status = "partially_complete"
        else:
            status = "failed"

        return CompletionGateResult(
            status=status,
            generation_complete=not missing_slugs,
            build_successful=build_ok,
            qa_passed=qa_passed,
            all_pages_generated=not missing_slugs,
            all_routes_valid=all_routes_valid,
            imports_valid=True,
            critical_requirements_met=critical_met,
            ai_code_generated=ai_code_generated,
            generation_quality=generation_quality,
            blocking_reasons=blocking,
            warnings=warnings,
        )

    def _build_generation_graph(self):
        graph = StateGraph(GenerationGraphState)

        async def node_plan(state: GenerationGraphState) -> GenerationGraphState:
            if await job_store.is_cancelled_async(state.get("job_id")):
                raise asyncio.CancelledError("Generation cancelled by user.")
            exe_id = uuid.UUID(state["execution_id"])
            order = state.get("step_order", 0) + 1
            if state.get("job_id"):
                await job_store.update_job_async(
                    state["job_id"],
                    "running",
                    "Agent 1 (Planner): Analyzing requirements & design tokens...",
                    stage="planning",
                )
            t0 = time.perf_counter()
            if not state["agent_configs"].get("planner", True):
                await self._record_step(exe_id, "planner", order, "skipped", 0, output_summary="Planner disabled by admin.")
                return {"step_order": order}

            await self._start_step(exe_id, "planner", order, input_summary=state.get("user_prompt") or "Existing brief")
            plan = await self._planner.run(
                user_prompt=state.get("user_prompt"),
                existing_brief=state.get("existing_brief"),
                existing_sitemap=state.get("existing_sitemap"),
                project_name=state.get("project_name", "Website"),
            )
            ms = int((time.perf_counter() - t0) * 1000)
            await self._record_step(
                exe_id,
                "planner",
                order,
                "completed",
                ms,
                input_summary=state.get("user_prompt") or "Existing brief",
                output_summary=f"Category={plan.business_category}, pages={len(plan.sitemap.pages)}, theme={plan.design_spec.theme_mode}, provider={plan.ai_provider}",
                logs={"provider": plan.ai_provider, "model": plan.ai_model},
            )
            return {"plan": plan, "step_order": order}

        async def node_build(state: GenerationGraphState) -> GenerationGraphState:
            if await job_store.is_cancelled_async(state.get("job_id")):
                raise asyncio.CancelledError("Generation cancelled by user.")
            exe_id = uuid.UUID(state["execution_id"])
            order = state.get("step_order", 0) + 1
            if not state["agent_configs"].get("builder", True):
                await self._record_step(exe_id, "builder", order, "skipped", 0, output_summary="Builder disabled by admin.")
                return {"built_pages": [], "step_order": order}
            if state.get("job_id"):
                await job_store.update_job_async(
                    state["job_id"],
                    "running",
                    "Agent 2 (Builder): Generating AI source code for planned pages...",
                    stage="generating_code",
                    progress_pct=30,
                    current_agent="builder",
                    completed_tasks=["planner"],
                    pending_tasks=["builder", "tester", "seo_geo", "completion_gate"],
                )
            t0 = time.perf_counter()
            plan = state["plan"]
            await self._start_step(exe_id, "builder", order, input_summary=f"Building {len(plan.sitemap.pages)} pages ({plan.business_category})")
            total_pages = max(1, len(plan.sitemap.pages))
            built_count = 0

            async def _on_page_built(bp: BuiltPageSpec) -> None:
                nonlocal built_count
                built_count += 1
                try:
                    async with AsyncSessionLocal() as db:
                        exe_res = await db.execute(select(AgentExecution).where(AgentExecution.id == exe_id))
                        exe_row = exe_res.scalar_one_or_none()
                        if exe_row:
                            cp = dict(exe_row.checkpoint_data or {})
                            pages_cp = dict(cp.get("pages") or {})
                            pages_cp[bp.slug] = bp.model_dump()
                            cp["pages"] = pages_cp
                            cp["plan"] = plan.model_dump()
                            exe_row.checkpoint_data = cp
                            await db.commit()
                except Exception as exc:
                    logger.warning("Checkpoint save skipped for %s: %s", bp.slug, exc)
                if state.get("job_id"):
                    pct = 30 + int((built_count / total_pages) * 35)
                    await job_store.update_job_async(
                        state["job_id"],
                        "running",
                        f"Agent 2 (Builder): Generated '{bp.slug}' ({built_count}/{total_pages})...",
                        stage="generating_code",
                        progress_pct=pct,
                        current_agent="builder",
                    )

            built = await self._builder.build_all_pages(
                plan,
                completed_pages=state.get("resumed_pages"),
                on_page_built=_on_page_built,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            providers_used = sorted({p.ai_provider for p in built if p.ai_provider})
            models_used = sorted({p.ai_model for p in built if p.ai_model})
            await self._record_step(
                exe_id,
                "builder",
                order,
                "completed",
                ms,
                input_summary=f"Building {len(plan.sitemap.pages)} pages ({plan.business_category})",
                output_summary=f"Generated {len(built)} pages ({', '.join(providers_used)}): {', '.join(p.slug for p in built)}",
                logs={"providers": providers_used, "models": models_used},
            )
            return {"built_pages": built, "step_order": order}

        async def node_test(state: GenerationGraphState) -> GenerationGraphState:
            if await job_store.is_cancelled_async(state.get("job_id")):
                raise asyncio.CancelledError("Generation cancelled by user.")
            exe_id = uuid.UUID(state["execution_id"])
            order = state.get("step_order", 0) + 1
            if not state["agent_configs"].get("tester", True):
                await self._record_step(exe_id, "tester", order, "skipped", 0, output_summary="Quality Testing Agent disabled by admin.")
                return {"test_report": QualityTestReport(actually_executed=False, passed=True, pages_tested=0), "step_order": order}

            if state.get("job_id"):
                await job_store.update_job_async(
                    state["job_id"],
                    "running",
                    "Agent 5 (Tester): Running Playwright desktop & mobile checks...",
                    stage="validating",
                    progress_pct=70,
                    current_agent="tester",
                    completed_tasks=["planner", "builder"],
                    pending_tasks=["tester", "seo_geo", "completion_gate"],
                )
            t0 = time.perf_counter()
            built = state.get("built_pages", [])
            retries_so_far = int(state.get("test_retries", 0))
            await self._start_step(
                exe_id,
                "tester",
                order,
                input_summary=f"Testing {len(built)} pages across desktop, tablet & mobile",
                retry_count=retries_so_far,
            )
            is_final_qa_pass = retries_so_far >= int(state.get("max_test_retries", 2))
            report = await self._tester.run_tests(
                built,
                known_slugs=[p.slug for p in built],
                include_ai_summary=is_final_qa_pass,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            qa_err = None
            if not report.passed:
                if report.issues:
                    qa_err = "; ".join(
                        f"[{i.page_slug}/{i.viewport}/{i.category}/{i.severity}] {i.description}"
                        + (f" (Fix: {i.recommended_fix})" if i.recommended_fix else "")
                        for i in report.issues[:3]
                    )[:900]
                elif not report.actually_executed:
                    qa_err = "Playwright browser verification did not complete on any page."
                else:
                    qa_err = f"Playwright QA reported failure across {report.pages_tested} tested page(s)."
            await self._record_step(
                exe_id,
                "tester",
                order,
                "completed" if report.passed else "failed",
                ms,
                input_summary=f"Testing {len(built)} pages across desktop, tablet & mobile",
                output_summary=f"Executed={report.actually_executed}, passed={report.passed}, issues={report.total_issues}",
                retry_count=retries_so_far,
                error_message=qa_err,
                logs=report.model_dump(),
            )
            return {"test_report": report, "step_order": order}

        async def node_fix(state: GenerationGraphState) -> GenerationGraphState:
            exe_id = uuid.UUID(state["execution_id"])
            order = state.get("step_order", 0) + 1
            retries = state.get("test_retries", 0) + 1
            if state.get("job_id"):
                await job_store.update_job_async(state["job_id"], "running", f"Agent 2 (Builder): Repairing detected issues (attempt {retries})...")
            t0 = time.perf_counter()
            report = state["test_report"]
            plan = state["plan"]
            await self._start_step(
                exe_id,
                "builder",
                order,
                input_summary=f"Fixing {report.total_issues} issue(s)",
                retry_count=retries,
            )
            fixed_pages: list[BuiltPageSpec] = []
            for p in state.get("built_pages", []):
                page_issues = [i for i in report.issues if i.page_slug == p.slug]
                if page_issues:
                    fixed_pages.append(await self._builder.fix_page_issues(p, page_issues, plan))
                else:
                    fixed_pages.append(p)
            ms = int((time.perf_counter() - t0) * 1000)
            await self._record_step(
                exe_id,
                "builder",
                order,
                "completed",
                ms,
                input_summary=f"Fixing {report.total_issues} issue(s)",
                output_summary=f"Targeted fix pass {retries} complete.",
                retry_count=retries,
            )
            return {"built_pages": fixed_pages, "test_retries": retries, "step_order": order}

        def route_after_test(state: GenerationGraphState) -> str:
            report = state.get("test_report")
            if not report or not report.actually_executed or report.passed:
                return "done_testing"
            if state.get("test_retries", 0) < state.get("max_test_retries", 2):
                return "fix"
            return "done_testing"

        graph.add_node("plan", node_plan)
        graph.add_node("build", node_build)
        graph.add_node("test", node_test)
        graph.add_node("fix", node_fix)

        graph.set_entry_point("plan")
        graph.add_edge("plan", "build")
        graph.add_edge("build", "test")
        graph.add_conditional_edges(
            "test",
            route_after_test,
            {"fix": "fix", "done_testing": END},
        )
        graph.add_edge("fix", "test")
        return graph.compile()

    async def run_generation_pipeline(
        self,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        user_prompt: Optional[str] = None,
        job_id: Optional[str] = None,
        max_test_retries: int = 2,
        resume_execution_id: Optional[uuid.UUID] = None,
    ) -> dict[str, Any]:
        """Execute full autonomous website generation, testing, SEO/GEO audit, and memory persistence."""
        async with AsyncSessionLocal() as db:
            proj_res = await db.execute(select(Project).where(Project.id == project_id))
            project = proj_res.scalar_one_or_none()
            if not project:
                raise ValueError("Project not found")

            brief_res = await db.execute(select(BusinessBrief).where(BusinessBrief.project_id == project_id))
            brief_row = brief_res.scalar_one_or_none()
            existing_brief = None
            existing_sitemap = None
            if brief_row:
                existing_brief = BusinessBriefSchema(
                    business_name=brief_row.business_name or project.name,
                    niche=brief_row.niche or "General Business",
                    target_audience=brief_row.target_audience or "Customers",
                    location=brief_row.location or "Online",
                    services=brief_row.services or ["Consulting"],
                    brand_tone=brief_row.brand_tone or "Professional",
                    goals=brief_row.goals or ["Grow online presence"],
                )
                saved_plan = (brief_row.structured_data or {}).get("content_plan")
                if saved_plan:
                    try:
                        existing_sitemap = SitemapResponse.model_validate(saved_plan)
                    except Exception:
                        existing_sitemap = None

            resumed_pages: dict[str, BuiltPageSpec] = {}
            if resume_execution_id is not None:
                prev_res = await db.execute(
                    select(AgentExecution).where(
                        AgentExecution.id == resume_execution_id,
                        AgentExecution.project_id == project_id,
                    )
                )
                prev_exe = prev_res.scalar_one_or_none()
                if prev_exe and isinstance(prev_exe.checkpoint_data, dict):
                    raw_pages = prev_exe.checkpoint_data.get("pages") or {}
                    for slug_k, page_dict in raw_pages.items():
                        try:
                            resumed_pages[slug_k] = BuiltPageSpec.model_validate(page_dict)
                        except Exception:
                            pass

            agent_configs = await self._get_agent_configs(db)
            exe = AgentExecution(
                project_id=project_id,
                user_id=user_id,
                workflow_type="generate",
                status="running",
                current_agent="planner",
                input_prompt=user_prompt or (brief_row.raw_input if brief_row else project.name),
            )
            db.add(exe)
            await db.commit()
            await db.refresh(exe)
            execution_id = exe.id
            project_name = project.name

        try:
            set_telemetry_context(
                "generation_pipeline",
                user_id=user_id,
                project_id=project_id,
                reset_generation_calls=True,
            )
            reset_generation_gemini_counter()
            if job_id:
                await job_store.update_job_async(
                    job_id,
                    "running",
                    "Waiting in queue for an available AI generation slot...",
                    stage="queued",
                )
            sem = await _get_generation_semaphore()
            async with sem:
                if await job_store.is_cancelled_async(job_id):
                    raise asyncio.CancelledError("Generation cancelled by user.")
                compiled = self._build_generation_graph()
                final_state = await compiled.ainvoke(
                    {
                        "execution_id": str(execution_id),
                        "job_id": job_id,
                        "project_id": str(project_id),
                        "user_id": str(user_id),
                        "user_prompt": user_prompt,
                        "project_name": project_name,
                        "existing_brief": existing_brief,
                        "existing_sitemap": existing_sitemap,
                        "agent_configs": agent_configs,
                        "test_retries": 0,
                        "max_test_retries": max_test_retries,
                        "step_order": 0,
                        "resumed_pages": resumed_pages,
                    }
                )

            plan: WebsitePlanSpec = final_state["plan"]
            built_pages: list[BuiltPageSpec] = final_state["built_pages"]
            test_report: Optional[QualityTestReport] = final_state.get("test_report")
            step_order = final_state.get("step_order", 3)

            # Persist pages, brief, SEO/GEO analysis, and evaluate strict Completion Gate
            if job_id:
                await job_store.update_job_async(
                    job_id,
                    "running",
                    "Agent 4 (SEO/GEO): Auditing & running strict completion gate...",
                    stage="optimizing",
                    progress_pct=85,
                    current_agent="seo_geo",
                    completed_tasks=["planner", "builder", "tester"],
                    pending_tasks=["seo_geo", "completion_gate"],
                )

            t_seo = time.perf_counter()
            async with AsyncSessionLocal() as db:
                if brief_row is None:
                    brief_row = BusinessBrief(
                        project_id=project_id,
                        raw_input=user_prompt,
                        business_name=plan.brief.business_name,
                        niche=plan.brief.niche,
                        target_audience=plan.brief.target_audience,
                        location=plan.brief.location,
                        services=plan.brief.services,
                        brand_tone=plan.brief.brand_tone,
                        goals=plan.brief.goals,
                        structured_data={
                            "content_plan": plan.sitemap.model_dump(),
                            "design_spec": plan.design_spec.model_dump(),
                            "business_category": plan.business_category,
                        },
                    )
                    db.add(brief_row)
                else:
                    sd = dict(brief_row.structured_data or {})
                    sd["content_plan"] = plan.sitemap.model_dump()
                    sd["design_spec"] = plan.design_spec.model_dump()
                    sd["business_category"] = plan.business_category
                    brief_row.structured_data = sd

                persisted_pages: list[Page] = []
                for bp in built_pages:
                    existing_res = await db.execute(
                        select(Page).where(Page.project_id == project_id, Page.slug == bp.slug)
                    )
                    page_obj = existing_res.scalar_one_or_none()
                    if page_obj:
                        db.add(
                            PageVersion(
                                page_id=page_obj.id,
                                version_number=page_obj.version_number,
                                html_content=page_obj.html_content,
                                css_content=page_obj.css_content,
                                meta_title=page_obj.meta_title,
                                meta_description=page_obj.meta_description,
                                change_description="Pre-agentic-regeneration snapshot",
                                created_by=user_id,
                            )
                        )
                        page_obj.html_content = bp.html_content
                        page_obj.css_content = bp.css_content
                        page_obj.meta_title = bp.meta_title
                        page_obj.meta_description = bp.meta_description
                        page_obj.keywords = bp.keywords
                        page_obj.version_number += 1
                    else:
                        page_obj = Page(
                            project_id=project_id,
                            slug=bp.slug,
                            title=bp.title,
                            html_content=bp.html_content,
                            css_content=bp.css_content,
                            meta_title=bp.meta_title,
                            meta_description=bp.meta_description,
                            keywords=bp.keywords,
                            version_number=1,
                        )
                        db.add(page_obj)
                    persisted_pages.append(page_obj)

                await db.flush()

                seo_score = 0.0
                geo_score = 0.0
                quality_score = 0.0
                audit_res: dict[str, Any] = {}
                if agent_configs.get("seo_geo", True):
                    await self._start_step(
                        execution_id,
                        "seo_geo",
                        step_order + 1,
                        input_summary=f"Optimizing SEO/GEO for {len(persisted_pages)} pages",
                    )
                    pre_seo_built = {bp.slug: bp for bp in built_pages}
                    pre_seo_passed = bool(test_report and test_report.actually_executed and test_report.passed)

                    audit_res = await self._seo_geo.optimize_and_audit_project_pages(
                        persisted_pages,
                        brief=plan.brief,
                        plan=plan,
                        apply_optimizations=True,
                    )
                    seo_score = audit_res["seo_score"]
                    geo_score = audit_res["geo_score"]
                    quality_score = audit_res["quality_score"]

                    # Sync optimized HTML/metadata back to built_pages for completion gate & Playwright re-check
                    by_slug = {p.slug: p for p in persisted_pages}
                    updated_built: list[BuiltPageSpec] = []
                    for bp in built_pages:
                        po = by_slug.get(bp.slug)
                        if po:
                            updated_built.append(
                                bp.model_copy(
                                    update={
                                        "html_content": po.html_content,
                                        "meta_title": po.meta_title or bp.meta_title,
                                        "meta_description": po.meta_description or bp.meta_description,
                                    }
                                )
                            )
                        else:
                            updated_built.append(bp)
                    built_pages = updated_built

                    if audit_res.get("pages_modified", 0) > 0 and agent_configs.get("tester", True):
                        post_seo_report = await self._tester.run_tests(
                            built_pages, known_slugs=[p.slug for p in built_pages]
                        )
                        if pre_seo_passed and post_seo_report.actually_executed and not post_seo_report.passed:
                            broken_slugs = {i.page_slug for i in post_seo_report.issues if i.page_slug in pre_seo_built}
                            if broken_slugs:
                                rolled_back: list[BuiltPageSpec] = []
                                for bp in built_pages:
                                    if bp.slug in broken_slugs:
                                        orig = pre_seo_built[bp.slug]
                                        if bp.slug in by_slug:
                                            by_slug[bp.slug].html_content = orig.html_content
                                            by_slug[bp.slug].meta_title = orig.meta_title
                                            by_slug[bp.slug].meta_description = orig.meta_description
                                        rolled_back.append(orig)
                                    else:
                                        rolled_back.append(bp)
                                built_pages = rolled_back
                                post_seo_report = await self._tester.run_tests(
                                    built_pages, known_slugs=[p.slug for p in built_pages]
                                )
                                logger.warning("Rolled back SEO/GEO edits on %s to preserve Playwright QA pass.", sorted(broken_slugs))
                        test_report = post_seo_report

                    all_issues = audit_res["all_issues"]
                    high_c = sum(1 for i in all_issues if i.get("severity") == "high")
                    med_c = sum(1 for i in all_issues if i.get("severity") == "medium")
                    low_c = sum(1 for i in all_issues if i.get("severity") == "low")

                    report_row = AnalysisReport(
                        project_id=project_id,
                        report_type=ReportType.quality,
                        seo_score=seo_score,
                        geo_score=geo_score,
                        quality_score=quality_score,
                        total_issues=len(all_issues),
                        high_priority=high_c,
                        medium_priority=med_c,
                        low_priority=low_c,
                    )
                    db.add(report_row)
                    await db.flush()

                    for iss in all_issues:
                        sev_str = iss.get("severity", "medium")
                        sev = (
                            IssueSeverity(sev_str)
                            if sev_str in ("high", "medium", "low")
                            else IssueSeverity.medium
                        )
                        db.add(
                            Issue(
                                report_id=report_row.id,
                                rule_id=iss.get("rule_id", "RULE"),
                                severity=sev,
                                description=iss.get("description", ""),
                                why_it_matters=iss.get("why_it_matters"),
                                recommended_fix=iss.get("recommended_fix"),
                                suggested_correction=iss.get("suggested_correction"),
                                page_slug=iss.get("page_slug", "home"),
                            )
                        )

                    await self._record_step(
                        execution_id,
                        "seo_geo",
                        step_order + 1,
                        "completed",
                        int((time.perf_counter() - t_seo) * 1000),
                        output_summary=(
                            f"SEO={audit_res.get('before_seo_score', seo_score):.1f}%->{seo_score:.1f}%, "
                            f"GEO={audit_res.get('before_geo_score', geo_score):.1f}%->{geo_score:.1f}%, "
                            f"modified={audit_res.get('pages_modified', 0)}, issues={len(audit_res['all_issues'])}"
                        ),
                    )
                else:
                    await self._record_step(
                        execution_id,
                        "seo_geo",
                        step_order + 1,
                        "skipped",
                        0,
                        output_summary="SEO/GEO Agent disabled by admin.",
                    )

                await self._memory.update_from_plan(
                    db=db,
                    project_id=project_id,
                    business_context=plan.brief.model_dump(),
                    design_tokens=plan.design_spec.model_dump(),
                    site_structure={
                        "category": plan.business_category,
                        "pages": [p.slug for p in built_pages],
                        "required_sections": plan.required_sections,
                    },
                )
                await self._memory.record_analysis(
                    db=db,
                    project_id=project_id,
                    seo_score=seo_score,
                    geo_score=geo_score,
                    quality_score=quality_score,
                    issue_count=len(audit_res["all_issues"]) if agent_configs.get("seo_geo", True) else 0,
                )

                proj_res = await db.execute(select(Project).where(Project.id == project_id))
                proj = proj_res.scalar_one_or_none()
                if proj:
                    proj.status = ProjectStatus.active

                db.add(
                    AuditHistory(
                        project_id=project_id,
                        user_id=user_id,
                        action="agentic_website_generated",
                        entity_type="project",
                        entity_id=str(project_id),
                        new_value={
                            "execution_id": str(execution_id),
                            "pages_created": [p.slug for p in built_pages],
                            "seo_score": seo_score,
                            "geo_score": geo_score,
                            "playwright_passed": test_report.passed if test_report else False,
                        },
                    )
                )

                gate = self.evaluate_completion_gate(
                    plan=plan,
                    built_pages=built_pages,
                    test_report=test_report,
                    tester_enabled=agent_configs.get("tester", True),
                )
                all_manifest = [e.model_dump() for bp in built_pages for e in bp.manifest_entries]
                reqs_dump = [r.model_dump() for r in plan.requirements]

                tester_failed = bool(
                    agent_configs.get("tester", True)
                    and test_report is not None
                    and not test_report.passed
                )
                has_terminal_failure = bool(gate.status == "failed" or tester_failed)
                terminal_errors: list[str] = list(gate.blocking_reasons or [])
                if tester_failed and test_report and test_report.issues:
                    issue_lines = [
                        f"[{i.page_slug}/{i.viewport}/{i.category}] {i.description}"
                        for i in test_report.issues[:3]
                    ]
                    terminal_errors.extend(msg for msg in issue_lines if msg not in terminal_errors)
                elif tester_failed and not terminal_errors:
                    terminal_errors.append("Quality Testing Agent checks failed.")

                exe_res = await db.execute(select(AgentExecution).where(AgentExecution.id == execution_id))
                exe_row = exe_res.scalar_one_or_none()
                if exe_row:
                    exe_row.status = "failed" if has_terminal_failure else "completed"
                    exe_row.completion_status = "failed" if gate.status == "failed" else gate.status
                    exe_row.current_agent = "tester" if tester_failed else "completed"
                    exe_row.error_message = "; ".join(terminal_errors)[:1000] if has_terminal_failure and terminal_errors else None
                    exe_row.completed_at = datetime.now(timezone.utc)
                    exe_row.file_manifest = all_manifest
                    exe_row.requirements_state = reqs_dump
                    exe_row.result_summary = {
                        "pages_created": [p.slug for p in built_pages],
                        "seo_score": seo_score,
                        "geo_score": geo_score,
                        "before_seo_score": audit_res.get("before_seo_score", seo_score),
                        "after_seo_score": audit_res.get("after_seo_score", seo_score),
                        "before_geo_score": audit_res.get("before_geo_score", geo_score),
                        "after_geo_score": audit_res.get("after_geo_score", geo_score),
                        "per_page_seo": audit_res.get("per_page_seo", {}),
                        "per_page_geo": audit_res.get("per_page_geo", {}),
                        "site_checks": audit_res.get("site_checks", {}),
                        "optimizations_applied": audit_res.get("optimizations_applied", {}),
                        "quality_score": quality_score,
                        "playwright_executed": test_report.actually_executed if test_report else False,
                        "playwright_passed": test_report.passed if test_report else False,
                        "playwright_issues": test_report.total_issues if test_report else 0,
                        "completion_status": gate.status,
                        "blocking_reasons": gate.blocking_reasons,
                        "warnings": gate.warnings,
                    }

                await db.commit()

            summary = {
                "execution_id": str(execution_id),
                "pages_created": len(built_pages),
                "slugs": [p.slug for p in built_pages],
                "seo_score": seo_score,
                "geo_score": geo_score,
                "before_seo_score": audit_res.get("before_seo_score", seo_score),
                "after_seo_score": audit_res.get("after_seo_score", seo_score),
                "before_geo_score": audit_res.get("before_geo_score", geo_score),
                "after_geo_score": audit_res.get("after_geo_score", geo_score),
                "per_page_seo": audit_res.get("per_page_seo", {}),
                "per_page_geo": audit_res.get("per_page_geo", {}),
                "site_checks": audit_res.get("site_checks", {}),
                "optimizations_applied": audit_res.get("optimizations_applied", {}),
                "playwright_passed": test_report.passed if test_report else False,
                "playwright_executed": test_report.actually_executed if test_report else False,
                "completion_status": gate.status,
                "blocking_reasons": gate.blocking_reasons,
                "warnings": gate.warnings,
                "ai_source": plan.ai_source,
                "planner_provider": plan.ai_provider,
                "planner_model": plan.ai_model,
                "builder_providers": sorted({p.ai_provider for p in built_pages}),
            }
            if job_id:
                final_job_status = "failed" if gate.status == "failed" else "completed"
                await job_store.update_job_async(
                    job_id,
                    final_job_status,
                    f"Generation finished ({gate.status})."
                    if gate.status != "failed"
                    else f"Completion gate failed: {'; '.join(gate.blocking_reasons[:2])}",
                    result=summary,
                    error="; ".join(gate.blocking_reasons) if gate.status == "failed" else None,
                    stage=gate.status,
                    progress_pct=100,
                    current_agent="completed",
                    completed_tasks=["planner", "builder", "tester", "seo_geo", "completion_gate"],
                    pending_tasks=[],
                    completion_status=gate.status,
                )
            return summary

        except asyncio.CancelledError:
            logger.info("Orchestrator generation cancelled for project %s", project_id)
            try:
                async with AsyncSessionLocal() as db:
                    exe_res = await db.execute(select(AgentExecution).where(AgentExecution.id == execution_id))
                    exe_row = exe_res.scalar_one_or_none()
                    if exe_row:
                        exe_row.status = "cancelled"
                        exe_row.error_message = "Cancelled by user."
                        exe_row.completed_at = datetime.now(timezone.utc)
                        await db.commit()
            except Exception:
                pass
            if job_id:
                await job_store.update_job_async(
                    job_id,
                    "cancelled",
                    "Generation job cancelled by user.",
                    stage="cancelled",
                )
            raise

        except Exception as exc:
            logger.exception("Orchestrator generation failed for project %s", project_id)
            err_msg = str(exc)[:1000]
            try:
                async with AsyncSessionLocal() as db:
                    exe_res = await db.execute(select(AgentExecution).where(AgentExecution.id == execution_id))
                    exe_row = exe_res.scalar_one_or_none()
                    if exe_row:
                        now_utc = datetime.now(timezone.utc)
                        running_steps = (
                            await db.execute(
                                select(AgentExecutionStep).where(
                                    AgentExecutionStep.execution_id == execution_id,
                                    AgentExecutionStep.status == "running",
                                )
                            )
                        ).scalars().all()
                        if running_steps:
                            for rs in running_steps:
                                rs.status = "failed"
                                rs.error_message = err_msg[:500]
                                if rs.created_at:
                                    rs.duration_ms = max(rs.duration_ms, int((now_utc - rs.created_at).total_seconds() * 1000))
                        elif exe_row.current_agent and exe_row.current_agent != "completed":
                            db.add(
                                AgentExecutionStep(
                                    execution_id=execution_id,
                                    agent_name=exe_row.current_agent,
                                    step_order=1,
                                    status="failed",
                                    error_message=err_msg[:500],
                                    output_summary="Execution aborted with error.",
                                )
                            )
                        exe_row.status = "failed"
                        exe_row.error_message = err_msg
                        exe_row.completed_at = now_utc
                        await db.commit()
            except Exception:
                pass
            if job_id:
                await job_store.update_job_async(job_id, "failed", error=str(exc), stage="failed")
            raise

import uuid
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.database import get_db, AsyncSessionLocal
from app.models.project import Project
from app.models.brief import BusinessBrief
from app.models.page import Page
from app.models.analysis import AnalysisReport, Issue, ReportType
from app.models.user import User
from app.schemas.analysis import AnalysisReportResponse, IssueResponse
from app.services.seo_engine import SEOEngine
from app.services.geo_engine import GEOEngine
from app.services.job_store import job_store
from app.utils.security import get_current_user

router = APIRouter()


def _serialize_report(report: AnalysisReport, issues: list[Issue]) -> AnalysisReportResponse:
    return AnalysisReportResponse(
        id=report.id,
        project_id=report.project_id,
        report_type=report.report_type.value,
        seo_score=report.seo_score,
        geo_score=report.geo_score,
        quality_score=report.quality_score,
        total_issues=report.total_issues,
        high_priority=report.high_priority,
        medium_priority=report.medium_priority,
        low_priority=report.low_priority,
        created_at=report.created_at,
        issues=[IssueResponse.model_validate(i) for i in issues],
    )


async def _execute_analysis(
    project_id: uuid.UUID,
    report_type: ReportType,
    db: AsyncSession,
) -> tuple[AnalysisReport, list[Issue]]:
    pages_result = await db.execute(select(Page).where(Page.project_id == project_id))
    pages = pages_result.scalars().all()

    if not pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No pages to analyze. Generate pages first.",
        )

    brief_res = await db.execute(select(BusinessBrief).where(BusinessBrief.project_id == project_id))
    brief = brief_res.scalar_one_or_none()
    geo_context = {}
    if brief:
        geo_context = {
            "business_name": brief.business_name or "",
            "location": brief.location or "",
            "services": brief.services or [],
        }

    seo_engine = SEOEngine()
    geo_engine = GEOEngine()

    all_issues: list[dict] = []
    seo_scores: list[float] = []
    geo_scores: list[float] = []

    for page in pages:
        if report_type in (ReportType.seo, ReportType.quality):
            seo_res = seo_engine.run(page)
            seo_scores.append(seo_res["score"])
            all_issues.extend(seo_res["issues"])
        if report_type in (ReportType.geo, ReportType.quality):
            geo_res = geo_engine.run(page, context=geo_context)
            geo_scores.append(geo_res["score"])
            all_issues.extend(geo_res["issues"])

    avg_seo = round(sum(seo_scores) / len(seo_scores), 2) if seo_scores else None
    avg_geo = round(sum(geo_scores) / len(geo_scores), 2) if geo_scores else None

    if avg_seo is not None and avg_geo is not None:
        quality_score = round((avg_seo + avg_geo) / 2.0, 2)
    elif avg_seo is not None:
        quality_score = avg_seo
    else:
        quality_score = avg_geo

    high = sum(1 for i in all_issues if i["severity"] == "high")
    medium = sum(1 for i in all_issues if i["severity"] == "medium")
    low = sum(1 for i in all_issues if i["severity"] == "low")

    report = AnalysisReport(
        project_id=project_id,
        report_type=report_type,
        seo_score=avg_seo,
        geo_score=avg_geo,
        quality_score=quality_score,
        total_issues=len(all_issues),
        high_priority=high,
        medium_priority=medium,
        low_priority=low,
    )
    db.add(report)
    await db.flush()

    issue_objs: list[Issue] = []
    for iss in all_issues:
        issue_obj = Issue(
            report_id=report.id,
            page_slug=iss["page_slug"],
            rule_id=iss["rule_id"],
            description=iss["description"],
            severity=iss["severity"],
            why_it_matters=iss.get("why_it_matters"),
            recommended_fix=iss.get("recommended_fix"),
            suggested_correction=iss.get("suggested_correction"),
        )
        db.add(issue_obj)
        issue_objs.append(issue_obj)

    await db.flush()
    await db.refresh(report)
    for obj in issue_objs:
        await db.refresh(obj)
    return report, issue_objs


async def _analysis_job_task(job_id: str, project_id: uuid.UUID, report_type: ReportType):
    job_store.update_job(job_id, "running", "Running SEO/GEO analysis...")
    async with AsyncSessionLocal() as db:
        try:
            report, issues = await _execute_analysis(project_id, report_type, db)
            await db.commit()
            payload = _serialize_report(report, issues).model_dump(mode="json")
            job_store.update_job(job_id, "completed", "Analysis complete.", result=payload)
        except Exception as exc:
            await db.rollback()
            job_store.update_job(job_id, "failed", error=str(exc))


async def _ensure_project(project_id: uuid.UUID, user_id: uuid.UUID, db: AsyncSession) -> Project:
    proj_result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == user_id)
    )
    project = proj_result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.post("/{project_id}/analyze")
async def run_analysis(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    async_job: bool = Query(default=False, description="Run analysis as a background job"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run combined SEO + GEO analysis on all project pages and save the report."""
    await _ensure_project(project_id, current_user.id, db)

    if async_job:
        job = job_store.create_job(project_id, "analyze")
        background_tasks.add_task(_analysis_job_task, job["job_id"], project_id, ReportType.quality)
        return job

    report, issue_objs = await _execute_analysis(project_id, ReportType.quality, db)
    return _serialize_report(report, issue_objs)


@router.post("/{project_id}/analysis/{report_type}", response_model=AnalysisReportResponse)
async def run_typed_analysis(
    project_id: uuid.UUID,
    report_type: ReportType,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run SEO, GEO, or combined quality analysis for a project."""
    await _ensure_project(project_id, current_user.id, db)
    report, issue_objs = await _execute_analysis(project_id, report_type, db)
    return _serialize_report(report, issue_objs)


@router.get("/{project_id}/reports", response_model=list[AnalysisReportResponse])
@router.get("/{project_id}/analysis", response_model=list[AnalysisReportResponse])
async def list_reports(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all historical analysis reports for a project."""
    await _ensure_project(project_id, current_user.id, db)
    res = await db.execute(
        select(AnalysisReport)
        .options(selectinload(AnalysisReport.issues))
        .where(AnalysisReport.project_id == project_id)
        .order_by(AnalysisReport.created_at.desc())
    )
    reports = res.scalars().all()
    return [_serialize_report(r, list(r.issues)) for r in reports]


@router.get("/{project_id}/analysis/{report_type}", response_model=AnalysisReportResponse)
async def get_latest_report_by_type(
    project_id: uuid.UUID,
    report_type: ReportType,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the latest analysis report of a given type (seo, geo, or quality)."""
    await _ensure_project(project_id, current_user.id, db)
    res = await db.execute(
        select(AnalysisReport)
        .options(selectinload(AnalysisReport.issues))
        .where(AnalysisReport.project_id == project_id, AnalysisReport.report_type == report_type)
        .order_by(AnalysisReport.created_at.desc())
        .limit(1)
    )
    report = res.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis report not found")
    return _serialize_report(report, list(report.issues))


@router.get("/{project_id}/issues", response_model=list[IssueResponse])
async def list_project_issues(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all issues across analysis reports for a project."""
    await _ensure_project(project_id, current_user.id, db)
    res = await db.execute(
        select(Issue)
        .join(AnalysisReport, Issue.report_id == AnalysisReport.id)
        .where(AnalysisReport.project_id == project_id)
        .order_by(Issue.created_at.desc())
    )
    return res.scalars().all()

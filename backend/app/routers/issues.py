import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.analysis import AnalysisReport, Issue, IssueStatus
from app.models.project import Project
from app.models.page import Page
from app.models.version import PageVersion
from app.models.audit import AuditHistory
from app.models.user import User
from app.schemas.analysis import ApprovalResponse
from app.utils.security import get_current_user

router = APIRouter()


async def _get_owned_issue(
    issue_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession,
) -> tuple[Issue, AnalysisReport]:
    result = await db.execute(
        select(Issue, AnalysisReport)
        .join(AnalysisReport, Issue.report_id == AnalysisReport.id)
        .join(Project, AnalysisReport.project_id == Project.id)
        .where(Issue.id == issue_id, Project.owner_id == user_id)
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    return row[0], row[1]


@router.post("/{issue_id}/approve", response_model=ApprovalResponse)
async def approve_issue(
    issue_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Approve an issue fix: apply suggested_correction to the page and create a new version."""
    issue, report = await _get_owned_issue(issue_id, current_user.id, db)

    if issue.status != IssueStatus.pending:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Issue is already {issue.status.value}",
        )

    new_version = None

    if issue.suggested_correction:
        page_result = await db.execute(
            select(Page).where(Page.project_id == report.project_id, Page.slug == issue.page_slug)
        )
        page = page_result.scalar_one_or_none()
        if page:
            version = PageVersion(
                page_id=page.id,
                version_number=page.version_number,
                html_content=page.html_content,
                css_content=page.css_content,
                meta_title=page.meta_title,
                meta_description=page.meta_description,
                change_description=f"Auto-fix for issue {issue.rule_id}",
                created_by=current_user.id,
            )
            db.add(version)

            page.html_content = issue.suggested_correction
            page.version_number += 1
            await db.flush()
            new_version = page.version_number

    issue.status = IssueStatus.approved
    db.add(AuditHistory(
        project_id=report.project_id,
        user_id=current_user.id,
        action="issue_approved",
        entity_type="issue",
        entity_id=str(issue.id),
        old_value={"status": "pending"},
        new_value={"status": "approved", "page_version": new_version},
    ))
    await db.flush()

    msg = (
        "Issue approved and correction applied."
        if new_version is not None
        else "Issue approved (no automatic patch available; apply manual edit in editor)."
    )

    return ApprovalResponse(
        issue_id=issue_id,
        status="approved",
        message=msg,
        page_version=new_version,
    )


@router.post("/{issue_id}/reject", response_model=ApprovalResponse)
async def reject_issue(
    issue_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Reject an issue fix."""
    issue, report = await _get_owned_issue(issue_id, current_user.id, db)

    if issue.status != IssueStatus.pending:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Issue is already {issue.status.value}",
        )

    issue.status = IssueStatus.rejected
    db.add(AuditHistory(
        project_id=report.project_id,
        user_id=current_user.id,
        action="issue_rejected",
        entity_type="issue",
        entity_id=str(issue.id),
        old_value={"status": "pending"},
        new_value={"status": "rejected"},
    ))
    await db.flush()

    return ApprovalResponse(
        issue_id=issue_id,
        status="rejected",
        message="Issue rejected. No changes applied.",
    )

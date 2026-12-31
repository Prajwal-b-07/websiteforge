import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.project import Project
from app.models.page import Page
from app.models.audit import AuditHistory
from app.models.user import User
from app.services.export_service import ExportService
from app.utils.security import get_current_user

router = APIRouter()


@router.get("/{project_id}/export")
async def export_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export all project pages as a downloadable ZIP file."""
    proj_result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = proj_result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    pages_result = await db.execute(select(Page).where(Page.project_id == project_id))
    pages = pages_result.scalars().all()

    if not pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No pages to export. Generate pages first.",
        )

    exporter = ExportService()
    zip_bytes = exporter.export(project, list(pages))

    safe_name = project.name.replace(" ", "_").replace("/", "-")
    filename = f"{safe_name}_website.zip"

    db.add(AuditHistory(
        project_id=project.id,
        user_id=current_user.id,
        action="website_exported",
        entity_type="project",
        entity_id=str(project.id),
        new_value={"filename": filename, "pages_exported": len(pages)},
    ))
    await db.flush()

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

import difflib
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.project import Project
from app.models.page import Page
from app.models.version import PageVersion
from app.models.audit import AuditHistory
from app.models.user import User
from app.schemas.page import PageResponse, PageUpdate, PageVersionResponse
from app.utils.security import get_current_user

router = APIRouter()


async def _ensure_project_owner(project_id: uuid.UUID, user_id: uuid.UUID, db: AsyncSession) -> Project:
    proj = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == user_id)
    )
    project = proj.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


async def _get_page_or_404(project_id: uuid.UUID, slug: str, user_id: uuid.UUID, db: AsyncSession) -> Page:
    await _ensure_project_owner(project_id, user_id, db)
    result = await db.execute(
        select(Page).where(Page.project_id == project_id, Page.slug == slug)
    )
    page = result.scalar_one_or_none()
    if not page:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
    return page


@router.get("/{project_id}/pages", response_model=list[PageResponse])
async def list_pages(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all pages belonging to a project."""
    await _ensure_project_owner(project_id, current_user.id, db)
    result = await db.execute(
        select(Page).where(Page.project_id == project_id).order_by(Page.created_at.asc())
    )
    return result.scalars().all()


@router.get("/{project_id}/pages/{slug}", response_model=PageResponse)
async def get_page(
    project_id: uuid.UUID,
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a page by project and slug."""
    return await _get_page_or_404(project_id, slug, current_user.id, db)


@router.put("/{project_id}/pages/{slug}", response_model=PageResponse)
async def update_page(
    project_id: uuid.UUID,
    slug: str,
    page_update: PageUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update page content, creating a new version snapshot."""
    page = await _get_page_or_404(project_id, slug, current_user.id, db)

    version = PageVersion(
        page_id=page.id,
        version_number=page.version_number,
        html_content=page.html_content,
        css_content=page.css_content,
        meta_title=page.meta_title,
        meta_description=page.meta_description,
        change_description=page_update.change_description or "Manual edit",
        created_by=current_user.id,
    )
    db.add(version)

    old_meta = {"meta_title": page.meta_title, "meta_description": page.meta_description}

    if page_update.html_content is not None:
        page.html_content = page_update.html_content
    if page_update.css_content is not None:
        page.css_content = page_update.css_content
    if page_update.meta_title is not None:
        page.meta_title = page_update.meta_title
    if page_update.meta_description is not None:
        page.meta_description = page_update.meta_description
    if page_update.keywords is not None:
        page.keywords = page_update.keywords

    page.version_number += 1

    db.add(AuditHistory(
        project_id=project_id,
        user_id=current_user.id,
        action="page_updated",
        entity_type="page",
        entity_id=str(page.id),
        old_value=old_meta,
        new_value={"version_number": page.version_number, "meta_title": page.meta_title},
    ))

    await db.flush()
    await db.refresh(page)
    return page


@router.delete("/{project_id}/pages/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_page(
    project_id: uuid.UUID,
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete an individual page (prevents deleting the last remaining page)."""
    page = await _get_page_or_404(project_id, slug, current_user.id, db)
    all_pages_res = await db.execute(select(Page).where(Page.project_id == project_id))
    if len(all_pages_res.scalars().all()) <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete the last remaining page of a project.",
        )
    await db.delete(page)
    db.add(
        AuditHistory(
            project_id=project_id,
            user_id=current_user.id,
            action="page_deleted",
            entity_type="page",
            entity_id=str(page.id),
            old_value={"slug": page.slug},
        )
    )
    await db.flush()
    return None


@router.get("/{project_id}/pages/{slug}/versions", response_model=list[PageVersionResponse])
async def list_versions(
    project_id: uuid.UUID,
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all versions of a page."""
    page = await _get_page_or_404(project_id, slug, current_user.id, db)
    result = await db.execute(
        select(PageVersion).where(PageVersion.page_id == page.id).order_by(PageVersion.version_number.desc())
    )
    return result.scalars().all()


@router.get("/{project_id}/pages/{slug}/versions/compare")
async def compare_versions(
    project_id: uuid.UUID,
    slug: str,
    v1: int = Query(..., description="First version number"),
    v2: int = Query(..., description="Second version number (or current page version)"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Compare two versions of a page and return a unified HTML diff."""
    page = await _get_page_or_404(project_id, slug, current_user.id, db)
    res = await db.execute(
        select(PageVersion).where(PageVersion.page_id == page.id)
    )
    versions_by_num = {ver.version_number: ver for ver in res.scalars().all()}

    def _get_content(ver_num: int) -> tuple[str, str | None, str | None]:
        if ver_num == page.version_number:
            return (page.html_content or "", page.meta_title, page.meta_description)
        ver = versions_by_num.get(ver_num)
        if not ver:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Version {ver_num} not found",
            )
        return (ver.html_content or "", ver.meta_title, ver.meta_description)

    html1, title1, desc1 = _get_content(v1)
    html2, title2, desc2 = _get_content(v2)

    diff_lines = list(difflib.unified_diff(
        html1.splitlines(),
        html2.splitlines(),
        fromfile=f"{slug}@v{v1}",
        tofile=f"{slug}@v{v2}",
        lineterm="",
    ))

    return {
        "page_slug": slug,
        "v1": {"version_number": v1, "meta_title": title1, "meta_description": desc1},
        "v2": {"version_number": v2, "meta_title": title2, "meta_description": desc2},
        "html_diff": "\n".join(diff_lines),
        "has_changes": len(diff_lines) > 0,
    }


@router.post("/{project_id}/pages/{slug}/versions/{version_id}/restore", response_model=PageResponse)
async def restore_version(
    project_id: uuid.UUID,
    slug: str,
    version_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Restore a page to a specific version."""
    page = await _get_page_or_404(project_id, slug, current_user.id, db)
    ver_result = await db.execute(
        select(PageVersion).where(PageVersion.id == version_id, PageVersion.page_id == page.id)
    )
    version = ver_result.scalar_one_or_none()
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")

    snapshot = PageVersion(
        page_id=page.id,
        version_number=page.version_number,
        html_content=page.html_content,
        css_content=page.css_content,
        meta_title=page.meta_title,
        meta_description=page.meta_description,
        change_description=f"Auto-snapshot before restore to v{version.version_number}",
        created_by=current_user.id,
    )
    db.add(snapshot)

    page.html_content = version.html_content
    page.css_content = version.css_content
    page.meta_title = version.meta_title
    page.meta_description = version.meta_description
    page.version_number += 1

    db.add(AuditHistory(
        project_id=project_id,
        user_id=current_user.id,
        action="page_version_restored",
        entity_type="page",
        entity_id=str(page.id),
        new_value={"restored_from_version": version.version_number, "new_version": page.version_number},
    ))

    await db.flush()
    await db.refresh(page)
    return page


@router.delete("/{project_id}/pages/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_page(
    project_id: uuid.UUID,
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete an individual page (prevents deleting the last remaining page)."""
    page = await _get_page_or_404(project_id, slug, current_user.id, db)
    all_pages_res = await db.execute(select(Page).where(Page.project_id == project_id))
    if len(all_pages_res.scalars().all()) <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete the last remaining page of a project.",
        )
    await db.delete(page)
    db.add(
        AuditHistory(
            project_id=project_id,
            user_id=current_user.id,
            action="page_deleted",
            entity_type="page",
            entity_id=str(page.id),
            old_value={"slug": page.slug},
        )
    )
    await db.flush()
    return None

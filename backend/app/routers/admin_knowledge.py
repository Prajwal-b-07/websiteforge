"""
Administrator-only Shared AI Knowledge Base & Visual Reference Library API.
Protected by `require_admin`; normal users are strictly rejected with HTTP 403.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.admin import AdminActivityLog
from app.models.knowledge import (
    KnowledgeCategory,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeEmbedding,
    KnowledgeProcessingJob,
    KnowledgeRetrievalLog,
)
from app.models.user import User
from app.services.knowledge_base import SharedKnowledgeRAGService
from app.services.knowledge_ingestion import (
    KnowledgeIngestionService,
    extract_zip_entries,
    validate_file_upload,
)
from app.utils.security import require_admin

router = APIRouter()


def _log_kb_action(
    db: AsyncSession,
    admin: User,
    action: str,
    target_type: str,
    target_id: Optional[str],
    details: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> None:
    db.add(
        AdminActivityLog(
            admin_id=admin.id,
            admin_email=admin.email,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            status="success",
            ip_address=ip_address,
        )
    )


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = None
    kind: str = "document"  # document | visual


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = None


class DocumentMetadataUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    category_id: Optional[uuid.UUID] = None
    tags: Optional[list[str]] = None
    source: Optional[str] = None
    version: Optional[str] = None
    visibility: Optional[str] = None
    visual_metadata: Optional[dict[str, Any]] = None


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    category_slug: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.1, ge=0.0, le=1.0)


def _serialize_doc(doc: KnowledgeDocument, category_name: Optional[str] = None) -> dict[str, Any]:
    return {
        "id": str(doc.id),
        "title": doc.title,
        "description": doc.description,
        "category_id": str(doc.category_id) if doc.category_id else None,
        "category_name": category_name,
        "tags": doc.tags or [],
        "file_type": doc.file_type,
        "original_filename": doc.original_filename,
        "file_size_bytes": doc.file_size_bytes,
        "source": doc.source,
        "version": doc.version,
        "visibility": doc.visibility,
        "is_visual_reference": doc.is_visual_reference,
        "visual_metadata": doc.visual_metadata or {},
        "extracted_text_preview": doc.extracted_text_preview,
        "processing_status": doc.processing_status,
        "processing_error": doc.processing_error,
        "chunk_count": doc.chunk_count,
        "retrieval_count": doc.retrieval_count,
        "last_retrieved_at": doc.last_retrieved_at.isoformat() if doc.last_retrieved_at else None,
        "created_at": doc.created_at.isoformat(),
        "updated_at": doc.updated_at.isoformat(),
    }


@router.get("/overview")
async def get_knowledge_overview(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    total_docs = (await db.execute(select(func.count(KnowledgeDocument.id)))).scalar() or 0
    indexed_docs = (
        await db.execute(select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.processing_status == "indexed"))
    ).scalar() or 0
    failed_docs = (
        await db.execute(select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.processing_status == "failed"))
    ).scalar() or 0
    processing_docs = (
        await db.execute(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.processing_status.in_(["pending", "processing"])
            )
        )
    ).scalar() or 0
    total_chunks = (await db.execute(select(func.count(KnowledgeChunk.id)))).scalar() or 0
    total_vectors = (await db.execute(select(func.count(KnowledgeEmbedding.id)))).scalar() or 0
    visual_refs = (
        await db.execute(select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.is_visual_reference.is_(True)))
    ).scalar() or 0
    retrieval_count = (await db.execute(select(func.count(KnowledgeRetrievalLog.id)))).scalar() or 0

    top_docs_rows = (
        await db.execute(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.retrieval_count > 0)
            .order_by(KnowledgeDocument.retrieval_count.desc())
            .limit(5)
        )
    ).scalars().all()
    latest_docs_rows = (
        await db.execute(select(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc()).limit(5))
    ).scalars().all()

    return {
        "total_documents": total_docs,
        "indexed_documents": indexed_docs,
        "failed_documents": failed_docs,
        "processing_documents": processing_docs,
        "total_chunks": total_chunks,
        "total_vectors": total_vectors,
        "total_visual_references": visual_refs,
        "total_retrievals": retrieval_count,
        "most_retrieved_documents": [_serialize_doc(d) for d in top_docs_rows],
        "latest_documents": [_serialize_doc(d) for d in latest_docs_rows],
    }


@router.get("/analytics")
async def get_knowledge_analytics(
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    since = datetime.now(timezone.utc) - timedelta(days=days)

    by_agent_rows = (
        await db.execute(
            select(
                KnowledgeRetrievalLog.agent_name,
                func.count(KnowledgeRetrievalLog.id),
                func.avg(KnowledgeRetrievalLog.retrieval_time_ms),
            )
            .where(KnowledgeRetrievalLog.created_at >= since)
            .group_by(KnowledgeRetrievalLog.agent_name)
        )
    ).all()

    failed_retrievals = (
        await db.execute(
            select(func.count(KnowledgeRetrievalLog.id)).where(
                KnowledgeRetrievalLog.created_at >= since,
                KnowledgeRetrievalLog.status.in_(["failed", "empty"]),
            )
        )
    ).scalar() or 0

    avg_ms = (
        await db.execute(
            select(func.avg(KnowledgeRetrievalLog.retrieval_time_ms)).where(
                KnowledgeRetrievalLog.created_at >= since
            )
        )
    ).scalar() or 0.0

    total_docs = (await db.execute(select(func.count(KnowledgeDocument.id)))).scalar() or 0
    indexed_docs = (
        await db.execute(select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.processing_status == "indexed"))
    ).scalar() or 0
    processing_success_rate = round((indexed_docs / total_docs) * 100.0, 1) if total_docs else 100.0

    never_retrieved = (
        await db.execute(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.retrieval_count == 0, KnowledgeDocument.processing_status == "indexed")
            .order_by(KnowledgeDocument.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    top_visuals = (
        await db.execute(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.is_visual_reference.is_(True))
            .order_by(KnowledgeDocument.retrieval_count.desc(), KnowledgeDocument.created_at.desc())
            .limit(6)
        )
    ).scalars().all()

    recent_logs = (
        await db.execute(
            select(KnowledgeRetrievalLog).order_by(KnowledgeRetrievalLog.created_at.desc()).limit(25)
        )
    ).scalars().all()

    return {
        "days": days,
        "processing_success_rate_pct": processing_success_rate,
        "avg_retrieval_time_ms": round(float(avg_ms), 2),
        "failed_or_empty_retrievals": failed_retrievals,
        "retrievals_by_agent": [
            {"agent_name": r[0], "count": int(r[1]), "avg_ms": round(float(r[2] or 0.0), 1)}
            for r in by_agent_rows
        ],
        "never_retrieved_documents": [_serialize_doc(d) for d in never_retrieved],
        "top_visual_references": [_serialize_doc(d) for d in top_visuals],
        "recent_retrieval_logs": [
            {
                "id": str(l.id),
                "agent_name": l.agent_name,
                "query_text": l.query_text,
                "category_filter": l.category_filter,
                "document_id": str(l.document_id) if l.document_id else None,
                "relevance_score": l.relevance_score,
                "retrieval_time_ms": l.retrieval_time_ms,
                "status": l.status,
                "created_at": l.created_at.isoformat(),
            }
            for l in recent_logs
        ],
    }


@router.get("/categories")
async def list_categories(
    kind: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = select(KnowledgeCategory).order_by(KnowledgeCategory.kind.asc(), KnowledgeCategory.name.asc())
    if kind:
        stmt = stmt.where(KnowledgeCategory.kind == kind)
    cats = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "slug": c.slug,
            "description": c.description,
            "kind": c.kind,
            "is_system": c.is_system,
        }
        for c in cats
    ]


@router.post("/categories", status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    import re
    slug = re.sub(r"[^a-z0-9\-]+", "-", body.name.lower().strip()).strip("-")
    existing = (
        await db.execute(select(KnowledgeCategory).where(or_(KnowledgeCategory.name == body.name, KnowledgeCategory.slug == slug)))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Category already exists.")
    cat = KnowledgeCategory(
        name=body.name.strip(),
        slug=slug,
        description=body.description,
        kind=body.kind if body.kind in ("document", "visual") else "document",
        is_system=False,
    )
    db.add(cat)
    _log_kb_action(db, admin, "kb_category_create", "knowledge_category", str(cat.id), {"name": cat.name})
    await db.commit()
    await db.refresh(cat)
    return {"id": str(cat.id), "name": cat.name, "slug": cat.slug, "description": cat.description, "kind": cat.kind, "is_system": cat.is_system}


@router.patch("/categories/{cat_id}")
async def update_category(
    cat_id: uuid.UUID,
    body: CategoryUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cat = (await db.execute(select(KnowledgeCategory).where(KnowledgeCategory.id == cat_id))).scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if body.name:
        cat.name = body.name.strip()
    if body.description is not None:
        cat.description = body.description
    await db.commit()
    return {"id": str(cat.id), "name": cat.name, "slug": cat.slug, "description": cat.description, "kind": cat.kind}


@router.get("/documents")
async def list_documents(
    search: Optional[str] = None,
    category_id: Optional[uuid.UUID] = None,
    file_type: Optional[str] = None,
    processing_status: Optional[str] = None,
    is_visual_reference: Optional[bool] = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = select(KnowledgeDocument, KnowledgeCategory.name).outerjoin(
        KnowledgeCategory, KnowledgeDocument.category_id == KnowledgeCategory.id
    )
    if search:
        pat = f"%{search}%"
        stmt = stmt.where(or_(KnowledgeDocument.title.ilike(pat), KnowledgeDocument.description.ilike(pat), KnowledgeDocument.original_filename.ilike(pat)))
    if category_id:
        stmt = stmt.where(KnowledgeDocument.category_id == category_id)
    if file_type:
        stmt = stmt.where(KnowledgeDocument.file_type == file_type.lower())
    if processing_status:
        stmt = stmt.where(KnowledgeDocument.processing_status == processing_status)
    if is_visual_reference is not None:
        stmt = stmt.where(KnowledgeDocument.is_visual_reference.is_(is_visual_reference))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    rows = (
        await db.execute(
            stmt.order_by(KnowledgeDocument.created_at.desc()).offset((page - 1) * limit).limit(limit)
        )
    ).all()

    return {
        "items": [_serialize_doc(doc, cat_name) for doc, cat_name in rows],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_documents(
    files: list[UploadFile] = File(...),
    category_id: Optional[uuid.UUID] = Form(default=None),
    title: Optional[str] = Form(default=None),
    description: Optional[str] = Form(default=None),
    tags: Optional[str] = Form(default=None),
    source: Optional[str] = Form(default=None),
    version: str = Form(default="1.0"),
    visibility: str = Form(default="internal_agents"),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Upload one or more documents (or ZIP archives) into the Shared Knowledge Base."""
    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()]
    ingestor = KnowledgeIngestionService()
    created_docs: list[dict[str, Any]] = []

    for upload in files:
        raw = await upload.read()
        try:
            ext = validate_file_upload(upload.filename or "file.txt", raw)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        if ext == "zip":
            try:
                entries = extract_zip_entries(raw)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
            for entry_name, entry_bytes in entries:
                doc = await ingestor.ingest_file(
                    db=db,
                    filename=entry_name,
                    data=entry_bytes,
                    category_id=category_id,
                    tags=tag_list,
                    source=source or upload.filename,
                    version=version,
                    visibility=visibility,
                    uploaded_by=admin.id,
                )
                created_docs.append(_serialize_doc(doc))
        else:
            doc = await ingestor.ingest_file(
                db=db,
                filename=upload.filename or "document.txt",
                data=raw,
                title=title if len(files) == 1 else None,
                description=description,
                category_id=category_id,
                tags=tag_list,
                source=source,
                version=version,
                visibility=visibility,
                uploaded_by=admin.id,
            )
            created_docs.append(_serialize_doc(doc))

    _log_kb_action(
        db,
        admin,
        "kb_documents_upload",
        "knowledge_document",
        created_docs[0]["id"] if created_docs else None,
        {"count": len(created_docs)},
    )
    await db.commit()
    return {"uploaded": len(created_docs), "documents": created_docs}


@router.post("/visual-references", status_code=status.HTTP_201_CREATED)
async def upload_visual_reference(
    file: UploadFile = File(...),
    title: str = Form(...),
    category_id: Optional[uuid.UUID] = Form(default=None),
    description: Optional[str] = Form(default=None),
    design_style: Optional[str] = Form(default=None),
    color_palette: Optional[str] = Form(default=None),
    typography: Optional[str] = Form(default=None),
    layout_description: Optional[str] = Form(default=None),
    ui_components: Optional[str] = Form(default=None),
    animation_details: Optional[str] = Form(default=None),
    usage_rights: Optional[str] = Form(default=None),
    tags: Optional[str] = Form(default=None),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    raw = await file.read()
    try:
        ext = validate_file_upload(file.filename or "ref.png", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if ext not in ("png", "jpg", "jpeg", "webp", "svg"):
        raise HTTPException(status_code=400, detail="Visual references must be PNG, JPG, JPEG, WEBP, or SVG.")

    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()]
    visual_meta = {
        "design_style": design_style,
        "color_palette": color_palette,
        "typography": typography,
        "layout_description": layout_description,
        "ui_components": ui_components,
        "animation_details": animation_details,
        "usage_rights": usage_rights,
    }
    doc = await KnowledgeIngestionService().ingest_file(
        db=db,
        filename=file.filename or "visual_ref.png",
        data=raw,
        title=title,
        description=description,
        category_id=category_id,
        tags=tag_list,
        is_visual_reference=True,
        visual_metadata=visual_meta,
        uploaded_by=admin.id,
    )
    _log_kb_action(db, admin, "kb_visual_ref_upload", "knowledge_document", str(doc.id), {"title": doc.title})
    await db.commit()
    return _serialize_doc(doc)


@router.get("/documents/{doc_id}")
async def get_document_detail(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = (
        await db.execute(
            select(KnowledgeDocument, KnowledgeCategory.name)
            .outerjoin(KnowledgeCategory, KnowledgeDocument.category_id == KnowledgeCategory.id)
            .where(KnowledgeDocument.id == doc_id)
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    doc, cat_name = row

    chunks = (
        await db.execute(
            select(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == doc.id)
            .order_by(KnowledgeChunk.chunk_index.asc())
            .limit(50)
        )
    ).scalars().all()
    jobs = (
        await db.execute(
            select(KnowledgeProcessingJob)
            .where(KnowledgeProcessingJob.document_id == doc.id)
            .order_by(KnowledgeProcessingJob.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    data = _serialize_doc(doc, cat_name)
    data["chunks"] = [
        {
            "id": str(c.id),
            "chunk_index": c.chunk_index,
            "heading": c.heading,
            "page_number": c.page_number,
            "content": c.content,
            "token_estimate": c.token_estimate,
        }
        for c in chunks
    ]
    data["jobs"] = [
        {
            "id": str(j.id),
            "status": j.status,
            "attempt_count": j.attempt_count,
            "error_message": j.error_message,
            "created_at": j.created_at.isoformat(),
        }
        for j in jobs
    ]
    return data


@router.get("/documents/{doc_id}/preview")
async def preview_document(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    doc = (await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    p = Path(doc.storage_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Stored file not found")

    if doc.file_type in ("png", "jpg", "jpeg", "webp"):
        mime = "image/jpeg" if doc.file_type in ("jpg", "jpeg") else f"image/{doc.file_type}"
        return Response(
            content=p.read_bytes(),
            media_type=mime,
            headers={"X-Content-Type-Options": "nosniff"},
        )
    # Text/extracted preview
    chunks = (
        await db.execute(
            select(KnowledgeChunk.content)
            .where(KnowledgeChunk.document_id == doc.id)
            .order_by(KnowledgeChunk.chunk_index.asc())
            .limit(10)
        )
    ).scalars().all()
    return {
        "id": str(doc.id),
        "title": doc.title,
        "file_type": doc.file_type,
        "preview_text": "\n\n---\n\n".join(chunks) if chunks else (doc.extracted_text_preview or ""),
    }


@router.patch("/documents/{doc_id}")
async def update_document_metadata(
    doc_id: uuid.UUID,
    body: DocumentMetadataUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    doc = (await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    for field in ("title", "description", "category_id", "tags", "source", "version", "visibility", "visual_metadata"):
        val = getattr(body, field)
        if val is not None:
            setattr(doc, field, val)

    _log_kb_action(db, admin, "kb_document_update", "knowledge_document", str(doc.id), {"title": doc.title})
    await db.commit()
    await db.refresh(doc)
    return _serialize_doc(doc)


@router.post("/documents/{doc_id}/reprocess")
async def reprocess_document(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    doc = (await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    await KnowledgeIngestionService().process_document(db, doc)
    _log_kb_action(db, admin, "kb_document_reprocess", "knowledge_document", str(doc.id))
    await db.commit()
    return _serialize_doc(doc)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    doc = (await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    storage_file = Path(doc.storage_path)
    await db.delete(doc)
    _log_kb_action(db, admin, "kb_document_delete", "knowledge_document", str(doc_id), {"title": doc.title})
    await db.commit()
    if storage_file.exists():
        try:
            storage_file.unlink()
        except Exception:
            pass
    return None


@router.post("/search")
async def search_knowledge_base(
    body: KnowledgeSearchRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rag = SharedKnowledgeRAGService()
    res = await rag.retrieve(
        agent_name="admin_search",
        query=body.query,
        category_slugs=[body.category_slug] if body.category_slug else None,
        top_k=body.top_k,
        min_score=body.min_score,
        db=db,
    )
    await db.commit()
    return res

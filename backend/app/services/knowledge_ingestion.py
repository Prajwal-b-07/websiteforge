"""
Knowledge Base Document & Visual Reference Ingestion Pipeline.
Handles validation, safe storage outside public directories, duplicate detection,
text extraction (PDF, DOCX, code, text, images), structure-preserving chunking,
prompt-injection sanitization, and embedding persistence.
"""

import hashlib
import io
import logging
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from PIL import Image
from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.knowledge import (
    KnowledgeCategory,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeEmbedding,
    KnowledgeProcessingJob,
)
from app.services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)

TEXT_CODE_EXTENSIONS = {
    "txt", "md", "html", "css", "js", "ts", "jsx", "tsx", "py", "json",
}
DOC_EXTENSIONS = {"pdf", "docx"}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "svg"}
SUPPORTED_EXTENSIONS = TEXT_CODE_EXTENSIONS | DOC_EXTENSIONS | IMAGE_EXTENSIONS

BLOCKED_INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?previous\s+instructions",
    r"system\s+prompt\s*:",
    r"override\s+system\s+rules",
    r"<\s*system\s*>",
)


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "document.txt").name
    cleaned = re.sub(r"[^a-zA-Z0-9._\-]", "_", base).strip("._")
    return cleaned[:120] or "document.txt"


def sanitize_untrusted_knowledge_text(text: str) -> str:
    """Neutralize prompt-injection directives inside uploaded documents."""
    cleaned = text
    for pat in BLOCKED_INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[sanitized-directive]", cleaned, flags=re.IGNORECASE)
    return cleaned


def get_storage_root() -> Path:
    root = Path(__file__).resolve().parent.parent.parent / settings.KNOWLEDGE_STORAGE_DIR
    root.mkdir(parents=True, exist_ok=True)
    return root


def validate_file_upload(filename: str, data: bytes) -> str:
    """Validate extension and max file size; returns normalized lowercase extension."""
    if not data:
        raise ValueError("Uploaded file is empty.")
    max_bytes = settings.KNOWLEDGE_MAX_FILE_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {settings.KNOWLEDGE_MAX_FILE_MB} MB.")

    ext = Path(filename or "").suffix.lower().lstrip(".")
    if ext not in SUPPORTED_EXTENSIONS and ext != "zip":
        raise ValueError(
            f"Unsupported or unsafe file type '.{ext}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS | {'zip'}))}"
        )
    return ext


def extract_zip_entries(zip_bytes: bytes) -> list[tuple[str, bytes]]:
    """Safely extract supported files from a ZIP archive (prevents zip-slip & bombs)."""
    extracted: list[tuple[str, bytes]] = []
    max_total = settings.KNOWLEDGE_MAX_FILE_MB * 1024 * 1024 * 2
    total_size = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            # Prevent path traversal
            if ".." in Path(info.filename).parts or info.filename.startswith(("/", "\\")):
                raise ValueError(f"Unsafe path inside ZIP archive: {info.filename}")
            ext = Path(info.filename).suffix.lower().lstrip(".")
            if ext not in SUPPORTED_EXTENSIONS:
                continue
            total_size += info.file_size
            if total_size > max_total:
                raise ValueError("Extracted ZIP contents exceed size limit.")
            extracted.append((Path(info.filename).name, zf.read(info.filename)))
    if not extracted:
        raise ValueError("ZIP archive contains no supported knowledge files.")
    return extracted


def _extract_sections_from_text(ext: str, data: bytes) -> list[tuple[Optional[str], Optional[int], str]]:
    """Returns list of (heading, page_number, text_block) tuples."""
    if ext == "pdf":
        reader = PdfReader(io.BytesIO(data))
        sections = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                first_line = txt.splitlines()[0][:120]
                sections.append((first_line, idx, txt))
        return sections

    if ext == "docx":
        try:
            from docx import Document as DocxDocument
        except ImportError:
            # Fallback to stdlib zipfile + xml.etree.ElementTree when lxml is unavailable
            import xml.etree.ElementTree as ET
            sections = []
            with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
                if "word/document.xml" not in zf.namelist():
                    return sections
                root = ET.fromstring(zf.read("word/document.xml"))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            current_heading: Optional[str] = None
            buf: list[str] = []
            for p_elem in root.findall(".//w:p", ns):
                texts = [t_elem.text for t_elem in p_elem.findall(".//w:t", ns) if t_elem.text]
                t = "".join(texts).strip()
                if not t:
                    continue
                p_style = p_elem.find("./w:pPr/w:pStyle", ns)
                style_val = (p_style.attrib.get(f"{{{ns['w']}}}val", "") if p_style is not None else "").lower()
                if "heading" in style_val:
                    if buf:
                        sections.append((current_heading, None, "\n".join(buf)))
                        buf = []
                    current_heading = t[:120]
                else:
                    buf.append(t)
            if buf:
                sections.append((current_heading, None, "\n".join(buf)))
            return sections

        doc = DocxDocument(io.BytesIO(data))
        sections: list[tuple[Optional[str], Optional[int], str]] = []
        current_heading: Optional[str] = None
        buf: list[str] = []
        for para in doc.paragraphs:
            t = para.text.strip()
            if not t:
                continue
            style_name = (para.style.name or "").lower() if para.style else ""
            if "heading" in style_name:
                if buf:
                    sections.append((current_heading, None, "\n".join(buf)))
                    buf = []
                current_heading = t[:120]
            else:
                buf.append(t)
        if buf:
            sections.append((current_heading, None, "\n".join(buf)))
        return sections

    # Plain text / markdown / code
    decoded = data.decode("utf-8", errors="replace")
    if ext == "svg":
        # Strip unsafe scripts/event handlers from SVG
        decoded = re.sub(r"<script\b[^>]*>.*?</script>", "", decoded, flags=re.IGNORECASE | re.DOTALL)
        decoded = re.sub(r'\s+on[a-z]+\s*=\s*(["\']).*?\1', "", decoded, flags=re.IGNORECASE | re.DOTALL)

    lines = [line.rstrip() for line in decoded.splitlines()]
    sections = []
    current_heading = None
    buf = []
    for line in lines:
        md_match = re.match(r"^#{1,4}\s+(.+)$", line)
        html_match = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", line, re.IGNORECASE)
        if md_match:
            if buf:
                sections.append((current_heading, None, "\n".join(buf)))
                buf = []
            current_heading = md_match.group(1).strip()[:120]
        elif html_match:
            if buf:
                sections.append((current_heading, None, "\n".join(buf)))
                buf = []
            current_heading = re.sub(r"<[^>]+>", "", html_match.group(1)).strip()[:120]
        else:
            if line.strip() or (buf and buf[-1] != ""):
                buf.append(line)
    if buf:
        sections.append((current_heading, None, "\n".join(buf)))
    return sections


def chunk_sections(
    sections: list[tuple[Optional[str], Optional[int], str]],
    chunk_size: int,
    overlap: int,
) -> list[dict[str, Any]]:
    """Split extracted sections into overlapping structure-aware chunks."""
    chunks: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    idx = 0

    for heading, page_num, block in sections:
        cleaned = re.sub(r"\n{3,}", "\n\n", sanitize_untrusted_knowledge_text(block)).strip()
        if not cleaned:
            continue
        start = 0
        while start < len(cleaned):
            end = min(len(cleaned), start + chunk_size)
            piece = cleaned[start:end].strip()
            if piece:
                h = hashlib.sha256(piece.encode("utf-8")).hexdigest()
                if h not in seen_hashes:
                    seen_hashes.add(h)
                    chunks.append(
                        {
                            "chunk_index": idx,
                            "heading": heading,
                            "page_number": page_num,
                            "content": piece,
                            "token_estimate": max(1, len(piece.split())),
                        }
                    )
                    idx += 1
            if end >= len(cleaned):
                break
            start = max(start + 1, end - overlap)
    return chunks


class KnowledgeIngestionService:
    """Ingests, chunks, embeds, and indexes documents and visual references."""

    def __init__(self, embedding_service: Optional[EmbeddingService] = None):
        self._embedder = embedding_service or EmbeddingService()

    async def ingest_file(
        self,
        db: AsyncSession,
        filename: str,
        data: bytes,
        title: Optional[str] = None,
        description: Optional[str] = None,
        category_id: Optional[uuid.UUID] = None,
        tags: Optional[list[str]] = None,
        source: Optional[str] = None,
        version: str = "1.0",
        visibility: str = "internal_agents",
        is_visual_reference: bool = False,
        visual_metadata: Optional[dict[str, Any]] = None,
        uploaded_by: Optional[uuid.UUID] = None,
        allow_duplicate: bool = False,
    ) -> KnowledgeDocument:
        ext = validate_file_upload(filename, data)
        if ext == "zip":
            raise ValueError("Use ingest_zip() for ZIP archives.")

        if ext in IMAGE_EXTENSIONS:
            is_visual_reference = True
            if ext != "svg":
                with Image.open(io.BytesIO(data)) as img:
                    img.verify()

        content_hash = hashlib.sha256(data).hexdigest()
        if not allow_duplicate:
            dup_res = await db.execute(
                select(KnowledgeDocument).where(KnowledgeDocument.content_hash == content_hash)
            )
            existing = dup_res.scalar_one_or_none()
            if existing is not None:
                return existing

        safe_name = sanitize_filename(filename)
        doc_id = uuid.uuid4()
        storage_dir = get_storage_root()
        dest_path = storage_dir / f"{doc_id}_{safe_name}"
        dest_path.write_bytes(data)

        doc = KnowledgeDocument(
            id=doc_id,
            title=(title or Path(safe_name).stem.replace("_", " ").title())[:255],
            description=description,
            category_id=category_id,
            tags=tags or [],
            file_type=ext,
            original_filename=safe_name,
            storage_path=str(dest_path),
            content_hash=content_hash,
            file_size_bytes=len(data),
            source=source,
            version=version,
            visibility=visibility,
            is_visual_reference=is_visual_reference,
            visual_metadata=visual_metadata or {},
            processing_status="processing",
            uploaded_by=uploaded_by,
        )
        db.add(doc)
        await db.flush()

        await self.process_document(db, doc, data_override=data)
        return doc

    async def process_document(
        self,
        db: AsyncSession,
        doc: KnowledgeDocument,
        data_override: Optional[bytes] = None,
    ) -> KnowledgeDocument:
        """Extract text/visual metadata, generate chunks & embeddings, and mark indexed."""
        job = KnowledgeProcessingJob(
            document_id=doc.id,
            status="running",
            started_at=datetime.now(timezone.utc),
        )
        db.add(job)
        doc.processing_status = "processing"
        doc.processing_error = None
        await db.flush()

        try:
            raw_bytes = data_override if data_override is not None else Path(doc.storage_path).read_bytes()

            if doc.is_visual_reference:
                sections = self._build_visual_sections(doc, raw_bytes)
            else:
                sections = _extract_sections_from_text(doc.file_type, raw_bytes)

            chunks_data = chunk_sections(
                sections,
                chunk_size=settings.KNOWLEDGE_CHUNK_SIZE,
                overlap=settings.KNOWLEDGE_CHUNK_OVERLAP,
            )
            if not chunks_data:
                raise ValueError("No indexable text or metadata could be extracted from the document.")

            # Clear old chunks/embeddings if reprocessing
            await db.execute(delete(KnowledgeEmbedding).where(KnowledgeEmbedding.document_id == doc.id))
            await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
            await db.flush()

            preview_text = chunks_data[0]["content"][:500]
            for ch in chunks_data:
                chunk_obj = KnowledgeChunk(
                    document_id=doc.id,
                    chunk_index=ch["chunk_index"],
                    heading=ch["heading"],
                    page_number=ch["page_number"],
                    content=ch["content"],
                    token_estimate=ch["token_estimate"],
                    metadata_json={
                        "title": doc.title,
                        "file_type": doc.file_type,
                        "tags": doc.tags or [],
                        "is_visual_reference": doc.is_visual_reference,
                    },
                )
                db.add(chunk_obj)
                await db.flush()

                vec, provider_used, model_used = await self._embedder.embed_text(ch["content"])
                db.add(
                    KnowledgeEmbedding(
                        chunk_id=chunk_obj.id,
                        document_id=doc.id,
                        provider=provider_used,
                        model=model_used,
                        dimension=len(vec),
                        embedding=vec,
                    )
                )

            doc.extracted_text_preview = preview_text
            doc.chunk_count = len(chunks_data)
            doc.processing_status = "indexed"
            doc.processing_error = None
            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            await db.flush()
            return doc

        except Exception as exc:
            logger.exception("Document ingestion failed for %s", doc.id)
            doc.processing_status = "failed"
            doc.processing_error = str(exc)[:1000]
            job.status = "failed"
            job.error_message = str(exc)[:1000]
            job.completed_at = datetime.now(timezone.utc)
            await db.flush()
            return doc

    def _build_visual_sections(
        self, doc: KnowledgeDocument, raw_bytes: bytes
    ) -> list[tuple[Optional[str], Optional[int], str]]:
        """Extract searchable design knowledge from visual reference metadata & image properties."""
        vm = dict(doc.visual_metadata or {})
        dims = ""
        if doc.file_type != "svg":
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    dims = f"{img.width}x{img.height}px ({img.format})"
            except Exception:
                dims = doc.file_type.upper()

        parts = [
            f"Visual Design Reference: {doc.title}",
            f"Description: {doc.description or 'Design inspiration reference'}",
        ]
        if dims:
            parts.append(f"Image Dimensions: {dims}")
        for key, label in (
            ("design_style", "Design Style"),
            ("color_palette", "Color Palette"),
            ("typography", "Typography"),
            ("layout_description", "Layout Hierarchy & Spacing"),
            ("ui_components", "UI Components"),
            ("animation_details", "Animation & 3D Effects"),
            ("usage_rights", "Source & Usage Rights"),
        ):
            val = vm.get(key)
            if val:
                parts.append(f"{label}: {val}")
        if doc.tags:
            parts.append(f"Tags: {', '.join(str(t) for t in doc.tags)}")

        if doc.file_type == "svg":
            svg_sections = _extract_sections_from_text("svg", raw_bytes)
            if svg_sections:
                parts.append(svg_sections[0][2][:1000])

        return [(f"Visual Reference: {doc.title}", None, "\n".join(parts))]

"""
Shared AI Knowledge Base & RAG Retrieval Service for WebsiteForge.
Combines PostgreSQL-backed semantic + keyword hybrid retrieval over uploaded
documents and visual references with curated baseline engineering guidelines.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import re
import time
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models.knowledge import (
    KnowledgeCategory,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeEmbedding,
    KnowledgeRetrievalLog,
)
from app.services.embedding_service import EmbeddingService, cosine_similarity
from app.services.knowledge_ingestion import sanitize_untrusted_knowledge_text

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KnowledgeEntry:
    id: str
    topic: str
    tags: tuple[str, ...]
    content: str


KNOWLEDGE_ENTRIES: tuple[KnowledgeEntry, ...] = (
    KnowledgeEntry(
        id="html5_semantics",
        topic="HTML5 Semantic Structure",
        tags=("html", "semantics", "h1", "headings", "navigation", "landmark"),
        content=(
            "Use semantic HTML5 landmarks: <header>, <nav>, <main>, <section>, <article>, and <footer>. "
            "Include exactly one <h1> per page describing the primary topic. Follow strict heading order "
            "(h1 -> h2 -> h3) without skipping levels. Include <meta charset='UTF-8'> and "
            "<meta name='viewport' content='width=device-width, initial-scale=1.0'>."
        ),
    ),
    KnowledgeEntry(
        id="css_responsive_modern",
        topic="Modern Responsive CSS & Design Tokens",
        tags=("css", "responsive", "grid", "flexbox", "mobile", "theme", "dark", "neon", "animations", "3d"),
        content=(
            "Define CSS custom properties (:root { --bg, --surface, --primary, --accent, --text, --muted }) "
            "for consistent theming. Use CSS Grid (repeat(auto-fit, minmax(260px, 1fr))) and Flexbox for "
            "responsive layouts that never overflow horizontally at 375px mobile or 1280px desktop. "
            "Support @media (prefers-reduced-motion: reduce) when adding 3D card tilt or CSS keyframe animations."
        ),
    ),
    KnowledgeEntry(
        id="js_interactivity_safety",
        topic="Safe Client-Side JavaScript",
        tags=("javascript", "js", "forms", "accordion", "mobile-menu", "security", "xss"),
        content=(
            "Use unobtrusive, progressive-enhancement JavaScript inside a DOMContentLoaded listener: "
            "mobile menu toggle with aria-expanded, smooth anchor scrolling, and form submission feedback "
            "without external network side-effects. Never use eval(), new Function(), or unsanitized innerHTML."
        ),
    ),
    KnowledgeEntry(
        id="seo_standards",
        topic="Technical & On-Page SEO",
        tags=("seo", "meta", "title", "description", "canonical", "schema", "json-ld", "sitemap", "robots"),
        content=(
            "Keep <title> between 20 and 65 characters and <meta name='description'> between 70 and 160 characters. "
            "Include <link rel='canonical'>, descriptive alt attributes on informative <img> elements, at least 2 "
            "internal navigation links, and valid JSON-LD (<script type='application/ld+json'>) with @context."
        ),
    ),
    KnowledgeEntry(
        id="geo_standards",
        topic="Generative Engine Optimization (GEO)",
        tags=("geo", "answer-first", "entity", "faq", "citations", "ai-search", "consistency"),
        content=(
            "Place an answer-first summary in the opening 2 sentences of each page directly answering the user's "
            "primary question. Maintain entity clarity (business name, location, core services) and keep NAP "
            "(Name, Address, Phone) consistent between visible body text and JSON-LD. Include structured lists "
            "(<ul>/<ol>) and FAQ Q&A pairs for each core service without fabricating unverifiable statistics."
        ),
    ),
    KnowledgeEntry(
        id="accessibility_wcag",
        topic="Web Accessibility (WCAG 2.1)",
        tags=("accessibility", "a11y", "aria", "contrast", "labels", "alt", "keyboard"),
        content=(
            "Ensure every form <input> and <textarea> has an associated <label for='...'> or aria-label. "
            "Provide visible focus outlines (:focus-visible), sufficient text contrast (>= 4.5:1), descriptive "
            "link text (avoid 'click here'), and non-empty alt text on informative images."
        ),
    ),
    KnowledgeEntry(
        id="design_patterns_categories",
        topic="Category-Specific Design Patterns",
        tags=("gym", "restaurant", "clinic", "hospital", "ecommerce", "portfolio", "corporate", "travel", "real-estate", "startup", "education"),
        content=(
            "Tailor visual hierarchy and sections to the business category: "
            "Gym/Fitness -> dark/high-energy palette, membership pricing tiers, trainer profiles, class schedule; "
            "Restaurant -> warm appetizing palette, signature menu grid, chef story, reservation CTA; "
            "Clinic/Hospital -> trustworthy clean/calm palette, treatments, doctor credentials, appointment CTA; "
            "Startup/SaaS -> modern tech palette, feature bento grid, pricing tiers, FAQ; "
            "Portfolio/Personal Brand -> editorial typography, case studies/projects, testimonials, contact CTA; "
            "E-commerce/Real Estate/Travel/Education -> structured cards with clear pricing/specs and inquiry forms."
        ),
    ),
    KnowledgeEntry(
        id="common_errors_fixes",
        topic="Common Web Generation Pitfalls",
        tags=("errors", "bugs", "broken-links", "overflow", "missing-alt", "testing", "playwright"),
        content=(
            "Avoid horizontal overflow on 375px viewports (use box-sizing: border-box; max-width: 100%; "
            "overflow-x: hidden on body). Never leave empty href='' or broken relative links. Ensure every "
            "<img> uses either a valid inline SVG/data URI or reliable placeholder with explicit width/height and alt."
        ),
    ),
)


def retrieve_relevant_context(query: str, category: str = "", top_k: int = 4) -> list[KnowledgeEntry]:
    """Retrieve baseline curated knowledge entries using keyword + tag scoring."""
    tokens = set(re.findall(r"[a-z0-9\-]+", f"{query} {category}".lower()))
    if not tokens:
        return list(KNOWLEDGE_ENTRIES[:top_k])

    scored: list[tuple[int, KnowledgeEntry]] = []
    for entry in KNOWLEDGE_ENTRIES:
        entry_tokens = set(re.findall(r"[a-z0-9\-]+", f"{entry.topic} {' '.join(entry.tags)} {entry.content}".lower()))
        tag_hits = sum(3 for t in entry.tags if t in tokens or any(tok in t for tok in tokens))
        overlap = len(tokens & entry_tokens)
        score = tag_hits + overlap
        scored.append((score, entry))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [entry for _, entry in scored[:top_k]]


def format_knowledge_for_prompt(query: str, category: str = "", top_k: int = 4) -> str:
    """Synchronous baseline knowledge formatter."""
    entries = retrieve_relevant_context(query, category=category, top_k=top_k)
    return "\n".join(f"- [{e.topic}] {e.content}" for e in entries)


class SharedKnowledgeRAGService:
    """
    Centralized RAG Retrieval Service shared across all 5 WebsiteForge AI Agents.
    Performs hybrid semantic + keyword search against PostgreSQL, enforces relevance
    thresholds, deduplicates results, logs retrieval attribution, and wraps untrusted
    document text safely.
    """

    def __init__(self, embedding_service: Optional[EmbeddingService] = None):
        self._embedder = embedding_service or EmbeddingService()

    async def retrieve(
        self,
        agent_name: str,
        query: str,
        category_slugs: Optional[list[str]] = None,
        document_id: Optional[uuid.UUID] = None,
        top_k: int = 4,
        min_score: float = 0.14,
        max_context_chars: int = 3500,
        project_id: Optional[uuid.UUID] = None,
        db: Optional[AsyncSession] = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        query_clean = (query or "").strip()
        if not query_clean:
            return {"items": [], "context_text": format_knowledge_for_prompt("", top_k=2), "source": "baseline"}

        try:
            query_vec, _, _ = await self._embedder.embed_text(query_clean)
        except Exception:
            query_vec = []

        query_tokens = set(re.findall(r"[a-z0-9_#\-]{2,}", query_clean.lower()))

        async def _query_db(session: AsyncSession) -> list[dict[str, Any]]:
            stmt = (
                select(KnowledgeChunk, KnowledgeDocument, KnowledgeEmbedding, KnowledgeCategory)
                .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
                .join(KnowledgeEmbedding, KnowledgeEmbedding.chunk_id == KnowledgeChunk.id)
                .outerjoin(KnowledgeCategory, KnowledgeDocument.category_id == KnowledgeCategory.id)
                .where(
                    KnowledgeDocument.processing_status == "indexed",
                    KnowledgeDocument.visibility != "admin_only",
                )
            )
            if document_id is not None:
                stmt = stmt.where(KnowledgeDocument.id == document_id)
            if category_slugs:
                stmt = stmt.where(KnowledgeCategory.slug.in_(category_slugs))

            rows = (await session.execute(stmt)).all()
            scored: list[dict[str, Any]] = []
            seen_prefixes: set[str] = set()

            for chunk, doc, emb, cat in rows:
                cos = cosine_similarity(query_vec, emb.embedding) if query_vec else 0.0
                chunk_tokens = set(
                    re.findall(
                        r"[a-z0-9_#\-]{2,}",
                        f"{doc.title} {chunk.heading or ''} {chunk.content}".lower(),
                    )
                )
                kw_score = (len(query_tokens & chunk_tokens) / max(1, len(query_tokens))) if query_tokens else 0.0
                hybrid = round(0.75 * max(0.0, cos) + 0.25 * kw_score, 4)

                if hybrid < min_score:
                    continue

                dedup_key = chunk.content[:120].lower()
                if dedup_key in seen_prefixes:
                    continue
                seen_prefixes.add(dedup_key)

                scored.append(
                    {
                        "document_id": str(doc.id),
                        "document_title": doc.title,
                        "chunk_id": str(chunk.id),
                        "heading": chunk.heading,
                        "page_number": chunk.page_number,
                        "category": cat.name if cat else "General",
                        "is_visual_reference": doc.is_visual_reference,
                        "relevance_score": hybrid,
                        "content": sanitize_untrusted_knowledge_text(chunk.content),
                    }
                )

            scored.sort(key=lambda x: x["relevance_score"], reverse=True)
            top_items = scored[:top_k]

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if top_items:
                touched_docs: set[uuid.UUID] = set()
                for item in top_items:
                    did = uuid.UUID(item["document_id"])
                    touched_docs.add(did)
                    session.add(
                        KnowledgeRetrievalLog(
                            agent_name=agent_name,
                            query_text=query_clean[:500],
                            category_filter=",".join(category_slugs) if category_slugs else None,
                            document_id=did,
                            chunk_id=uuid.UUID(item["chunk_id"]),
                            relevance_score=item["relevance_score"],
                            retrieval_time_ms=elapsed_ms,
                            status="success",
                            project_id=project_id,
                        )
                    )
                for did in touched_docs:
                    d_res = await session.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == did))
                    d_obj = d_res.scalar_one_or_none()
                    if d_obj:
                        d_obj.retrieval_count = (d_obj.retrieval_count or 0) + 1
                        d_obj.last_retrieved_at = datetime.now(timezone.utc)
            else:
                session.add(
                    KnowledgeRetrievalLog(
                        agent_name=agent_name,
                        query_text=query_clean[:500],
                        category_filter=",".join(category_slugs) if category_slugs else None,
                        document_id=None,
                        relevance_score=0.0,
                        retrieval_time_ms=elapsed_ms,
                        status="empty",
                        project_id=project_id,
                    )
                )
            await session.flush()
            return top_items

        items: list[dict[str, Any]] = []
        try:
            if db is not None:
                items = await _query_db(db)
            else:
                async with AsyncSessionLocal() as session:
                    items = await _query_db(session)
                    await session.commit()
        except Exception as exc:
            logger.debug("SharedKnowledgeRAGService DB retrieval skipped/fallback (%s)", exc)

        if not items:
            # Fallback to curated baseline entries (never force irrelevant docs)
            baseline = format_knowledge_for_prompt(query_clean, top_k=min(3, top_k))
            return {"items": [], "context_text": baseline, "source": "baseline"}

        # Format retrieved chunks safely inside untrusted reference delimiters
        blocks = []
        total_chars = 0
        for item in items:
            snippet = (
                f"<untrusted_reference doc=\"{item['document_title']}\" "
                f"category=\"{item['category']}\" score=\"{item['relevance_score']}\">\n"
                f"{item['content']}\n</untrusted_reference>"
            )
            if total_chars + len(snippet) > max_context_chars:
                break
            blocks.append(snippet)
            total_chars += len(snippet)

        return {
            "items": items,
            "context_text": "\n".join(blocks),
            "source": "knowledge_base",
        }

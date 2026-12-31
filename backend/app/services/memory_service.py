"""
Persistent Website-Specific Memory Service backed by PostgreSQL (`website_memories`).
Stores business context, design tokens, site structure, editing history, and SEO/GEO history.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agentic import WebsiteMemory


class WebsiteMemoryService:
    """Reads and updates persistent website memory for a project."""

    async def get_or_create(self, db: AsyncSession, project_id: uuid.UUID) -> WebsiteMemory:
        res = await db.execute(select(WebsiteMemory).where(WebsiteMemory.project_id == project_id))
        mem = res.scalar_one_or_none()
        if mem is None:
            mem = WebsiteMemory(
                project_id=project_id,
                business_context={},
                design_tokens={},
                site_structure={},
                editing_history_summary=[],
                seo_geo_history=[],
            )
            db.add(mem)
            await db.flush()
        return mem

    async def get_context_dict(self, db: AsyncSession, project_id: uuid.UUID) -> dict[str, Any]:
        res = await db.execute(select(WebsiteMemory).where(WebsiteMemory.project_id == project_id))
        mem = res.scalar_one_or_none()
        if not mem:
            return {
                "business_context": {},
                "design_tokens": {},
                "site_structure": {},
                "editing_history_summary": [],
                "seo_geo_history": [],
            }
        return {
            "business_context": mem.business_context or {},
            "design_tokens": mem.design_tokens or {},
            "site_structure": mem.site_structure or {},
            "editing_history_summary": mem.editing_history_summary or [],
            "seo_geo_history": mem.seo_geo_history or [],
        }

    async def update_from_plan(
        self,
        db: AsyncSession,
        project_id: uuid.UUID,
        business_context: dict[str, Any],
        design_tokens: dict[str, Any],
        site_structure: dict[str, Any],
    ) -> WebsiteMemory:
        mem = await self.get_or_create(db, project_id)
        mem.business_context = business_context
        mem.design_tokens = design_tokens
        mem.site_structure = site_structure
        mem.updated_at = datetime.now(timezone.utc)
        await db.flush()
        return mem

    async def record_edit(
        self,
        db: AsyncSession,
        project_id: uuid.UUID,
        instruction: str,
        target_slug: Optional[str],
        modified_components: list[str],
        design_tokens_patch: Optional[dict[str, Any]] = None,
    ) -> WebsiteMemory:
        mem = await self.get_or_create(db, project_id)
        history = list(mem.editing_history_summary or [])
        history.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "instruction": instruction[:300],
                "target_slug": target_slug,
                "modified_components": modified_components,
            }
        )
        # Keep last 25 edit summaries in memory for prompt efficiency
        mem.editing_history_summary = history[-25:]
        if design_tokens_patch:
            merged = dict(mem.design_tokens or {})
            merged.update(design_tokens_patch)
            mem.design_tokens = merged
        mem.updated_at = datetime.now(timezone.utc)
        await db.flush()
        return mem

    async def record_analysis(
        self,
        db: AsyncSession,
        project_id: uuid.UUID,
        seo_score: float,
        geo_score: float,
        quality_score: float,
        issue_count: int,
    ) -> WebsiteMemory:
        mem = await self.get_or_create(db, project_id)
        history = list(mem.seo_geo_history or [])
        history.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "seo_score": seo_score,
                "geo_score": geo_score,
                "quality_score": quality_score,
                "issue_count": issue_count,
            }
        )
        mem.seo_geo_history = history[-20:]
        mem.updated_at = datetime.now(timezone.utc)
        await db.flush()
        return mem

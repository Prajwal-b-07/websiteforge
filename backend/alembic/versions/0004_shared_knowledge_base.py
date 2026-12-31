"""shared ai knowledge base and visual reference library

Revision ID: 0004_shared_knowledge_base
Revises: 0003_agentic_ai_transformation
Create Date: 2026-11-29 00:52:00.000000

"""
from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_shared_knowledge_base"
down_revision: Union[str, None] = "0003_agentic_ai_transformation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DOCUMENT_CATEGORIES = [
    ("UI/UX Design", "ui-ux-design", "User experience, layout hierarchy, usability, and interaction principles."),
    ("Frontend Development", "frontend-development", "HTML, CSS, JavaScript, TypeScript, React, and Next.js engineering."),
    ("Design Systems", "design-systems", "Color palettes, typography scales, spacing tokens, and component guidelines."),
    ("Animation and 3D", "animation-and-3d", "Framer Motion, CSS keyframes, Three.js, and 3D interactive references."),
    ("Backend Development", "backend-development", "FastAPI, REST APIs, authentication, and server architecture."),
    ("Database Design", "database-design", "PostgreSQL schemas, indexing, migrations, and query optimization."),
    ("SEO and GEO Optimization", "seo-and-geo-optimization", "Technical SEO, structured data, and Generative Engine Optimization."),
    ("Performance Optimization", "performance-optimization", "Core Web Vitals, bundle optimization, caching, and asset delivery."),
    ("Web Security", "web-security", "OWASP best practices, XSS prevention, sanitization, and auth hardening."),
    ("Testing and Quality Assurance", "testing-and-quality-assurance", "Playwright E2E, accessibility checks, and automated QA."),
    ("Website Templates and Patterns", "website-templates-and-patterns", "Reusable sections, hero blocks, pricing grids, and page patterns."),
    ("Coding Standards", "coding-standards", "Clean code, modularity, linting, and maintainability rules."),
    ("Visual Reference Library", "visual-reference-library", "Visual design references and screenshot analyses."),
    ("Custom Knowledge", "custom-knowledge", "Custom domain or project-specific knowledge."),
]

VISUAL_CATEGORIES = [
    ("Premium Automotive Websites", "premium-automotive-websites", "Luxury and performance automotive brand showcases."),
    ("Modern SaaS Dashboards", "modern-saas-dashboards", "Analytics, telemetry, and SaaS application interfaces."),
    ("Luxury E-commerce Websites", "luxury-ecommerce-websites", "High-end retail, product galleries, and checkout experiences."),
    ("Creative Portfolios", "creative-portfolios", "Editorial, agency, and designer portfolio layouts."),
    ("Restaurant Websites", "restaurant-websites", "Hospitality, menu grids, and reservation-focused designs."),
    ("Agency and Corporate Websites", "agency-and-corporate-websites", "Enterprise, consulting, and B2B corporate sites."),
    ("Dark and Neon Websites", "dark-and-neon-websites", "Futuristic dark-mode and neon-accented interfaces."),
    ("Colorful Animated Websites", "colorful-animated-websites", "Vibrant motion-rich landing pages."),
    ("Minimalist Websites", "minimalist-websites", "Clean whitespace-driven typography-focused layouts."),
    ("Mobile Website Designs", "mobile-website-designs", "Mobile-first responsive layouts and navigation patterns."),
]


def upgrade() -> None:
    op.create_table(
        "knowledge_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(length=30), nullable=False, server_default="document"),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_categories_name", "knowledge_categories", ["name"], unique=True)
    op.create_index("ix_knowledge_categories_slug", "knowledge_categories", ["slug"], unique=True)
    op.create_index("ix_knowledge_categories_kind", "knowledge_categories", ["kind"])

    op.create_table(
        "knowledge_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("file_type", sa.String(length=20), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_path", sa.String(length=512), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(length=255), nullable=True),
        sa.Column("version", sa.String(length=40), nullable=False, server_default="1.0"),
        sa.Column("visibility", sa.String(length=30), nullable=False, server_default="internal_agents"),
        sa.Column("is_visual_reference", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("visual_metadata", sa.JSON(), nullable=True),
        sa.Column("extracted_text_preview", sa.Text(), nullable=True),
        sa.Column("processing_status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retrieval_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "uploaded_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_documents_category_id", "knowledge_documents", ["category_id"])
    op.create_index("ix_knowledge_documents_file_type", "knowledge_documents", ["file_type"])
    op.create_index("ix_knowledge_documents_content_hash", "knowledge_documents", ["content_hash"])
    op.create_index("ix_knowledge_documents_is_visual_reference", "knowledge_documents", ["is_visual_reference"])
    op.create_index("ix_knowledge_documents_processing_status", "knowledge_documents", ["processing_status"])
    op.create_index("ix_knowledge_documents_created_at", "knowledge_documents", ["created_at"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("heading", sa.String(length=255), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])

    op.create_table(
        "knowledge_embeddings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "chunk_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_chunks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=60), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("embedding", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_embeddings_chunk_id", "knowledge_embeddings", ["chunk_id"], unique=True)
    op.create_index("ix_knowledge_embeddings_document_id", "knowledge_embeddings", ["document_id"])

    op.create_table(
        "knowledge_retrieval_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("agent_name", sa.String(length=60), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("category_filter", sa.String(length=120), nullable=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("relevance_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("retrieval_time_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="success"),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_retrieval_logs_agent_name", "knowledge_retrieval_logs", ["agent_name"])
    op.create_index("ix_knowledge_retrieval_logs_document_id", "knowledge_retrieval_logs", ["document_id"])
    op.create_index("ix_knowledge_retrieval_logs_status", "knowledge_retrieval_logs", ["status"])
    op.create_index("ix_knowledge_retrieval_logs_created_at", "knowledge_retrieval_logs", ["created_at"])

    op.create_table(
        "knowledge_processing_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_processing_jobs_document_id", "knowledge_processing_jobs", ["document_id"])
    op.create_index("ix_knowledge_processing_jobs_status", "knowledge_processing_jobs", ["status"])

    # Seed initial system categories
    now = datetime.now(timezone.utc)
    cat_table = sa.table(
        "knowledge_categories",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("slug", sa.String),
        sa.column("description", sa.Text),
        sa.column("kind", sa.String),
        sa.column("is_system", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    rows = []
    for name, slug, desc in DOCUMENT_CATEGORIES:
        rows.append(
            {
                "id": uuid.uuid4(),
                "name": name,
                "slug": slug,
                "description": desc,
                "kind": "document",
                "is_system": True,
                "created_at": now,
                "updated_at": now,
            }
        )
    for name, slug, desc in VISUAL_CATEGORIES:
        rows.append(
            {
                "id": uuid.uuid4(),
                "name": name,
                "slug": slug,
                "description": desc,
                "kind": "visual",
                "is_system": True,
                "created_at": now,
                "updated_at": now,
            }
        )
    op.bulk_insert(cat_table, rows)


def downgrade() -> None:
    op.drop_table("knowledge_processing_jobs")
    op.drop_table("knowledge_retrieval_logs")
    op.drop_table("knowledge_embeddings")
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_documents")
    op.drop_table("knowledge_categories")

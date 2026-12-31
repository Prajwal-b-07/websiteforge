# WebsiteForge — Current Architecture Snapshot

> Verified against the current `WebsiteForge/` repository (`backend/`, `frontend/`).

---

## 1. High-Level Layered Topology

1. **Presentation Layer (`frontend/`):** Next.js `14.2.18` (App Router), React `18`, TypeScript `5`, Tailwind CSS `3`, Framer Motion `v11`, Recharts `v2`, Three.js `0.187.0` (`29` `page.tsx` App Router pages under `frontend/src/app`).
2. **API Gateway (`backend/app/main.py`, `backend/app/routers/`):** Python `3.11.9` + FastAPI `0.115.5` over Uvicorn with `RateLimitMiddleware` (`60` auth / `40` AI req/min) and **16 routers**:
   - `auth.py`, `projects.py`, `brief.py`, `content.py`, `generate.py`, `pages.py`, `analysis.py`, `issues.py`, `export.py`, `jobs.py`, `admin.py`, `support.py`, `themes.py`, `agent_edit.py`, `admin_knowledge.py`, `ai_infrastructure.py`
3. **Multi-Agent Orchestration (`backend/app/agents/`):** LangGraph `1.2.24` (`orchestrator.py`) coordinating:
   - `planning_agent.py`
   - `builder_agent.py` + `design_intelligence.py`
   - `editing_agent.py`
   - `testing_agent.py` (`playwright 1.65.2`)
   - `seo_geo_agent.py`
   - `schemas.py`
4. **Domain Services & AI Routing (`backend/app/services/` — 19 service modules):**
   - **AI & Budgets:** `ai_service.py`, `ollama_provider.py` (`qwen2.5-coder:7b` HTTP `:11434`), `gemini_key_manager.py` (AES-256-GCM key storage + cooldowns), `budget_controller.py`, `embedding_service.py`
   - **Generation & Optimization:** `brief_analyzer.py`, `content_planner.py`, `website_composer.py`, `memory_service.py`, `seo_engine.py`, `geo_engine.py`, `evaluation_service.py`, `export_service.py`
   - **Platform & Infra:** `knowledge_base.py`, `knowledge_ingestion.py`, `job_store.py`, `redis_client.py`, `usage_service.py`, `analyzer_base.py`
5. **Data Persistence (`backend/app/models/`, `backend/alembic/versions/`):**
   - PostgreSQL `15` + SQLAlchemy `2.0.36` (`asyncpg`) across `11` model modules: `admin.py`, `agentic.py`, `ai_infrastructure.py`, `analysis.py`, `audit.py`, `brief.py`, `knowledge.py`, `page.py`, `project.py`, `user.py`, `version.py`.
   - `7` Alembic migrations (`0001_initial_schema.py` through `0007_generation_checkpoints_and_manifest.py`).
   - Redis `8.2.0` supported for distributed queues & rate limiting in `ENVIRONMENT=production`; optional locally when `REDIS_URL` is unconfigured.

---

## 2. Core Execution Flows
- **Generation:** `POST /projects/{id}/generate` -> `UsageLimitService` (00:00 IST reset) -> `AgentOrchestrator` (`node_plan` -> `node_build` -> `node_test` <-> bounded `node_fix` -> `SeoGeoAgent`) -> SSE `/agent-executions/stream`.
- **Conversational Editing:** `POST /projects/{id}/ai-edit` -> `PageVersion` snapshot -> `WebsiteEditingAgent` -> Playwright check -> `POST /agent-executions/{id}/retry` (preserves prior failed step history).
- **Static Delivery:** `ExportService` strips broken external links, normalizes internal `.html` hrefs, adds `sitemap.xml`, `robots.txt`, and `404.html`, and packages a downloadable ZIP bundle.

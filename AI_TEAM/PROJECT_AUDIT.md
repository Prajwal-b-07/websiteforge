# WebsiteForge 2.0 — Read-Only Repository Audit Report

> **Mode:** Strict Read-Only Audit (zero source/config/dependency modifications)  
> **Target Repository:** `WebsiteForge/` (`backend/`, `frontend/`, `AI_TEAM/`)  
> **Prepared for:** Multi-Agent Upgrade Team (**ChatGPT** Chief Architect, **Claude** Senior Backend Developer, **Gemini** UI/UX & Frontend Specialist)

---

## 1. Current Architecture Overview

WebsiteForge is a full-stack multi-agent AI website-generation platform structured across five cleanly separated layers:

| Layer | Technology Stack | Verified Implementation Scope |
|---|---|---|
| **Presentation (`frontend/`)** | Next.js `14.2.18` (App Router), React `18`, TypeScript `5`, Tailwind CSS `3`, Framer Motion `11`, Recharts `2`, Three.js `0.187.0`, Axios `1.7` | `frontend/src/lib/api.ts`, `29` `page.tsx` App Router routes (public landing, dashboard, `/projects/new`, `/projects/[id]/plan`, `/projects/[id]/editor`, SEO/GEO/Quality views, Admin & AI Infrastructure panels), `35` components under `frontend/src/components/` |
| **API Gateway (`backend/app/main.py`, `routers/`)** | Python `3.11.9`, FastAPI `0.115.5`, Uvicorn `0.32.1`, `RateLimitMiddleware` (`60` auth/min, `40` AI/min) | `16` FastAPI routers (`auth`, `projects`, `brief`, `content`, `generate`, `pages`, `analysis`, `issues`, `export`, `jobs`, `admin`, `support`, `themes`, `agent_edit`, `admin_knowledge`, `ai_infrastructure`) + `/health` & `/health/ready` |
| **Multi-Agent Orchestration (`backend/app/agents/`)** | LangGraph `1.2.24` (`StateGraph`) | `orchestrator.py` (`1,089` lines) coordinating Planning, Builder, Testing/Fix, SEO/GEO, plus standalone Conversational Editing; Pydantic contracts in `schemas.py` |
| **Domain Services & AI Gateway (`backend/app/services/`)** | Custom `AIService` multi-provider gateway, Ollama HTTP client (`qwen2.5-coder:7b`), `google-genai 3.6.1`, Playwright `1.65.2` | `19` service modules handling task routing, DB runtime config overrides (`SystemSetting`), AES-256-GCM Gemini multi-key rotation, token/call budget limits, semantic caching, RAG (`knowledge_base.py`), `JobStore` (Redis + local fallback), `UsageLimitService`, and ZIP export |
| **Data Persistence (`backend/app/models/`, `alembic/`)** | PostgreSQL `15` + SQLAlchemy `2.0.36` (`asyncpg` / `psycopg2-binary`), Alembic `1.14.0`, optional Redis `8.2.0` | `11` model files (`admin`, `agentic`, `ai_infrastructure`, `analysis`, `audit`, `brief`, `knowledge`, `page`, `project`, `user`, `version`) and `7` Alembic migrations (`0001_initial_schema.py` → `0007_generation_checkpoints_and_manifest.py`) |

---

## 2. Existing Functionality Inventory

### 2.1 LangGraph Multi-Agent Workflow (`backend/app/agents/orchestrator.py`)
1. **Concurrency & Execution Record:** `run_generation_pipeline()` initializes an `AgentExecution` record (`workflow_type="generate"`, `status="running"`), binds telemetry context (`user_id`, `project_id`), resets per-generation Gemini call counters, and acquires `_get_generation_semaphore()` (`AI_MAX_CONCURRENT_GENERATIONS=2` default in `config.py`).
2. **LangGraph `StateGraph` (`_build_generation_graph()`):**
   - `node_plan`: Invokes `WebsitePlanningAgent` (`planning_agent.py`), producing `WebsitePlanSpec` (`brief`, `sitemap`, `design_spec`, `business_category`, `requirements`, `page_sections`).
   - `node_build`: Invokes `WebsiteBuilderAgent.build_design_system()` then builds each planned page via `build_page()`, persisting per-page snapshots into `AgentExecution.checkpoint_data` and checking cancellation via `job_store.is_cancelled_async()`.
   - `node_test`: Runs `QualityTestingAgent.run_tests()` across Desktop (`1280×800`), Tablet (`768×1024`), and Mobile (`375×812`) viewports using headless Chromium (`sync_playwright` via `asyncio.to_thread` with `WindowsProactorEventLoopPolicy` on Win32).
   - `route_after_test` → `node_fix`: If Playwright executed, found defects, and `test_retries < max_test_retries` (`2`), loops into `node_fix` (`fix_page_issues()`), then re-runs `node_test`.
3. **Post-Graph Pipeline Steps (Outside `StateGraph`):**
   - Persists `BusinessBrief`, upserts `Page` rows while archiving prior state to `PageVersion`.
   - Runs `SEOGEOOptimizationAgent` (`seo_geo_agent.py`) with an explicit **post-SEO Playwright regression guard** (`orchestrator.py` lines `750+`) that rolls back individual page mutations if SEO/GEO markup injection breaks browser checks.
   - Evaluates `evaluate_completion_gate()` (`generation_quality = 40 * ai_ratio + 30 * build_ok + 30 * qa_passed`), updates `WebsiteMemory`, and derives canonical terminal status (`failed` if gate fails or required tester failed).

### 2.2 Agent Inventory & Responsibilities

| Agent | File (`backend/app/agents/`) | Size | Responsibilities |
|---|---|---|---|
| **Planning Agent** | `planning_agent.py` | `46,798 B` | Wraps `BriefAnalyzerService` & `ContentPlannerService`; defines `CATEGORY_DESIGN_DEFAULTS`; produces structured brief, multi-page sitemap, design tokens, and formal requirement checklist |
| **Builder Agent + Design Intelligence** | `builder_agent.py` + `design_intelligence.py` | `105,104 B` + `20,478 B` | Generates shared `design-system.css` and standalone semantic HTML5 documents; enforces luminance contrast (`_hex_luma`, `_contrast_safe_text_and_muted`), header/footer normalization, RFC-3986 inline SVG visuals (`_upgrade_visual_media`), e-commerce `wf_cart` hydration, Chart.js hardening, deterministic emergency fallback (`_render_dynamic_html`), and targeted repair (`fix_page_issues`) |
| **Editing Agent** | `editing_agent.py` | `15,354 B` | Standalone `Agent 3` for conversational page edits (`POST /projects/{id}/ai-edit`), slug detection, regex page add/delete, RAG context injection, and automatic `PageVersion` snapshots with undo (`/ai-edit/undo`) without consuming daily generation slots |
| **Quality Testing Agent** | `testing_agent.py` | `37,305 B` | Runs Playwright Chromium checks (overflow, broken images, alt text, JS/console errors, internal 404s, form labels, CSS loading) + optional Ollama `quality_analysis` summary |
| **SEO / GEO Agent** | `seo_geo_agent.py` | `26,100 B` | Audits SEO/GEO readiness (local deterministic scoring + Schema.org `SoftwareApplication`/`LocalBusiness` JSON-LD, `sitemap.xml`, `robots.txt`); carries explicit honesty `DISCLAIMER` |

### 2.3 Validation, Enhancement, Database, APIs & Integrations
- **Request & Quota Layer (`routers/generate.py`, `services/usage_service.py`):** Checks project ownership, executes atomic `SELECT ... FOR UPDATE` on `DailyUsageRecord` (Asia/Kolkata midnight reset; `1` generation/day default, `50` edits/day default), prevents duplicate active jobs via `job_store.enqueue_job_async()`, falls back from Redis queue to FastAPI `BackgroundTasks` when `REDIS_URL` is empty, and supports checkpointed resume (`POST /{project_id}/generate/resume`) without charging a second daily slot.
- **AI Multi-Provider Gateway (`services/ai_service.py`, `budget_controller.py`, `gemini_key_manager.py`, `ollama_provider.py`):**
  - Central routing via `AIService.generate_json()` / `generate_text()` with DB `SystemSetting.provider_configs` runtime override (`5s` cache TTL), semantic cache (`_SEMANTIC_CACHE`, `300s` TTL, tenant-isolated by `user_id:project_id`), `OllamaProvider` HTTP (`localhost:11434`, `qwen2.5-coder:7b`), and `GeminiProvider` failover with daily quota detection (`_is_daily_quota_exhausted`), per-generation cap (`3` calls), per-user daily cap (`25` calls), token budgets, and `AiFailoverEvent` + `ApiTelemetryLog` recording.
- **Export Pipeline (`services/export_service.py`):** Converts project pages into a downloadable ZIP containing `style.css`, `{slug}.html`, `index.html` (meta-refresh redirect), `sitemap.xml`, `robots.txt`, `404.html`, and `README.txt`.
- **Dashboard & User Workflow (`frontend/src/`):**
  - Entry flows: `projects/new/page.tsx` supports both brief-first (`/brief` → `/plan`) and prompt-first autonomous generation (`POST /generate` → `/plan?job_id=...`).
  - Live telemetry: `AgentActivityCard.tsx` mirrors backend canonical status rules (`IDLE`, `WAITING`, `RUNNING`, `COMPLETED`, `FAILED`, `SKIPPED`) and failure diagnostics.
  - Editing & Preview: `editor/page.tsx` + `AiChatEditor.tsx` + `WebsitePreview.tsx` (`<iframe sandbox="allow-scripts" srcDoc={...}>`).
  - Admin Console: `admin/page.tsx` + `ai-infrastructure` views monitor 14-day timeseries, telemetry, provider configs, knowledge RAG ingestion, and support tickets.

---

## 3. Problems Identified (Technical Debt, Bugs, Bottlenecks, Visual & UX Gaps)

### 3.1 Architecture & Codebase Technical Debt
1. **Oversized Monolithic Modules:** `builder_agent.py` (`2,006` lines / `105 KB`), `orchestrator.py` (`1,089` lines / `52.5 KB`), and `ai_service.py` (`1,298` lines / `52.4 KB`) mix prompt templates, regex sanitizers, CSS tokens, HTML repair, DB telemetry writes, and state orchestration in single files, raising merge conflicts and regression risk during WebsiteForge 2.0 work.
2. **Duplicate Google AI SDK Dependencies:** `backend/requirements.txt` pins both the new `google-genai==3.6.1` (used by `GeminiProvider`) and legacy `google-generativeai==0.8.3` + `google-ai-generativelanguage==0.6.10`, increasing container weight and dependency drift risk.
3. **Dead / Stale Code Artifacts:** Both `backend/app/agents/design_intelligence.py` (`line 11`) and `backend/app/agents/builder_agent.py` (`line 14`) retain unused `from urllib.parse import quote_plus` imports; `backend/app/agents/builder_agent.py` also duplicates the `if fallback_reason` check at lines `792–796`.
4. **Routing Default Asymmetry:** In `ai_service.py`, `DEFAULT_TASK_ROUTING` assigns `gemini` to `10` of `11` tasks (only `quality_analysis` defaults to `ollama`), whereas `config.py` sets `AI_DEFAULT_PROVIDER="ollama"` and `AI_FALLBACK_PROVIDER="gemini"`. Because `_resolve_provider_order()` prioritizes `routing.get(effective_task)` before `default_provider`, fresh deployments without DB `SystemSetting.provider_configs` overrides attempt Gemini first on every generation call and incur cooldown/quota delays before failing over to Ollama.
5. **Process-Local Runtime State:** `_SEMANTIC_CACHE` (`ai_service.py`) and `_generation_semaphore` (`orchestrator.py`) are stored in-memory per Python process, meaning multi-worker Uvicorn or separate Redis background workers will neither share concurrency limits nor share cached responses.

### 3.2 Performance Bottlenecks
6. **Sequential Page Generation on Local LLM:** `builder_agent.py` builds the shared CSS and then generates each planned page sequentially inside `node_build`, with `1–2` attempts per page (`timeout_seconds=105.0` per HTML attempt + `45.0` CSS + Playwright + optional retries). According to `WEBSITEFORGE_VISUAL_GENERATION_REPORT.md`, 4–6 page local Ollama `qwen2.5-coder:7b` builds take **`514.48s`–`873.52s` (`8.5`–`14.5 minutes`)**, creating high latency and browser polling duration.

### 3.3 Generated Website Visual Quality Weaknesses (Verified via `visual_after/saas/home_desktop.png`)
Inspecting the actual rendered desktop screenshot of a generated SaaS output (`PulseGrid Cloud`) reveals concrete visual and content weaknesses despite passing `0`-error Playwright structural checks:
7. **Missing Header Brand Wordmark:** Top-left navbar shows only the `.brand-dot` SVG emblem without adjacent visible brand text (`PulseGrid Cloud`).
8. **Inverted/Awkward Hero Visual Flow:** `.hero-visual` renders in the left column while the `<h1>` headline and CTAs render on the right with imbalanced whitespace below CTA buttons.
9. **Generic Placeholder Card Copy & Empty Media Boxes:** Cards in the **Key Features** section render generic literals (`"Feature 1"`, `"Feature 1 Description"`, `"Item 1 / Item 2 / Item 3"`), nearly empty dark-purple `.card-media` containers with only a small top-left pill badge, and `"John Doe, CEO, XYZ Corp"` placeholder testimonials.
10. **Collapsed Single-Column Footer & Raw GEO Appendix:** Footer links (`Products / Resources / Status`) collapse into a centered single narrow stack with excess dark margin padding, and the appended `"Home Guide — PulseGrid Cloud"` GEO block reads mechanically (`Flexible Pricing Tiers` raw line) rather than integrated editorial design.
11. **Zero Curated Photographic / Component Library:** Visual richness relies solely on procedural SVG strings (`_upgrade_visual_media`) and a single monolithic `style.css` string rather than composable section primitives, crisp icon sets, or responsive Bento/grid tokens.

### 3.4 Frontend & Dashboard UX Issues
12. **Tightly Coupled Preview (`WebsitePreview.tsx`):** Preview renders purely by injecting `<style>${cssContent}</style>` into `<iframe srcDoc={...} sandbox="allow-scripts">`. Multi-file assets, relative JS modules, or React/Next.js bundles cannot preview inside this component.
13. **Legacy Hardcoded Fallback Slugs (`editor/page.tsx:32`):** `WebsiteEditorPage` retains a hardcoded `PAGE_SLUGS = ['home', 'about', 'services', 'contact', 'faq']` fallback instead of consistently driving navigation strictly from project plan/pages state.
14. **Edit vs. Plan Workflow Isolation:** `AiChatEditor` (`components/editor/AiChatEditor.tsx`) triggers synchronous `POST /ai-edit` with `activeSlug` only, whereas full multi-page generation runs asynchronously via `job_store` + SSE on `/plan`. There is no unified multi-file Workspace / File Tree / Code Inspector UI for WebsiteForge 2.0.

### 3.5 HTML/CSS/JS vs. React/Next.js Support Gap Assessment (Audit Req #10)
Partial forward hooks already exist:
- `ai_service.py` line `55` defines `"react_nextjs_generation": "gemini"` in `DEFAULT_TASK_ROUTING` and `"builder_react": "react_nextjs_generation"` in `OPERATION_TO_TASK`.
- `builder_agent.py` line `39` already allows `.tsx`, `.ts`, `.js`, `.json` in `ALLOWED_GENERATED_EXTS`.
- `models/agentic.py` (`AgentExecution.file_manifest`, added in migration `0007`) already has a JSON manifest column.

**However, end-to-end React/Next.js generation is blocked by four structural couplings:**
1. **Persistence Model (`models/page.py`):** `Page` and `PageVersion` only store two flat strings (`html_content`, `css_content`) — there is no normalized multi-file project workspace or virtual filesystem table (`ProjectFile` / typed `file_manifest` artifact tree with `src/app/page.tsx`, `src/components/...`, `package.json`, `tailwind.config.ts`).
2. **Builder & Editing Agents:** `WebsiteBuilderAgent` and `WebsiteEditingAgent` assume every artifact is a standalone `<!DOCTYPE html>` page validated by `validate_generated_html()` + a single `design-system.css`.
3. **Preview & Playwright QA:** `WebsitePreview.tsx` (`srcDoc` iframe) and `QualityTestingAgent` (`page.set_content()`) only evaluate standalone HTML documents, not compiled/transpiled Next.js/React bundles or in-browser Vite/Sandpack/WebContainer runtimes.
4. **Export Pipeline (`services/export_service.py`):** Hardcodes flat HTML rewriting (`_rewrite_offline_links()` changing `/slug` to `slug.html` + `index.html` meta-refresh) rather than emitting either a clean static `html-css-js` site (`index.html` directly, modular `assets/css/`, `assets/js/`) OR a buildable Next.js App Router repository (`package.json`, `next.config.*`, `tsconfig.json`, `src/app/**`, `src/components/**`, `README.md`).

---

## 4. Recommended Architecture Improvements

1. **Introduce a Dual-Target `OutputTarget` Contract (`html_css_js` | `nextjs_react`):**
   - Keep `html_css_js` as an upgraded, modular multi-file static target (`index.html` at root instead of meta-refresh redirect, `css/tokens.css`, `css/components.css`, `js/main.js`, per-page HTML).
   - Add a `nextjs_react` builder strategy generating a complete App Router project (`package.json`, `tailwind.config.*`, `src/app/layout.tsx`, `src/app/**/page.tsx`, reusable `src/components/*.tsx`) stored as a versioned multi-file artifact manifest (`ProjectFile` or `AgentExecution.file_manifest` + `PageVersion` snapshots).
2. **Decompose Monolithic Agents (`builder_agent.py`, `orchestrator.py`, `ai_service.py`):**
   - Split `builder_agent.py` (`2,006` lines) into focused modules: `design_tokens.py`, `section_primitives.py`, `html_builder.py`, `nextjs_builder.py`, `html_sanitizer.py`, and `repair_engine.py`.
   - Split `ai_service.py` into `provider_registry.py`, `routing_policy.py`, and `telemetry_recorder.py`.
   - Remove legacy `google-generativeai` from `requirements.txt` and unused `quote_plus` imports.
3. **Eliminate Placeholder Content & Upgrade Visual Generation:**
   - Replace literal placeholder blocks (`Feature 1`, `Item 1/2/3`, `John Doe`) with strict schema-enforced domain copy validators inside `validate_generated_html()` / `repair_engine.py` before Playwright even runs.
   - Fix `.hero-grid` visual/copy column ordering, render explicit brand wordmarks alongside logo icons in headers, enforce horizontal multi-column `.footer-grid` layout, and convert GEO blocks from plain summary boxes into styled accordion/FAQ/editorial blocks.
4. **Upgrade Preview & Editing Workspace (UI/UX):**
   - Keep the fast `srcDoc` iframe for `html_css_js`, add a multi-file file tree + Monaco/code viewer tab in the editor, and support React/Next.js live preview (via in-browser bundler/Sandpack or server-side preview sandbox) cleanly behind an adapter interface.
5. **Fix Config Alignment & Concurrency Scaling:**
   - Align `DEFAULT_TASK_ROUTING` with `AI_DEFAULT_PROVIDER` (defaulting generation tasks to `ollama` unless Gemini is intentionally configured as primary in Admin settings).
   - Move `_SEMANTIC_CACHE` and generation concurrency locks behind Redis when `REDIS_URL` is configured, while keeping in-memory local fallbacks.

---

## 5. Proposed WebsiteForge 2.0 Development Phases

| Phase | Owner Focus | Core Deliverables | Exit Criteria |
|---|---|---|---|
| **Phase 1: Backend Modularization & Hygiene** | **Claude** (Backend) + **ChatGPT** (Arch) | Extract `builder_agent.py` submodules (`sanitizer`, `repair`, `design_tokens`, `html_builder`); align `DEFAULT_TASK_ROUTING` with `AI_DEFAULT_PROVIDER`; prune `google-generativeai` & dead imports; add strict anti-placeholder validation (`Feature 1`, `John Doe`, empty `.card-media`) | All existing backend tests + regression suite green; `builder_agent.py` reduced cleanly into single-purpose modules |
| **Phase 2: Visual Quality & HTML/CSS/JS 2.0 Engine** | **Gemini** (UI/UX) + **Claude** (Backend) | Fix hero column alignment, brand wordmarks, horizontal multi-column footers, integrated FAQ/GEO blocks, clean modular `assets/css` + `assets/js` + real root `index.html` export, and curated SVG/icon/component patterns | Regenerate all 5 categories (`Business`, `SaaS`, `E-commerce`, `Restaurant`, `Portfolio`) with zero placeholder text and verified Playwright desktop/tablet/mobile screenshots |
| **Phase 3: Multi-File Manifest & Dual-Target (`html_css_js` + `nextjs_react`)** | **ChatGPT** (Contracts) + **Claude** (Agents/DB) | Formalize multi-file manifest storage (leveraging `file_manifest` / `ProjectFile` migration), implement `NextJsBuilderStrategy` generating App Router TSX/Tailwind projects, static TypeScript/lint validation, and `ExportService` target branching | Both `html_css_js` and `nextjs_react` exports produce valid, runnable, non-broken archives; Next.js export passes `tsc`/`next build` check |
| **Phase 4: WebsiteForge 2.0 Studio & Preview UI/UX** | **Gemini** (Frontend) | Add target selector (`HTML/CSS/JS` vs `Next.js + React`) in `/projects/new`, live File Explorer + Code Viewer in `/projects/[id]/editor`, React preview adapter alongside `WebsitePreview.tsx`, remove legacy `PAGE_SLUGS` fallback, and polish dashboard/agent activity UX | Full frontend `npm run build` + `tsc` + Playwright E2E flow covering both output modes |
| **Phase 5: Performance, Caching & Verification** | **All Team** | Optional bounded parallel page generation where provider concurrency allows, Redis-backed semantic cache/locks when `REDIS_URL` present, Playwright QA for React builds, and full E2E verification benchmark | Updated benchmark comparing generation latency, visual scores, SEO/GEO parity, and zero regressions across legacy flows |

---

## 6. Features That Must Not Be Broken

Every WebsiteForge 2.0 phase must preserve all verified working v1 behaviors:
1. **Multi-Stage LangGraph Pipeline & Bounded Self-Repair:** `plan → build → test ↔ fix` (`max_test_retries = 2`) with checkpointed resume (`POST /{project_id}/generate/resume`) and cancellation (`job_store.is_cancelled_async()`).
2. **Post-SEO Playwright Regression Guard:** Automatic rollback (`orchestrator.py`) if SEO/GEO markup injection degrades browser checks.
3. **Canonical Agent Activity Statuses & Diagnostics:** Real execution tracking (`IDLE`, `WAITING`, `RUNNING`, `COMPLETED`, `FAILED`, `SKIPPED`), SSE streaming (`/agent-executions/stream`), concrete Playwright failure messages, and retry behavior preserving prior step logs.
4. **Conversational Editing & Version Snapshots:** `POST /projects/{id}/ai-edit` with `WebsiteMemory`, `PageVersion` auto-snapshots, `/ai-edit/undo`, and separate edit allowance from daily new-website generation slots.
5. **Atomic Quota & Multi-Provider Controls:** `UsageLimitService` (`SELECT ... FOR UPDATE`, 00:00 IST reset), `BudgetController` token/monetary/call caps, `GeminiKeyManager` AES-256-GCM encrypted key rotation + cooldowns, and sanitized telemetry (`_scrub_error()`).
6. **Multi-Category Domain Logic & E-Commerce Cart:** Support for `Business`, `SaaS`, `E-commerce` (`localStorage('wf_cart')` + `/cart`, `/checkout`), `Restaurant`, and `Portfolio` with contrast clamping and RFC-3986 inline SVGs.
7. **Admin Console, RBAC & Knowledge RAG:** Strict `owner_id` project isolation, admin telemetry/AI-infrastructure endpoints, and `SharedKnowledgeRAGService` document ingestion.

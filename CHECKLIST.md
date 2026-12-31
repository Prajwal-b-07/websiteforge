# WebsiteForge — Implementation Checklist

> Tracks all PDR (Project Design Report) requirements. `[x]` indicates implemented in code; `[ ]` indicates pending or not yet executed locally.

---

## Module 1: Brief Analyzer

- [x] Natural language input interface (free-text textarea)
- [x] Structured form input (7 fields: business name, niche, target audience, location, services, brand tone, goals)
- [x] LLM extraction to Pydantic `BusinessBrief` schema via Gemini
- [x] Follow-up questions generated for missing or ambiguous fields
- [x] Schema validation with Pydantic v2 (type coercion + error messages)
- [x] Retry on malformed JSON response from LLM (up to 3 attempts)

---

## Module 2: Content Planner

- [x] Business profile → sitemap generation
- [x] 5 required pages: Home, About, Services, Contact, FAQ
- [x] Page titles, ordered sections, and heading hierarchy per page
- [x] Primary user questions per page (for GEO answer-first strategy)
- [x] FAQ Q&A pairs generated per service
- [x] Keyword themes per page
- [x] Answer-first content strategy enforced in prompts

---

## Module 3: Website Composer

- [x] Responsive multi-page static website (HTML + CSS)
- [x] Hero section with headline and CTA
- [x] Navigation bar with internal links to all pages
- [x] Services grid (card layout)
- [x] About section
- [x] Testimonial section
- [x] FAQ accordion (`<details>`/`<summary>`)
- [x] Contact section with address / phone / email
- [x] Footer with copyright
- [x] Exactly one `<h1>` per page (enforced by templates + SEO Engine check)
- [x] Proper heading hierarchy (h1 → h2 → h3, no skips)
- [x] Semantic HTML5 elements (`<header>`, `<main>`, `<section>`, `<article>`, `<footer>`, `<nav>`)
- [x] Responsive layouts (CSS Grid / Flexbox + viewport meta)
- [x] Descriptive `alt` text on informative `<img>` elements
- [x] Internal page navigation (links between all 5 pages, rewritten to relative `.html` on ZIP export)
- [x] SEO `<meta>` tags (title, description, keywords)
- [x] JSON-LD `LocalBusiness` structured data (`<script type="application/ld+json">`)
- [x] Desktop / mobile preview toggle in UI
- [x] Page HTML/section editing
- [x] Metadata editing (meta title, meta description)

---

## Module 4: SEO Engine (8 Rules)

- [x] `TITLE_LENGTH` — title 20–65 chars (severity: Medium, weight: 2)
- [x] `META_DESC` — description 70–160 chars (severity: Medium, weight: 2)
- [x] `H1_COUNT` — exactly one `<h1>` (severity: High, weight: 3)
- [x] `HEADING_SKIP` — no skipped heading levels (severity: Medium, weight: 2)
- [x] `IMG_ALT` — all informative images have non-empty `alt` (severity: High, weight: 3)
- [x] `SCHEMA_MISSING` — valid JSON-LD with `@context` present (severity: Medium, weight: 2)
- [x] `INTERNAL_LINKS` — ≥ 2 internal links (severity: Low, weight: 1)
- [x] `VIEWPORT` — viewport meta tag present (severity: High, weight: 3)
- [x] Rule ID displayed in UI
- [x] Issue description displayed
- [x] Severity level displayed (High / Medium / Low)
- [x] "Why it matters" rationale displayed
- [x] Recommended fix displayed
- [x] Each rule implemented as an independent testable function using `PageAudit(HTMLParser)`

---

## Module 5: GEO Engine (6 Rules)

- [x] `ANSWER_FIRST` — primary question addressed in first 2 sentences (AI-assisted suggestion, severity: Low, weight: 1)
- [x] `ENTITY_CLARITY` — business name, location, services on Home/About pages (rule-based, severity: Medium, weight: 2)
- [x] `CONSISTENCY` — name/address/phone consistent between content and JSON-LD (rule-based, severity: Medium, weight: 2)
- [x] `FAQ_COVERAGE` — ≥ 1 Q&A per core service on FAQ/Services pages (rule-based, severity: Medium, weight: 2)
- [x] `SOURCE_CUES` — flags potentially unsourced numeric/date claims (AI-assisted suggestion, severity: Low, weight: 1)
- [x] `STRUCTURE` — ≥ 2 descriptive multi-word headings and list elements (`<ul>`/`<ol>`) present (rule-based, severity: Low, weight: 1)
- [x] AI suggestions explicitly labelled as "AI Suggestion" / `[AI-assisted Suggestion]`
- [x] No AI citation guarantees made anywhere in UI or docs

---

## Module 6: Quality Dashboard

- [x] Live website preview
- [x] SEO readiness score (0–100, weighted formula)
- [x] GEO readiness score (0–100, weighted formula)
- [x] Content quality score (0–100)
- [x] Total issues count
- [x] Issue breakdown: High / Medium / Low priority counts
- [x] Full SEO analysis report (per-rule results)
- [x] Full GEO analysis report (per-rule results)
- [x] Prioritised recommendations list
- [x] Scoring formula implemented: `Score = 100 × Σ(weight × pass) / Σ(applicable weights)` (`High=3, Medium=2, Low=1`)
- [x] Accept button per recommendation
- [x] Reject button per recommendation
- [x] Fix applied **only** after user clicks Accept (no auto-apply)
- [x] Disclaimer text displayed prominently on dashboard: *"Scores represent compliance with documented SEO and GEO rules. They do not predict search rankings or guarantee AI citations."*

---

## User Account & Project Management

- [x] User registration (email + password + full name)
- [x] Login / logout (JWT bearer tokens)
- [x] Account settings: update profile (`PUT /auth/me`), change password (`POST /auth/change-password`), delete account (`DELETE /auth/me`)
- [x] Password hashing (bcrypt via passlib)
- [x] Project creation, listing, update, and deletion
- [x] Explicit website publish workflow (`POST /projects/{project_id}/publish`)
- [x] Project audit history timeline (`GET /projects/{project_id}/audit`)
- [x] Save business briefs (linked to project)
- [x] Save generated pages (linked to project)
- [x] Analysis report history (per project)
- [x] Page version history (per page)
- [x] Compare two versions (diff view)
- [x] Restore a previous version
- [x] New version created on save / restore / approved fix (when a page modification is applied)

---

## Database

- [x] Initial Alembic migration (`backend/alembic/versions/0001_initial_schema.py`)
- [x] Admin & telemetry Alembic migration (`backend/alembic/versions/0002_admin_control_panel.py`)
- [x] `users` table (with `role`, lockout tracking, `last_login_at`, `preferences`)
- [x] `projects` table (with `is_archived`)
- [x] `business_briefs` table
- [x] `pages` table
- [x] `analysis_reports` table
- [x] `issues` table
- [x] `page_versions` table
- [x] `audit_history` table
- [x] `password_reset_tokens`, `api_telemetry_logs`, `themes`, `system_settings`, `admin_activity_logs`, `support_tickets` tables

---

## API Endpoints

- [x] `GET /health`
- [x] `POST /auth/register`
- [x] `POST /auth/login`
- [x] `GET /auth/me`
- [x] `PUT /auth/me`
- [x] `POST /auth/change-password`
- [x] `DELETE /auth/me`
- [x] `POST /auth/logout`
- [x] `POST /projects`
- [x] `GET /projects`
- [x] `GET /projects/{project_id}`
- [x] `PUT /projects/{project_id}`
- [x] `DELETE /projects/{project_id}`
- [x] `POST /projects/{project_id}/publish`
- [x] `GET /projects/{project_id}/audit`
- [x] `GET /projects/{project_id}/brief`
- [x] `POST /projects/{project_id}/brief` (and `/brief/analyze`)
- [x] `GET /projects/{project_id}/content/plan`
- [x] `POST /projects/{project_id}/plan` (and `/content/generate-plan`)
- [x] `POST /projects/{project_id}/generate`
- [x] `GET /jobs/{job_id}` & `GET /projects/{project_id}/jobs/{job_id}`
- [x] `GET /projects/{project_id}/pages`
- [x] `GET /projects/{project_id}/pages/{slug}`
- [x] `PUT /projects/{project_id}/pages/{slug}`
- [x] `GET /projects/{project_id}/pages/{slug}/versions`
- [x] `GET /projects/{project_id}/pages/{slug}/versions/compare`
- [x] `POST /projects/{project_id}/pages/{slug}/versions/{version_id}/restore`
- [x] `POST /projects/{project_id}/analyze` & `POST /projects/{project_id}/analysis/{report_type}`
- [x] `GET /projects/{project_id}/reports` & `GET /projects/{project_id}/analysis/{report_type}`
- [x] `GET /projects/{project_id}/issues`
- [x] `POST /issues/{issue_id}/approve`
- [x] `POST /issues/{issue_id}/reject`
- [x] `GET /projects/{project_id}/export`
- [x] `POST /auth/admin/login` & `POST /auth/admin/logout`
- [x] `POST /auth/forgot-password` & `POST /auth/reset-password`
- [x] `PUT /auth/preferences`
- [x] `GET /themes`, `POST /support`, `GET /support`
- [x] `/admin/*` endpoints (`stats`, `users`, `websites`, `ai-monitoring`, `seo-geo-monitoring`, `themes`, `settings`, `system-health`, `audit-logs`, `support`)

---

## Admin Control Panel & Neon UI

- [x] Dedicated Admin Login (`/admin/login`) with RBAC (`ADMIN` vs `USER`) and login lockout protection (5 attempts / 15 min)
- [x] CLI admin bootstrap script (`backend/scripts/create_admin.py`) — no hardcoded admin credentials in frontend
- [x] Admin Dashboard (`/admin`), User Management (`/admin/users`) with self/last-admin protection, Website Management (`/admin/websites`)
- [x] AI Telemetry (`/admin/ai-monitoring`), SEO/GEO Monitoring (`/admin/seo-geo`), Theme Studio (`/admin/themes`), Settings (`/admin/settings`), Audit Logs (`/admin/audit-logs`), Support (`/admin/support`)
- [x] Futuristic 3D Neon dark theme (`Space Grotesk`, `Inter`, `JetBrains Mono`), Three.js 3D scenes with WebGL & `prefers-reduced-motion` fallbacks, and live Theme Customizer
- [x] Support ticket submission (`/support`) and Password Reset flow (`/forgot-password`, `/reset-password`)

---

## Security

- [x] All API keys stored in environment variables (`.env`)
- [x] No API keys exposed to the frontend at any point
- [x] Passwords hashed with bcrypt before storage
- [x] User permission validation on every project/page/issue endpoint
- [x] HTML input escaping to prevent XSS
- [x] Prompt injection protection (input sanitisation & delimiting before LLM calls)
- [x] LLM response validated against Pydantic schema
- [x] Retry with error feedback on malformed JSON from LLM
- [x] Graceful API failure handling (timeout, quota errors surfaced to user)
- [x] No recommendations auto-applied without explicit user approval

---

## Testing & Verification Status

> [!NOTE]
> **Verification Summary:** Executed `alembic upgrade head` against PostgreSQL, `pytest tests/ -v` (`26 passed` in 13.48s, including 6 admin RBAC/security tests), `scripts/run_evaluation.py` (using deterministic fallback after Gemini free-tier quota returned HTTP 429), live `/auth/admin/login` & `/admin/stats` verification against PostgreSQL, and frontend `npx tsc --noEmit` + `npm run build` (all 28 App Router routes built cleanly).

- [x] All 8 SEO rules covered in `backend/tests/test_seo_engine.py`
- [x] All 6 GEO rules covered in `backend/tests/test_geo_engine.py`
- [x] `backend/tests/fixtures/defective_page.html` — HTML with deliberate SEO/GEO violations
- [x] `backend/tests/fixtures/corrected_page.html` — HTML with all violations fixed
- [x] Auth tests (`backend/tests/test_auth.py`)
- [x] Project CRUD tests (`backend/tests/test_projects.py`)
- [x] Brief analyzer & website composer tests (`test_brief_analyzer.py`, `test_website_composer.py`)
- [x] Version history tests (`backend/tests/test_versions.py`)
- [x] Settings & audit tests (`backend/tests/test_settings_and_audit.py`)
- [x] Export tests (`backend/tests/test_export.py`)
- [x] Admin RBAC, lockout, last-admin protection, telemetry, themes, settings, password reset & support tests (`backend/tests/test_admin_rbac.py`)
- [x] 3-niche sample briefs (`examples/sample_briefs.json`) & evaluation worksheet (`examples/evaluation_worksheet.md`) + runner (`backend/scripts/run_evaluation.py`)
- [x] Backend `pytest tests/ -v` executed (`26 passed` in 13.48s)
- [x] Alembic migrations (`0001_initial_schema` & `0002_admin_control_panel`) applied to PostgreSQL (`alembic upgrade head`)
- [x] 3-niche sample sites generated in `examples/generated_samples/` and `examples/evaluation_worksheet.md` populated with measured runs
- [x] Frontend TypeScript check (`npx tsc --noEmit`), light-mode class sweep, and production build (`npm run build` — 28 routes) passed

---

*Last updated: 2024-25 academic year.*

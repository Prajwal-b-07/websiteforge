# WebsiteForge — AI-Driven Website Generation Platform

> **VTU B.E. Computer Science Mini Project** | Academic Year 2024–25

---

## Project Overview

WebsiteForge is an AI-powered web application that takes a plain-language business brief and automatically generates a complete, SEO- and GEO-optimised multi-page website. It demonstrates end-to-end use of large language models (Gemini) in a production-style full-stack architecture, covering natural-language understanding, structured content planning, HTML/CSS generation, rule-based quality analysis, and human-in-the-loop review.

**Objectives**
- Accept a business description via free text or structured form.
- Produce a ready-to-publish 5-page static website with semantic HTML and JSON-LD schema.
- Score the output against 8 SEO rules and 6 GEO (Generative Engine Optimisation) rules.
- Present actionable recommendations that the user must explicitly approve before any change is applied.
- Maintain a full version history so every edit and approved fix is reversible.

---

## Technology Stack

| Layer | Technology | Version |
|---|---|---|
| Frontend framework | Next.js (React) | 14.2.18 (React 18) |
| Language (Frontend) | TypeScript | 5.x |
| Styling | Tailwind CSS | 3.x |
| State management | React Hooks & Context (`useAuth`, `useProject`, `useAnalysis`) | React 18 |
| Forms & Validation | React Hook Form + Zod | 7.x / 3.x |
| Charts & UI | Recharts + Lucide React + Framer Motion | 2.x / 0.400.0 / 11.x |
| HTTP Client | Axios | 1.7.x |
| Backend framework | FastAPI | 0.115.5 |
| ASGI server | Uvicorn | 0.32.1 |
| ORM | SQLAlchemy (async) | 2.0.36 |
| Database driver | asyncpg | 0.30.0 |
| Migrations | Alembic | 1.14.0 |
| Database | PostgreSQL | 15 |
| AI / LLM | Google Gemini API (`gemini-1.5-flash`) | `google-generativeai` 0.8.3 |
| Auth | python-jose + passlib/bcrypt | 3.3.0 / 1.7.4 |
| Templating | Jinja2 | 3.1.4 |
| HTML parsing | Python standard library (`html.parser.HTMLParser`) | Python 3.10+ |
| Testing | pytest + pytest-asyncio + httpx | 8.3.4 / 0.24.0 / 0.28.0 |
| Containerisation | Docker + Docker Compose | 24+ / 2.x |

---

## Project Architecture

```mermaid
flowchart TD
    UI["Next.js Frontend\n(Port 3000)"]
    API["FastAPI Backend\n(Port 8000)"]
    DB["PostgreSQL 15\n(Port 5432)"]
    LLM["Gemini API\n(Google Cloud)"]

    UI -->|REST / JSON| API
    API -->|SQLAlchemy async| DB
    API -->|google-generativeai| LLM

    subgraph Modules
        M1["Module 1\nBrief Analyzer"]
        M2["Module 2\nContent Planner"]
        M3["Module 3\nWebsite Composer"]
        M4["Module 4\nSEO Engine"]
        M5["Module 5\nGEO Engine"]
        M6["Module 6\nQuality Dashboard"]
    end

    API --> M1 --> M2 --> M3
    M3 --> M4
    M3 --> M5
    M4 --> M6
    M5 --> M6
```

---

## Module Descriptions

### Module 1 — Brief Analyzer
Accepts a business description either as free-form text or via a 7-field structured form (business name, niche, target audience, location, services, brand tone, goals). Uses Gemini to extract and validate a typed `BusinessBrief` Pydantic schema; asks follow-up questions when mandatory fields are missing.

### Module 2 — Content Planner
Converts the validated brief into a full site map: five required pages (Home, About, Services, Contact, FAQ), each with a title, ordered sections, heading hierarchy, primary user questions, keyword themes, and an answer-first content strategy. FAQ pages include service-specific Q&A pairs.

### Module 3 — Website Composer
Generates a responsive multi-page static website (HTML + CSS) from the content plan using Jinja2 templates. Enforces exactly one `<h1>` per page, correct heading hierarchy, semantic HTML5 elements, descriptive `alt` text, internal navigation, SEO `<meta>` tags, `viewport` meta tag, and JSON-LD `LocalBusiness` structured data. Provides desktop/mobile preview and inline editing for text, metadata, and sections.

### Module 4 — SEO Engine
Runs 8 deterministic rule checks via `PageAudit(HTMLParser)` against the generated HTML (see **SEO Rules Reference**). Returns per-rule results with rule ID, severity, weight, description, "why it matters" rationale, and a recommended fix. All rules are implemented as independent functions testable with HTML fixtures.

### Module 5 — GEO Engine
Applies 6 rules targeting Generative Engine Optimisation (see **GEO Rules Reference**). Both `SEOEngine` and `GEOEngine` implement the common `Analyzer` abstract base class (`app/services/analyzer_base.py`). Rule-based checks are deterministic; AI-assisted checks (`ANSWER_FIRST`, `SOURCE_CUES`) label output clearly as *suggestions*. No citation guarantees are made.

### Module 6 — Quality Dashboard
Aggregates SEO score, GEO score, and content-quality score into a single dashboard. Displays total issues broken down by severity (`high`, `medium`, `low`). Each recommendation includes Accept / Reject buttons; fixes are applied **only** after user approval and recorded as a new page version when a correction is applied. The required disclaimer is shown prominently.

---

## Prerequisites

- **Node.js** 18 or later — [nodejs.org](https://nodejs.org)
- **Python** 3.10 or later
  - **Windows**: `winget install Python.Python.3.11` or `pymanager install 3.11`
  - **macOS/Linux**: `brew install python@3.11` or system package manager
- **PostgreSQL** 15 or later — [postgresql.org](https://www.postgresql.org/download/)
- **Gemini API Key** — obtain a free key at [Google AI Studio](https://aistudio.google.com/app/apikey) (no billing required for Gemini 1.5 Flash at the free tier)
- **Docker & Docker Compose** (optional, for the containerised setup)

---

## Quick Start

### Option A — Docker Compose (recommended)

```bash
# 1. Clone the repository
git clone <repo-url>
cd websiteforge

# 2. Export or configure your Gemini API key
#    Set GEMINI_API_KEY in your shell or a root .env file for docker-compose.yml.

# 3. Start all services
docker compose up --build

# 4. Apply database migrations (first run only)
docker compose exec backend alembic upgrade head
```

### Option B — Manual Setup

#### 1. Database Setup

```sql
-- Connect to PostgreSQL as a superuser, then:
CREATE DATABASE websiteforge;
CREATE USER websiteforge_user WITH PASSWORD 'yourpassword';
GRANT ALL PRIVILEGES ON DATABASE websiteforge TO websiteforge_user;
```

#### 2. Backend Setup

```bash
cd backend
cp .env.example .env
# Edit .env with your DATABASE_URL, SECRET_KEY, and GEMINI_API_KEY

pip install -r requirements.txt
alembic upgrade head
# Optional: create the initial ADMIN user for the Admin Control Panel
python scripts/create_admin.py --email admin@websiteforge.com --password YourStrongPassword --full-name "Platform Admin"
uvicorn app.main:app --reload
```

#### 3. Frontend Setup

```bash
cd frontend
cp .env.local.example .env.local
# Edit .env.local — set NEXT_PUBLIC_API_URL=http://localhost:8000

npm install
npm run dev
```

#### 4. Access the Application

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| Interactive API Docs | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |

---

## API Documentation

### Health

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Service health and version check |

### Authentication (`/auth`)

| Method | Path | Description |
|---|---|---|
| `POST` | `/auth/register` | Create a new user account |
| `POST` | `/auth/login` | Obtain a JWT access token |
| `GET` | `/auth/me` | Retrieve the currently authenticated user |
| `PUT` | `/auth/me` | Update current user profile (`full_name`, `email`) |
| `POST` | `/auth/change-password` | Verify current password and set a new password |
| `DELETE` | `/auth/me` | Delete the current user account (`204 No Content`) |
| `POST` | `/auth/logout` | Log out the current session |
| `POST` | `/auth/admin/login` | Admin-only login (enforces `ADMIN` role and lockout protection) |
| `POST` | `/auth/admin/logout` | Admin logout (recorded in admin audit log) |
| `POST` | `/auth/forgot-password` | Request a password reset token |
| `POST` | `/auth/reset-password` | Reset password using a valid token |
| `PUT` | `/auth/preferences` | Persist UI theme and glow preferences |

### Projects (`/projects`)

| Method | Path | Description |
|---|---|---|
| `POST` | `/projects` | Create a new project |
| `GET` | `/projects` | List all projects for the current user |
| `GET` | `/projects/{project_id}` | Get project details |
| `PUT` | `/projects/{project_id}` | Update project metadata |
| `DELETE` | `/projects/{project_id}` | Delete a project |
| `POST` | `/projects/{project_id}/publish` | Explicitly publish a project (requires ≥ 1 page; logs audit entry) |
| `GET` | `/projects/{project_id}/audit` | Retrieve project audit history ordered newest first |

### Brief & Content Planning (`/projects`)

| Method | Path | Description |
|---|---|---|
| `GET` | `/projects/{project_id}/brief` | Retrieve the saved business brief |
| `POST` | `/projects/{project_id}/brief` | Analyze and save a business brief (alias: `/projects/{project_id}/brief/analyze`) |
| `GET` | `/projects/{project_id}/content/plan` | Retrieve the saved content plan |
| `POST` | `/projects/{project_id}/plan` | Generate the content plan from the brief (alias: `/projects/{project_id}/content/generate-plan`) |

### Website Generation & Background Jobs

| Method | Path | Description |
|---|---|---|
| `POST` | `/projects/{project_id}/generate` | Start generating the 5-page website from the brief/plan |
| `GET` | `/jobs/{job_id}` | Poll background job status by job ID |
| `GET` | `/projects/{project_id}/jobs/{job_id}` | Poll background job status scoped to a project |

### Pages & Version History (`/projects`)

| Method | Path | Description |
|---|---|---|
| `GET` | `/projects/{project_id}/pages` | List all generated pages for a project |
| `GET` | `/projects/{project_id}/pages/{slug}` | Retrieve a single page by slug |
| `PUT` | `/projects/{project_id}/pages/{slug}` | Save edits to a page (creates a new version) |
| `GET` | `/projects/{project_id}/pages/{slug}/versions` | List all saved versions of a page |
| `GET` | `/projects/{project_id}/pages/{slug}/versions/compare` | Compare two versions of a page (`v1`, `v2` query params) |
| `POST` | `/projects/{project_id}/pages/{slug}/versions/{version_id}/restore` | Restore a previous version (creates a new version) |

### Analysis & Issues

| Method | Path | Description |
|---|---|---|
| `POST` | `/projects/{project_id}/analyze` | Run combined SEO + GEO + quality analysis |
| `POST` | `/projects/{project_id}/analysis/{report_type}` | Run a specific analysis (`seo`, `geo`, or `quality`) |
| `GET` | `/projects/{project_id}/reports` | List past analysis reports (alias: `/projects/{project_id}/analysis`) |
| `GET` | `/projects/{project_id}/analysis/{report_type}` | Get latest analysis report of a given type |
| `GET` | `/projects/{project_id}/issues` | List analysis issues for a project |
| `POST` | `/issues/{issue_id}/approve` | Approve a recommended fix (applies correction if available) |
| `POST` | `/issues/{issue_id}/reject` | Reject a recommended fix |

### Export

| Method | Path | Description |
|---|---|---|
| `GET` | `/projects/{project_id}/export` | Download the generated static website as a ZIP archive |

### Themes & Support

| Method | Path | Description |
|---|---|---|
| `GET` | `/themes` | List active Neon/Midnight UI theme presets |
| `POST` | `/support` | Submit a support ticket (authenticated user) |
| `GET` | `/support` | List support tickets for the current user |

### Admin Control Panel (`/admin`, requires `ADMIN` role)

| Method | Path | Description |
|---|---|---|
| `GET` | `/admin/stats` | Platform-wide analytics, trends, and activity from PostgreSQL |
| `GET` / `PATCH` / `DELETE` | `/admin/users` | User management (filter, activate/deactivate, role assignment with last-admin protection) |
| `GET` / `PATCH` / `DELETE` | `/admin/websites` | Platform-wide website management, preview, archive, and deletion |
| `GET` | `/admin/ai-monitoring` | Gemini API telemetry, token usage, latency, and error logs |
| `GET` | `/admin/seo-geo-monitoring` | Platform-wide SEO/GEO scores and rule failure breakdown |
| `GET` / `POST` / `PATCH` | `/admin/themes` | Manage UI theme presets |
| `GET` / `PUT` | `/admin/settings` | Manage platform settings (registration toggle, project limits) |
| `GET` | `/admin/system-health` | Live database and API health diagnostics |
| `GET` | `/admin/audit-logs` | Admin action audit trail |
| `GET` / `PATCH` | `/admin/support` | View and resolve user support tickets |

---

## Running Tests & Evaluation

```bash
cd backend
pytest tests/ -v
```

To run only SEO or GEO rule tests:

```bash
pytest tests/test_seo_engine.py -v
pytest tests/test_geo_engine.py -v
```

To run the 3-niche evaluation (`bakery`, `tutoring`, `clinic`) and populate `examples/evaluation_worksheet.md`:

```bash
cd backend
python scripts/run_evaluation.py
```

---

## Project Structure

```
websiteforge/
├── README.md
├── CHECKLIST.md
├── docker-compose.yml
│
├── examples/
│   ├── sample_briefs.json           # 3-niche sample briefs (bakery, tutoring, clinic)
│   └── evaluation_worksheet.md      # Evaluation metrics template & results
│
├── backend/
│   ├── Dockerfile
│   ├── .env.example
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       └── 0001_initial_schema.py
│   ├── scripts/
│   │   └── run_evaluation.py        # 3-niche evaluation runner
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                  # FastAPI app factory, router registration
│   │   ├── config.py                # pydantic-settings BaseSettings
│   │   ├── database.py              # Async SQLAlchemy engine + session
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── user.py
│   │   │   ├── project.py
│   │   │   ├── brief.py
│   │   │   ├── page.py
│   │   │   ├── analysis.py          # AnalysisReport + Issue
│   │   │   ├── version.py           # PageVersion
│   │   │   └── audit.py             # AuditHistory
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── project.py
│   │   │   ├── brief.py
│   │   │   ├── content.py
│   │   │   ├── page.py
│   │   │   └── analysis.py
│   │   ├── routers/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── projects.py
│   │   │   ├── brief.py
│   │   │   ├── content.py
│   │   │   ├── generate.py
│   │   │   ├── jobs.py
│   │   │   ├── pages.py
│   │   │   ├── analysis.py
│   │   │   ├── issues.py
│   │   │   └── export.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── ai_service.py        # Gemini API wrapper + JSON retry/fallback
│   │   │   ├── analyzer_base.py     # Abstract Analyzer ABC + weighted scoring
│   │   │   ├── brief_analyzer.py    # Module 1
│   │   │   ├── content_planner.py   # Module 2
│   │   │   ├── website_composer.py  # Module 3
│   │   │   ├── seo_engine.py        # Module 4 (PageAudit HTMLParser + 8 rules)
│   │   │   ├── geo_engine.py        # Module 5 (6 GEO rules)
│   │   │   ├── export_service.py    # Static ZIP export
│   │   │   └── job_store.py         # In-memory background job tracking
│   │   ├── prompts/
│   │   │   ├── brief_analyzer_v1.txt
│   │   │   ├── content_planner_v1.txt
│   │   │   ├── content_generator_v1.txt
│   │   │   └── geo_analyzer_v1.txt
│   │   ├── templates/
│   │   │   ├── base.html
│   │   │   ├── home.html
│   │   │   ├── about.html
│   │   │   ├── services.html
│   │   │   ├── contact.html
│   │   │   └── faq.html
│   │   └── utils/
│   │       ├── __init__.py
│   │       ├── html_utils.py        # HTML escaping & prompt injection sanitisation
│   │       └── security.py          # JWT helpers, bcrypt password hashing
│   └── tests/
│       ├── __init__.py
│       ├── fixtures/
│       │   ├── defective_page.html  # HTML with deliberate SEO/GEO defects
│       │   └── corrected_page.html  # HTML with all issues fixed
│       ├── test_auth.py
│       ├── test_projects.py
│       ├── test_brief_analyzer.py
│       ├── test_website_composer.py
│       ├── test_seo_engine.py
│       ├── test_geo_engine.py
│       ├── test_versions.py
│       ├── test_export.py
│       └── test_settings_and_audit.py
│
└── frontend/
    ├── Dockerfile
    ├── .env.local.example
    ├── package.json
    ├── postcss.config.js
    ├── tailwind.config.js
    ├── next.config.js
    ├── tsconfig.json
    ├── public/
    │   └── logo.svg
    └── src/
        ├── app/                     # Next.js App Router pages
        │   ├── globals.css
        │   ├── layout.tsx
        │   ├── page.tsx             # Landing page
        │   ├── (auth)/
        │   │   ├── login/page.tsx
        │   │   └── register/page.tsx
        │   └── (dashboard)/
        │       ├── layout.tsx
        │       ├── dashboard/page.tsx
        │       ├── settings/page.tsx
        │       └── projects/
        │           ├── page.tsx     # Project list
        │           ├── new/page.tsx
        │           └── [id]/
        │               ├── page.tsx
        │               ├── brief/page.tsx    # Module 1 UI
        │               ├── plan/page.tsx     # Module 2 UI
        │               ├── editor/page.tsx   # Module 3 UI + version history
        │               ├── seo/page.tsx      # Module 4 UI
        │               ├── geo/page.tsx      # Module 5 UI
        │               └── reports/page.tsx  # Module 6 Quality Dashboard
        ├── components/
        │   ├── analysis/
        │   │   ├── GEOReport.tsx
        │   │   ├── IssueCard.tsx
        │   │   ├── QualityDashboard.tsx
        │   │   ├── SEOReport.tsx
        │   │   └── ScoreGauge.tsx
        │   ├── brief/
        │   │   ├── BriefForm.tsx
        │   │   ├── BriefReview.tsx
        │   │   └── NLPInput.tsx
        │   ├── editor/
        │   │   ├── DeviceToggle.tsx
        │   │   ├── MetadataEditor.tsx
        │   │   ├── PageEditor.tsx
        │   │   └── WebsitePreview.tsx
        │   ├── layout/
        │   │   ├── Header.tsx
        │   │   ├── LandingNav.tsx
        │   │   └── Sidebar.tsx
        │   ├── projects/
        │   │   ├── ProjectCard.tsx
        │   │   └── ProjectList.tsx
        │   └── ui/
        │       ├── Badge.tsx
        │       ├── Button.tsx
        │       ├── Card.tsx
        │       ├── Input.tsx
        │       ├── Modal.tsx
        │       ├── Progress.tsx
        │       ├── Spinner.tsx
        │       └── Toast.tsx
        ├── hooks/
        │   ├── useAnalysis.ts
        │   ├── useAuth.ts
        │   └── useProject.ts
        ├── lib/
        │   ├── api.ts               # Axios API client wrappers
        │   ├── auth.ts              # Token/cookie helpers
        │   └── utils.ts
        └── types/
            └── index.ts             # Shared TypeScript types
```

---

## SEO Rules Reference

Scores are calculated as: **Score = 100 × Σ(weight × pass) / Σ(applicable weights)**

Severity weights: **High = 3**, **Medium = 2**, **Low = 1**.

| Rule ID | Description | Severity | Weight | What is checked |
|---|---|---|---|---|
| `TITLE_LENGTH` | Page `<title>` must be 20–65 characters | Medium | 2 | Characters in `<title>` tag |
| `META_DESC` | `<meta name="description">` must be 70–160 characters | Medium | 2 | `content` attribute length |
| `H1_COUNT` | Exactly one `<h1>` per page | High | 3 | Count of `<h1>` elements |
| `HEADING_SKIP` | No heading levels skipped (e.g. H1 → H3) | Medium | 2 | Heading tag sequence |
| `IMG_ALT` | Every informative `<img>` has non-empty `alt` text | High | 3 | Missing/empty `alt` attrs (marked N/A if no informative images) |
| `SCHEMA_MISSING` | Valid JSON-LD `<script type="application/ld+json">` with `@context` present | Medium | 2 | JSON-LD structured data block |
| `INTERNAL_LINKS` | At least 2 internal links per page | Low | 1 | `<a href>` links starting with `/`, `#`, `.html`, or relative paths |
| `VIEWPORT` | `<meta name="viewport">` tag present | High | 3 | Viewport meta tag presence |

---

## GEO Rules Reference

| Rule ID | Description | Type | Severity | Weight | What is checked |
|---|---|---|---|---|---|
| `ANSWER_FIRST` | Primary question answered in the first 2 sentences | AI-assisted (suggestion) | Low | 1 | Opening 2 sentences against primary question keywords |
| `ENTITY_CLARITY` | Business name, location, and primary services appear on Home/About pages | Rule-based | Medium | 2 | Keyword presence in visible page text |
| `CONSISTENCY` | Business name/address/phone consistent between visible text and JSON-LD | Rule-based | Medium | 2 | Cross-check of body text vs JSON-LD `name` |
| `FAQ_COVERAGE` | At least 1 Q&A per core service on FAQ/Services pages | Rule-based | Medium | 2 | Question count vs service list |
| `SOURCE_CUES` | Flags potentially unsourced numeric or date claims | AI-assisted (suggestion) | Low | 1 | Numeric/date claims without attribution phrases |
| `STRUCTURE` | At least 2 descriptive multi-word headings and list elements (`<ul>`/`<ol>`) present | Rule-based | Low | 1 | Heading word count and list tag presence |

> [!NOTE]
> AI-assisted GEO checks (`ANSWER_FIRST` and `SOURCE_CUES`) return *suggestions* only and are labelled accordingly in the UI.

---

## Scoring Formula

```
Score = 100 × Σ(weight_i × pass_i) / Σ(weight_i)
```

Where:
- `weight_i` is the numeric weight of rule *i* (`High = 3`, `Medium = 2`, `Low = 1`).
- `pass_i` is `1` if the rule passes for the page, `0` otherwise.
- Summation runs over all **applicable** rules (rules marked not applicable for a given page are excluded from both numerator and denominator).

The project-level score is the **mean** of per-page scores. Content Quality Score combines the SEO and GEO scores.

---

## Disclaimer

> **Scores represent compliance with documented SEO and GEO rules. They do not predict search rankings or guarantee AI citations.**

---

## Academic Information

| Field | Detail |
|---|---|
| Institution | Visvesvaraya Technological University (VTU) |
| Degree | B.E. Computer Science and Engineering |
| Project type | Mini Project |
| Academic year | 2024–25 |
| Subject code | *(as assigned by institution)* |

---

*Generated by WebsiteForge project scaffolding.*

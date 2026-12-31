# WebsiteForge — Project Master Plan

> Multi-model AI engineering workspace (`AI_TEAM/`) for coordinating architecture design, implementation, independent code review, and release validation across **WebsiteForge**.

---

## 1. Project Identity & Core Vision
- **Platform:** WebsiteForge — An AI-Powered Multi-Agent Automated Website Generation, Editing, Browser Verification, and SEO/GEO Optimization Platform.
- **Root Directory:** `WebsiteForge/` (`backend/`, `frontend/`, `examples/`, `AI_TEAM/`)
- **Academic & Research Deliverables:**
  - `WebsiteForge_Final_Project_Report.docx` / `.pdf`
  - `WebsiteForge_Mini_Project_Presentation.pptx` / `.pdf`
  - `WebsiteForge_IEEE_Conference_Paper.docx` / `.pdf`

---

## 2. Core Functional Pillars
1. **Natural-Language Brief & Sitemap Planning (`PlanningAgent`):**
   - Infers domain category (`Business`, `SaaS`, `E-Commerce`, `Restaurant`, `Portfolio`), visual tokens, and slug-conflict-free multi-page sitemaps grounded in optional `SharedKnowledgeRAGService` context.
2. **Design-System Synthesis & Page Building (`WebsiteBuilderAgent` + `DesignIntelligence`):**
   - Generates shared responsive `style.css`, semantic HTML5 pages, interactive Chart.js widgets, `wf_cart` storefront state, luminance-clamped colors, and RFC-3986 percent-encoded inline SVG data URIs.
3. **Browser Verification & Bounded Self-Repair (`QualityTestingAgent`):**
   - Evaluates Desktop (`1280×800`), Tablet (`768×1024`), and Mobile (`375×812`) viewports via headless Chromium Playwright, feeding DOM/runtime/layout defects into `node_fix` (strictly capped at `max_test_retries = 2`).
4. **Conversational Delta Editing & Versioning (`WebsiteEditingAgent`):**
   - Applies post-generation natural-language edits (`POST /projects/{id}/ai-edit`) informed by `WebsiteMemory`, capturing automatic `PageVersion` snapshots without consuming daily generation quotas.
5. **Weighted SEO & GEO Auditing (`SeoGeoAgent`):**
   - Evaluates 8 SEO rules and 6 GEO rules (`Score = 100 × Σ(wᵢ·passᵢ) / Σwᵢ`) alongside Schema.org JSON-LD injection and Playwright regression rollback protection.
6. **AI Infrastructure & Quota Control (`AIService`, `OllamaProvider`, `GeminiKeyManager`, `BudgetController`):**
   - Routes generation locally via Ollama (`qwen2.5-coder:7b`) with optional encrypted AES-256-GCM Gemini multi-key failover, daily IST (`Asia/Kolkata`) usage limits, and sanitized error telemetry.

---

## 3. AI_TEAM Collaboration Protocol

| Member | Primary Role | Focus Files |
|---|---|---|
| **Claude** | Backend refactoring, LangGraph state edge cases, security/RBAC hardening | `AI_TEAM/CLAUDE_TASKS.md` |
| **Gemini / Antigravity** | Full-stack feature execution, Playwright UI/visual QA, docs & build verification | `AI_TEAM/GEMINI_TASKS.md` |
| **ChatGPT** | Independent architecture review, benchmark scrutiny, claim verification | `AI_TEAM/CHATGPT_REVIEW.md` |

### Non-Negotiable Engineering Rules
- **Verify against source and live runs:** Never claim tests, routes, or external integrations (e.g., Redis in dev, Google Search Console, live stock APIs) work unless observed and verified.
- **Preserve secrets:** Never commit, read, print, or expose `.env`, `.env.local`, API keys, or JWT secrets.
- **Track every milestone:** Update `AI_TEAM/CHANGELOG.md` whenever backend, frontend, migration, or verification milestones change.

# WebsiteForge — Development Roadmap

---

## Completed Milestones
- [x] **Core Full-Stack Platform:** FastAPI (`16` routers), Next.js `14.2.18` (`29` App Router `page.tsx` routes), PostgreSQL `15` + `7` Alembic migrations (`0001`–`0007`), JWT/bcrypt auth, Admin RBAC, Knowledge Base RAG, and ZIP export.
- [x] **Multi-Provider AI & Budget Controls:** `AIService` routing, `OllamaProvider` (`qwen2.5-coder:7b` local inference), AES-256-GCM `GeminiKeyManager`, `BudgetController`, and sanitized error scrubbing (`_scrub_error`).
- [x] **Generation Visual Quality Overhaul:** Category-specific `DesignIntelligence` blueprints across Business, SaaS, E-Commerce (`wf_cart`), Restaurant, and Portfolio; perceptual luminance contrast guards; RFC-3986 SVG data URI fix; header height and footer landmark normalizers.
- [x] **Playwright Closed-Loop Verification & Bounded Repair:** Headless Chromium DOM probes across Desktop (`1280×800`), Tablet (`768×1024`), and Mobile (`375×812`), capped at `max_test_retries = 2` (`test_retries < 2`).
- [x] **Agent Activity Dashboard Consistency:** Canonical 6-state lifecycle (`IDLE`, `WAITING`, `RUNNING`, `SKIPPED`, `FAILED`, `COMPLETED`), truthful overall terminal aggregation (`FAILED` if any required step failed), SSE streaming + 3s fallback, and history-preserving `/agent-executions/{id}/retry`.
- [x] **5-Category Real Ollama Benchmark & Test Suite:** Validated `Meridian Advisory Group`, `PulseGrid Cloud`, `Vespera Atelier`, `Saffron & Ember Bistro`, and `Kanso Architecture Studio` (`25/25` overflow-free pages across 5 viewports, `0` Playwright issues), plus `78` passing backend `pytest` checks and clean Next.js build.
- [x] **Academic Deliverables:**
  - `WebsiteForge_Final_Project_Report.docx` / `.pdf`
  - `WebsiteForge_Mini_Project_Presentation.pptx` / `.pdf` (`14` slides)
  - `WebsiteForge_IEEE_Conference_Paper.docx` / `.pdf` (`6` pages, `19` verified references)

---

## Next Planned Phases

### Phase A — Production Deployment & Scaling
- [ ] Run dedicated Redis `7+` instance + background worker (`python -m app.worker`) in staging/production (`ENVIRONMENT=production`).
- [ ] Configure multi-worker horizontal scaling and pooled cloud LLM API fallback with billing telemetry monitoring.
- [ ] Add automated database backup/restore verification drills against `DATABASE_BACKUP_AND_RESTORE.md`.

### Phase B — Visual & Asset Intelligence
- [ ] Integrate curated licensed stock photography retrieval (with license attribution checks) alongside inline SVG graphics.
- [ ] Add Playwright screenshot pixel-diff regression checks between `PageVersion` edits.
- [ ] Expand industry-specific component packs beyond the initial 5 categories.

### Phase C — External Search & Collaboration
- [ ] Optional Google Search Console telemetry integration (user-authorized OAuth) separated clearly from internal rule-based compliance scores.
- [ ] Optional external live-URL structural auditing endpoint for already-hosted domains.
- [ ] Multi-user collaborative editing and multilingual site synthesis.

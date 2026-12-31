# Claude Tasks — Architecture, Backend & Reliability Queue

> Ownership queue for architecture hardening, FastAPI/LangGraph backend improvements, and edge-case audits.

---

## Active / Upcoming Tasks
- [ ] **Worker & Queue Hardening (`ENVIRONMENT=production`):** Validate `python -m app.worker` recovery and duplicate-job lock expiry behavior under concurrent `POST /projects/{id}/generate` bursts with live Redis.
- [ ] **Checkpoint Resumption Edge Cases:** Audit `POST /projects/{id}/generate/resume` behavior when partial slugs were persisted before a timeout or Ollama connection drop.
- [ ] **Budget & Key Rotation Concurrency:** Verify atomic token reservation/release inside `BudgetController` and `GeminiKeyManager` under parallel multi-user execution.
- [ ] **Export & Security Regression Audit:** Periodically audit `ExportService` and `admin_knowledge` ingestion sanitization against malformed HTML, SVG `<script>` payloads, and path traversal edge cases.

---

## Completed Reference Items
- [x] Separated canonical execution states (`IDLE`, `WAITING`, `RUNNING`, `SKIPPED`, `FAILED`, `COMPLETED`) and strict terminal execution aggregation.
- [x] Hardened SVG URI encoding (`urllib.parse.quote` RFC-3986) and footer landmark placement outside `</main>`.

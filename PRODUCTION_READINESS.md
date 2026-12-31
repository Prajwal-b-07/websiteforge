# WebsiteForge — Production Readiness Checklist

## Architecture & Reliability
- **Multi-Agent Orchestration:** 5 specialized agents (`planner`, `builder`, `editor`, `seo_geo`, `tester`) coordinated via LangGraph with execution & step persistence (`agent_executions`, `agent_execution_steps`).
- **Gemini Quota & Rate Limits:** Differentiates daily quota exhaustion (`GeminiQuotaExhaustedError`, fails fast without infinite loops) vs transient `429`/`503` (bounded exponential backoff + jitter + `Retry-After` respect). Explicitly records `ai_source` (`gemini` vs `deterministic_fallback`).
- **Redis Integration:**
  - `RateLimitMiddleware` uses atomic Redis `INCR` + `EXPIRE` across workers and **fails closed (`503`)** in `ENVIRONMENT=production` if Redis is unavailable (no silent in-memory fallback).
  - `JobStore` persists job state (`wf:job:{job_id}`), prevents duplicate active project jobs, and queues jobs onto `wf:queue:jobs` for `python -m app.worker`.
- **Database Integrity:** Non-destructive Alembic migrations (`0001`, `0002`, `0003`), atomic daily usage limits (`1` generation/day resetting `12:00 AM Asia/Kolkata`, separate `daily_edit_limit`).

## Security Controls
- JWT authentication (`HS256`) + bcrypt password hashing + SHA-256 password reset tokens.
- Role-based access control (`ADMIN` vs `USER`) with self/last-admin deletion protection and login lockout.
- Project ownership checks on all user/project/page/export/agent endpoints.
- Generated HTML isolated inside `<iframe sandbox="allow-scripts">` (without `allow-same-origin`) and sanitized against `eval()`, `Function()`, inline `on*` handlers, `javascript:` URIs, and `<iframe`/`<object`/`<embed>`.
- Health & readiness endpoints: `GET /health` and `GET /health/ready`.

## Local Blockers Before Cloud Production
1. **Live Redis Server:** Redis must be running (`REDIS_URL` set) when `ENVIRONMENT=production`.
2. **Gemini API Quota:** Ensure a non-exhausted/billed Gemini API key is configured for live LLM generation (otherwise deterministic fallback handles planning/editing).
3. **Production Secrets:** Rotate `SECRET_KEY`, database passwords, and admin credentials before deploying.

# AI Failover Architecture

## Priority & Failover Chain

1. **Eligible Gemini Projects** ordered by `priority ASC` (with optional `load_balance_projects` across equal-priority healthy projects).
2. **Next Eligible Gemini Project** when the active project hits `quota_exhausted`, `rate_limit_rpm`, `rate_limit_tpm`, `auth_error`, `provider_5xx`, `network_error`, or `timeout`.
3. **Ollama Provider** (`qwen2.5-coder:7b`) for compatible coding, editing, SEO, and fallback planning workloads.
4. **Deterministic Local Fallbacks** (category/design heuristics, HTML5/CSS3 templates, targeted patcher, 8-SEO / 6-GEO rules, Playwright QA).

> Note: Groq is not currently implemented and is intentionally omitted until a tested provider module is added.

Every failover and recovery event is persisted to `ai_failover_events` without exposing user prompts, generated HTML, or API keys.

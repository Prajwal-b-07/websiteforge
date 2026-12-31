# Gemini Token Budget Controller

## Budget & Safety Controls

Configured via `ai_budget_configs` (singleton `id=1`) and Admin UI (`/admin/ai-infrastructure` → **Budget Controller**):

- **Daily & Monthly Token Safety Targets** (`daily_token_target`, `monthly_token_target`)
- **Daily & Monthly Monetary Budgets** (`daily_monetary_budget_usd`, `monthly_monetary_budget_usd`, `is_free_tier`)
- **Configurable Thresholds**: `normal_threshold_pct` (50%), `warning_threshold_pct` (75%), `critical_threshold_pct` (90%), and `100%` (Exhausted)
- **Per-Generation & Per-User Caps**: `max_gemini_calls_per_generation` (default `3`), `max_gemini_calls_per_user_daily` (default `25`, tracked atomically in Redis + PostgreSQL)
- **Hard Limit & Emergency Switch**: When `hard_limit_enabled=True` and utilization reaches `100%`, or when `emergency_disable_gemini=True`, new Gemini requests are blocked, a `budget_blocked` failover event is recorded, and compatible tasks route automatically to Ollama.

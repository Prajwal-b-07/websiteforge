# AI Cost Monitoring & Analytics

## Cost Calculation Rules

- **Free-Tier Mode (`is_free_tier=True`)**: Observed token usage is tracked, while billable `estimated_cost_usd` is recorded as `$0.00`.
- **Paid Mode (`is_free_tier=False`)**: Cost is computed from **actual** `prompt_tokens` and `completion_tokens` using the admin-configurable `model_pricing_usd_per_1m` table (no code changes required to update pricing).
- **Unavailable Tokens**: If a provider omits token counts, `estimated_cost_usd` remains `NULL`.

## Analytics & Export
In **Admin → AI Infrastructure → Analytics & Usage**:
- Filter by `Daily`, `Weekly`, or `Monthly`.
- View input vs output token charts, usage by agent, usage by model, Gemini vs Ollama workload distribution, failure rates, and export sanitized CSV reports (`GET /admin/ai-infrastructure/analytics/export`).

# Troubleshooting AI Providers

## 1. Gemini Project Shows `quota_exhausted` or `rate_limited`
- WebsiteForge automatically places that GCP project in shared cooldown and fails over to the next eligible Gemini project or Ollama.
- Once cooldown expires (or after clicking **Reset Cooldown** in **Admin → AI Infrastructure → Failover & Health**), the project is eligible again.

## 2. Gemini Project Shows `auth_error`
- An HTTP `401`/`403` invalidates the key until replaced or re-tested.
- Add a valid key in **Admin → AI Infrastructure → Gemini Key Manager** and click **Test**.

## 3. Budget Controller Blocks Gemini (`budget_blocked`)
- Check **Admin → AI Infrastructure → Budget Controller** for `daily_token_target`, `monthly_token_target`, `hard_limit_enabled`, or `emergency_disable_gemini`.
- While blocked, compatible tasks automatically route to Ollama so generation continues.

## 4. Ollama Offline or Slow Cold Start
- Verify `curl http://localhost:11434/api/tags` and `ollama pull qwen2.5-coder:7b`.
- Keep `OLLAMA_TIMEOUT=180` for initial 7B model loading.

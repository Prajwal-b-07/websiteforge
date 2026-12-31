# Token Tracking Architecture

## Actual vs Unavailable Metadata

Every AI request logs to `api_telemetry_logs` with an `idempotency_key` (preventing duplicate accounting on retries):

- **Gemini (`google-genai`)**: Captures `prompt_token_count` (input), `candidates_token_count` (output), `thoughts_token_count` (thinking), `cached_content_token_count` (cached), and `total_token_count` when returned by the SDK.
- **Ollama (`/api/chat`)**: Captures `prompt_eval_count` (input) and `eval_count` (output) when returned.
- **Missing Metadata**: Fields are stored as `NULL` (unavailable) — token counts are **never fabricated**.
- **Attribution**: Records `provider`, `model`, `gemini_project_id`, `gemini_key_id`, `agent_name`, `task_type`, `user_id`, `project_id`, `response_time_ms`, `fallback_used`, and `error_category`.

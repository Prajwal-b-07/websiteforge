# Gemini Multi-Key Manager & Project Quota Grouping

## Core Principle: Google Cloud Project-Level Quotas

Google Gemini quotas are enforced at the **Google Cloud project** level, not per individual API key.
WebsiteForge models this via two PostgreSQL tables:
- `gemini_projects`: Represents a GCP project quota pool (`project_identifier`, `priority`, `is_enabled`, `health_status`, `cooldown_until`, `preferred_model`, `observed_requests`, `observed_tokens`).
- `gemini_api_keys`: Stores AES-256-GCM encrypted API keys (`encrypted_key`, `key_version`, `masked_key`, `priority`, `is_enabled`) linked via `project_id` to a `GeminiProject`.

### Cooldown & Failover Behavior
- If any key in **Project A** triggers a quota or rate-limit error, **Project A** enters cooldown (`cooldown_until` in PostgreSQL + `wf:gemini:cooldown:{project_identifier}` in Redis).
- All keys belonging to Project A are skipped together; selection moves to **Project B** (or **Ollama** if no Gemini projects are eligible).
- Full API keys are never returned by API endpoints or stored in logs/telemetry.

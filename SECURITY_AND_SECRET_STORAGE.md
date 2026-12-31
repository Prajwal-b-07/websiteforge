# Security & Secret Storage Architecture

## AES-256-GCM Key Storage (`app/utils/secret_crypto.py`)

- Gemini API keys added via Admin UI are encrypted at rest using **AES-256-GCM** with authenticated associated data (key version `v1`, 12-byte random nonce).
- Master key comes from `AI_ENCRYPTION_MASTER_KEY` (required in production; fails securely if missing/weak).
- Supports zero-downtime master-key rotation via `AI_ENCRYPTION_PREVIOUS_KEY` and `POST /admin/ai-infrastructure/keys/rotate-master`.
- Database stores `encrypted_key`, `key_version`, and `masked_key` (`AIza••••1234`).

## Zero Secret Exposure Guarantees
- API endpoints never return plaintext or encrypted keys.
- Frontend state and `localStorage` never store API keys.
- `_scrub_error()` and `_scrub_secret()` strip `AIza...`, `AQ....`, `GEMINI_API_KEY`, `OLLAMA_API_KEY`, and `Bearer` tokens from all logs and `api_telemetry_logs`.
- All `/admin/ai-infrastructure/*` endpoints enforce `require_admin` RBAC and log mutations to `admin_activity_logs`.

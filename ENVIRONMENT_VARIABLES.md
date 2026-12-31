# WebsiteForge — Environment Variables Reference

## Backend (`backend/.env`)

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | `postgresql+asyncpg://...` | Async PostgreSQL connection string |
| `SECRET_KEY` | Yes | *(change in prod)* | 32+ char random secret for JWT signing |
| `ALGORITHM` | No | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `60` | JWT access token lifetime in minutes |
| `GEMINI_API_KEY` | Yes | `""` | Google Gemini API key (server-side only) |
| `GEMINI_MODEL` | No | `gemini-1.5-flash` | Gemini model ID (e.g. `gemini-1.5-flash`, `gemini-2.5-flash`) |
| `ENVIRONMENT` | Yes (prod) | `development` | `development` or `production` (enforces strict Redis fail-closed mode) |
| `REDIS_URL` | Yes (prod) | `""` | Redis URL, e.g. `redis://localhost:6379/0` |
| `CORS_ORIGINS` | Yes (prod) | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed frontend origins (must NOT be `localhost` in prod) |
| `LOG_LEVEL` | No | `INFO` | Python logging level (`INFO`, `WARNING`, `ERROR`) |
| `JOB_MAX_RETRIES` | No | `2` | Bounded retry count for Redis worker jobs |
| `DEBUG` | No | `false` | FastAPI debug flag (keep `false` in production) |

## Frontend (`frontend/.env.local`)

| Variable | Required | Default | Description |
|---|---|---|---|
| `NEXT_PUBLIC_API_URL` | Yes | `http://localhost:8000` | Public URL of the FastAPI backend |
| `NEXT_PUBLIC_IMAGE_DOMAINS` | No | `localhost` | Comma-separated Next.js `images.domains` allowlist |

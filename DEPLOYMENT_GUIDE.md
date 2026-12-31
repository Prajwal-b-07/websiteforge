# WebsiteForge — Production Deployment Guide (Reference Only)

> This document describes future production deployment steps. Do not deploy without configuring production secrets, PostgreSQL, and Redis.

## 1. Production Architecture
- **Frontend:** Next.js 14 (`npm run build && npm run start`) behind HTTPS reverse proxy (Nginx / Caddy / Cloud LB).
- **Backend API:** FastAPI + Uvicorn (`uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2`).
- **Background Worker:** Dedicated Redis worker (`python -m app.worker`).
- **Database:** Managed PostgreSQL 15+.
- **Cache & Queue:** Managed Redis 7+ (required when `ENVIRONMENT=production`).

## 2. Production Startup Commands
- **Migrations:** `python -m alembic upgrade head`
- **Backend API:** `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2`
- **Background Worker:** `python -m app.worker`
- **Frontend Build & Start:**
  ```bash
  cd frontend
  npm ci
  npm run build
  npm run start
  ```

## 3. Production Verification Checks
1. Set `ENVIRONMENT=production`, `CORS_ORIGINS=https://your-domain.com`, `NEXT_PUBLIC_API_URL=https://api.your-domain.com`, and `REDIS_URL=redis://...`.
2. Verify `GET /health/ready` returns `200` with both `postgres.connected: true` and `redis.connected: true`.
3. Create the initial admin account via `python scripts/create_admin.py` (never hardcode credentials).

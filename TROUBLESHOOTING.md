# WebsiteForge — Troubleshooting Guide

## 1. Frontend Shows `Network Error` on Login / Register
- Ensure FastAPI is running on `http://0.0.0.0:8000` (`GET http://localhost:8000/health`).
- Check `CORS_ORIGINS` in `backend/.env` includes the exact browser origin (`http://localhost:3000` or `http://127.0.0.1:3000`).

## 2. `Cannot find module './682.js'` in Next.js Dev Server
- This happens if `npm run build` is executed while `npm run dev` is already running (overwriting `.next`).
- Stop `npm run dev`, delete `frontend/.next`, and restart `npm run dev`.

## 3. Gemini `429 RESOURCE_EXHAUSTED` or `503 UNAVAILABLE`
- Daily free-tier quota is exhausted (`GenerateRequestsPerDay...`) or the model has temporary high demand.
- `AIService` automatically fails fast on daily quota exhaustion and falls back to deterministic category-aware planning/editing, logging `ai_source: deterministic_fallback`.
- Switch `GEMINI_MODEL` or provide an active billed `GEMINI_API_KEY` in `backend/.env`, then restart the backend.

## 4. `HTTP 503` on Rate-Limited Endpoints in Production
- In `ENVIRONMENT=production`, Redis is mandatory for shared rate limiting. Verify `REDIS_URL` is set and Redis responds to `PING` (`GET /health/ready`).

## 5. Playwright Fails to Launch Chromium
- Reinstall Chromium via Python module: `.\.venv\Scripts\python.exe -m playwright install chromium`.

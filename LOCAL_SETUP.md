# WebsiteForge — Local Setup Guide

## Prerequisites
- **Python** 3.11+ (`backend/.venv`)
- **Node.js** 18+ (`npm`)
- **PostgreSQL** 15+ (running on `localhost:5432`)
- **Redis** 7+ (optional in `ENVIRONMENT=development`; **required** in `ENVIRONMENT=production`)
- **Playwright Chromium** (`python -m playwright install chromium`)

## 1. Environment Configuration
1. Copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL`, `SECRET_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `ENVIRONMENT=development`, and `REDIS_URL` (optional locally).
2. Copy `frontend/.env.local.example` to `frontend/.env.local` and set `NEXT_PUBLIC_API_URL=http://localhost:8000`.

## 2. Database Migrations & Initial Admin
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts/create_admin.py --email admin@websiteforge.com --password YourStrongPassword --full-name "Platform Admin"
```

## 3. Start Services Locally
- **Backend API:**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8000
  ```
- **Background Worker (when `REDIS_URL` is configured):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m app.worker
  ```
- **Frontend:**
  ```powershell
  cd frontend
  npm run dev
  ```
- **Docker Compose (includes PostgreSQL + Redis + Backend + Worker + Frontend):**
  ```bash
  docker compose up --build
  ```

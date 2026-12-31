import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.config import settings
from app.database import AsyncSessionLocal, create_all_tables
from app.services.redis_client import close_redis_client, ping_redis
from app.utils.rate_limit import RateLimitMiddleware

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
from app.routers import (
    auth,
    projects,
    brief,
    content,
    generate,
    pages,
    analysis,
    issues,
    export,
    jobs,
    admin,
    support,
    themes,
    agent_edit,
    admin_knowledge,
    ai_infrastructure,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create all DB tables
    await create_all_tables()
    yield
    await close_redis_client()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-driven website generation platform API",
    lifespan=lifespan,
)

# Rate limiting & CORS
app.add_middleware(RateLimitMiddleware, auth_limit_per_min=60, ai_limit_per_min=40)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(projects.router, prefix="/projects", tags=["Projects"])
app.include_router(brief.router, prefix="/projects", tags=["Brief"])
app.include_router(content.router, prefix="/projects", tags=["Content Planning"])
app.include_router(generate.router, prefix="/projects", tags=["Generation"])
app.include_router(pages.router, prefix="/projects", tags=["Pages"])
app.include_router(analysis.router, prefix="/projects", tags=["Analysis"])
app.include_router(issues.router, prefix="/issues", tags=["Issues"])
app.include_router(export.router, prefix="/projects", tags=["Export"])
app.include_router(jobs.router, tags=["Jobs"])
app.include_router(admin.router, prefix="/admin", tags=["Admin"])
app.include_router(support.router, prefix="/support", tags=["Support"])
app.include_router(themes.router, tags=["Themes & Public Config"])
app.include_router(agent_edit.router, tags=["Agentic AI & Usage"])
app.include_router(admin_knowledge.router, prefix="/admin/knowledge", tags=["Admin Knowledge Base"])
app.include_router(ai_infrastructure.router, prefix="/admin/ai-infrastructure", tags=["Admin AI Infrastructure"])


@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    """Readiness probe verifying PostgreSQL and Redis (required in production)."""
    db_ok = False
    db_err = None
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT 1"))
            db_ok = True
    except Exception as exc:
        db_err = str(exc)

    redis_ok, redis_err = await ping_redis()
    orch_ok = False
    orch_err = None
    try:
        from app.agents.orchestrator import AgentOrchestrator  # noqa: F401
        orch_ok = True
    except Exception as exc:
        orch_err = str(exc)

    ready = db_ok and (redis_ok or not settings.is_production)
    status_code = 200 if ready else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ready" if ready else "not_ready",
            "environment": settings.ENVIRONMENT,
            "postgres": {"connected": db_ok, "error": db_err},
            "redis": {"connected": redis_ok, "error": redis_err},
            "orchestrator": {"available": orch_ok, "error": orch_err},
        },
    )

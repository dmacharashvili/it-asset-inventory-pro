"""InventoryPro by vlab - FastAPI application entry point.

Run:  uvicorn app.main:app --reload
Docs: http://localhost:8000/docs
"""
import asyncio
import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.database import engine
from app.debug import debug_print
from app.logging_config import logger, setup_logging
from app.routers import (admin, assets, auth, categories, locations, movements, products, requests, suppliers,
                         users)
from app.services.expiry_service import run_expiry_check

# Windows consoles may not be UTF-8: never crash on symbols like ⚠ in prints
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

setup_logging()
API = "/api/v1"


async def _expiry_loop():
    """Run expiry check at startup and then every EXPIRY_CHECK_HOURS."""
    while True:
        try:
            await run_in_threadpool(run_expiry_check)
        except Exception:  # never kill the loop
            logger.exception("Expiry check failed")
        await asyncio.sleep(settings.EXPIRY_CHECK_HOURS * 3600)


def _ldap_sync_job():
    from app.database import SessionLocal
    from app.services.ldap_service import sync_users
    with SessionLocal() as db:
        sync_users(db)


async def _ldap_loop():
    """Automatic directory sync every LDAP_SYNC_HOURS (only when LDAP is enabled)."""
    while True:
        try:
            await run_in_threadpool(_ldap_sync_job)
        except Exception:
            logger.exception("Scheduled LDAP sync failed")
        await asyncio.sleep(settings.LDAP_SYNC_HOURS * 3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown hooks."""
    logger.info("Starting %s (env=%s, debug_print=%s)", settings.APP_NAME, settings.ENV, settings.DEBUG_PRINT)
    tasks = []
    if settings.EXPIRY_CHECK_HOURS > 0:
        tasks.append(asyncio.create_task(_expiry_loop()))
    if settings.LDAP_ENABLED and settings.LDAP_SYNC_HOURS > 0:
        tasks.append(asyncio.create_task(_ldap_loop()))
    yield
    for task in tasks:
        task.cancel()
    logger.info("Shutdown")


app = FastAPI(title=settings.APP_NAME, version="1.1.0", lifespan=lifespan,
              docs_url="/docs", redoc_url="/redoc", openapi_url=f"{API}/openapi.json")

app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Request-ID"])


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log every API request with a short request id (also returned in X-Request-ID)."""
    request_id = uuid.uuid4().hex[:8]
    request.state.request_id = request_id
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("[%s] Unhandled error on %s %s", request_id, request.method, request.url.path)
        response = JSONResponse({"detail": "Internal server error", "request_id": request_id}, status_code=500)
    ms = (time.perf_counter() - start) * 1000
    if request.url.path.startswith(API):
        logger.info("[%s] %s %s -> %s (%.0f ms)", request_id, request.method, request.url.path,
                    response.status_code, ms)
        debug_print("request", id=request_id, path=request.url.path, status=response.status_code)
    response.headers["X-Request-ID"] = request_id
    # security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith(API):
        response.headers["Cache-Control"] = "no-store"  # tokens / personal data never cached
    return response


@app.get(f"{API}/health", tags=["System"])
def health():
    """Health check: app + database."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "app": settings.APP_NAME}


for r in (auth, users, categories, products, movements, assets, locations, suppliers, requests, admin):
    app.include_router(r.router, prefix=API)

# Serve the separate frontend folder on "/" for local runs (Nginx does this on the server)
if settings.SERVE_FRONTEND and settings.FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=settings.FRONTEND_DIR, html=True), name="frontend")

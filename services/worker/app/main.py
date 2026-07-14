"""CLOSEOUT worker API — FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, build, config as config_api, demo, intent, portfolio, sources
from app.config import get_settings
from app.core.middleware import (
    CSRFMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.db import create_all
from app.queue.worker import start_background_worker, stop_background_worker

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure schema exists (idempotent; Alembic manages migrations in Docker).
    create_all()
    worker = start_background_worker()
    yield
    stop_background_worker()


app = FastAPI(title="CLOSEOUT — The Project Completion Engine", version="0.1.0", lifespan=lifespan)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CSRFMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (auth.router, sources.router, portfolio.router, intent.router,
               build.router, config_api.router, demo.router):
    app.include_router(router)


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name, "environment": settings.environment}

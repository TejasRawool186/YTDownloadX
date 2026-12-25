"""FastAPI application factory for YTDownloadX V2."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, FastAPI, Request

from apps.api.auth import router as auth_router
from apps.api.db import Base, create_db_engine, create_session_factory
from apps.api.errors import AppError, app_error_handler
from apps.api.routes.analyses import router as analyses_router
from apps.api.routes.artifacts import router as artifacts_router
from apps.api.routes.health import router as health_router
from apps.api.routes.imports import router as imports_router
from apps.api.routes.jobs import router as jobs_router
from apps.api.routes.shares import router as shares_router
from apps.api.routes.system import router as system_router
from packages.media_core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI v2 application."""
    cfg = settings or get_settings()
    cfg.media_root.mkdir(parents=True, exist_ok=True)

    engine = create_db_engine(cfg)
    Base.metadata.create_all(bind=engine)
    session_factory = create_session_factory(engine)

    app = FastAPI(
        title="YTDownloadX V2 API",
        version="2.0.0-alpha",
        docs_url="/api/v2/docs",
        openapi_url="/api/v2/openapi.json",
    )
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = session_factory

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("x-request-id") or f"req_{uuid.uuid4().hex[:12]}"
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response

    app.add_exception_handler(AppError, app_error_handler)

    v2 = APIRouter(prefix="/api/v2")
    v2.include_router(health_router)
    v2.include_router(auth_router)
    v2.include_router(imports_router)
    v2.include_router(analyses_router)
    v2.include_router(jobs_router)
    v2.include_router(artifacts_router)
    v2.include_router(shares_router)
    v2.include_router(system_router)
    app.include_router(v2)

    return app


app = create_app()

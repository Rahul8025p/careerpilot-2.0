"""FastAPI application entrypoint for CareerPilot 2.0."""

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, request_id_var, setup_logging
from app.core.rate_limit import (
    SlidingWindowRateLimiter,
    extract_client_identifier,
    rate_limit_exceeded_response,
)

setup_logging()
logger = get_logger(__name__)

OPENAPI_TAGS = [
    {"name": "Health", "description": "Service and database health checks."},
    {
        "name": "Authentication",
        "description": "User registration, login, and JWT token endpoints.",
    },
    {"name": "Users", "description": "Manage authenticated candidate profile."},
    {"name": "Resumes", "description": "Manage master resumes and version snapshots."},
    {"name": "Jobs", "description": "Manage target job postings."},
    {
        "name": "Job Matches",
        "description": "Link resumes to jobs and store alignment analysis results.",
    },
    {
        "name": "Analysis",
        "description": "AI-powered resume vs. job description analysis endpoints.",
    },
    {
        "name": "Optimization",
        "description": "RAG indexing, evidence-validated resume optimization, and approval workflow.",
    },
    {
        "name": "Interview Preparation",
        "description": "Generate tailored technical, project, behavioral, and gap-focused interview prep.",
    },
    {
        "name": "Workflows",
        "description": "LangGraph supervisor orchestration across all 3 CareerPilot agents.",
    },
    {
        "name": "AI Usage",
        "description": "Token consumption and estimated AI cost tracking.",
    },
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    logger.info(
        "Starting %s v%s in %s mode",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )
    yield
    logger.info("Shutting down %s", settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    setup_logging()

    docs_enabled = settings.ENABLE_API_DOCS and (
        settings.ENVIRONMENT.lower() != "production" or settings.DEBUG
    )

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Production backend for CareerPilot 2.0 — AI Career Assistant. "
            "Provides authenticated CRUD APIs, pgvector RAG, 3 domain AI agents, "
            "LangGraph orchestration, and AI token/cost tracking."
        ),
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )

    rate_limiter = SlidingWindowRateLimiter(settings)
    application.state.rate_limiter = rate_limiter

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @application.middleware("http")
    async def request_context_security_and_rate_limit(request: Request, call_next):
        req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        token = request_id_var.set(req_id)
        start_time = time.perf_counter()

        try:
            if (
                settings.RATE_LIMIT_ENABLED
                and request.url.path not in {"/health", "/health/db"}
                and request.method != "OPTIONS"
            ):
                client_key = extract_client_identifier(request)
                allowed, limit, retry_after = rate_limiter.is_allowed(
                    client_key, request.url.path
                )
                if not allowed:
                    logger.warning(
                        "Rate limit exceeded client=%s path=%s limit=%d",
                        client_key,
                        request.url.path,
                        limit,
                    )
                    resp = rate_limit_exceeded_response(limit, retry_after)
                    resp.headers["X-Request-ID"] = req_id
                    return resp

            response = await call_next(request)
            duration_ms = (time.perf_counter() - start_time) * 1000
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            logger.info(
                "%s %s -> %s (%.2f ms)",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )
            return response
        finally:
            request_id_var.reset(token)

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    return application


app = create_app()

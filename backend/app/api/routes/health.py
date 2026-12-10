"""Health check endpoints for liveness and PostgreSQL connectivity."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import check_db_connection
from app.core.logging import get_logger
from app.schemas.common import DBHealthResponse, ErrorResponse, HealthResponse

router = APIRouter(tags=["Health"])
logger = get_logger(__name__)


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service liveness check",
)
def health_check() -> HealthResponse:
    """Confirm that the FastAPI process is up and serving requests."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
    )


@router.get(
    "/health/db",
    response_model=DBHealthResponse,
    responses={503: {"model": ErrorResponse}},
    summary="PostgreSQL connectivity check",
)
def database_health_check() -> DBHealthResponse | JSONResponse:
    """Verify PostgreSQL is reachable using SELECT 1."""
    try:
        check_db_connection()
        return DBHealthResponse(status="ok", database="connected")
    except Exception as exc:
        logger.error("PostgreSQL health check failed: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "error": {
                    "code": "DATABASE_UNAVAILABLE",
                    "message": "Unable to connect to PostgreSQL.",
                }
            },
        )

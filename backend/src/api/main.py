"""
FastAPI application entry point.

Provides:
- CORS configuration for frontend
- Global error handlers for validation and HTTP exceptions
- Health check endpoint with dependency status
- Lifecycle management (startup/shutdown)
- API versioning and documentation
"""

from contextlib import asynccontextmanager
from datetime import datetime
import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..config import settings
from ..database import engine, close_db
from ..services.aggregation import start_scheduler, shutdown_scheduler
from .schemas.base import ErrorResponse, ErrorDetail, HealthCheckResponse


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan events.

    Startup:
    - Verify database connection
    - Start APScheduler for periodic tasks
    - Initialize Redis connection (future)

    Shutdown:
    - Close database connections
    - Stop APScheduler
    - Close Redis connections (future)
    """
    # Startup
    logger.info("🚀 Starting Bid Workflow API...")

    # Verify database connection
    async with engine.begin() as conn:
        logger.info("✅ Database connection established")

    # Start APScheduler for periodic tasks
    start_scheduler()
    logger.info("✅ APScheduler started for periodic tasks")

    yield

    # Shutdown
    logger.info("🛑 Shutting down Bid Workflow API...")

    # Stop APScheduler
    shutdown_scheduler(wait=True)
    logger.info("👋 APScheduler stopped")

    # Close database connections
    await close_db()
    logger.info("👋 Database connections closed")


# Create FastAPI application with comprehensive metadata
app = FastAPI(
    title="Bid Workflow API",
    description="Opportunity aggregation & subscription system for automated tender discovery",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    # Enable OpenAPI 3.1 features
    openapi_version="3.1.0",
)


# Security: Trusted host middleware (prevent host header attacks)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "*.localhost"]  # Update for production
)


# Configure CORS for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",  # Create React App default
        "http://localhost:5173",  # Vite default
        "http://localhost:5174",  # Vite alternative
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],  # Expose request ID for error tracking
)


# Global exception handler for validation errors (422)
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Handle Pydantic validation errors with structured response.

    Returns HTTP 422 with detailed field-level error information.
    """
    details = [
        ErrorDetail(
            field=".".join(str(loc) for loc in error["loc"][1:]),  # Skip 'body' prefix
            message=error["msg"],
            code=error["type"],
        )
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(
            error="VALIDATION_ERROR",
            message="Request validation failed",
            details=details,
        ).model_dump(),
    )


# Global exception handler for HTTP exceptions (4xx, 5xx)
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """
    Handle HTTP exceptions with structured error response.

    Provides consistent error format across all HTTP error codes.
    """
    error_map = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        429: "TOO_MANY_REQUESTS",
        500: "INTERNAL_SERVER_ERROR",
        502: "BAD_GATEWAY",
        503: "SERVICE_UNAVAILABLE",
    }

    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=error_map.get(exc.status_code, "HTTP_ERROR"),
            message=exc.detail,
        ).model_dump(),
    )


# Global exception handler for unexpected errors (500)
@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """
    Catch-all handler for unexpected exceptions.

    Logs the full error for debugging while returning safe error message to client.
    """
    logger.error(f"Unexpected error: {exc}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error="INTERNAL_SERVER_ERROR",
            message="An unexpected error occurred. Please contact support if this persists.",
        ).model_dump(),
    )


@app.get(
    "/health",
    response_model=HealthCheckResponse,
    tags=["Monitoring"],
    summary="Health check endpoint"
)
async def health_check():
    """
    Comprehensive health check with dependency status.

    Returns:
        HealthCheckResponse: Service status with database and Redis connection health

    Example Response:
        {
            "status": "healthy",
            "timestamp": "2025-01-18T12:00:00Z",
            "version": "0.1.0",
            "database": "connected",
            "redis": "connected"
        }
    """
    # Check database connection
    try:
        async with engine.connect() as conn:
            db_status = "connected"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_status = "disconnected"

    # Future: Check Redis connection
    redis_status = "not_configured"  # TODO: Add Redis health check in T013

    # Determine overall status
    if db_status == "connected":
        overall_status = "healthy"
    else:
        overall_status = "degraded"

    return HealthCheckResponse(
        status=overall_status,
        timestamp=datetime.now(),
        version="0.1.0",
        database=db_status,
        redis=redis_status,
    )


@app.get("/", tags=["Root"], summary="API root endpoint")
async def root():
    """
    Root endpoint with API information and navigation links.

    Returns:
        dict: Welcome message, documentation links, and service metadata
    """
    return {
        "message": "Bid Workflow API - Opportunity Aggregation & Subscription System",
        "version": "0.1.0",
        "documentation": {
            "swagger": "/docs",
            "redoc": "/redoc",
            "openapi": "/openapi.json",
        },
        "endpoints": {
            "health": "/health",
        },
    }

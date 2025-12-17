"""
IQ-167 V5.0 ULTRA - Authentication & Authorization Service
Main FastAPI application entry point.

Port: 8012 (API), 9112 (Metrics)
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from config import settings
from database import check_database_connection, Base, engine
from redis_client import redis_manager

# Import routers
from routers import (
    health,
    auth,
    tokens,
    mfa,
    sessions,
    oauth,
    api_keys,
    permissions,
)

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    "auth_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "auth_request_latency_seconds",
    "Request latency in seconds",
    ["method", "endpoint"]
)
ACTIVE_SESSIONS = Gauge(
    "auth_active_sessions",
    "Number of active user sessions"
)
LOGIN_ATTEMPTS = Counter(
    "auth_login_attempts_total",
    "Total login attempts",
    ["status", "reason"]
)
TOKEN_OPERATIONS = Counter(
    "auth_token_operations_total",
    "Token operations",
    ["operation", "status"]
)
MFA_OPERATIONS = Counter(
    "auth_mfa_operations_total",
    "MFA operations",
    ["operation", "status"]
)
SECURITY_EVENTS = Counter(
    "auth_security_events_total",
    "Security events",
    ["event_type", "severity"]
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting Authentication & Authorization Service...")
    
    # Initialize database
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables initialized")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    # Initialize Redis connection
    try:
        await redis_manager.initialize()
        logger.info("Redis connection initialized")
    except Exception as e:
        logger.error(f"Redis initialization failed: {e}")
        raise
    
    # Start background tasks
    cleanup_task = asyncio.create_task(token_cleanup_task())
    session_monitor_task = asyncio.create_task(session_monitor_task_fn())
    
    logger.info(f"Auth Service started on port {settings.SERVICE_PORT}")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Authentication & Authorization Service...")
    cleanup_task.cancel()
    session_monitor_task.cancel()
    
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    
    try:
        await session_monitor_task
    except asyncio.CancelledError:
        pass
    
    await redis_manager.close()
    logger.info("Auth Service shutdown complete")


async def token_cleanup_task():
    """Background task to clean up expired tokens."""
    while True:
        try:
            await asyncio.sleep(settings.TOKEN_CLEANUP_INTERVAL)
            count = await redis_manager.cleanup_expired_tokens()
            if count > 0:
                logger.info(f"Cleaned up {count} expired tokens")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Token cleanup error: {e}")


async def session_monitor_task_fn():
    """Background task to monitor active sessions."""
    while True:
        try:
            await asyncio.sleep(60)  # Check every minute
            active_count = await redis_manager.get_active_session_count()
            ACTIVE_SESSIONS.set(active_count)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Session monitor error: {e}")


# Create FastAPI app
app = FastAPI(
    title="IQ-167 Authentication & Authorization Service",
    description="Secure authentication, authorization, and access control for IQ-167 trading platform",
    version="5.0.0",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Middleware to track request metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    # Calculate latency
    latency = (datetime.utcnow() - start_time).total_seconds()
    
    # Record metrics
    endpoint = request.url.path
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=endpoint,
        status=response.status_code
    ).inc()
    REQUEST_LATENCY.labels(
        method=request.method,
        endpoint=endpoint
    ).observe(latency)
    
    return response


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Add security headers to responses."""
    response = await call_next(request)
    
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    
    return response


# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(tokens.router, prefix="/tokens", tags=["Tokens"])
app.include_router(mfa.router, prefix="/mfa", tags=["Multi-Factor Authentication"])
app.include_router(sessions.router, prefix="/sessions", tags=["Sessions"])
app.include_router(oauth.router, prefix="/oauth", tags=["OAuth2/OIDC"])
app.include_router(api_keys.router, prefix="/api-keys", tags=["API Keys"])
app.include_router(permissions.router, prefix="/permissions", tags=["Permissions"])


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions."""
    # Log security-related errors
    if exc.status_code in [401, 403]:
        SECURITY_EVENTS.labels(
            event_type="unauthorized_access",
            severity="warning"
        ).inc()
        logger.warning(
            f"Security event: {exc.status_code} - {exc.detail} - "
            f"IP: {request.client.host if request.client else 'unknown'} - "
            f"Path: {request.url.path}"
        )
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    SECURITY_EVENTS.labels(
        event_type="internal_error",
        severity="error"
    ).inc()
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal server error",
            "status_code": 500,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.SERVICE_HOST,
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else settings.WORKERS
    )

"""
IQ-167 V5.0 ULTRA - Admin & Configuration Service
Main FastAPI Application

Provides centralized administration for:
- System configuration management
- User and role management
- Agent configuration
- Exchange/venue settings
- Audit logging
- Feature flags
- System maintenance
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from src.core.config import settings
from src.core.database import engine, async_session_factory, Base
from src.core.redis import RedisClient
from src.core.encryption import EncryptionService
from src.api import (
    health_router,
    config_router,
    users_router,
    roles_router,
    agents_router,
    exchanges_router,
    audit_router,
    features_router,
    maintenance_router,
    secrets_router,
)
from src.services.audit_service import AuditService
from src.services.config_service import ConfigService

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    'admin_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'admin_request_latency_seconds',
    'HTTP request latency',
    ['method', 'endpoint']
)
ACTIVE_CONNECTIONS = Gauge(
    'admin_active_connections',
    'Number of active connections'
)
CONFIG_CHANGES = Counter(
    'admin_config_changes_total',
    'Total configuration changes',
    ['config_type', 'action']
)
AUDIT_EVENTS = Counter(
    'admin_audit_events_total',
    'Total audit events logged',
    ['event_type', 'severity']
)

# Global service instances
redis_client: RedisClient = None
audit_service: AuditService = None
config_service: ConfigService = None
encryption_service: EncryptionService = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global redis_client, audit_service, config_service, encryption_service
    
    logger.info("Starting Admin & Configuration Service...")
    
    # Initialize database tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables initialized")
    
    # Initialize Redis client
    redis_client = RedisClient()
    await redis_client.connect()
    logger.info("Redis connection established")
    
    # Initialize encryption service
    encryption_service = EncryptionService(settings.ENCRYPTION_KEY)
    logger.info("Encryption service initialized")
    
    # Initialize services
    audit_service = AuditService(async_session_factory, redis_client)
    config_service = ConfigService(async_session_factory, redis_client, audit_service)
    
    # Load initial configuration into cache
    await config_service.load_all_configs_to_cache()
    logger.info("Configuration loaded into cache")
    
    # Store service instances in app state
    app.state.redis = redis_client
    app.state.audit_service = audit_service
    app.state.config_service = config_service
    app.state.encryption_service = encryption_service
    app.state.db_session_factory = async_session_factory
    
    logger.info(f"Admin Service started on port {settings.SERVICE_PORT}")
    
    yield
    
    # Cleanup
    logger.info("Shutting down Admin Service...")
    await redis_client.close()
    await engine.dispose()
    logger.info("Admin Service shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="IQ-167 Admin & Configuration Service",
    description="Centralized administration and configuration management for the IQ-167 trading platform",
    version="5.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENABLE_DOCS else None,
    redoc_url="/redoc" if settings.ENABLE_DOCS else None,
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
    """Track request metrics and connection count."""
    ACTIVE_CONNECTIONS.inc()
    
    start_time = datetime.utcnow()
    
    try:
        response = await call_next(request)
        
        # Record metrics
        duration = (datetime.utcnow() - start_time).total_seconds()
        endpoint = request.url.path
        method = request.method
        
        REQUEST_COUNT.labels(
            method=method,
            endpoint=endpoint,
            status=response.status_code
        ).inc()
        
        REQUEST_LATENCY.labels(
            method=method,
            endpoint=endpoint
        ).observe(duration)
        
        return response
        
    finally:
        ACTIVE_CONNECTIONS.dec()


@app.middleware("http")
async def audit_middleware(request: Request, call_next):
    """Log administrative actions for audit trail."""
    # Skip health checks and metrics
    if request.url.path in ["/health", "/ready", "/live", "/metrics"]:
        return await call_next(request)
    
    # Get user info from headers
    user_id = request.headers.get("X-User-ID", "anonymous")
    user_role = request.headers.get("X-User-Role", "unknown")
    
    # Store in request state for handlers
    request.state.user_id = user_id
    request.state.user_role = user_role
    request.state.client_ip = request.client.host if request.client else "unknown"
    
    response = await call_next(request)
    
    # Log modifying operations
    if request.method in ["POST", "PUT", "PATCH", "DELETE"]:
        if hasattr(request.app.state, 'audit_service'):
            try:
                await request.app.state.audit_service.log_api_request(
                    user_id=user_id,
                    method=request.method,
                    endpoint=request.url.path,
                    status_code=response.status_code,
                    client_ip=request.state.client_ip,
                    user_agent=request.headers.get("User-Agent", "unknown")
                )
            except Exception as e:
                logger.error(f"Failed to log audit event: {e}")
    
    return response


# Include routers
app.include_router(health_router, tags=["Health"])
app.include_router(config_router, prefix="/api/v1/config", tags=["Configuration"])
app.include_router(users_router, prefix="/api/v1/users", tags=["Users"])
app.include_router(roles_router, prefix="/api/v1/roles", tags=["Roles"])
app.include_router(agents_router, prefix="/api/v1/agents", tags=["Agents"])
app.include_router(exchanges_router, prefix="/api/v1/exchanges", tags=["Exchanges"])
app.include_router(audit_router, prefix="/api/v1/audit", tags=["Audit"])
app.include_router(features_router, prefix="/api/v1/features", tags=["Features"])
app.include_router(maintenance_router, prefix="/api/v1/maintenance", tags=["Maintenance"])
app.include_router(secrets_router, prefix="/api/v1/secrets", tags=["Secrets"])


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions with consistent format."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": True,
            "message": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    logger.exception(f"Unhandled exception: {exc}")
    
    # Log to audit
    if hasattr(request.app.state, 'audit_service'):
        try:
            await request.app.state.audit_service.log_error(
                user_id=getattr(request.state, 'user_id', 'unknown'),
                error_type=type(exc).__name__,
                error_message=str(exc),
                endpoint=request.url.path
            )
        except:
            pass
    
    return JSONResponse(
        status_code=500,
        content={
            "error": True,
            "message": "Internal server error",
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
        reload=settings.DEBUG_MODE,
        workers=settings.WORKERS,
        log_level=settings.LOG_LEVEL.lower(),
    )

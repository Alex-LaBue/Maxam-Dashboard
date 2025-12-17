"""
IQ-167 V5.0 ULTRA - Admin Dashboard Service

Main FastAPI application providing comprehensive administrative
management console for the IQ-167 trading platform.

Port: 8025 (HTTP), 9125 (Prometheus metrics)
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

from config import get_settings, SERVICE_REGISTRY, SERVICE_CATEGORIES
from database import init_db, close_db

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

settings = get_settings()

# =============================================================================
# Prometheus Metrics
# =============================================================================

REQUEST_COUNT = Counter(
    "admin_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "admin_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

ACTIVE_SESSIONS = Gauge(
    "admin_active_sessions",
    "Number of active admin sessions"
)

SERVICE_HEALTH_STATUS = Gauge(
    "admin_service_health_status",
    "Service health status (1=healthy, 0=unhealthy)",
    ["service_id"]
)

AUDIT_EVENTS = Counter(
    "admin_audit_events_total",
    "Total audit events",
    ["event_type", "category", "severity"]
)

API_KEY_USAGE = Counter(
    "admin_api_key_usage_total",
    "API key usage count",
    ["key_prefix"]
)

ACTIVE_ALERTS = Gauge(
    "admin_active_alerts",
    "Number of active system alerts",
    ["severity"]
)


# =============================================================================
# Application Lifespan
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan management."""
    logger.info(f"Starting {settings.service_name} v{settings.service_version}")
    
    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
    
    # Start background tasks
    app.state.health_check_task = asyncio.create_task(periodic_health_check())
    
    logger.info(f"Admin Dashboard Service running on port {settings.service_port}")
    
    yield
    
    # Cleanup
    logger.info("Shutting down Admin Dashboard Service...")
    
    # Cancel background tasks
    if hasattr(app.state, "health_check_task"):
        app.state.health_check_task.cancel()
        try:
            await app.state.health_check_task
        except asyncio.CancelledError:
            pass
    
    # Close database
    await close_db()
    
    logger.info("Admin Dashboard Service shutdown complete")


async def periodic_health_check():
    """Background task to periodically check service health."""
    while True:
        try:
            await check_all_services_health()
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Health check error: {e}")
        
        await asyncio.sleep(settings.health_check_interval)


async def check_all_services_health():
    """Check health of all registered services."""
    async with httpx.AsyncClient(timeout=settings.health_check_timeout) as client:
        for service_id, service_info in SERVICE_REGISTRY.items():
            try:
                url = f"http://localhost:{service_info['port']}/health"
                response = await client.get(url)
                is_healthy = response.status_code == 200
                SERVICE_HEALTH_STATUS.labels(service_id=service_id).set(1 if is_healthy else 0)
            except Exception:
                SERVICE_HEALTH_STATUS.labels(service_id=service_id).set(0)


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="IQ-167 Admin Dashboard Service",
    description="Administrative management console for IQ-167 trading platform",
    version=settings.service_version,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan
)

# =============================================================================
# Middleware
# =============================================================================

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# GZip middleware
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Collect request metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    duration = (datetime.utcnow() - start_time).total_seconds()
    endpoint = request.url.path
    method = request.method
    status = response.status_code
    
    REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=status).inc()
    REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(duration)
    
    return response


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    """Log requests."""
    logger.info(f"{request.method} {request.url.path}")
    response = await call_next(request)
    return response


# =============================================================================
# Import and Include Routers
# =============================================================================

from routers import (
    health,
    dashboard,
    users,
    services,
    config as config_router,
    audit,
    api_keys,
    alerts,
    reports,
    backups,
    feature_flags,
    metrics
)

app.include_router(health.router, prefix="/health", tags=["Health"])
app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["Dashboard"])
app.include_router(users.router, prefix="/api/v1/users", tags=["Users"])
app.include_router(services.router, prefix="/api/v1/services", tags=["Services"])
app.include_router(config_router.router, prefix="/api/v1/config", tags=["Configuration"])
app.include_router(audit.router, prefix="/api/v1/audit", tags=["Audit"])
app.include_router(api_keys.router, prefix="/api/v1/api-keys", tags=["API Keys"])
app.include_router(alerts.router, prefix="/api/v1/alerts", tags=["Alerts"])
app.include_router(reports.router, prefix="/api/v1/reports", tags=["Reports"])
app.include_router(backups.router, prefix="/api/v1/backups", tags=["Backups"])
app.include_router(feature_flags.router, prefix="/api/v1/feature-flags", tags=["Feature Flags"])
app.include_router(metrics.router, prefix="/api/v1/metrics", tags=["Metrics"])


# =============================================================================
# Prometheus Metrics Endpoint
# =============================================================================

@app.get("/metrics")
async def prometheus_metrics():
    """Expose Prometheus metrics."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# =============================================================================
# Root Endpoint
# =============================================================================

@app.get("/")
async def root():
    """Root endpoint with service information."""
    return {
        "service": settings.service_name,
        "version": settings.service_version,
        "status": "running",
        "environment": settings.environment,
        "endpoints": {
            "docs": "/docs",
            "redoc": "/redoc",
            "health": "/health",
            "metrics": "/metrics",
            "api": "/api/v1"
        },
        "features": {
            "user_management": settings.feature_user_management,
            "system_config": settings.feature_system_config,
            "audit_logs": settings.feature_audit_logs,
            "service_monitoring": settings.feature_service_monitoring,
            "database_admin": settings.feature_database_admin,
            "api_management": settings.feature_api_management,
            "report_generation": settings.feature_report_generation,
            "backup_restore": settings.feature_backup_restore
        },
        "service_registry": {
            "total_services": len(SERVICE_REGISTRY),
            "categories": list(SERVICE_CATEGORIES.keys())
        }
    }


# =============================================================================
# API Info Endpoint
# =============================================================================

@app.get("/api/v1")
async def api_info():
    """API version information."""
    return {
        "version": "v1",
        "service": settings.service_name,
        "available_endpoints": [
            "/api/v1/dashboard",
            "/api/v1/users",
            "/api/v1/services",
            "/api/v1/config",
            "/api/v1/audit",
            "/api/v1/api-keys",
            "/api/v1/alerts",
            "/api/v1/reports",
            "/api/v1/backups",
            "/api/v1/feature-flags",
            "/api/v1/metrics"
        ]
    }


# =============================================================================
# Error Handlers
# =============================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "An unexpected error occurred",
            "request_id": request.headers.get("X-Request-ID")
        }
    )


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.service_port,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )

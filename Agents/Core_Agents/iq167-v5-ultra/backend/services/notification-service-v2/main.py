"""
IQ-167 V5.0 ULTRA - Notification Service

Multi-channel notification delivery system with support for email, SMS,
push notifications, webhooks, Slack, Discord, Telegram, and more.
"""

import asyncio
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any

import structlog
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

from config import (
    get_settings,
    NOTIFICATION_CHANNELS,
    NOTIFICATION_TYPES,
    NOTIFICATION_PRIORITIES,
    NOTIFICATION_CATEGORIES
)
from database import init_db, close_db

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
)

logger = structlog.get_logger()
settings = get_settings()


# =============================================================================
# Prometheus Metrics
# =============================================================================

REQUEST_COUNT = Counter(
    "notification_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "notification_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"]
)

NOTIFICATIONS_TOTAL = Counter(
    "notifications_total",
    "Total notifications created",
    ["notification_type", "channel", "priority"]
)

NOTIFICATIONS_DELIVERED = Counter(
    "notifications_delivered_total",
    "Total notifications delivered",
    ["channel", "status"]
)

NOTIFICATIONS_PENDING = Gauge(
    "notifications_pending",
    "Current pending notifications",
    ["channel"]
)

DELIVERY_LATENCY = Histogram(
    "notification_delivery_duration_seconds",
    "Notification delivery latency",
    ["channel"]
)

QUEUE_SIZE = Gauge(
    "notification_queue_size",
    "Current notification queue size",
    ["queue_name"]
)


# =============================================================================
# Lifespan Management
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    logger.info("Starting notification service", version=settings.service_version)
    
    # Initialize database
    await init_db()
    logger.info("Database initialized")
    
    # Start background workers if enabled
    # TODO: Start queue workers
    
    yield
    
    # Cleanup
    logger.info("Shutting down notification service")
    await close_db()
    logger.info("Database connections closed")


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="IQ-167 Notification Service",
    description="Multi-channel notification delivery system for IQ-167 trading platform",
    version=settings.service_version,
    docs_url="/docs",
    redoc_url="/redoc",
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
    allow_headers=["*"],
)

# GZip compression
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Record request metrics."""
    start_time = time.time()
    
    response = await call_next(request)
    
    duration = time.time() - start_time
    endpoint = request.url.path
    method = request.method
    status = response.status_code
    
    REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=status).inc()
    REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(duration)
    
    return response


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    """Log requests."""
    request_id = str(uuid.uuid4())[:8]
    
    logger.info(
        "Request started",
        request_id=request_id,
        method=request.method,
        path=request.url.path
    )
    
    response = await call_next(request)
    
    logger.info(
        "Request completed",
        request_id=request_id,
        status_code=response.status_code
    )
    
    response.headers["X-Request-ID"] = request_id
    return response


# =============================================================================
# Exception Handlers
# =============================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle uncaught exceptions."""
    logger.error(
        "Unhandled exception",
        error=str(exc),
        path=request.url.path
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.debug else "An unexpected error occurred"
        }
    )


# =============================================================================
# Import and Register Routers
# =============================================================================

from routers import (
    health,
    notifications,
    templates,
    channels,
    subscriptions,
    preferences,
    delivery,
    webhooks,
    history,
    metrics
)

app.include_router(health.router)
app.include_router(notifications.router)
app.include_router(templates.router)
app.include_router(channels.router)
app.include_router(subscriptions.router)
app.include_router(preferences.router)
app.include_router(delivery.router)
app.include_router(webhooks.router)
app.include_router(history.router)
app.include_router(metrics.router)


# =============================================================================
# Root Endpoints
# =============================================================================

@app.get("/")
async def root():
    """Service root endpoint."""
    return {
        "service": settings.service_name,
        "version": settings.service_version,
        "status": "operational",
        "timestamp": datetime.utcnow().isoformat(),
        "endpoints": {
            "health": "/health",
            "notifications": "/notifications",
            "templates": "/templates",
            "channels": "/channels",
            "subscriptions": "/subscriptions",
            "preferences": "/preferences",
            "delivery": "/delivery",
            "webhooks": "/webhooks",
            "history": "/history",
            "metrics": "/metrics",
            "docs": "/docs"
        }
    }


@app.get("/info")
async def service_info():
    """Detailed service information."""
    return {
        "service": settings.service_name,
        "version": settings.service_version,
        "environment": settings.environment,
        "features": {
            "email": settings.smtp_enabled or settings.sendgrid_enabled or settings.ses_enabled,
            "sms": settings.sms_enabled,
            "push": settings.push_enabled,
            "webhook": settings.webhook_enabled,
            "slack": settings.slack_enabled,
            "discord": settings.discord_enabled,
            "telegram": settings.telegram_enabled,
            "teams": settings.teams_enabled
        },
        "channels": list(NOTIFICATION_CHANNELS.keys()),
        "notification_types": list(NOTIFICATION_TYPES.keys()),
        "priorities": list(NOTIFICATION_PRIORITIES.keys()),
        "categories": list(NOTIFICATION_CATEGORIES.keys()),
        "configuration": {
            "queue_enabled": settings.queue_enabled,
            "rate_limiting": settings.rate_limit_enabled,
            "retry_enabled": settings.retry_enabled,
            "deduplication": settings.dedup_enabled,
            "template_engine": settings.template_engine,
            "quiet_hours": settings.quiet_hours_enabled,
            "analytics": settings.analytics_enabled
        }
    }


@app.get("/prometheus")
async def prometheus_metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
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

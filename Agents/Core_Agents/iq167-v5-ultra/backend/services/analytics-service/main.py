"""
Analytics & Reporting Service
IQ-167 V5.0 ULTRA

Provides comprehensive analytics, performance metrics, report generation,
and data export capabilities for the trading platform.
"""
import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager
from datetime import datetime

import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from src.core.config import settings
from src.core.database import init_db, close_db
from src.core.redis import redis_client
from src.api import (
    health_router,
    dashboards_router,
    performance_router,
    reports_router,
    exports_router,
    alerts_router,
    trades_router,
)
from src.services.report_generator import report_generator
from src.services.data_aggregator import data_aggregator
from src.services.dashboard_service import dashboard_service

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    "analytics_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "analytics_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
)
REPORTS_QUEUED = Gauge(
    "analytics_reports_queued",
    "Number of reports in queue",
)
AGGREGATIONS_RUNNING = Gauge(
    "analytics_aggregations_running",
    "Number of active aggregations",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info(f"Starting {settings.service_name} v{settings.service_version}")
    
    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise
    
    # Connect to Redis
    try:
        await redis_client.connect()
        logger.info("Redis connected")
    except Exception as e:
        logger.error(f"Failed to connect to Redis: {e}")
        raise
    
    # Start report generator
    try:
        await report_generator.start()
        logger.info("Report generator started")
    except Exception as e:
        logger.error(f"Failed to start report generator: {e}")
    
    # Start data aggregator
    try:
        await data_aggregator.start()
        logger.info("Data aggregator started")
    except Exception as e:
        logger.error(f"Failed to start data aggregator: {e}")
    
    logger.info(f"Analytics service started on {settings.host}:{settings.port}")
    
    yield
    
    # Shutdown
    logger.info("Shutting down analytics service...")
    
    await report_generator.stop()
    await data_aggregator.stop()
    await redis_client.disconnect()
    await close_db()
    
    logger.info("Analytics service stopped")


# Create FastAPI application
app = FastAPI(
    title="IQ-167 Analytics & Reporting Service",
    description="Analytics, performance metrics, and report generation for the trading platform",
    version=settings.service_version,
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests and track metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    # Calculate duration
    duration = (datetime.utcnow() - start_time).total_seconds()
    
    # Log request
    logger.debug(
        f"{request.method} {request.url.path} "
        f"status={response.status_code} duration={duration:.3f}s"
    )
    
    # Update metrics
    endpoint = request.url.path
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=endpoint,
        status=response.status_code,
    ).inc()
    REQUEST_LATENCY.labels(
        method=request.method,
        endpoint=endpoint,
    ).observe(duration)
    
    return response


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.debug else "An unexpected error occurred",
        },
    )


# Prometheus metrics endpoint
@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    # Update gauges
    try:
        queue_len = await redis_client.client.llen(f"{settings.redis_prefix}queue:reports")
        REPORTS_QUEUED.set(queue_len)
    except Exception:
        pass
    
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


# Include routers
app.include_router(health_router)
app.include_router(dashboards_router)
app.include_router(performance_router)
app.include_router(reports_router)
app.include_router(exports_router)
app.include_router(alerts_router)
app.include_router(trades_router)


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": settings.service_name,
        "version": settings.service_version,
        "status": "running",
        "docs": "/docs" if settings.debug else "disabled",
    }


# Signal handlers
def handle_shutdown(signum, frame):
    """Handle shutdown signals."""
    logger.info(f"Received signal {signum}, initiating shutdown...")
    sys.exit(0)


if __name__ == "__main__":
    # Register signal handlers
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)
    
    # Run server
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers if not settings.debug else 1,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
    )

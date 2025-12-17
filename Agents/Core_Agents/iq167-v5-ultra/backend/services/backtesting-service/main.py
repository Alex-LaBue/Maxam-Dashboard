"""
IQ-167 V5.0 ULTRA Backtesting Service
Main application entry point.
"""
import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from src.core.config import settings
from src.core.database import init_db, close_db
from src.core.redis import redis_client
from src.services.backtest_manager import backtest_manager
from src.services.data_provider import data_provider
from src.api import (
    health_router,
    backtests_router,
    strategies_router,
    optimization_router,
    data_router,
)

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    "backtest_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "backtest_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
)
BACKTESTS_QUEUED = Gauge(
    "backtests_queued",
    "Number of backtests in queue",
)
BACKTESTS_RUNNING = Gauge(
    "backtests_running",
    "Number of running backtests",
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    logger.info(f"Starting {settings.service_name} v{settings.service_version}")
    
    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    # Connect to Redis
    try:
        await redis_client.connect()
        logger.info("Redis connected")
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        raise
    
    # Start data provider
    try:
        await data_provider.start()
        logger.info("Data provider started")
    except Exception as e:
        logger.warning(f"Data provider start warning: {e}")
    
    # Start backtest manager
    try:
        await backtest_manager.start()
        logger.info("Backtest manager started")
    except Exception as e:
        logger.error(f"Backtest manager start failed: {e}")
        raise
    
    logger.info(f"Service ready on port {settings.port}")
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")
    
    await backtest_manager.stop()
    await data_provider.stop()
    await redis_client.disconnect()
    await close_db()
    
    logger.info("Shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="IQ-167 Backtesting Service",
    description="Event-driven backtesting framework with strategy optimization",
    version=settings.service_version,
    lifespan=lifespan,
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
    """Log requests and collect metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    # Calculate duration
    duration = (datetime.utcnow() - start_time).total_seconds()
    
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
    
    # Log request
    logger.debug(
        f"{request.method} {endpoint} - {response.status_code} - {duration:.3f}s"
    )
    
    return response


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle uncaught exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# Prometheus metrics endpoint
@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    # Update gauges
    try:
        BACKTESTS_QUEUED.set(await redis_client.get_queue_length())
        BACKTESTS_RUNNING.set(await redis_client.get_running_count())
    except Exception:
        pass
    
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


# Mount routers
app.include_router(health_router, prefix="")
app.include_router(backtests_router, prefix="/api/v1")
app.include_router(strategies_router, prefix="/api/v1")
app.include_router(optimization_router, prefix="/api/v1")
app.include_router(data_router, prefix="/api/v1")


# Signal handlers
def handle_signal(signum, frame):
    """Handle shutdown signals."""
    logger.info(f"Received signal {signum}")
    sys.exit(0)


signal.signal(signal.SIGINT, handle_signal)
signal.signal(signal.SIGTERM, handle_signal)


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers if not settings.debug else 1,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
    )

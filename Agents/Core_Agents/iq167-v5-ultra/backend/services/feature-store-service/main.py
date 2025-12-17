"""
IQ-167 V5.0 ULTRA - Feature Store Service
Main FastAPI application for ML feature management and serving.

This service provides:
- Feature registration and discovery
- Online feature serving (low-latency real-time)
- Offline feature serving (batch processing)
- Feature transformation pipelines
- Feature versioning and lineage
- Feature statistics and monitoring
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from config import settings
from database import engine, Base
from redis_client import redis_manager

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    'feature_store_requests_total',
    'Total requests to Feature Store',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'feature_store_request_latency_seconds',
    'Request latency in seconds',
    ['method', 'endpoint']
)
FEATURE_SERVING_LATENCY = Histogram(
    'feature_serving_latency_seconds',
    'Feature serving latency',
    ['serving_type', 'feature_set']
)
ONLINE_STORE_SIZE = Gauge(
    'feature_store_online_size',
    'Number of features in online store'
)
FEATURE_FRESHNESS = Gauge(
    'feature_store_freshness_seconds',
    'Feature freshness in seconds',
    ['feature_set']
)
MATERIALIZATION_JOBS = Gauge(
    'feature_store_materialization_jobs',
    'Active materialization jobs'
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting Feature Store Service...")
    
    # Initialize database
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created/verified")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
    
    # Initialize Redis connection
    try:
        await redis_manager.connect()
        logger.info("Redis connection established")
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
    
    # Start background tasks
    app.state.background_tasks = []
    
    # Feature freshness monitor
    async def monitor_freshness():
        while True:
            try:
                # Update freshness metrics
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Freshness monitor error: {e}")
    
    task = asyncio.create_task(monitor_freshness())
    app.state.background_tasks.append(task)
    
    logger.info("Feature Store Service started successfully")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Feature Store Service...")
    
    # Cancel background tasks
    for task in app.state.background_tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    
    # Close Redis
    await redis_manager.disconnect()
    
    # Close database
    await engine.dispose()
    
    logger.info("Feature Store Service shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="IQ-167 V5.0 ULTRA - Feature Store Service",
    description="ML Feature Management and Serving Platform",
    version="5.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gzip middleware
app.add_middleware(GZipMiddleware, minimum_size=1000)


# Request timing middleware
@app.middleware("http")
async def add_timing_middleware(request: Request, call_next):
    """Add request timing and metrics."""
    import time
    start_time = time.time()
    
    response = await call_next(request)
    
    duration = time.time() - start_time
    
    # Record metrics
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code
    ).inc()
    
    REQUEST_LATENCY.labels(
        method=request.method,
        endpoint=request.url.path
    ).observe(duration)
    
    # Add timing header
    response.headers["X-Response-Time"] = f"{duration:.4f}s"
    
    return response


# Exception handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code,
            "path": str(request.url.path)
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "status_code": 500,
            "path": str(request.url.path)
        }
    )


# Import and include routers
from routers import (
    health_router,
    features_router,
    feature_sets_router,
    feature_views_router,
    online_store_router,
    offline_store_router,
    transformations_router,
    materialization_router,
    lineage_router,
    statistics_router
)

app.include_router(health_router, tags=["Health"])
app.include_router(features_router, prefix="/features", tags=["Features"])
app.include_router(feature_sets_router, prefix="/feature-sets", tags=["Feature Sets"])
app.include_router(feature_views_router, prefix="/feature-views", tags=["Feature Views"])
app.include_router(online_store_router, prefix="/online", tags=["Online Store"])
app.include_router(offline_store_router, prefix="/offline", tags=["Offline Store"])
app.include_router(transformations_router, prefix="/transformations", tags=["Transformations"])
app.include_router(materialization_router, prefix="/materialization", tags=["Materialization"])
app.include_router(lineage_router, prefix="/lineage", tags=["Lineage"])
app.include_router(statistics_router, prefix="/statistics", tags=["Statistics"])


# Prometheus metrics endpoint
@app.get("/metrics", include_in_schema=False)
async def metrics():
    """Expose Prometheus metrics."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with service information."""
    return {
        "service": "IQ-167 V5.0 ULTRA - Feature Store Service",
        "version": "5.0.0",
        "status": "operational",
        "timestamp": datetime.utcnow().isoformat(),
        "endpoints": {
            "features": "/features",
            "feature_sets": "/feature-sets",
            "feature_views": "/feature-views",
            "online_store": "/online",
            "offline_store": "/offline",
            "transformations": "/transformations",
            "materialization": "/materialization",
            "lineage": "/lineage",
            "statistics": "/statistics",
            "health": "/health",
            "docs": "/docs",
            "metrics": "/metrics"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else settings.WORKERS
    )

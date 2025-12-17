"""
IQ-167 V5.0 ULTRA - Model Registry Service
Main FastAPI application.

Model registry for versioning, deployment, and serving of ML models
for all IQ-167 trading agents.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from config import settings
from database import init_db, close_db
from redis_client import redis_manager

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# ================================================================
# Prometheus Metrics
# ================================================================

REQUEST_COUNT = Counter(
    "model_registry_requests_total",
    "Total number of requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "model_registry_request_latency_seconds",
    "Request latency in seconds",
    ["method", "endpoint"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

MODEL_COUNT = Gauge(
    "model_registry_models_total",
    "Total number of registered models"
)

VERSION_COUNT = Gauge(
    "model_registry_versions_total",
    "Total number of model versions",
    ["stage"]
)

DEPLOYMENT_COUNT = Gauge(
    "model_registry_deployments_total",
    "Total number of active deployments",
    ["environment", "status"]
)

INFERENCE_COUNT = Counter(
    "model_registry_inferences_total",
    "Total number of inference requests",
    ["model_name", "version", "status"]
)

INFERENCE_LATENCY = Histogram(
    "model_registry_inference_latency_ms",
    "Inference latency in milliseconds",
    ["model_name", "version"],
    buckets=[1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500]
)


# ================================================================
# Application Lifespan
# ================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info(f"Starting {settings.SERVICE_NAME} v{settings.SERVICE_VERSION}")
    
    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise
    
    # Initialize Redis
    try:
        await redis_manager.connect()
        logger.info("Redis connected")
    except Exception as e:
        logger.warning(f"Redis connection failed (non-fatal): {e}")
    
    # Start background tasks
    asyncio.create_task(metrics_collector())
    
    yield
    
    # Cleanup
    logger.info("Shutting down...")
    await redis_manager.disconnect()
    await close_db()
    logger.info("Shutdown complete")


async def metrics_collector():
    """Background task to collect metrics."""
    while True:
        try:
            await asyncio.sleep(60)
            # Collect metrics here
            logger.debug("Metrics collected")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Metrics collection error: {e}")


# ================================================================
# FastAPI Application
# ================================================================

app = FastAPI(
    title="IQ-167 V5.0 ULTRA - Model Registry Service",
    description="""
    Model Registry Service for the IQ-167 multi-asset algorithmic trading platform.
    
    Provides:
    - Model versioning and metadata management
    - Model artifact storage
    - Deployment and serving configuration
    - A/B testing framework
    - Model lineage tracking
    - Performance monitoring
    """,
    version=settings.SERVICE_VERSION,
    lifespan=lifespan
)


# ================================================================
# Middleware
# ================================================================

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gzip compression
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    """Add request timing and metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    # Calculate duration
    duration = (datetime.utcnow() - start_time).total_seconds()
    
    # Record metrics
    endpoint = request.url.path
    method = request.method
    status = response.status_code
    
    REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=status).inc()
    REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(duration)
    
    # Add timing header
    response.headers["X-Response-Time"] = f"{duration * 1000:.2f}ms"
    
    return response


# ================================================================
# Import and Register Routers
# ================================================================

from routers import (
    health_router,
    models_router,
    versions_router,
    artifacts_router,
    deployments_router,
    endpoints_router,
    ab_tests_router,
    serving_router,
    lineage_router,
    alerts_router,
    metrics_router
)

app.include_router(health_router, tags=["Health"])
app.include_router(models_router, prefix="/models", tags=["Models"])
app.include_router(versions_router, prefix="/versions", tags=["Versions"])
app.include_router(artifacts_router, prefix="/artifacts", tags=["Artifacts"])
app.include_router(deployments_router, prefix="/deployments", tags=["Deployments"])
app.include_router(endpoints_router, prefix="/endpoints", tags=["Endpoints"])
app.include_router(ab_tests_router, prefix="/ab-tests", tags=["A/B Tests"])
app.include_router(serving_router, prefix="/serving", tags=["Serving"])
app.include_router(lineage_router, prefix="/lineage", tags=["Lineage"])
app.include_router(alerts_router, prefix="/alerts", tags=["Alerts"])
app.include_router(metrics_router, prefix="/metrics", tags=["Metrics"])


# ================================================================
# Root Endpoints
# ================================================================

@app.get("/")
async def root() -> Dict[str, Any]:
    """Root endpoint with service information."""
    return {
        "service": "IQ-167 V5.0 ULTRA - Model Registry Service",
        "version": settings.SERVICE_VERSION,
        "status": "running",
        "endpoints": {
            "models": "/models - Model management",
            "versions": "/versions - Version management",
            "artifacts": "/artifacts - Artifact storage",
            "deployments": "/deployments - Deployment management",
            "endpoints": "/endpoints - Serving endpoints",
            "ab_tests": "/ab-tests - A/B testing",
            "serving": "/serving - Model inference",
            "lineage": "/lineage - Model lineage",
            "alerts": "/alerts - Alert management",
            "metrics": "/metrics - Performance metrics",
            "health": "/health - Health check"
        },
        "docs": "/docs"
    }


@app.get("/prometheus")
async def prometheus_metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# ================================================================
# Exception Handlers
# ================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.DEBUG else "An unexpected error occurred"
        }
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    """Handle ValueError exceptions."""
    return JSONResponse(
        status_code=400,
        content={
            "error": "Bad request",
            "detail": str(exc)
        }
    )


# ================================================================
# Main Entry Point
# ================================================================

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else settings.WORKERS,
        log_level=settings.LOG_LEVEL.lower()
    )

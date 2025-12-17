"""
IQ-167 V5.0 ULTRA - Feature Store Service

Main FastAPI application for managing ML features across all AI agents.
Provides feature definitions, transformations, storage, and serving.
"""

import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

from config import get_settings
from database import init_db, close_db
from redis_client import redis_client

# Import routers
from routers import (
    health,
    data_sources,
    feature_groups,
    features,
    transformations,
    feature_views,
    materialization,
    serving,
    statistics,
    entities,
    training_datasets,
    scheduled_jobs
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

settings = get_settings()

# Prometheus metrics
REQUEST_COUNT = Counter(
    "feature_store_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "feature_store_request_latency_seconds",
    "Request latency in seconds",
    ["method", "endpoint"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0]
)

FEATURE_SERVING_LATENCY = Histogram(
    "feature_store_serving_latency_seconds",
    "Feature serving latency in seconds",
    ["entity_type"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1]
)

ONLINE_STORE_SIZE = Gauge(
    "feature_store_online_store_keys",
    "Number of keys in online store"
)

FEATURE_GROUPS_TOTAL = Gauge(
    "feature_store_feature_groups_total",
    "Total number of feature groups"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info(f"Starting {settings.SERVICE_NAME} v{settings.SERVICE_VERSION}")
    
    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
    
    # Connect to Redis
    try:
        await redis_client.connect()
        logger.info("Connected to Redis online store")
    except Exception as e:
        logger.error(f"Failed to connect to Redis: {e}")
    
    yield
    
    # Shutdown
    logger.info(f"Shutting down {settings.SERVICE_NAME}")
    
    # Disconnect from Redis
    try:
        await redis_client.disconnect()
        logger.info("Disconnected from Redis")
    except Exception as e:
        logger.error(f"Error disconnecting from Redis: {e}")
    
    # Close database
    try:
        await close_db()
        logger.info("Database connections closed")
    except Exception as e:
        logger.error(f"Error closing database: {e}")


# Create FastAPI application
app = FastAPI(
    title="IQ-167 Feature Store Service",
    description="ML Feature Store for managing features across all AI trading agents",
    version=settings.SERVICE_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Middleware to collect request metrics."""
    start_time = time.time()
    
    response = await call_next(request)
    
    duration = time.time() - start_time
    endpoint = request.url.path
    method = request.method
    status = response.status_code
    
    REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=status).inc()
    REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(duration)
    
    response.headers["X-Response-Time"] = f"{duration:.4f}s"
    return response


# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(data_sources.router, prefix="/data-sources", tags=["Data Sources"])
app.include_router(feature_groups.router, prefix="/feature-groups", tags=["Feature Groups"])
app.include_router(features.router, prefix="/features", tags=["Features"])
app.include_router(transformations.router, prefix="/transformations", tags=["Transformations"])
app.include_router(feature_views.router, prefix="/feature-views", tags=["Feature Views"])
app.include_router(materialization.router, prefix="/materialization", tags=["Materialization"])
app.include_router(serving.router, prefix="/serving", tags=["Feature Serving"])
app.include_router(statistics.router, prefix="/statistics", tags=["Statistics"])
app.include_router(entities.router, prefix="/entities", tags=["Entities"])
app.include_router(training_datasets.router, prefix="/training-datasets", tags=["Training Datasets"])
app.include_router(scheduled_jobs.router, prefix="/scheduled-jobs", tags=["Scheduled Jobs"])


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "status": "running",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.get("/info")
async def info() -> Dict[str, Any]:
    """Service information endpoint."""
    # Get online store stats
    online_stats = await redis_client.get_online_store_stats()
    
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "port": settings.SERVICE_PORT,
        "metrics_port": settings.METRICS_PORT,
        "configuration": {
            "max_feature_groups": settings.MAX_FEATURE_GROUPS,
            "max_features_per_group": settings.MAX_FEATURES_PER_GROUP,
            "max_transformations": settings.MAX_TRANSFORMATIONS,
            "online_store_ttl_seconds": settings.ONLINE_STORE_TTL_SECONDS,
            "offline_store_retention_days": settings.OFFLINE_STORE_RETENTION_DAYS,
            "serving_timeout_ms": settings.SERVING_TIMEOUT_MS,
            "serving_max_features_per_request": settings.SERVING_MAX_FEATURES_PER_REQUEST,
            "materialization_interval_minutes": settings.MATERIALIZATION_INTERVAL_MINUTES,
            "drift_detection_enabled": settings.DRIFT_DETECTION_ENABLED
        },
        "online_store": online_stats,
        "integrations": {
            "experiment_tracking_url": settings.EXPERIMENT_TRACKING_URL,
            "model_registry_url": settings.MODEL_REGISTRY_URL,
            "data_ingestion_url": settings.DATA_INGESTION_URL,
            "clickhouse_enabled": settings.CLICKHOUSE_ENABLED
        },
        "timestamp": datetime.utcnow().isoformat()
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG,
        workers=1
    )

"""
IQ-167 V5.0 ULTRA - ML Training Service
Main FastAPI application for model training, experiment tracking, and model registry.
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
from database import init_database, check_database_connection
from redis_client import redis_manager

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================
# Prometheus Metrics
# ============================================================

REQUEST_COUNT = Counter(
    'ml_requests_total',
    'Total ML service requests',
    ['method', 'endpoint', 'status']
)

REQUEST_LATENCY = Histogram(
    'ml_request_latency_seconds',
    'Request latency in seconds',
    ['method', 'endpoint']
)

TRAINING_JOBS = Gauge(
    'ml_training_jobs_active',
    'Number of active training jobs'
)

EXPERIMENTS_TOTAL = Counter(
    'ml_experiments_total',
    'Total experiments created',
    ['status']
)

MODELS_REGISTERED = Counter(
    'ml_models_registered_total',
    'Total models registered',
    ['model_type', 'framework']
)

MODEL_DEPLOYMENTS = Gauge(
    'ml_model_deployments_active',
    'Active model deployments',
    ['stage']
)

FEATURE_COMPUTATIONS = Counter(
    'ml_feature_computations_total',
    'Total feature computations',
    ['feature_set']
)

GPU_UTILIZATION = Gauge(
    'ml_gpu_utilization_percent',
    'GPU utilization percentage',
    ['gpu_id']
)


# ============================================================
# Application Lifespan
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting IQ-167 ML Training Service...")
    
    # Initialize database
    await init_database()
    logger.info("Database initialized")
    
    # Initialize Redis
    await redis_manager.initialize()
    logger.info("Redis connected")
    
    # Initialize ML components
    from services import (
        training_service, experiment_service,
        model_registry_service, feature_service
    )
    
    # Start background tasks
    background_tasks = []
    
    # Training job monitor
    async def monitor_training_jobs():
        while True:
            try:
                active_jobs = await training_service.get_active_job_count()
                TRAINING_JOBS.set(active_jobs)
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Training monitor error: {e}")
                await asyncio.sleep(60)
    
    # Model deployment monitor
    async def monitor_deployments():
        while True:
            try:
                deployments = await model_registry_service.get_deployment_counts()
                for stage, count in deployments.items():
                    MODEL_DEPLOYMENTS.labels(stage=stage).set(count)
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Deployment monitor error: {e}")
                await asyncio.sleep(60)
    
    # Feature computation cleanup
    async def cleanup_old_features():
        while True:
            try:
                await feature_service.cleanup_expired_features()
                await asyncio.sleep(3600)  # Every hour
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Feature cleanup error: {e}")
                await asyncio.sleep(3600)
    
    background_tasks.append(asyncio.create_task(monitor_training_jobs()))
    background_tasks.append(asyncio.create_task(monitor_deployments()))
    background_tasks.append(asyncio.create_task(cleanup_old_features()))
    
    logger.info("ML Training Service started successfully")
    
    yield
    
    # Shutdown
    logger.info("Shutting down ML Training Service...")
    
    for task in background_tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    
    await redis_manager.close()
    logger.info("ML Training Service stopped")


# ============================================================
# FastAPI Application
# ============================================================

app = FastAPI(
    title="IQ-167 ML Training Service",
    description="Machine Learning Training, Experiment Tracking, and Model Registry",
    version="5.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# ============================================================
# Middleware
# ============================================================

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
    """Collect request metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    duration = (datetime.utcnow() - start_time).total_seconds()
    
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code
    ).inc()
    
    REQUEST_LATENCY.labels(
        method=request.method,
        endpoint=request.url.path
    ).observe(duration)
    
    return response


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Add security headers."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    return response


# ============================================================
# Include Routers
# ============================================================

from routers import (
    health_router,
    training_router,
    experiments_router,
    models_router,
    features_router,
    pipelines_router,
    deployments_router,
    metrics_router
)

app.include_router(health_router, tags=["Health"])
app.include_router(training_router, prefix="/training", tags=["Training"])
app.include_router(experiments_router, prefix="/experiments", tags=["Experiments"])
app.include_router(models_router, prefix="/models", tags=["Model Registry"])
app.include_router(features_router, prefix="/features", tags=["Feature Store"])
app.include_router(pipelines_router, prefix="/pipelines", tags=["Pipelines"])
app.include_router(deployments_router, prefix="/deployments", tags=["Deployments"])
app.include_router(metrics_router, prefix="/ml-metrics", tags=["ML Metrics"])


# ============================================================
# Prometheus Metrics Endpoint
# ============================================================

@app.get("/metrics")
async def get_metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# ============================================================
# Exception Handlers
# ============================================================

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


# ============================================================
# Root Endpoint
# ============================================================

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "IQ-167 ML Training Service",
        "version": "5.0.0",
        "status": "running",
        "docs": "/docs"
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

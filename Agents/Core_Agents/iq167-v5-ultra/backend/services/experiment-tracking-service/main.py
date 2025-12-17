"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Main Application Entry Point.
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from config import settings
from database import init_db, close_db
from redis_client import redis_client

# Import routers
from routers import (
    health,
    projects,
    experiments,
    runs,
    parameters,
    metrics,
    artifacts,
    studies,
    trials,
    comparisons,
    checkpoints,
    notifications
)


# ================================================================
# Prometheus Metrics
# ================================================================

REQUEST_COUNT = Counter(
    "experiment_tracking_requests_total",
    "Total requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "experiment_tracking_request_latency_seconds",
    "Request latency",
    ["method", "endpoint"]
)

ACTIVE_RUNS = Counter(
    "experiment_tracking_active_runs",
    "Number of active runs"
)


# ================================================================
# Lifespan Management
# ================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan management."""
    # Startup
    print(f"Starting {settings.SERVICE_NAME} v{settings.SERVICE_VERSION}")
    
    # Initialize database
    await init_db()
    print("Database initialized")
    
    # Connect to Redis
    await redis_client.connect()
    print("Redis connected")
    
    yield
    
    # Shutdown
    print("Shutting down...")
    
    # Close Redis
    await redis_client.disconnect()
    print("Redis disconnected")
    
    # Close database
    await close_db()
    print("Database closed")


# ================================================================
# Application Factory
# ================================================================

def create_app() -> FastAPI:
    """Create FastAPI application."""
    
    app = FastAPI(
        title="IQ-167 V5.0 ULTRA - Experiment Tracking Service",
        description="ML experiment tracking, hyperparameter tuning, and run management",
        version=settings.SERVICE_VERSION,
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=lifespan
    )
    
    # ================================================================
    # Middleware
    # ================================================================
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"]
    )
    
    # Compression
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    
    # Request timing middleware
    @app.middleware("http")
    async def timing_middleware(request: Request, call_next):
        start_time = datetime.utcnow()
        
        response = await call_next(request)
        
        duration = (datetime.utcnow() - start_time).total_seconds()
        
        # Record metrics
        endpoint = request.url.path
        method = request.method
        status = response.status_code
        
        REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=status).inc()
        REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(duration)
        
        # Add timing header
        response.headers["X-Response-Time"] = f"{duration:.4f}s"
        
        return response
    
    # ================================================================
    # Exception Handlers
    # ================================================================
    
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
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
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "detail": str(exc) if settings.DEBUG else None,
                "path": str(request.url.path)
            }
        )
    
    # ================================================================
    # Register Routers
    # ================================================================
    
    # Health check
    app.include_router(health.router)
    
    # API v1 routers
    api_prefix = settings.API_PREFIX
    
    app.include_router(projects.router, prefix=api_prefix)
    app.include_router(experiments.router, prefix=api_prefix)
    app.include_router(runs.router, prefix=api_prefix)
    app.include_router(parameters.router, prefix=api_prefix)
    app.include_router(metrics.router, prefix=api_prefix)
    app.include_router(artifacts.router, prefix=api_prefix)
    app.include_router(studies.router, prefix=api_prefix)
    app.include_router(trials.router, prefix=api_prefix)
    app.include_router(comparisons.router, prefix=api_prefix)
    app.include_router(checkpoints.router, prefix=api_prefix)
    app.include_router(notifications.router, prefix=api_prefix)
    
    # ================================================================
    # Root Endpoints
    # ================================================================
    
    @app.get("/")
    async def root() -> Dict[str, Any]:
        """Root endpoint with service info."""
        return {
            "service": settings.SERVICE_NAME,
            "version": settings.SERVICE_VERSION,
            "status": "running",
            "timestamp": datetime.utcnow().isoformat(),
            "docs": "/docs" if settings.DEBUG else "disabled",
            "endpoints": {
                "health": "/health",
                "metrics": "/metrics",
                "api": settings.API_PREFIX
            }
        }
    
    @app.get("/metrics")
    async def prometheus_metrics():
        """Prometheus metrics endpoint."""
        return Response(
            content=generate_latest(),
            media_type=CONTENT_TYPE_LATEST
        )
    
    @app.get("/info")
    async def service_info() -> Dict[str, Any]:
        """Detailed service information."""
        redis_stats = await redis_client.get_stats()
        
        return {
            "service": settings.SERVICE_NAME,
            "version": settings.SERVICE_VERSION,
            "debug": settings.DEBUG,
            "configuration": {
                "max_experiments_per_project": settings.MAX_EXPERIMENTS_PER_PROJECT,
                "max_runs_per_experiment": settings.MAX_RUNS_PER_EXPERIMENT,
                "max_trials_per_study": settings.MAX_TRIALS_PER_STUDY,
                "metrics_retention_days": settings.METRICS_RETENTION_DAYS,
                "artifact_storage_type": settings.ARTIFACT_STORAGE_TYPE
            },
            "integrations": {
                "mlflow_enabled": settings.MLFLOW_ENABLED,
                "wandb_enabled": settings.WANDB_ENABLED
            },
            "redis": redis_stats
        }
    
    return app


# Create application instance
app = create_app()


# ================================================================
# Main Entry Point
# ================================================================

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        workers=settings.WORKERS,
        reload=settings.DEBUG
    )

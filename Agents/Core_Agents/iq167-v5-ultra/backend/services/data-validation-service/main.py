"""
IQ-167 V5.0 ULTRA - Data Validation Service

Main FastAPI application for data quality monitoring, schema validation,
anomaly detection, and quality metrics tracking.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from config import get_settings
from database import init_db, close_db

# Import routers
from routers import (
    health,
    schemas,
    rules,
    expectations,
    jobs,
    profiling,
    anomalies,
    quality,
    alerts,
    schedules
)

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
    "data_validation_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "data_validation_request_latency_seconds",
    "Request latency in seconds",
    ["method", "endpoint"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

VALIDATION_JOBS_TOTAL = Gauge(
    "data_validation_jobs_total",
    "Total validation jobs",
    ["status"]
)

VALIDATION_SUCCESS_RATE = Gauge(
    "data_validation_success_rate",
    "Validation success rate",
    ["schema"]
)

ANOMALIES_DETECTED = Counter(
    "data_validation_anomalies_total",
    "Total anomalies detected",
    ["severity", "detector"]
)

QUALITY_SCORE = Gauge(
    "data_validation_quality_score",
    "Data quality score",
    ["schema", "dimension"]
)

SCHEMAS_TOTAL = Gauge(
    "data_validation_schemas_total",
    "Total schemas registered"
)


# =============================================================================
# Lifespan Management
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan management."""
    logger.info(f"Starting {settings.SERVICE_NAME} v{settings.SERVICE_VERSION}")
    
    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    logger.info(f"Service ready on port {settings.SERVICE_PORT}")
    
    yield
    
    # Cleanup
    logger.info("Shutting down service...")
    await close_db()
    logger.info("Service shutdown complete")


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="IQ-167 Data Validation Service",
    description="Data quality monitoring, schema validation, anomaly detection, and quality metrics",
    version=settings.SERVICE_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)


# =============================================================================
# Middleware
# =============================================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Track request metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    # Calculate latency
    latency = (datetime.utcnow() - start_time).total_seconds()
    
    # Skip metrics endpoint
    if not request.url.path.startswith("/metrics"):
        endpoint = request.url.path.split("/")[1] if len(request.url.path.split("/")) > 1 else "root"
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=endpoint,
            status=response.status_code
        ).inc()
        REQUEST_LATENCY.labels(
            method=request.method,
            endpoint=endpoint
        ).observe(latency)
    
    return response


# =============================================================================
# Include Routers
# =============================================================================

app.include_router(health.router, tags=["Health"])
app.include_router(schemas.router, prefix="/schemas", tags=["Schemas"])
app.include_router(rules.router, prefix="/rules", tags=["Validation Rules"])
app.include_router(expectations.router, prefix="/expectations", tags=["Expectations"])
app.include_router(jobs.router, prefix="/jobs", tags=["Validation Jobs"])
app.include_router(profiling.router, prefix="/profiling", tags=["Data Profiling"])
app.include_router(anomalies.router, prefix="/anomalies", tags=["Anomaly Detection"])
app.include_router(quality.router, prefix="/quality", tags=["Quality Metrics"])
app.include_router(alerts.router, prefix="/alerts", tags=["Alerts"])
app.include_router(schedules.router, prefix="/schedules", tags=["Scheduled Validations"])


# =============================================================================
# Root Endpoints
# =============================================================================

@app.get("/")
async def root():
    """Service information."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "status": "running",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/info")
async def info():
    """Detailed service information."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "description": "Data quality monitoring, schema validation, anomaly detection",
        "capabilities": {
            "schema_validation": True,
            "expectations": True,
            "data_profiling": True,
            "anomaly_detection": settings.ANOMALY_DETECTION_ENABLED,
            "quality_metrics": True,
            "alerting": settings.ALERTING_ENABLED
        },
        "limits": {
            "max_schemas": settings.MAX_SCHEMAS,
            "max_rules_per_schema": settings.MAX_RULES_PER_SCHEMA,
            "max_expectations_per_suite": settings.MAX_EXPECTATIONS_PER_SUITE,
            "max_anomaly_detectors": settings.MAX_ANOMALY_DETECTORS
        },
        "quality_dimensions": [
            "completeness",
            "accuracy",
            "consistency",
            "timeliness",
            "uniqueness"
        ],
        "anomaly_methods": [
            "zscore",
            "iqr",
            "isolation_forest",
            "local_outlier_factor",
            "moving_average",
            "prophet"
        ],
        "ports": {
            "http": settings.SERVICE_PORT,
            "metrics": settings.METRICS_PORT
        }
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# =============================================================================
# Exception Handlers
# =============================================================================

@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    """Handle validation errors."""
    return JSONResponse(
        status_code=400,
        content={
            "error": "Validation Error",
            "detail": str(exc),
            "path": request.url.path
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "detail": str(exc) if settings.DEBUG else "An unexpected error occurred",
            "path": request.url.path
        }
    )


# =============================================================================
# Run Application
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower()
    )

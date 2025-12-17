"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service

Main FastAPI application for workflow definitions, task orchestration,
DAG execution, and pipeline management.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
import structlog

from config import get_settings, WORKFLOW_TYPES, TASK_TYPES
from database import init_db, close_db

settings = get_settings()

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
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# =============================================================================
# Prometheus Metrics
# =============================================================================

REQUEST_COUNT = Counter(
    "workflow_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "workflow_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"]
)

WORKFLOW_RUNS = Counter(
    "workflow_runs_total",
    "Total workflow runs",
    ["workflow_type", "status"]
)

TASK_RUNS = Counter(
    "workflow_task_runs_total",
    "Total task runs",
    ["task_type", "status"]
)

ACTIVE_WORKFLOWS = Gauge(
    "workflow_active_runs",
    "Currently active workflow runs"
)

ACTIVE_TASKS = Gauge(
    "workflow_active_tasks",
    "Currently active tasks"
)

QUEUE_SIZE = Gauge(
    "workflow_queue_size",
    "Task queue size",
    ["queue_name"]
)


# =============================================================================
# Lifespan Management
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting Workflow Orchestration Service", 
                version=settings.SERVICE_VERSION)
    
    await init_db()
    logger.info("Database initialized")
    
    # Start background scheduler if enabled
    if settings.SCHEDULER_ENABLED:
        logger.info("Scheduler enabled")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Workflow Orchestration Service")
    await close_db()


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="IQ-167 Workflow Orchestration Service",
    description="Workflow definitions, task orchestration, and DAG execution for IQ-167 trading platform",
    version=settings.SERVICE_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan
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
    """Collect HTTP metrics."""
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
async def logging_middleware(request: Request, call_next):
    """Log all requests."""
    request_id = request.headers.get("X-Request-ID", str(datetime.utcnow().timestamp()))
    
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
    """Handle all unhandled exceptions."""
    logger.error(
        "Unhandled exception",
        error=str(exc),
        path=request.url.path
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": str(exc) if settings.DEBUG else "An error occurred"
        }
    )


# =============================================================================
# Include Routers
# =============================================================================

from routers import (
    health,
    workflows,
    tasks,
    runs,
    schedules,
    triggers,
    events,
    artifacts,
    queues,
    metrics
)

app.include_router(health.router)
app.include_router(workflows.router)
app.include_router(tasks.router)
app.include_router(runs.router)
app.include_router(schedules.router)
app.include_router(triggers.router)
app.include_router(events.router)
app.include_router(artifacts.router)
app.include_router(queues.router)
app.include_router(metrics.router)


# =============================================================================
# Root Endpoints
# =============================================================================

@app.get("/")
async def root():
    """Service root endpoint."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "status": "operational",
        "timestamp": datetime.utcnow().isoformat(),
        "endpoints": {
            "health": "/health",
            "workflows": "/workflows",
            "tasks": "/tasks",
            "runs": "/runs",
            "schedules": "/schedules",
            "triggers": "/triggers",
            "events": "/events",
            "artifacts": "/artifacts",
            "queues": "/queues",
            "metrics": "/metrics",
            "docs": "/docs"
        }
    }


@app.get("/info")
async def info():
    """Service information."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "environment": settings.ENVIRONMENT,
        "workflow_types": len(WORKFLOW_TYPES),
        "task_types": len(TASK_TYPES),
        "features": {
            "scheduler": settings.SCHEDULER_ENABLED,
            "metrics": settings.METRICS_ENABLED,
            "tracing": settings.TRACING_ENABLED
        },
        "configuration": {
            "max_concurrent_workflows": settings.MAX_CONCURRENT_WORKFLOWS,
            "max_concurrent_tasks": settings.MAX_CONCURRENT_TASKS,
            "workflow_timeout": settings.WORKFLOW_TIMEOUT_SECONDS,
            "task_timeout": settings.TASK_TIMEOUT_SECONDS,
            "dag_max_nodes": settings.DAG_MAX_NODES,
            "dag_parallelism": settings.DAG_PARALLELISM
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
# Entry Point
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

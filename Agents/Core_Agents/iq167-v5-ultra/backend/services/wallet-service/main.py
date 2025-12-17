"""
IQ-167 V5.0 ULTRA - Wallet & Custody Service
Main FastAPI application entry point.

Port: 8013 (API), 9113 (Metrics)
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from config import settings
from database import check_database_connection, Base, engine
from redis_client import redis_manager

# Import routers
from routers import (
    health,
    wallets,
    addresses,
    transactions,
    withdrawals,
    custody,
    policies,
    signing,
)

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    "wallet_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "wallet_request_latency_seconds",
    "Request latency in seconds",
    ["method", "endpoint"]
)
WALLET_BALANCE = Gauge(
    "wallet_balance_usd",
    "Wallet balance in USD",
    ["wallet_type", "chain"]
)
TRANSACTION_COUNT = Counter(
    "wallet_transactions_total",
    "Total transactions",
    ["type", "chain", "status"]
)
PENDING_WITHDRAWALS = Gauge(
    "wallet_pending_withdrawals",
    "Number of pending withdrawals"
)
SIGNING_OPERATIONS = Counter(
    "wallet_signing_operations_total",
    "Signing operations",
    ["operation", "status"]
)
CUSTODY_OPERATIONS = Counter(
    "wallet_custody_operations_total",
    "Custody provider operations",
    ["provider", "operation", "status"]
)
SECURITY_EVENTS = Counter(
    "wallet_security_events_total",
    "Security events",
    ["event_type", "severity"]
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting Wallet & Custody Service...")
    
    # Initialize database
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables initialized")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    # Initialize Redis connection
    try:
        await redis_manager.initialize()
        logger.info("Redis connection initialized")
    except Exception as e:
        logger.error(f"Redis initialization failed: {e}")
        raise
    
    # Start background tasks
    balance_monitor_task = asyncio.create_task(balance_monitor())
    withdrawal_processor_task = asyncio.create_task(withdrawal_processor())
    transaction_monitor_task = asyncio.create_task(transaction_monitor())
    
    logger.info(f"Wallet Service started on port {settings.SERVICE_PORT}")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Wallet & Custody Service...")
    balance_monitor_task.cancel()
    withdrawal_processor_task.cancel()
    transaction_monitor_task.cancel()
    
    for task in [balance_monitor_task, withdrawal_processor_task, transaction_monitor_task]:
        try:
            await task
        except asyncio.CancelledError:
            pass
    
    await redis_manager.close()
    logger.info("Wallet Service shutdown complete")


async def balance_monitor():
    """Background task to monitor wallet balances."""
    while True:
        try:
            await asyncio.sleep(settings.BALANCE_CHECK_INTERVAL)
            # Balance monitoring logic handled by WalletService
            logger.debug("Balance monitoring tick")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Balance monitor error: {e}")


async def withdrawal_processor():
    """Background task to process pending withdrawals."""
    while True:
        try:
            await asyncio.sleep(settings.WITHDRAWAL_PROCESS_INTERVAL)
            # Withdrawal processing logic handled by WithdrawalService
            logger.debug("Withdrawal processing tick")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Withdrawal processor error: {e}")


async def transaction_monitor():
    """Background task to monitor transaction confirmations."""
    while True:
        try:
            await asyncio.sleep(settings.TRANSACTION_MONITOR_INTERVAL)
            # Transaction monitoring logic handled by TransactionService
            logger.debug("Transaction monitoring tick")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Transaction monitor error: {e}")


# Create FastAPI app
app = FastAPI(
    title="IQ-167 Wallet & Custody Service",
    description="Secure wallet management, custody integration, and transaction signing",
    version="5.0.0",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

# Add middleware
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
    """Middleware to track request metrics."""
    start_time = datetime.utcnow()
    
    response = await call_next(request)
    
    latency = (datetime.utcnow() - start_time).total_seconds()
    
    endpoint = request.url.path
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


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Add security headers to responses."""
    response = await call_next(request)
    
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    
    return response


# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(wallets.router, prefix="/wallets", tags=["Wallets"])
app.include_router(addresses.router, prefix="/addresses", tags=["Addresses"])
app.include_router(transactions.router, prefix="/transactions", tags=["Transactions"])
app.include_router(withdrawals.router, prefix="/withdrawals", tags=["Withdrawals"])
app.include_router(custody.router, prefix="/custody", tags=["Custody"])
app.include_router(policies.router, prefix="/policies", tags=["Policies"])
app.include_router(signing.router, prefix="/signing", tags=["Signing"])


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions."""
    if exc.status_code in [401, 403]:
        SECURITY_EVENTS.labels(
            event_type="unauthorized_access",
            severity="warning"
        ).inc()
        logger.warning(
            f"Security event: {exc.status_code} - {exc.detail} - "
            f"IP: {request.client.host if request.client else 'unknown'} - "
            f"Path: {request.url.path}"
        )
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    SECURITY_EVENTS.labels(
        event_type="internal_error",
        severity="error"
    ).inc()
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal server error",
            "status_code": 500,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.SERVICE_HOST,
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else settings.WORKERS
    )

"""
IQ-167 V5.0 ULTRA Risk Service

Comprehensive risk management service providing:
- VaR/CVaR calculations (parametric, historical, Monte Carlo)
- Risk limits monitoring and alerting
- Hedging recommendations
- Stress testing and scenario analysis
- Portfolio Greeks for derivatives
"""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

import structlog
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from src.api import health_router, risk_router, admin_router
from src.core.config import settings
from src.core.database import init_db, close_db
from src.core.redis import init_redis, close_redis
from src.core.kafka import init_kafka, close_kafka
from src.services.risk_manager import RiskManager

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)

# Global risk manager instance
risk_manager: Optional[RiskManager] = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global risk_manager
    
    logger.info("Starting IQ-167 Risk Service", version="5.0.0")
    
    # Initialize database
    await init_db()
    logger.info("Database connection established")
    
    # Initialize Redis
    await init_redis()
    logger.info("Redis connection established")
    
    # Initialize Kafka
    await init_kafka()
    logger.info("Kafka connection established")
    
    # Initialize risk manager
    risk_manager = RiskManager()
    logger.info("Risk manager initialized")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Risk Service")
    
    # Close risk manager
    if risk_manager:
        await risk_manager.close()
    
    # Close connections
    await close_kafka()
    await close_redis()
    await close_db()
    
    logger.info("Risk Service shutdown complete")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title="IQ-167 Risk Service",
        description="Comprehensive Risk Management Service",
        version="5.0.0",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )
    
    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Mount Prometheus metrics
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)
    
    # Include routers
    app.include_router(health_router, tags=["Health"])
    app.include_router(risk_router, prefix="/api/v1/risk", tags=["Risk"])
    app.include_router(admin_router, prefix="/api/v1/admin", tags=["Admin"])
    
    return app


app = create_app()


def get_risk_manager() -> RiskManager:
    """Get the global risk manager instance."""
    if risk_manager is None:
        raise RuntimeError("Risk manager not initialized")
    return risk_manager


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        reload=settings.debug,
        log_level="info",
    )

"""
IQ-167 V5.0 ULTRA Portfolio Service

Main FastAPI application for portfolio management.
"""

import logging
from contextlib import asynccontextmanager
from typing import Optional

import structlog
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from src.core.config import settings
from src.core.database import init_db, close_db
from src.core.redis import init_redis, close_redis
from src.core.kafka import init_kafka, close_kafka
from src.services.portfolio_manager import PortfolioManager

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# Global portfolio manager
_portfolio_manager: Optional[PortfolioManager] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global _portfolio_manager
    
    logger.info("Starting Portfolio Service...")
    
    # Initialize database
    logger.info("Initializing database...")
    await init_db()
    
    # Initialize Redis
    logger.info("Initializing Redis...")
    await init_redis()
    
    # Initialize Kafka
    logger.info("Initializing Kafka...")
    try:
        await init_kafka()
    except Exception as e:
        logger.warning("Kafka initialization failed", error=str(e))
    
    # Initialize portfolio manager
    _portfolio_manager = PortfolioManager()
    
    logger.info(
        "Portfolio Service started",
        host=settings.host,
        port=settings.port,
    )
    
    yield
    
    # Cleanup
    logger.info("Shutting down Portfolio Service...")
    
    if _portfolio_manager:
        await _portfolio_manager.close()
        _portfolio_manager = None
    
    await close_kafka()
    await close_redis()
    await close_db()
    
    logger.info("Portfolio Service stopped")


def create_app() -> FastAPI:
    """Create FastAPI application."""
    app = FastAPI(
        title="IQ-167 Portfolio Service",
        description="Portfolio management service for IQ-167 V5.0 ULTRA",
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
    
    # Prometheus metrics
    if settings.metrics_enabled:
        metrics_app = make_asgi_app()
        app.mount("/metrics", metrics_app)
    
    # Include routers
    from src.api import (
        health_router,
        portfolios_router,
        positions_router,
        transactions_router,
        performance_router,
    )
    
    app.include_router(health_router)
    app.include_router(portfolios_router, prefix="/api/v1")
    app.include_router(positions_router, prefix="/api/v1")
    app.include_router(transactions_router, prefix="/api/v1")
    app.include_router(performance_router, prefix="/api/v1")
    
    return app


def get_portfolio_manager() -> PortfolioManager:
    """Get portfolio manager instance."""
    if _portfolio_manager is None:
        raise RuntimeError("Portfolio manager not initialized")
    return _portfolio_manager


# Create application instance
app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "src.main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        reload=settings.debug,
    )

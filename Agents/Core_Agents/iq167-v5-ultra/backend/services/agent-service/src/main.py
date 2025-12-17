"""
IQ-167 V5.0 ULTRA Agent Service

Multi-Agent AI Trading System with 7 specialized agents:
- Sentiment Agent: NLP/LLM analysis of market sentiment
- Fundamental Agent: Valuation and on-chain analysis
- Technical Agent: Technical indicators and ML patterns
- Liquidity Agent: Order book and execution analysis
- Portfolio Agent: Position sizing and allocation
- Risk Agent: Risk management and hedging
- Master Integration Agent: Decision synthesis and execution
"""

import asyncio
import signal
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from src.api import agents_router, health_router, signals_router, admin_router
from src.core.config import settings
from src.core.database import init_db, close_db
from src.core.redis import init_redis, close_redis
from src.core.kafka import init_kafka, close_kafka
from src.services.agent_orchestrator import AgentOrchestrator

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

# Global orchestrator instance
orchestrator: AgentOrchestrator | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global orchestrator
    
    logger.info("Starting IQ-167 Agent Service", version="5.0.0")
    
    # Initialize database
    await init_db()
    logger.info("Database connection established")
    
    # Initialize Redis
    await init_redis()
    logger.info("Redis connection established")
    
    # Initialize Kafka
    await init_kafka()
    logger.info("Kafka connection established")
    
    # Initialize agent orchestrator
    orchestrator = AgentOrchestrator()
    await orchestrator.initialize()
    logger.info("Agent orchestrator initialized", agents=orchestrator.agent_count)
    
    # Start background tasks
    orchestrator_task = asyncio.create_task(orchestrator.run())
    
    yield
    
    # Shutdown
    logger.info("Shutting down Agent Service")
    
    # Stop orchestrator
    if orchestrator:
        await orchestrator.shutdown()
    orchestrator_task.cancel()
    
    # Close connections
    await close_kafka()
    await close_redis()
    await close_db()
    
    logger.info("Agent Service shutdown complete")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title="IQ-167 Agent Service",
        description="Multi-Agent AI Trading System",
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
    app.include_router(agents_router, prefix="/api/v1/agents", tags=["Agents"])
    app.include_router(signals_router, prefix="/api/v1/signals", tags=["Signals"])
    app.include_router(admin_router, prefix="/api/v1/admin", tags=["Admin"])
    
    return app


app = create_app()


def get_orchestrator() -> AgentOrchestrator:
    """Get the global orchestrator instance."""
    if orchestrator is None:
        raise RuntimeError("Orchestrator not initialized")
    return orchestrator


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        reload=settings.debug,
        log_level="info",
    )

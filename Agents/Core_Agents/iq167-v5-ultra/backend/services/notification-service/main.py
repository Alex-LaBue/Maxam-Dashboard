"""
Notification Service - Main Application Entry Point
"""
import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app, Counter, Histogram, Gauge

from src.core.config import settings
from src.core.database import init_db, close_db
from src.core.redis import redis_client
from src.core.kafka import kafka_client
from src.services import notification_manager
from src.api import (
    health_router,
    notifications_router,
    preferences_router,
    alerts_router,
    webhooks_router,
    templates_router,
    devices_router,
)

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    "notification_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "notification_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
)
NOTIFICATIONS_SENT = Counter(
    "notification_sent_total",
    "Total notifications sent",
    ["channel", "status"],
)
ACTIVE_CONNECTIONS = Gauge(
    "notification_active_connections",
    "Active database connections",
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    logger.info(f"Starting {settings.service_name} v{settings.service_version}")
    
    # Initialize database
    await init_db()
    logger.info("Database initialized")
    
    # Connect to Redis
    await redis_client.connect()
    logger.info("Redis connected")
    
    # Start Kafka consumer
    try:
        await kafka_client.start_consumer()
        await kafka_client.start_producer()
        
        # Register message handlers
        kafka_client.register_handler("notifications", handle_notification_event)
        kafka_client.register_handler("alerts", handle_alert_event)
        kafka_client.register_handler("order-events", handle_order_event)
        kafka_client.register_handler("agent-signals", handle_agent_signal)
        
        # Start consuming in background
        asyncio.create_task(kafka_client.consume())
        logger.info("Kafka consumer started")
    except Exception as e:
        logger.warning(f"Kafka not available: {e}")
    
    # Start notification manager
    await notification_manager.start()
    logger.info("Notification manager started")
    
    logger.info(f"Service ready on {settings.host}:{settings.port}")
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")
    
    await notification_manager.stop()
    await kafka_client.stop()
    await redis_client.disconnect()
    await close_db()
    
    logger.info("Shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="IQ-167 Notification Service",
    description="Multi-channel notification delivery system for trading alerts and updates",
    version=settings.service_version,
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests and track metrics."""
    import time
    start_time = time.time()
    
    response = await call_next(request)
    
    duration = time.time() - start_time
    
    # Track metrics
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code,
    ).inc()
    REQUEST_LATENCY.labels(
        method=request.method,
        endpoint=request.url.path,
    ).observe(duration)
    
    # Log request
    logger.debug(
        f"{request.method} {request.url.path} - {response.status_code} - {duration:.3f}s"
    )
    
    return response


# Exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle unhandled exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": str(exc)},
    )


# Mount Prometheus metrics
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

# Include routers
app.include_router(health_router)
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(preferences_router, prefix="/api/v1")
app.include_router(alerts_router, prefix="/api/v1")
app.include_router(webhooks_router, prefix="/api/v1")
app.include_router(templates_router, prefix="/api/v1")
app.include_router(devices_router, prefix="/api/v1")


# Kafka message handlers
async def handle_notification_event(message: dict):
    """Handle notification events from Kafka."""
    try:
        event_type = message.get("type")
        
        if event_type == "send":
            await notification_manager.send(
                user_id=message["user_id"],
                title=message["title"],
                message=message["message"],
                category=message.get("category"),
                priority=message.get("priority"),
                data=message.get("data"),
            )
        elif event_type == "batch":
            await notification_manager.send_batch(
                user_ids=message["user_ids"],
                title=message["title"],
                message=message["message"],
            )
    except Exception as e:
        logger.error(f"Error handling notification event: {e}")


async def handle_alert_event(message: dict):
    """Handle alert events from Kafka."""
    try:
        from src.models import AlertType
        
        await notification_manager.send_alert(
            user_id=message["user_id"],
            alert_type=AlertType(message["alert_type"]),
            title=message["title"],
            message=message["message"],
            data=message.get("data"),
            action_url=message.get("action_url"),
        )
    except Exception as e:
        logger.error(f"Error handling alert event: {e}")


async def handle_order_event(message: dict):
    """Handle order events from trading service."""
    try:
        from src.models import AlertType
        
        event_type = message.get("type")
        
        alert_type_map = {
            "order_filled": AlertType.ORDER_FILLED,
            "order_cancelled": AlertType.ORDER_CANCELLED,
            "order_rejected": AlertType.ORDER_REJECTED,
            "stop_loss_triggered": AlertType.STOP_LOSS_TRIGGERED,
            "take_profit_triggered": AlertType.TAKE_PROFIT_TRIGGERED,
        }
        
        alert_type = alert_type_map.get(event_type)
        if alert_type:
            await notification_manager.send_alert(
                user_id=message["user_id"],
                alert_type=alert_type,
                title=message.get("title", f"Order {event_type.replace('_', ' ').title()}"),
                message=message.get("message", ""),
                data=message.get("data"),
            )
    except Exception as e:
        logger.error(f"Error handling order event: {e}")


async def handle_agent_signal(message: dict):
    """Handle AI agent signals."""
    try:
        from src.models import AlertType
        
        await notification_manager.send_alert(
            user_id=message["user_id"],
            alert_type=AlertType.AGENT_SIGNAL,
            title=f"Agent Signal: {message.get('action', 'Update')}",
            message=message.get("message", ""),
            data={
                "agent_type": message.get("agent_type"),
                "symbol": message.get("symbol"),
                "action": message.get("action"),
                "confidence": message.get("confidence"),
                "score": message.get("score"),
            },
        )
    except Exception as e:
        logger.error(f"Error handling agent signal: {e}")


def main():
    """Main entry point."""
    # Handle signals
    def signal_handler(sig, frame):
        logger.info("Received shutdown signal")
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Run server
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers if not settings.debug else 1,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
    )


if __name__ == "__main__":
    main()

"""
=============================================================================
IQ-167 V5.0 ULTRA - API Router
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Main API router combining all endpoints
=============================================================================
"""

from fastapi import APIRouter

from app.api.v1.endpoints import health, users

# Create main router
api_router = APIRouter()

# Include health endpoints (no prefix)
api_router.include_router(health.router)

# Include v1 API endpoints
api_router.include_router(users.router, prefix="/api/v1")

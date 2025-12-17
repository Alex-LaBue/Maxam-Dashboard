"""
Webhook endpoints API.
"""
import logging
import secrets
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.models import WebhookEndpoint
from src.services import webhook_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


# Request/Response Models

class CreateWebhookRequest(BaseModel):
    """Request to create a webhook endpoint."""
    name: str = Field(..., max_length=100)
    url: str = Field(..., max_length=512)
    categories: Optional[List[str]] = None
    alert_types: Optional[List[str]] = None
    headers: Optional[Dict[str, str]] = None
    auth_type: Optional[str] = Field(None, pattern=r"^(none|basic|bearer|hmac)$")
    auth_value: Optional[str] = None


class UpdateWebhookRequest(BaseModel):
    """Request to update a webhook endpoint."""
    name: Optional[str] = Field(None, max_length=100)
    url: Optional[str] = Field(None, max_length=512)
    enabled: Optional[bool] = None
    categories: Optional[List[str]] = None
    alert_types: Optional[List[str]] = None
    headers: Optional[Dict[str, str]] = None
    auth_type: Optional[str] = Field(None, pattern=r"^(none|basic|bearer|hmac)$")
    auth_value: Optional[str] = None


class WebhookResponse(BaseModel):
    """Webhook endpoint response."""
    id: str
    user_id: str
    name: str
    url: str
    secret: Optional[str]
    enabled: bool
    categories: Optional[List[str]]
    alert_types: Optional[List[str]]
    headers: Optional[Dict[str, str]]
    auth_type: Optional[str]
    last_triggered_at: Optional[datetime]
    last_success_at: Optional[datetime]
    last_failure_at: Optional[datetime]
    failure_count: int
    created_at: datetime


# Endpoints

@router.post("")
async def create_webhook(
    user_id: str,
    request: CreateWebhookRequest,
    session: AsyncSession = Depends(get_session),
):
    """Create a new webhook endpoint."""
    # Check existing webhooks limit (e.g., max 10 per user)
    count_result = await session.execute(
        select(func.count(WebhookEndpoint.id)).where(
            WebhookEndpoint.user_id == UUID(user_id)
        )
    )
    current_count = count_result.scalar()
    
    if current_count >= 10:
        raise HTTPException(
            status_code=400,
            detail="Maximum number of webhooks reached (10)",
        )
    
    # Check for duplicate name
    existing = await session.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.user_id == UUID(user_id),
            WebhookEndpoint.name == request.name,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail="Webhook with this name already exists",
        )
    
    # Generate secret for HMAC signing
    secret = secrets.token_urlsafe(32)
    
    webhook = WebhookEndpoint(
        id=uuid4(),
        user_id=UUID(user_id),
        name=request.name,
        url=request.url,
        secret=secret,
        categories=request.categories,
        alert_types=request.alert_types,
        headers=request.headers,
        auth_type=request.auth_type or "none",
        auth_value=request.auth_value,
    )
    session.add(webhook)
    await session.commit()
    
    return WebhookResponse(
        id=str(webhook.id),
        user_id=str(webhook.user_id),
        name=webhook.name,
        url=webhook.url,
        secret=webhook.secret,
        enabled=webhook.enabled,
        categories=webhook.categories,
        alert_types=webhook.alert_types,
        headers=webhook.headers,
        auth_type=webhook.auth_type,
        last_triggered_at=webhook.last_triggered_at,
        last_success_at=webhook.last_success_at,
        last_failure_at=webhook.last_failure_at,
        failure_count=webhook.failure_count,
        created_at=webhook.created_at,
    )


@router.get("")
async def list_webhooks(
    user_id: str,
    enabled: Optional[bool] = None,
    session: AsyncSession = Depends(get_session),
):
    """List webhook endpoints for a user."""
    query = select(WebhookEndpoint).where(
        WebhookEndpoint.user_id == UUID(user_id)
    ).order_by(WebhookEndpoint.created_at.desc())
    
    if enabled is not None:
        query = query.where(WebhookEndpoint.enabled == enabled)
    
    result = await session.execute(query)
    webhooks = result.scalars().all()
    
    return {
        "webhooks": [
            WebhookResponse(
                id=str(w.id),
                user_id=str(w.user_id),
                name=w.name,
                url=w.url,
                secret=None,  # Don't expose secret in list
                enabled=w.enabled,
                categories=w.categories,
                alert_types=w.alert_types,
                headers=w.headers,
                auth_type=w.auth_type,
                last_triggered_at=w.last_triggered_at,
                last_success_at=w.last_success_at,
                last_failure_at=w.last_failure_at,
                failure_count=w.failure_count,
                created_at=w.created_at,
            )
            for w in webhooks
        ],
        "total": len(webhooks),
    }


@router.get("/{webhook_id}")
async def get_webhook(
    webhook_id: str,
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get a specific webhook endpoint."""
    result = await session.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == UUID(webhook_id),
            WebhookEndpoint.user_id == UUID(user_id),
        )
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    return WebhookResponse(
        id=str(webhook.id),
        user_id=str(webhook.user_id),
        name=webhook.name,
        url=webhook.url,
        secret=webhook.secret,  # Include secret for single item
        enabled=webhook.enabled,
        categories=webhook.categories,
        alert_types=webhook.alert_types,
        headers=webhook.headers,
        auth_type=webhook.auth_type,
        last_triggered_at=webhook.last_triggered_at,
        last_success_at=webhook.last_success_at,
        last_failure_at=webhook.last_failure_at,
        failure_count=webhook.failure_count,
        created_at=webhook.created_at,
    )


@router.put("/{webhook_id}")
async def update_webhook(
    webhook_id: str,
    user_id: str,
    request: UpdateWebhookRequest,
    session: AsyncSession = Depends(get_session),
):
    """Update a webhook endpoint."""
    result = await session.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == UUID(webhook_id),
            WebhookEndpoint.user_id == UUID(user_id),
        )
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    # Update fields
    if request.name is not None:
        # Check for duplicate name
        existing = await session.execute(
            select(WebhookEndpoint).where(
                WebhookEndpoint.user_id == UUID(user_id),
                WebhookEndpoint.name == request.name,
                WebhookEndpoint.id != UUID(webhook_id),
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail="Webhook with this name already exists",
            )
        webhook.name = request.name
    
    if request.url is not None:
        webhook.url = request.url
    
    if request.enabled is not None:
        webhook.enabled = request.enabled
        if request.enabled:
            # Reset failure count when re-enabling
            webhook.failure_count = 0
    
    if request.categories is not None:
        webhook.categories = request.categories
    
    if request.alert_types is not None:
        webhook.alert_types = request.alert_types
    
    if request.headers is not None:
        webhook.headers = request.headers
    
    if request.auth_type is not None:
        webhook.auth_type = request.auth_type
    
    if request.auth_value is not None:
        webhook.auth_value = request.auth_value
    
    await session.commit()
    
    return WebhookResponse(
        id=str(webhook.id),
        user_id=str(webhook.user_id),
        name=webhook.name,
        url=webhook.url,
        secret=webhook.secret,
        enabled=webhook.enabled,
        categories=webhook.categories,
        alert_types=webhook.alert_types,
        headers=webhook.headers,
        auth_type=webhook.auth_type,
        last_triggered_at=webhook.last_triggered_at,
        last_success_at=webhook.last_success_at,
        last_failure_at=webhook.last_failure_at,
        failure_count=webhook.failure_count,
        created_at=webhook.created_at,
    )


@router.delete("/{webhook_id}")
async def delete_webhook(
    webhook_id: str,
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Delete a webhook endpoint."""
    result = await session.execute(
        delete(WebhookEndpoint).where(
            WebhookEndpoint.id == UUID(webhook_id),
            WebhookEndpoint.user_id == UUID(user_id),
        )
    )
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    await session.commit()
    return {"success": True}


@router.post("/{webhook_id}/test")
async def test_webhook(
    webhook_id: str,
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Test a webhook endpoint with a test payload."""
    result = await webhook_service.test_endpoint(webhook_id, user_id)
    
    if not result.get("success") and "error" in result:
        if result["error"] == "Endpoint not found":
            raise HTTPException(status_code=404, detail="Webhook not found")
    
    return result


@router.post("/{webhook_id}/rotate-secret")
async def rotate_webhook_secret(
    webhook_id: str,
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Rotate the webhook secret."""
    result = await session.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == UUID(webhook_id),
            WebhookEndpoint.user_id == UUID(user_id),
        )
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    # Generate new secret
    webhook.secret = secrets.token_urlsafe(32)
    await session.commit()
    
    return {
        "success": True,
        "secret": webhook.secret,
    }

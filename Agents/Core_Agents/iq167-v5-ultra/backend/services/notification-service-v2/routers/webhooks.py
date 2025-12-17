"""
IQ-167 V5.0 ULTRA - Notification Service Webhooks Router

Webhook endpoint management for notification delivery.
"""

import uuid
import secrets
import hmac
import hashlib
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Header
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field, HttpUrl

from database import get_db
from config import get_settings, NOTIFICATION_TYPES, NOTIFICATION_CATEGORIES
from models import WebhookEndpoint, NotificationDelivery

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class WebhookCreate(BaseModel):
    """Create a webhook endpoint."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    url: str
    method: str = Field(default="POST", pattern="^(POST|PUT|PATCH)$")
    
    # Authentication
    auth_type: Optional[str] = None  # none, basic, bearer, hmac
    auth_config: Optional[Dict[str, Any]] = None
    
    # Headers
    custom_headers: Optional[Dict[str, str]] = None
    
    # Subscriptions
    notification_types: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    
    # Settings
    rate_limit_per_minute: int = Field(default=60, ge=1, le=1000)
    
    # Owner
    user_id: Optional[str] = None


class WebhookUpdate(BaseModel):
    """Update a webhook endpoint."""
    name: Optional[str] = None
    description: Optional[str] = None
    url: Optional[str] = None
    method: Optional[str] = None
    auth_type: Optional[str] = None
    auth_config: Optional[Dict[str, Any]] = None
    custom_headers: Optional[Dict[str, str]] = None
    notification_types: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    is_enabled: Optional[bool] = None
    rate_limit_per_minute: Optional[int] = None


class WebhookResponse(BaseModel):
    """Webhook response."""
    id: str
    name: str
    description: Optional[str]
    url: str
    method: str
    auth_type: Optional[str]
    notification_types: List[str]
    categories: List[str]
    is_enabled: bool
    last_success_at: Optional[datetime]
    last_failure_at: Optional[datetime]
    consecutive_failures: int
    rate_limit_per_minute: int
    created_at: datetime
    
    class Config:
        from_attributes = True


class WebhookTestRequest(BaseModel):
    """Test webhook request."""
    notification_type: str = "system_alert"
    payload: Optional[Dict[str, Any]] = None


# =============================================================================
# Helper Functions
# =============================================================================

def generate_signature(payload: str, secret: str) -> str:
    """Generate HMAC signature for webhook payload."""
    return hmac.new(
        secret.encode(),
        payload.encode(),
        hashlib.sha256
    ).hexdigest()


def verify_signature(payload: str, signature: str, secret: str) -> bool:
    """Verify HMAC signature."""
    expected = generate_signature(payload, secret)
    return hmac.compare_digest(signature, expected)


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=WebhookResponse, status_code=201)
async def create_webhook(
    webhook: WebhookCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a webhook endpoint."""
    # Validate notification types
    for nt in webhook.notification_types:
        if nt not in NOTIFICATION_TYPES and nt != "*":
            raise HTTPException(status_code=400, detail=f"Invalid notification type: {nt}")
    
    # Validate categories
    for cat in webhook.categories:
        if cat not in NOTIFICATION_CATEGORIES and cat != "*":
            raise HTTPException(status_code=400, detail=f"Invalid category: {cat}")
    
    # Generate signing secret
    secret = secrets.token_urlsafe(32)
    
    db_webhook = WebhookEndpoint(
        id=str(uuid.uuid4()),
        name=webhook.name,
        description=webhook.description,
        url=webhook.url,
        method=webhook.method,
        auth_type=webhook.auth_type,
        auth_config=webhook.auth_config,
        secret=secret,
        custom_headers=webhook.custom_headers,
        notification_types=webhook.notification_types or ["*"],
        categories=webhook.categories or ["*"],
        rate_limit_per_minute=webhook.rate_limit_per_minute,
        user_id=webhook.user_id
    )
    
    db.add(db_webhook)
    await db.commit()
    await db.refresh(db_webhook)
    
    response = WebhookResponse.model_validate(db_webhook)
    
    # Include secret in creation response only
    return {
        **response.model_dump(),
        "secret": secret
    }


@router.get("", response_model=List[WebhookResponse])
async def list_webhooks(
    user_id: Optional[str] = None,
    is_enabled: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List webhook endpoints."""
    query = select(WebhookEndpoint)
    
    filters = []
    
    if user_id:
        filters.append(WebhookEndpoint.user_id == user_id)
    
    if is_enabled is not None:
        filters.append(WebhookEndpoint.is_enabled == is_enabled)
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    webhooks = result.scalars().all()
    
    return [WebhookResponse.model_validate(w) for w in webhooks]


@router.get("/stats")
async def get_webhook_stats(
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db)
):
    """Get webhook statistics."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    # Total webhooks
    total_query = select(func.count(WebhookEndpoint.id))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # Active/inactive
    active_query = select(func.count(WebhookEndpoint.id)).where(
        WebhookEndpoint.is_enabled == True
    )
    result = await db.execute(active_query)
    active = result.scalar() or 0
    
    # Failing webhooks
    failing_query = select(func.count(WebhookEndpoint.id)).where(
        WebhookEndpoint.consecutive_failures > 0
    )
    result = await db.execute(failing_query)
    failing = result.scalar() or 0
    
    # Delivery stats for webhooks
    delivery_query = select(
        NotificationDelivery.status,
        func.count(NotificationDelivery.id)
    ).where(
        and_(
            NotificationDelivery.channel == "webhook",
            NotificationDelivery.created_at >= cutoff
        )
    ).group_by(NotificationDelivery.status)
    
    result = await db.execute(delivery_query)
    delivery_by_status = {row[0]: row[1] for row in result.all()}
    
    return {
        "period_days": days,
        "total_webhooks": total,
        "active_webhooks": active,
        "inactive_webhooks": total - active,
        "failing_webhooks": failing,
        "deliveries": delivery_by_status
    }


@router.get("/{webhook_id}", response_model=WebhookResponse)
async def get_webhook(
    webhook_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get webhook by ID."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    return WebhookResponse.model_validate(webhook)


@router.put("/{webhook_id}", response_model=WebhookResponse)
async def update_webhook(
    webhook_id: str,
    update: WebhookUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a webhook endpoint."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    update_data = update.model_dump(exclude_unset=True)
    
    for field, value in update_data.items():
        setattr(webhook, field, value)
    
    await db.commit()
    await db.refresh(webhook)
    
    return WebhookResponse.model_validate(webhook)


@router.delete("/{webhook_id}", status_code=204)
async def delete_webhook(
    webhook_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a webhook endpoint."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    await db.delete(webhook)
    await db.commit()


@router.post("/{webhook_id}/enable")
async def enable_webhook(
    webhook_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable a webhook endpoint."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    webhook.is_enabled = True
    webhook.consecutive_failures = 0
    await db.commit()
    
    return {"status": "enabled", "webhook_id": webhook_id}


@router.post("/{webhook_id}/disable")
async def disable_webhook(
    webhook_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable a webhook endpoint."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    webhook.is_enabled = False
    await db.commit()
    
    return {"status": "disabled", "webhook_id": webhook_id}


@router.post("/{webhook_id}/rotate-secret")
async def rotate_webhook_secret(
    webhook_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Rotate the signing secret for a webhook."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    new_secret = secrets.token_urlsafe(32)
    webhook.secret = new_secret
    
    await db.commit()
    
    return {
        "status": "rotated",
        "webhook_id": webhook_id,
        "new_secret": new_secret
    }


@router.post("/{webhook_id}/test")
async def test_webhook(
    webhook_id: str,
    test_request: WebhookTestRequest,
    db: AsyncSession = Depends(get_db)
):
    """Send a test notification to webhook."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    # Build test payload
    payload = test_request.payload or {
        "event": "test",
        "notification_type": test_request.notification_type,
        "notification": {
            "id": str(uuid.uuid4()),
            "type": test_request.notification_type,
            "title": "Test Notification",
            "body": "This is a test notification from IQ-167",
            "timestamp": datetime.utcnow().isoformat()
        }
    }
    
    import json
    import httpx
    
    payload_str = json.dumps(payload)
    signature = generate_signature(payload_str, webhook.secret)
    
    headers = {
        "Content-Type": "application/json",
        settings.webhook_signature_header: f"sha256={signature}"
    }
    
    if webhook.custom_headers:
        headers.update(webhook.custom_headers)
    
    # Add auth headers
    if webhook.auth_type == "bearer" and webhook.auth_config:
        headers["Authorization"] = f"Bearer {webhook.auth_config.get('token', '')}"
    elif webhook.auth_type == "basic" and webhook.auth_config:
        import base64
        credentials = f"{webhook.auth_config.get('username', '')}:{webhook.auth_config.get('password', '')}"
        encoded = base64.b64encode(credentials.encode()).decode()
        headers["Authorization"] = f"Basic {encoded}"
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method=webhook.method,
                url=webhook.url,
                content=payload_str,
                headers=headers,
                timeout=settings.webhook_timeout
            )
        
        success = 200 <= response.status_code < 300
        
        if success:
            webhook.last_success_at = datetime.utcnow()
            webhook.consecutive_failures = 0
        else:
            webhook.last_failure_at = datetime.utcnow()
            webhook.consecutive_failures += 1
        
        await db.commit()
        
        return {
            "success": success,
            "status_code": response.status_code,
            "response_headers": dict(response.headers),
            "response_body": response.text[:1000] if response.text else None
        }
    
    except Exception as e:
        webhook.last_failure_at = datetime.utcnow()
        webhook.consecutive_failures += 1
        await db.commit()
        
        return {
            "success": False,
            "error": str(e)
        }


@router.get("/{webhook_id}/deliveries")
async def get_webhook_deliveries(
    webhook_id: str,
    days: int = Query(7, ge=1, le=90),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """Get delivery history for a webhook."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    query = select(NotificationDelivery).where(
        and_(
            NotificationDelivery.channel == "webhook",
            NotificationDelivery.recipient == webhook.url,
            NotificationDelivery.created_at >= cutoff
        )
    ).order_by(desc(NotificationDelivery.created_at))
    
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    deliveries = result.scalars().all()
    
    return [
        {
            "id": d.id,
            "notification_id": d.notification_id,
            "status": d.status,
            "sent_at": d.sent_at.isoformat() if d.sent_at else None,
            "delivered_at": d.delivered_at.isoformat() if d.delivered_at else None,
            "attempt_number": d.attempt_number,
            "error_message": d.error_message
        }
        for d in deliveries
    ]


@router.post("/incoming/{webhook_id}")
async def receive_webhook(
    webhook_id: str,
    request: Request,
    x_webhook_signature: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """Receive incoming webhook (for bidirectional webhooks)."""
    result = await db.execute(
        select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)
    )
    webhook = result.scalar_one_or_none()
    
    if not webhook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    if not webhook.is_enabled:
        raise HTTPException(status_code=403, detail="Webhook is disabled")
    
    body = await request.body()
    body_str = body.decode()
    
    # Verify signature if present
    if x_webhook_signature and webhook.secret:
        if x_webhook_signature.startswith("sha256="):
            signature = x_webhook_signature[7:]
        else:
            signature = x_webhook_signature
        
        if not verify_signature(body_str, signature, webhook.secret):
            raise HTTPException(status_code=401, detail="Invalid signature")
    
    # Parse payload
    import json
    try:
        payload = json.loads(body_str)
    except json.JSONDecodeError:
        payload = {"raw": body_str}
    
    # Log the incoming webhook
    # TODO: Store in a webhook events table
    
    return {
        "received": True,
        "webhook_id": webhook_id,
        "timestamp": datetime.utcnow().isoformat()
    }

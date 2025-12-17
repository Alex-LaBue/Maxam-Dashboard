"""
IQ-167 V5.0 ULTRA - Notification Service Templates Router

Notification template management endpoints.
"""

import uuid
import re
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from database import get_db
from config import get_settings, NOTIFICATION_TYPES, NOTIFICATION_CATEGORIES, TEMPLATE_VARIABLES
from models import NotificationTemplate

router = APIRouter(prefix="/templates", tags=["Templates"])
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class TemplateCreate(BaseModel):
    """Create a template."""
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=100, pattern=r"^[a-z0-9_-]+$")
    description: Optional[str] = None
    notification_type: str
    
    # Default content
    default_title: str = Field(..., min_length=1, max_length=500)
    default_body: str = Field(..., min_length=1)
    default_html_body: Optional[str] = None
    
    # Channel-specific content
    email_subject: Optional[str] = None
    email_body: Optional[str] = None
    email_html: Optional[str] = None
    
    sms_body: Optional[str] = None
    
    push_title: Optional[str] = None
    push_body: Optional[str] = None
    push_data: Optional[Dict[str, Any]] = None
    
    slack_message: Optional[str] = None
    slack_blocks: Optional[List[Dict[str, Any]]] = None
    
    discord_message: Optional[str] = None
    discord_embed: Optional[Dict[str, Any]] = None
    
    telegram_message: Optional[str] = None
    
    teams_message: Optional[str] = None
    teams_card: Optional[Dict[str, Any]] = None
    
    webhook_payload: Optional[Dict[str, Any]] = None
    
    # Variables
    variables_schema: Optional[Dict[str, Any]] = None
    required_variables: List[str] = Field(default_factory=list)
    
    # Defaults
    default_priority: str = Field(default="medium")
    default_channels: List[str] = Field(default_factory=list)
    default_ttl_seconds: Optional[int] = None
    
    # Metadata
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TemplateUpdate(BaseModel):
    """Update a template."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    
    default_title: Optional[str] = None
    default_body: Optional[str] = None
    default_html_body: Optional[str] = None
    
    email_subject: Optional[str] = None
    email_body: Optional[str] = None
    email_html: Optional[str] = None
    
    sms_body: Optional[str] = None
    
    push_title: Optional[str] = None
    push_body: Optional[str] = None
    
    slack_message: Optional[str] = None
    slack_blocks: Optional[List[Dict[str, Any]]] = None
    
    discord_message: Optional[str] = None
    
    telegram_message: Optional[str] = None
    
    variables_schema: Optional[Dict[str, Any]] = None
    required_variables: Optional[List[str]] = None
    
    default_priority: Optional[str] = None
    default_channels: Optional[List[str]] = None
    
    is_active: Optional[bool] = None
    tags: Optional[List[str]] = None


class TemplateResponse(BaseModel):
    """Template response."""
    id: str
    name: str
    slug: str
    description: Optional[str]
    notification_type: str
    category: str
    version: int
    default_title: str
    default_body: str
    default_priority: str
    default_channels: List[str]
    is_active: bool
    is_system: bool
    required_variables: List[str]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class TemplateRenderRequest(BaseModel):
    """Request to render a template."""
    template_id: Optional[str] = None
    template_slug: Optional[str] = None
    variables: Dict[str, Any] = Field(default_factory=dict)
    channel: Optional[str] = None


# =============================================================================
# Helper Functions
# =============================================================================

def extract_variables(template_text: str) -> List[str]:
    """Extract variable names from template text."""
    # Match {{ variable_name }} patterns
    pattern = r'\{\{\s*(\w+)\s*\}\}'
    return list(set(re.findall(pattern, template_text)))


def render_template(template_text: str, variables: Dict[str, Any]) -> str:
    """Simple template rendering (replace {{ var }} with values)."""
    result = template_text
    for key, value in variables.items():
        pattern = r'\{\{\s*' + re.escape(key) + r'\s*\}\}'
        result = re.sub(pattern, str(value), result)
    return result


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=TemplateResponse, status_code=201)
async def create_template(
    template: TemplateCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a notification template."""
    # Validate notification type
    if template.notification_type not in NOTIFICATION_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid notification type"
        )
    
    type_config = NOTIFICATION_TYPES[template.notification_type]
    category = type_config["category"]
    
    # Check for duplicate slug
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.slug == template.slug)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Template slug already exists")
    
    # Extract variables from templates
    all_variables = set(template.required_variables)
    for text in [template.default_body, template.email_body, template.sms_body,
                 template.push_body, template.slack_message, template.discord_message,
                 template.telegram_message]:
        if text:
            all_variables.update(extract_variables(text))
    
    db_template = NotificationTemplate(
        id=str(uuid.uuid4()),
        name=template.name,
        slug=template.slug,
        description=template.description,
        notification_type=template.notification_type,
        category=category,
        default_title=template.default_title,
        default_body=template.default_body,
        default_html_body=template.default_html_body,
        email_subject=template.email_subject,
        email_body=template.email_body,
        email_html=template.email_html,
        sms_body=template.sms_body,
        push_title=template.push_title,
        push_body=template.push_body,
        push_data=template.push_data,
        slack_message=template.slack_message,
        slack_blocks=template.slack_blocks,
        discord_message=template.discord_message,
        discord_embed=template.discord_embed,
        telegram_message=template.telegram_message,
        teams_message=template.teams_message,
        teams_card=template.teams_card,
        webhook_payload=template.webhook_payload,
        variables_schema=template.variables_schema,
        required_variables=list(all_variables),
        default_priority=template.default_priority,
        default_channels=template.default_channels or type_config.get("default_channels", []),
        default_ttl_seconds=template.default_ttl_seconds,
        tags=template.tags,
        metadata=template.metadata
    )
    
    db.add(db_template)
    await db.commit()
    await db.refresh(db_template)
    
    return TemplateResponse.model_validate(db_template)


@router.get("", response_model=List[TemplateResponse])
async def list_templates(
    notification_type: Optional[str] = None,
    category: Optional[str] = None,
    is_active: Optional[bool] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List notification templates."""
    query = select(NotificationTemplate)
    
    filters = []
    
    if notification_type:
        filters.append(NotificationTemplate.notification_type == notification_type)
    
    if category:
        filters.append(NotificationTemplate.category == category)
    
    if is_active is not None:
        filters.append(NotificationTemplate.is_active == is_active)
    
    if search:
        filters.append(
            or_(
                NotificationTemplate.name.ilike(f"%{search}%"),
                NotificationTemplate.slug.ilike(f"%{search}%"),
                NotificationTemplate.description.ilike(f"%{search}%")
            )
        )
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.order_by(NotificationTemplate.name)
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    templates = result.scalars().all()
    
    return [TemplateResponse.model_validate(t) for t in templates]


@router.get("/variables")
async def list_template_variables():
    """List available template variables."""
    return TEMPLATE_VARIABLES


@router.get("/stats")
async def get_template_stats(db: AsyncSession = Depends(get_db)):
    """Get template statistics."""
    # Total templates
    total_query = select(func.count(NotificationTemplate.id))
    result = await db.execute(total_query)
    total = result.scalar() or 0
    
    # By category
    category_query = select(
        NotificationTemplate.category,
        func.count(NotificationTemplate.id)
    ).group_by(NotificationTemplate.category)
    
    result = await db.execute(category_query)
    by_category = {row[0]: row[1] for row in result.all()}
    
    # Active/inactive
    active_query = select(func.count(NotificationTemplate.id)).where(
        NotificationTemplate.is_active == True
    )
    result = await db.execute(active_query)
    active = result.scalar() or 0
    
    return {
        "total_templates": total,
        "active_templates": active,
        "inactive_templates": total - active,
        "by_category": by_category
    }


@router.get("/{template_id}", response_model=TemplateResponse)
async def get_template(
    template_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get template by ID."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    return TemplateResponse.model_validate(template)


@router.get("/slug/{slug}")
async def get_template_by_slug(
    slug: str,
    db: AsyncSession = Depends(get_db)
):
    """Get template by slug."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.slug == slug)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    return TemplateResponse.model_validate(template)


@router.get("/{template_id}/full")
async def get_template_full(
    template_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get full template with all channel-specific content."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    return {
        "id": template.id,
        "name": template.name,
        "slug": template.slug,
        "description": template.description,
        "notification_type": template.notification_type,
        "category": template.category,
        "version": template.version,
        "default": {
            "title": template.default_title,
            "body": template.default_body,
            "html_body": template.default_html_body
        },
        "email": {
            "subject": template.email_subject,
            "body": template.email_body,
            "html": template.email_html
        },
        "sms": {
            "body": template.sms_body
        },
        "push": {
            "title": template.push_title,
            "body": template.push_body,
            "data": template.push_data
        },
        "slack": {
            "message": template.slack_message,
            "blocks": template.slack_blocks
        },
        "discord": {
            "message": template.discord_message,
            "embed": template.discord_embed
        },
        "telegram": {
            "message": template.telegram_message
        },
        "teams": {
            "message": template.teams_message,
            "card": template.teams_card
        },
        "webhook": {
            "payload": template.webhook_payload
        },
        "variables": {
            "schema": template.variables_schema,
            "required": template.required_variables
        },
        "defaults": {
            "priority": template.default_priority,
            "channels": template.default_channels,
            "ttl_seconds": template.default_ttl_seconds
        },
        "is_active": template.is_active,
        "is_system": template.is_system,
        "created_at": template.created_at.isoformat(),
        "updated_at": template.updated_at.isoformat()
    }


@router.put("/{template_id}", response_model=TemplateResponse)
async def update_template(
    template_id: str,
    template_update: TemplateUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a template."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    if template.is_system:
        raise HTTPException(status_code=400, detail="Cannot modify system template")
    
    update_data = template_update.model_dump(exclude_unset=True)
    
    for field, value in update_data.items():
        setattr(template, field, value)
    
    # Increment version
    template.version += 1
    
    await db.commit()
    await db.refresh(template)
    
    return TemplateResponse.model_validate(template)


@router.delete("/{template_id}", status_code=204)
async def delete_template(
    template_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a template."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    if template.is_system:
        raise HTTPException(status_code=400, detail="Cannot delete system template")
    
    await db.delete(template)
    await db.commit()


@router.post("/{template_id}/activate")
async def activate_template(
    template_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Activate a template."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    template.is_active = True
    await db.commit()
    
    return {"status": "activated", "template_id": template_id}


@router.post("/{template_id}/deactivate")
async def deactivate_template(
    template_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Deactivate a template."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    template.is_active = False
    await db.commit()
    
    return {"status": "deactivated", "template_id": template_id}


@router.post("/render")
async def render_template_content(
    request: TemplateRenderRequest,
    db: AsyncSession = Depends(get_db)
):
    """Render a template with provided variables."""
    # Get template
    if request.template_id:
        result = await db.execute(
            select(NotificationTemplate).where(NotificationTemplate.id == request.template_id)
        )
    elif request.template_slug:
        result = await db.execute(
            select(NotificationTemplate).where(NotificationTemplate.slug == request.template_slug)
        )
    else:
        raise HTTPException(status_code=400, detail="Provide template_id or template_slug")
    
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Check required variables
    missing = [v for v in template.required_variables if v not in request.variables]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required variables: {missing}"
        )
    
    # Render based on channel
    channel = request.channel or "default"
    
    rendered = {
        "template_id": template.id,
        "template_slug": template.slug,
        "channel": channel
    }
    
    if channel == "email":
        rendered["subject"] = render_template(
            template.email_subject or template.default_title, request.variables
        )
        rendered["body"] = render_template(
            template.email_body or template.default_body, request.variables
        )
        if template.email_html:
            rendered["html"] = render_template(template.email_html, request.variables)
    elif channel == "sms":
        rendered["body"] = render_template(
            template.sms_body or template.default_body, request.variables
        )
    elif channel == "push":
        rendered["title"] = render_template(
            template.push_title or template.default_title, request.variables
        )
        rendered["body"] = render_template(
            template.push_body or template.default_body, request.variables
        )
    elif channel == "slack":
        rendered["message"] = render_template(
            template.slack_message or template.default_body, request.variables
        )
    elif channel == "discord":
        rendered["message"] = render_template(
            template.discord_message or template.default_body, request.variables
        )
    elif channel == "telegram":
        rendered["message"] = render_template(
            template.telegram_message or template.default_body, request.variables
        )
    else:
        rendered["title"] = render_template(template.default_title, request.variables)
        rendered["body"] = render_template(template.default_body, request.variables)
    
    return rendered


@router.post("/{template_id}/clone")
async def clone_template(
    template_id: str,
    new_name: str,
    new_slug: str,
    db: AsyncSession = Depends(get_db)
):
    """Clone a template."""
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Check slug uniqueness
    result = await db.execute(
        select(NotificationTemplate).where(NotificationTemplate.slug == new_slug)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Slug already exists")
    
    new_template = NotificationTemplate(
        id=str(uuid.uuid4()),
        name=new_name,
        slug=new_slug,
        description=f"Clone of {template.name}",
        notification_type=template.notification_type,
        category=template.category,
        version=1,
        default_title=template.default_title,
        default_body=template.default_body,
        default_html_body=template.default_html_body,
        email_subject=template.email_subject,
        email_body=template.email_body,
        email_html=template.email_html,
        sms_body=template.sms_body,
        push_title=template.push_title,
        push_body=template.push_body,
        push_data=template.push_data,
        slack_message=template.slack_message,
        slack_blocks=template.slack_blocks,
        discord_message=template.discord_message,
        discord_embed=template.discord_embed,
        telegram_message=template.telegram_message,
        teams_message=template.teams_message,
        teams_card=template.teams_card,
        webhook_payload=template.webhook_payload,
        variables_schema=template.variables_schema,
        required_variables=template.required_variables,
        default_priority=template.default_priority,
        default_channels=template.default_channels,
        default_ttl_seconds=template.default_ttl_seconds,
        is_active=False,
        is_system=False
    )
    
    db.add(new_template)
    await db.commit()
    await db.refresh(new_template)
    
    return TemplateResponse.model_validate(new_template)

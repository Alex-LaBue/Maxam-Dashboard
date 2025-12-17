"""
Notification templates API endpoints.
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.models import (
    NotificationTemplate,
    NotificationCategory,
    NotificationPriority,
    NotificationChannel,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/templates", tags=["Templates"])


# Request/Response Models

class PushTemplateConfig(BaseModel):
    """Push notification template config."""
    title: str
    body: str
    image_url: Optional[str] = None
    action_url: Optional[str] = None


class SlackTemplateConfig(BaseModel):
    """Slack template config."""
    blocks: List[Dict[str, Any]]


class CreateTemplateRequest(BaseModel):
    """Request to create a template."""
    name: str = Field(..., max_length=100)
    description: Optional[str] = None
    category: NotificationCategory
    subject_template: Optional[str] = Field(None, max_length=255)
    title_template: str = Field(..., max_length=255)
    body_template: str
    html_template: Optional[str] = None
    push_template: Optional[PushTemplateConfig] = None
    sms_template: Optional[str] = None
    slack_template: Optional[SlackTemplateConfig] = None
    variables: Optional[List[str]] = None
    default_values: Optional[Dict[str, Any]] = None
    channels: List[str]
    priority: NotificationPriority = NotificationPriority.NORMAL


class UpdateTemplateRequest(BaseModel):
    """Request to update a template."""
    name: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    category: Optional[NotificationCategory] = None
    subject_template: Optional[str] = Field(None, max_length=255)
    title_template: Optional[str] = Field(None, max_length=255)
    body_template: Optional[str] = None
    html_template: Optional[str] = None
    push_template: Optional[PushTemplateConfig] = None
    sms_template: Optional[str] = None
    slack_template: Optional[SlackTemplateConfig] = None
    variables: Optional[List[str]] = None
    default_values: Optional[Dict[str, Any]] = None
    channels: Optional[List[str]] = None
    priority: Optional[NotificationPriority] = None
    active: Optional[bool] = None


class TemplateResponse(BaseModel):
    """Template response."""
    id: str
    name: str
    description: Optional[str]
    category: str
    subject_template: Optional[str]
    title_template: str
    body_template: str
    html_template: Optional[str]
    push_template: Optional[Dict[str, Any]]
    sms_template: Optional[str]
    slack_template: Optional[Dict[str, Any]]
    variables: Optional[List[str]]
    default_values: Optional[Dict[str, Any]]
    channels: List[str]
    priority: str
    active: bool
    created_at: datetime
    updated_at: datetime


class PreviewTemplateRequest(BaseModel):
    """Request to preview a template."""
    variables: Dict[str, Any]


# Endpoints

@router.post("")
async def create_template(
    request: CreateTemplateRequest,
    session: AsyncSession = Depends(get_session),
):
    """Create a new notification template."""
    # Check for duplicate name
    existing = await session.execute(
        select(NotificationTemplate).where(
            NotificationTemplate.name == request.name
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail="Template with this name already exists",
        )
    
    # Validate channels
    valid_channels = [c.value for c in NotificationChannel]
    for channel in request.channels:
        if channel not in valid_channels:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid channel: {channel}",
            )
    
    template = NotificationTemplate(
        id=uuid4(),
        name=request.name,
        description=request.description,
        category=request.category,
        subject_template=request.subject_template,
        title_template=request.title_template,
        body_template=request.body_template,
        html_template=request.html_template,
        push_template=request.push_template.dict() if request.push_template else None,
        sms_template=request.sms_template,
        slack_template=request.slack_template.dict() if request.slack_template else None,
        variables=request.variables,
        default_values=request.default_values,
        channels=request.channels,
        priority=request.priority,
    )
    session.add(template)
    await session.commit()
    
    return TemplateResponse(
        id=str(template.id),
        name=template.name,
        description=template.description,
        category=template.category.value,
        subject_template=template.subject_template,
        title_template=template.title_template,
        body_template=template.body_template,
        html_template=template.html_template,
        push_template=template.push_template,
        sms_template=template.sms_template,
        slack_template=template.slack_template,
        variables=template.variables,
        default_values=template.default_values,
        channels=template.channels,
        priority=template.priority.value,
        active=template.active,
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


@router.get("")
async def list_templates(
    category: Optional[NotificationCategory] = None,
    active: Optional[bool] = None,
    limit: int = Query(default=50, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    """List notification templates."""
    query = select(NotificationTemplate).order_by(
        NotificationTemplate.category,
        NotificationTemplate.name,
    )
    
    if category:
        query = query.where(NotificationTemplate.category == category)
    
    if active is not None:
        query = query.where(NotificationTemplate.active == active)
    
    query = query.limit(limit).offset(offset)
    
    result = await session.execute(query)
    templates = result.scalars().all()
    
    # Get total count
    count_query = select(func.count(NotificationTemplate.id))
    if category:
        count_query = count_query.where(NotificationTemplate.category == category)
    if active is not None:
        count_query = count_query.where(NotificationTemplate.active == active)
    
    count_result = await session.execute(count_query)
    total = count_result.scalar()
    
    return {
        "templates": [
            TemplateResponse(
                id=str(t.id),
                name=t.name,
                description=t.description,
                category=t.category.value,
                subject_template=t.subject_template,
                title_template=t.title_template,
                body_template=t.body_template,
                html_template=t.html_template,
                push_template=t.push_template,
                sms_template=t.sms_template,
                slack_template=t.slack_template,
                variables=t.variables,
                default_values=t.default_values,
                channels=t.channels,
                priority=t.priority.value,
                active=t.active,
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
            for t in templates
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/name/{name}")
async def get_template_by_name(
    name: str,
    session: AsyncSession = Depends(get_session),
):
    """Get a template by name."""
    result = await session.execute(
        select(NotificationTemplate).where(
            NotificationTemplate.name == name,
            NotificationTemplate.active == True,
        )
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    return TemplateResponse(
        id=str(template.id),
        name=template.name,
        description=template.description,
        category=template.category.value,
        subject_template=template.subject_template,
        title_template=template.title_template,
        body_template=template.body_template,
        html_template=template.html_template,
        push_template=template.push_template,
        sms_template=template.sms_template,
        slack_template=template.slack_template,
        variables=template.variables,
        default_values=template.default_values,
        channels=template.channels,
        priority=template.priority.value,
        active=template.active,
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


@router.get("/{template_id}")
async def get_template(
    template_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get a specific template."""
    result = await session.execute(
        select(NotificationTemplate).where(
            NotificationTemplate.id == UUID(template_id)
        )
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    return TemplateResponse(
        id=str(template.id),
        name=template.name,
        description=template.description,
        category=template.category.value,
        subject_template=template.subject_template,
        title_template=template.title_template,
        body_template=template.body_template,
        html_template=template.html_template,
        push_template=template.push_template,
        sms_template=template.sms_template,
        slack_template=template.slack_template,
        variables=template.variables,
        default_values=template.default_values,
        channels=template.channels,
        priority=template.priority.value,
        active=template.active,
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


@router.put("/{template_id}")
async def update_template(
    template_id: str,
    request: UpdateTemplateRequest,
    session: AsyncSession = Depends(get_session),
):
    """Update a template."""
    result = await session.execute(
        select(NotificationTemplate).where(
            NotificationTemplate.id == UUID(template_id)
        )
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Update fields
    if request.name is not None:
        # Check for duplicate name
        existing = await session.execute(
            select(NotificationTemplate).where(
                NotificationTemplate.name == request.name,
                NotificationTemplate.id != UUID(template_id),
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail="Template with this name already exists",
            )
        template.name = request.name
    
    if request.description is not None:
        template.description = request.description
    
    if request.category is not None:
        template.category = request.category
    
    if request.subject_template is not None:
        template.subject_template = request.subject_template
    
    if request.title_template is not None:
        template.title_template = request.title_template
    
    if request.body_template is not None:
        template.body_template = request.body_template
    
    if request.html_template is not None:
        template.html_template = request.html_template
    
    if request.push_template is not None:
        template.push_template = request.push_template.dict()
    
    if request.sms_template is not None:
        template.sms_template = request.sms_template
    
    if request.slack_template is not None:
        template.slack_template = request.slack_template.dict()
    
    if request.variables is not None:
        template.variables = request.variables
    
    if request.default_values is not None:
        template.default_values = request.default_values
    
    if request.channels is not None:
        valid_channels = [c.value for c in NotificationChannel]
        for channel in request.channels:
            if channel not in valid_channels:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid channel: {channel}",
                )
        template.channels = request.channels
    
    if request.priority is not None:
        template.priority = request.priority
    
    if request.active is not None:
        template.active = request.active
    
    await session.commit()
    
    return TemplateResponse(
        id=str(template.id),
        name=template.name,
        description=template.description,
        category=template.category.value,
        subject_template=template.subject_template,
        title_template=template.title_template,
        body_template=template.body_template,
        html_template=template.html_template,
        push_template=template.push_template,
        sms_template=template.sms_template,
        slack_template=template.slack_template,
        variables=template.variables,
        default_values=template.default_values,
        channels=template.channels,
        priority=template.priority.value,
        active=template.active,
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


@router.delete("/{template_id}")
async def delete_template(
    template_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Delete a template."""
    result = await session.execute(
        delete(NotificationTemplate).where(
            NotificationTemplate.id == UUID(template_id)
        )
    )
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    
    await session.commit()
    return {"success": True}


@router.post("/{template_id}/preview")
async def preview_template(
    template_id: str,
    request: PreviewTemplateRequest,
    session: AsyncSession = Depends(get_session),
):
    """Preview a template with variables."""
    from jinja2 import Environment, BaseLoader
    
    result = await session.execute(
        select(NotificationTemplate).where(
            NotificationTemplate.id == UUID(template_id)
        )
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Merge with default values
    all_vars = {**(template.default_values or {}), **request.variables}
    
    # Render templates
    jinja_env = Environment(loader=BaseLoader())
    
    try:
        title = jinja_env.from_string(template.title_template).render(**all_vars)
        body = jinja_env.from_string(template.body_template).render(**all_vars)
        
        result = {
            "title": title,
            "body": body,
        }
        
        if template.subject_template:
            result["subject"] = jinja_env.from_string(template.subject_template).render(**all_vars)
        
        if template.html_template:
            result["html"] = jinja_env.from_string(template.html_template).render(**all_vars)
        
        if template.sms_template:
            result["sms"] = jinja_env.from_string(template.sms_template).render(**all_vars)
        
        return result
        
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Template rendering error: {str(e)}",
        )


@router.post("/{template_id}/duplicate")
async def duplicate_template(
    template_id: str,
    new_name: str = Query(..., max_length=100),
    session: AsyncSession = Depends(get_session),
):
    """Duplicate a template with a new name."""
    result = await session.execute(
        select(NotificationTemplate).where(
            NotificationTemplate.id == UUID(template_id)
        )
    )
    template = result.scalar_one_or_none()
    
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Check for duplicate name
    existing = await session.execute(
        select(NotificationTemplate).where(
            NotificationTemplate.name == new_name
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail="Template with this name already exists",
        )
    
    new_template = NotificationTemplate(
        id=uuid4(),
        name=new_name,
        description=template.description,
        category=template.category,
        subject_template=template.subject_template,
        title_template=template.title_template,
        body_template=template.body_template,
        html_template=template.html_template,
        push_template=template.push_template,
        sms_template=template.sms_template,
        slack_template=template.slack_template,
        variables=template.variables,
        default_values=template.default_values,
        channels=template.channels,
        priority=template.priority,
        active=False,  # New templates start inactive
    )
    session.add(new_template)
    await session.commit()
    
    return TemplateResponse(
        id=str(new_template.id),
        name=new_template.name,
        description=new_template.description,
        category=new_template.category.value,
        subject_template=new_template.subject_template,
        title_template=new_template.title_template,
        body_template=new_template.body_template,
        html_template=new_template.html_template,
        push_template=new_template.push_template,
        sms_template=new_template.sms_template,
        slack_template=new_template.slack_template,
        variables=new_template.variables,
        default_values=new_template.default_values,
        channels=new_template.channels,
        priority=new_template.priority.value,
        active=new_template.active,
        created_at=new_template.created_at,
        updated_at=new_template.updated_at,
    )

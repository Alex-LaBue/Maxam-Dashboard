"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Projects Router - Project management endpoints.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_

from database import get_db
from models import Project, Experiment

router = APIRouter(prefix="/projects", tags=["Projects"])


# ================================================================
# Request/Response Schemas
# ================================================================

class ProjectCreate(BaseModel):
    """Project creation request."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProjectUpdate(BaseModel):
    """Project update request."""
    description: Optional[str] = None
    owner: Optional[str] = None
    team: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ProjectResponse(BaseModel):
    """Project response."""
    id: UUID
    name: str
    description: Optional[str]
    owner: Optional[str]
    team: Optional[str]
    tags: List[str]
    metadata: Dict[str, Any]
    is_active: bool
    experiment_count: int
    run_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ================================================================
# Endpoints
# ================================================================

@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(
    data: ProjectCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new project."""
    # Check for duplicate name
    existing = await db.execute(
        select(Project).where(Project.name == data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail=f"Project '{data.name}' already exists")
    
    project = Project(
        id=uuid4(),
        name=data.name,
        description=data.description,
        owner=data.owner,
        team=data.team,
        tags=data.tags,
        metadata=data.metadata,
        is_active=True,
        experiment_count=0,
        run_count=0,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(project)
    await db.commit()
    await db.refresh(project)
    
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        owner=project.owner,
        team=project.team,
        tags=project.tags or [],
        metadata=project.metadata or {},
        is_active=project.is_active,
        experiment_count=project.experiment_count,
        run_count=project.run_count,
        created_at=project.created_at,
        updated_at=project.updated_at
    )


@router.get("", response_model=List[ProjectResponse])
async def list_projects(
    owner: Optional[str] = Query(None),
    team: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List projects with filters."""
    query = select(Project)
    
    if owner:
        query = query.where(Project.owner == owner)
    if team:
        query = query.where(Project.team == team)
    if is_active is not None:
        query = query.where(Project.is_active == is_active)
    if search:
        query = query.where(
            or_(
                Project.name.ilike(f"%{search}%"),
                Project.description.ilike(f"%{search}%")
            )
        )
    
    query = query.order_by(Project.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(query)
    projects = result.scalars().all()
    
    return [
        ProjectResponse(
            id=p.id,
            name=p.name,
            description=p.description,
            owner=p.owner,
            team=p.team,
            tags=p.tags or [],
            metadata=p.metadata or {},
            is_active=p.is_active,
            experiment_count=p.experiment_count,
            run_count=p.run_count,
            created_at=p.created_at,
            updated_at=p.updated_at
        )
        for p in projects
    ]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get project by ID."""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        owner=project.owner,
        team=project.team,
        tags=project.tags or [],
        metadata=project.metadata or {},
        is_active=project.is_active,
        experiment_count=project.experiment_count,
        run_count=project.run_count,
        created_at=project.created_at,
        updated_at=project.updated_at
    )


@router.get("/by-name/{name}", response_model=ProjectResponse)
async def get_project_by_name(
    name: str = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get project by name."""
    result = await db.execute(
        select(Project).where(Project.name == name)
    )
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        owner=project.owner,
        team=project.team,
        tags=project.tags or [],
        metadata=project.metadata or {},
        is_active=project.is_active,
        experiment_count=project.experiment_count,
        run_count=project.run_count,
        created_at=project.created_at,
        updated_at=project.updated_at
    )


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID = Path(...),
    data: ProjectUpdate = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """Update project."""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(project, key, value)
    
    project.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(project)
    
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        owner=project.owner,
        team=project.team,
        tags=project.tags or [],
        metadata=project.metadata or {},
        is_active=project.is_active,
        experiment_count=project.experiment_count,
        run_count=project.run_count,
        created_at=project.created_at,
        updated_at=project.updated_at
    )


@router.delete("/{project_id}")
async def delete_project(
    project_id: UUID = Path(...),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db)
):
    """Delete project."""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    if project.experiment_count > 0 and not force:
        raise HTTPException(
            status_code=400,
            detail=f"Project has {project.experiment_count} experiments. Use force=true to delete."
        )
    
    await db.delete(project)
    await db.commit()
    
    return {"message": f"Project {project_id} deleted"}


@router.post("/{project_id}/archive")
async def archive_project(
    project_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Archive a project."""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    project.is_active = False
    project.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"project_id": str(project_id), "is_active": False}


@router.post("/{project_id}/restore")
async def restore_project(
    project_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Restore an archived project."""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    project.is_active = True
    project.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"project_id": str(project_id), "is_active": True}


@router.get("/{project_id}/stats")
async def get_project_stats(
    project_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get project statistics."""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Count experiments by type
    type_result = await db.execute(
        select(Experiment.experiment_type, func.count(Experiment.id))
        .where(Experiment.project_id == project_id)
        .group_by(Experiment.experiment_type)
    )
    by_type = dict(type_result.all())
    
    return {
        "project_id": str(project_id),
        "experiment_count": project.experiment_count,
        "run_count": project.run_count,
        "experiments_by_type": by_type
    }

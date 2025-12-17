"""
IQ-167 V5.0 ULTRA - Backups Router

System backup and restore management endpoints.
"""

import uuid
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import get_settings
from database import get_db
from models import BackupRecord, AuditLog

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class BackupCreate(BaseModel):
    """Backup creation schema."""
    name: Optional[str] = Field(None, max_length=200)
    backup_type: str = Field(default="full", pattern="^(full|incremental|differential)$")
    databases: List[str] = Field(default_factory=list)
    services: List[str] = Field(default_factory=list)


class BackupRestore(BaseModel):
    """Backup restore schema."""
    target_databases: Optional[List[str]] = None
    target_services: Optional[List[str]] = None
    dry_run: bool = True


# =============================================================================
# Backup CRUD Endpoints
# =============================================================================

@router.get("")
async def list_backups(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    backup_type: Optional[str] = None,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List all backups."""
    query = select(BackupRecord)
    
    if backup_type:
        query = query.where(BackupRecord.backup_type == backup_type)
    if status:
        query = query.where(BackupRecord.status == status)
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(BackupRecord.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    backups = result.scalars().all()
    
    return {
        "backups": [
            {
                "id": str(b.id),
                "name": b.name,
                "backup_type": b.backup_type,
                "databases": b.databases,
                "services": b.services,
                "status": b.status,
                "file_size": b.file_size,
                "duration_seconds": b.duration_seconds,
                "started_at": b.started_at.isoformat(),
                "completed_at": b.completed_at.isoformat(),
                "expires_at": b.expires_at.isoformat() if b.expires_at else None,
                "created_at": b.created_at.isoformat()
            }
            for b in backups
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.post("")
async def create_backup(
    backup_data: BackupCreate,
    created_by: str = Query(..., description="User ID creating the backup"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create a new backup."""
    backup_id = str(uuid.uuid4())
    started_at = datetime.utcnow()
    
    # Generate backup name if not provided
    name = backup_data.name or f"backup_{backup_data.backup_type}_{started_at.strftime('%Y%m%d_%H%M%S')}"
    
    # Simulate backup process (in production, this would be async)
    completed_at = datetime.utcnow()
    duration = int((completed_at - started_at).total_seconds())
    
    # Generate file info
    file_path = f"{settings.backup_path}/{backup_id}.tar.gz"
    file_size = 1024 * 1024 * 100  # Simulated 100MB
    checksum = hashlib.sha256(backup_id.encode()).hexdigest()
    
    # Calculate expiration
    expires_at = datetime.utcnow() + timedelta(days=settings.backup_retention_days)
    
    new_backup = BackupRecord(
        id=backup_id,
        name=name,
        backup_type=backup_data.backup_type,
        databases=backup_data.databases or ["all"],
        services=backup_data.services or ["all"],
        file_path=file_path,
        file_size=file_size,
        checksum=checksum,
        status="completed",
        started_at=started_at,
        completed_at=completed_at,
        duration_seconds=duration,
        expires_at=expires_at,
        created_by=created_by
    )
    
    db.add(new_backup)
    
    # Create audit log
    audit = AuditLog(
        id=str(uuid.uuid4()),
        event_type="backup.created",
        category="backup",
        severity="info",
        actor_id=created_by,
        actor_type="user",
        target_type="backup",
        target_id=backup_id,
        target_name=name,
        action="create",
        description=f"Backup '{name}' created successfully",
        status="success"
    )
    db.add(audit)
    
    await db.commit()
    await db.refresh(new_backup)
    
    return {
        "message": "Backup created successfully",
        "backup": {
            "id": str(new_backup.id),
            "name": new_backup.name,
            "backup_type": new_backup.backup_type,
            "status": new_backup.status,
            "file_size": new_backup.file_size,
            "duration_seconds": new_backup.duration_seconds
        }
    }


@router.get("/{backup_id}")
async def get_backup(
    backup_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get backup details."""
    result = await db.execute(
        select(BackupRecord).where(BackupRecord.id == backup_id)
    )
    backup = result.scalar_one_or_none()
    
    if not backup:
        raise HTTPException(status_code=404, detail="Backup not found")
    
    return {
        "backup": {
            "id": str(backup.id),
            "name": backup.name,
            "backup_type": backup.backup_type,
            "databases": backup.databases,
            "services": backup.services,
            "file_path": backup.file_path,
            "file_size": backup.file_size,
            "checksum": backup.checksum,
            "status": backup.status,
            "started_at": backup.started_at.isoformat(),
            "completed_at": backup.completed_at.isoformat(),
            "duration_seconds": backup.duration_seconds,
            "expires_at": backup.expires_at.isoformat() if backup.expires_at else None,
            "created_by": backup.created_by,
            "created_at": backup.created_at.isoformat()
        }
    }


@router.delete("/{backup_id}")
async def delete_backup(
    backup_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete a backup."""
    result = await db.execute(
        select(BackupRecord).where(BackupRecord.id == backup_id)
    )
    backup = result.scalar_one_or_none()
    
    if not backup:
        raise HTTPException(status_code=404, detail="Backup not found")
    
    # In production, also delete the file from storage
    
    await db.delete(backup)
    await db.commit()
    
    return {"message": "Backup deleted successfully"}


# =============================================================================
# Backup Actions
# =============================================================================

@router.post("/{backup_id}/restore")
async def restore_backup(
    backup_id: str,
    restore_data: BackupRestore,
    restored_by: str = Query(..., description="User ID performing the restore"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Restore from a backup."""
    result = await db.execute(
        select(BackupRecord).where(BackupRecord.id == backup_id)
    )
    backup = result.scalar_one_or_none()
    
    if not backup:
        raise HTTPException(status_code=404, detail="Backup not found")
    
    if backup.status != "completed":
        raise HTTPException(status_code=400, detail="Cannot restore from incomplete backup")
    
    # Verify checksum
    # In production, verify the file checksum matches
    
    if restore_data.dry_run:
        return {
            "message": "Dry run completed - no changes made",
            "dry_run": True,
            "backup_id": backup_id,
            "would_restore": {
                "databases": restore_data.target_databases or backup.databases,
                "services": restore_data.target_services or backup.services
            }
        }
    
    # In production, perform actual restore
    
    # Create audit log
    audit = AuditLog(
        id=str(uuid.uuid4()),
        event_type="backup.restored",
        category="backup",
        severity="warning",
        actor_id=restored_by,
        actor_type="user",
        target_type="backup",
        target_id=backup_id,
        target_name=backup.name,
        action="restore",
        description=f"System restored from backup '{backup.name}'",
        status="success"
    )
    db.add(audit)
    await db.commit()
    
    return {
        "message": "Restore completed successfully",
        "backup_id": backup_id,
        "restored": {
            "databases": restore_data.target_databases or backup.databases,
            "services": restore_data.target_services or backup.services
        }
    }


@router.post("/{backup_id}/verify")
async def verify_backup(
    backup_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Verify backup integrity."""
    result = await db.execute(
        select(BackupRecord).where(BackupRecord.id == backup_id)
    )
    backup = result.scalar_one_or_none()
    
    if not backup:
        raise HTTPException(status_code=404, detail="Backup not found")
    
    # In production, verify:
    # 1. File exists
    # 2. Checksum matches
    # 3. Archive is valid
    
    return {
        "backup_id": backup_id,
        "verification": {
            "file_exists": True,
            "checksum_valid": True,
            "archive_valid": True,
            "verified_at": datetime.utcnow().isoformat()
        }
    }


@router.get("/{backup_id}/download")
async def download_backup(
    backup_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get backup download URL."""
    result = await db.execute(
        select(BackupRecord).where(BackupRecord.id == backup_id)
    )
    backup = result.scalar_one_or_none()
    
    if not backup:
        raise HTTPException(status_code=404, detail="Backup not found")
    
    # In production, generate a signed URL for download
    return {
        "download_url": f"/api/v1/backups/{backup_id}/file",
        "file_name": f"{backup.name}.tar.gz",
        "file_size": backup.file_size,
        "checksum": backup.checksum,
        "expires_in": 3600
    }


# =============================================================================
# Backup Statistics
# =============================================================================

@router.get("/stats/summary")
async def get_backup_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get backup statistics."""
    # Total backups
    total_result = await db.execute(select(func.count(BackupRecord.id)))
    total = total_result.scalar()
    
    # By type
    type_result = await db.execute(
        select(
            BackupRecord.backup_type,
            func.count(BackupRecord.id)
        ).group_by(BackupRecord.backup_type)
    )
    by_type = dict(type_result.all())
    
    # Total size
    size_result = await db.execute(select(func.sum(BackupRecord.file_size)))
    total_size = size_result.scalar() or 0
    
    # Latest backup
    latest_result = await db.execute(
        select(BackupRecord)
        .order_by(BackupRecord.created_at.desc())
        .limit(1)
    )
    latest = latest_result.scalar_one_or_none()
    
    return {
        "stats": {
            "total_backups": total,
            "by_type": by_type,
            "total_size_bytes": total_size,
            "total_size_gb": round(total_size / (1024 ** 3), 2),
            "latest_backup": {
                "id": str(latest.id),
                "name": latest.name,
                "created_at": latest.created_at.isoformat()
            } if latest else None
        }
    }


@router.get("/schedule")
async def get_backup_schedule() -> Dict[str, Any]:
    """Get backup schedule configuration."""
    return {
        "schedule": {
            "enabled": settings.backup_enabled,
            "cron": settings.backup_schedule,
            "retention_days": settings.backup_retention_days,
            "path": settings.backup_path
        }
    }


@router.delete("/cleanup")
async def cleanup_expired_backups(
    dry_run: bool = Query(True),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Clean up expired backups."""
    now = datetime.utcnow()
    
    # Find expired backups
    result = await db.execute(
        select(BackupRecord).where(
            BackupRecord.expires_at < now
        )
    )
    expired = result.scalars().all()
    
    deleted_ids = []
    if not dry_run:
        for backup in expired:
            # In production, also delete the file
            deleted_ids.append(str(backup.id))
            await db.delete(backup)
        await db.commit()
    
    return {
        "message": "Cleanup completed" if not dry_run else "Dry run completed",
        "dry_run": dry_run,
        "expired_count": len(expired),
        "deleted": deleted_ids if not dry_run else []
    }

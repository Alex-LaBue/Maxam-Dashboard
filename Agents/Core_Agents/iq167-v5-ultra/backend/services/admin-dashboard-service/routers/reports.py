"""
IQ-167 V5.0 ULTRA - Reports Router

Report generation and management endpoints.
"""

import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import get_settings, REPORT_TEMPLATES
from database import get_db
from models import Report

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class ReportGenerate(BaseModel):
    """Report generation request schema."""
    template: str = Field(..., max_length=100)
    name: Optional[str] = Field(None, max_length=200)
    format: str = Field(default="pdf", pattern="^(pdf|xlsx|csv|json)$")
    parameters: Optional[Dict] = None


class ReportSchedule(BaseModel):
    """Report scheduling schema."""
    template: str
    name: str
    schedule: str  # Cron expression
    format: str = "pdf"
    parameters: Optional[Dict] = None
    recipients: Optional[List[str]] = None


# =============================================================================
# Report Template Endpoints
# =============================================================================

@router.get("/templates")
async def list_report_templates() -> Dict[str, Any]:
    """List available report templates."""
    return {
        "templates": [
            {
                "id": template_id,
                "name": template_info["name"],
                "description": template_info["description"],
                "schedule": template_info.get("schedule"),
                "format": template_info.get("format", "pdf")
            }
            for template_id, template_info in REPORT_TEMPLATES.items()
        ]
    }


@router.get("/templates/{template_id}")
async def get_report_template(template_id: str) -> Dict[str, Any]:
    """Get report template details."""
    if template_id not in REPORT_TEMPLATES:
        raise HTTPException(status_code=404, detail="Template not found")
    
    template_info = REPORT_TEMPLATES[template_id]
    
    return {
        "template": {
            "id": template_id,
            "name": template_info["name"],
            "description": template_info["description"],
            "schedule": template_info.get("schedule"),
            "format": template_info.get("format", "pdf"),
            "parameters": {
                "start_date": {"type": "date", "required": False},
                "end_date": {"type": "date", "required": False}
            }
        }
    }


# =============================================================================
# Report Generation Endpoints
# =============================================================================

@router.post("/generate")
async def generate_report(
    report_data: ReportGenerate,
    requested_by: str = Query(..., description="User ID requesting the report"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Generate a new report."""
    if report_data.template not in REPORT_TEMPLATES:
        raise HTTPException(status_code=400, detail="Invalid template")
    
    template_info = REPORT_TEMPLATES[report_data.template]
    
    # Create report record
    new_report = Report(
        id=str(uuid.uuid4()),
        name=report_data.name or template_info["name"],
        template=report_data.template,
        format=report_data.format,
        parameters=report_data.parameters or {},
        status="pending",
        requested_by=requested_by
    )
    
    db.add(new_report)
    await db.commit()
    await db.refresh(new_report)
    
    # In production, this would trigger async report generation
    # For now, simulate completion
    new_report.status = "generating"
    new_report.started_at = datetime.utcnow()
    await db.commit()
    
    return {
        "message": "Report generation started",
        "report": {
            "id": str(new_report.id),
            "name": new_report.name,
            "template": new_report.template,
            "format": new_report.format,
            "status": new_report.status
        }
    }


@router.get("")
async def list_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    template: Optional[str] = None,
    requested_by: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List generated reports."""
    query = select(Report)
    
    if status:
        query = query.where(Report.status == status)
    if template:
        query = query.where(Report.template == template)
    if requested_by:
        query = query.where(Report.requested_by == requested_by)
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(Report.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    reports = result.scalars().all()
    
    return {
        "reports": [
            {
                "id": str(r.id),
                "name": r.name,
                "template": r.template,
                "format": r.format,
                "status": r.status,
                "file_path": r.file_path,
                "file_size": r.file_size,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "requested_by": r.requested_by,
                "created_at": r.created_at.isoformat()
            }
            for r in reports
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.get("/{report_id}")
async def get_report(
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get report details."""
    result = await db.execute(
        select(Report).where(Report.id == report_id)
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    return {
        "report": {
            "id": str(report.id),
            "name": report.name,
            "template": report.template,
            "format": report.format,
            "parameters": report.parameters,
            "status": report.status,
            "file_path": report.file_path,
            "file_size": report.file_size,
            "started_at": report.started_at.isoformat() if report.started_at else None,
            "completed_at": report.completed_at.isoformat() if report.completed_at else None,
            "error_message": report.error_message,
            "requested_by": report.requested_by,
            "created_at": report.created_at.isoformat()
        }
    }


@router.get("/{report_id}/download")
async def download_report(
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get report download URL."""
    result = await db.execute(
        select(Report).where(Report.id == report_id)
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    if report.status != "completed":
        raise HTTPException(status_code=400, detail="Report is not ready for download")
    
    if not report.file_path:
        raise HTTPException(status_code=404, detail="Report file not found")
    
    # In production, generate a signed URL for download
    return {
        "download_url": f"/api/v1/reports/{report_id}/file",
        "file_name": f"{report.name}.{report.format}",
        "file_size": report.file_size,
        "expires_in": 3600
    }


@router.delete("/{report_id}")
async def delete_report(
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete a report."""
    result = await db.execute(
        select(Report).where(Report.id == report_id)
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    # In production, also delete the file from storage
    
    await db.delete(report)
    await db.commit()
    
    return {"message": "Report deleted successfully"}


# =============================================================================
# Report Actions
# =============================================================================

@router.post("/{report_id}/retry")
async def retry_report(
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Retry a failed report."""
    result = await db.execute(
        select(Report).where(Report.id == report_id)
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    if report.status not in ("failed", "pending"):
        raise HTTPException(status_code=400, detail="Can only retry failed or pending reports")
    
    report.status = "pending"
    report.error_message = None
    report.started_at = None
    report.completed_at = None
    
    await db.commit()
    
    return {
        "message": "Report retry initiated",
        "report_id": report_id
    }


@router.post("/{report_id}/cancel")
async def cancel_report(
    report_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Cancel a pending or generating report."""
    result = await db.execute(
        select(Report).where(Report.id == report_id)
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    if report.status not in ("pending", "generating"):
        raise HTTPException(status_code=400, detail="Can only cancel pending or generating reports")
    
    report.status = "cancelled"
    
    await db.commit()
    
    return {"message": "Report cancelled"}


# =============================================================================
# Report Statistics
# =============================================================================

@router.get("/stats/summary")
async def get_report_stats(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get report statistics."""
    since = datetime.utcnow() - timedelta(days=days)
    
    # Total reports
    total_result = await db.execute(
        select(func.count(Report.id)).where(Report.created_at >= since)
    )
    total = total_result.scalar()
    
    # By status
    status_result = await db.execute(
        select(
            Report.status,
            func.count(Report.id)
        ).where(
            Report.created_at >= since
        ).group_by(Report.status)
    )
    by_status = dict(status_result.all())
    
    # By template
    template_result = await db.execute(
        select(
            Report.template,
            func.count(Report.id)
        ).where(
            Report.created_at >= since
        ).group_by(Report.template)
    )
    by_template = dict(template_result.all())
    
    # By format
    format_result = await db.execute(
        select(
            Report.format,
            func.count(Report.id)
        ).where(
            Report.created_at >= since
        ).group_by(Report.format)
    )
    by_format = dict(format_result.all())
    
    return {
        "stats": {
            "time_period_days": days,
            "total_reports": total,
            "by_status": by_status,
            "by_template": by_template,
            "by_format": by_format
        }
    }


@router.get("/formats")
async def list_formats() -> Dict[str, Any]:
    """List available report formats."""
    return {
        "formats": [
            {"id": fmt, "name": fmt.upper()}
            for fmt in settings.report_formats
        ]
    }

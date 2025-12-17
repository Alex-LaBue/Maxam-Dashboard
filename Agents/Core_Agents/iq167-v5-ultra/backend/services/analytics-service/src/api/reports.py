"""
Reports API endpoints.
"""
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Header, BackgroundTasks
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.config import settings
from src.models import Report, ReportType, ReportFormat, ReportStatus
from src.services.report_generator import report_generator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


def get_user_id(x_user_id: str = Header(...)) -> UUID:
    """Extract user ID from header."""
    try:
        return UUID(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user ID")


class CreateReportRequest(BaseModel):
    """Request to create a report."""
    name: str = Field(..., max_length=255)
    report_type: ReportType
    format: ReportFormat = ReportFormat.JSON
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    config: Dict[str, Any] = Field(default_factory=dict)


class ReportResponse(BaseModel):
    """Report response schema."""
    id: str
    name: str
    report_type: str
    format: str
    status: str
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    file_path: Optional[str] = None
    file_size_bytes: Optional[int] = None
    download_url: Optional[str] = None
    created_at: str
    completed_at: Optional[str] = None
    error_message: Optional[str] = None


@router.post("")
async def create_report(
    request: CreateReportRequest,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Create and queue a new report for generation.
    
    Reports are generated asynchronously. Poll the status endpoint
    to check when generation is complete.
    """
    # Add date range to config if provided
    config = request.config.copy()
    if request.period_start:
        config["start_date"] = request.period_start.isoformat()
    if request.period_end:
        config["end_date"] = request.period_end.isoformat()
    
    report = await report_generator.queue_report(
        session=session,
        user_id=user_id,
        name=request.name,
        report_type=request.report_type,
        report_format=request.format,
        config=config,
        period_start=request.period_start,
        period_end=request.period_end,
    )
    
    return {
        "id": str(report.id),
        "status": report.status.value,
        "message": "Report queued for generation",
    }


@router.get("")
async def list_reports(
    report_type: Optional[ReportType] = None,
    status: Optional[ReportStatus] = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    List user's reports with optional filtering.
    """
    conditions = [Report.user_id == user_id]
    
    if report_type:
        conditions.append(Report.report_type == report_type)
    if status:
        conditions.append(Report.status == status)
    
    # Get total count
    count_stmt = select(Report).where(and_(*conditions))
    count_result = await session.execute(count_stmt)
    total = len(count_result.scalars().all())
    
    # Get paginated results
    stmt = (
        select(Report)
        .where(and_(*conditions))
        .order_by(desc(Report.created_at))
        .offset(offset)
        .limit(limit)
    )
    
    result = await session.execute(stmt)
    reports = result.scalars().all()
    
    return {
        "reports": [
            {
                "id": str(r.id),
                "name": r.name,
                "report_type": r.report_type.value,
                "format": r.format.value,
                "status": r.status.value,
                "period_start": r.period_start.isoformat() if r.period_start else None,
                "period_end": r.period_end.isoformat() if r.period_end else None,
                "created_at": r.created_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in reports
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/types")
async def list_report_types() -> List[Dict[str, str]]:
    """List available report types."""
    return [
        {
            "type": ReportType.PERFORMANCE.value,
            "name": "Performance Report",
            "description": "Detailed performance metrics and equity curve analysis",
        },
        {
            "type": ReportType.TRADE_ANALYSIS.value,
            "name": "Trade Analysis Report",
            "description": "Trade-level analysis with attribution by symbol and agent",
        },
        {
            "type": ReportType.RISK.value,
            "name": "Risk Report",
            "description": "Risk metrics including VaR, volatility, and stress scenarios",
        },
        {
            "type": ReportType.PORTFOLIO.value,
            "name": "Portfolio Report",
            "description": "Portfolio composition, allocation, and concentration analysis",
        },
        {
            "type": ReportType.TAX.value,
            "name": "Tax Report",
            "description": "Trade history formatted for tax reporting (informational only)",
        },
        {
            "type": ReportType.REGULATORY.value,
            "name": "Regulatory Report",
            "description": "Compliance metrics and regulatory reporting data",
        },
    ]


@router.get("/{report_id}")
async def get_report(
    report_id: UUID,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Get report details."""
    stmt = select(Report).where(
        and_(
            Report.id == report_id,
            Report.user_id == user_id,
        )
    )
    
    result = await session.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    return {
        "id": str(report.id),
        "name": report.name,
        "report_type": report.report_type.value,
        "format": report.format.value,
        "status": report.status.value,
        "config": report.config,
        "period_start": report.period_start.isoformat() if report.period_start else None,
        "period_end": report.period_end.isoformat() if report.period_end else None,
        "file_path": report.file_path,
        "file_size_bytes": report.file_size_bytes,
        "download_url": report.download_url,
        "expires_at": report.expires_at.isoformat() if report.expires_at else None,
        "created_at": report.created_at.isoformat(),
        "started_at": report.started_at.isoformat() if report.started_at else None,
        "completed_at": report.completed_at.isoformat() if report.completed_at else None,
        "error_message": report.error_message,
    }


@router.get("/{report_id}/status")
async def get_report_status(
    report_id: UUID,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Get report generation status."""
    stmt = select(Report).where(
        and_(
            Report.id == report_id,
            Report.user_id == user_id,
        )
    )
    
    result = await session.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    return {
        "id": str(report.id),
        "status": report.status.value,
        "started_at": report.started_at.isoformat() if report.started_at else None,
        "completed_at": report.completed_at.isoformat() if report.completed_at else None,
        "error_message": report.error_message,
    }


@router.get("/{report_id}/download")
async def download_report(
    report_id: UUID,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
):
    """Download completed report file."""
    stmt = select(Report).where(
        and_(
            Report.id == report_id,
            Report.user_id == user_id,
        )
    )
    
    result = await session.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    if report.status != ReportStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"Report not ready. Status: {report.status.value}"
        )
    
    if not report.file_path:
        raise HTTPException(status_code=404, detail="Report file not found")
    
    file_path = Path(report.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Report file not found on disk")
    
    # Determine media type
    media_types = {
        ".json": "application/json",
        ".csv": "text/csv",
        ".pdf": "application/pdf",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    media_type = media_types.get(file_path.suffix, "application/octet-stream")
    
    return FileResponse(
        path=file_path,
        filename=f"{report.name}{file_path.suffix}",
        media_type=media_type,
    )


@router.delete("/{report_id}")
async def delete_report(
    report_id: UUID,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, str]:
    """Delete a report."""
    stmt = select(Report).where(
        and_(
            Report.id == report_id,
            Report.user_id == user_id,
        )
    )
    
    result = await session.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    # Delete file if exists
    if report.file_path:
        file_path = Path(report.file_path)
        if file_path.exists():
            file_path.unlink()
    
    await session.delete(report)
    
    return {"message": "Report deleted"}

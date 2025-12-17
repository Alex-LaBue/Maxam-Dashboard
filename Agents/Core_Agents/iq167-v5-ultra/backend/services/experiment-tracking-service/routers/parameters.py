"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Parameters Router - Run parameter management.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from database import get_db
from models import Run, RunParameter
from config import settings

router = APIRouter(prefix="/parameters", tags=["Parameters"])


# ================================================================
# Request/Response Schemas
# ================================================================

class ParameterLog(BaseModel):
    """Single parameter to log."""
    key: str = Field(..., max_length=256)
    value: Any
    value_type: Optional[str] = None


class ParametersLogRequest(BaseModel):
    """Log multiple parameters."""
    run_id: UUID
    parameters: Dict[str, Any]


class ParameterResponse(BaseModel):
    """Parameter response."""
    id: UUID
    run_id: UUID
    key: str
    value: str
    value_type: str
    
    class Config:
        from_attributes = True


# ================================================================
# Endpoints
# ================================================================

@router.post("/log", status_code=201)
async def log_parameters(
    data: ParametersLogRequest,
    db: AsyncSession = Depends(get_db)
):
    """Log parameters for a run."""
    # Verify run exists
    run_result = await db.execute(
        select(Run).where(Run.id == data.run_id)
    )
    run = run_result.scalar_one_or_none()
    
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    # Check parameter limit
    existing_count = await db.execute(
        select(RunParameter).where(RunParameter.run_id == data.run_id)
    )
    existing = len(existing_count.scalars().all())
    
    if existing + len(data.parameters) > settings.MAX_PARAMS_PER_RUN:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum parameters ({settings.MAX_PARAMS_PER_RUN}) exceeded"
        )
    
    logged = []
    for key, value in data.parameters.items():
        # Determine value type
        if isinstance(value, bool):
            value_type = "bool"
            str_value = str(value).lower()
        elif isinstance(value, int):
            value_type = "int"
            str_value = str(value)
        elif isinstance(value, float):
            value_type = "float"
            str_value = str(value)
        elif isinstance(value, (list, dict)):
            value_type = "json"
            import json
            str_value = json.dumps(value)
        else:
            value_type = "string"
            str_value = str(value)
        
        # Check if parameter exists
        existing_param = await db.execute(
            select(RunParameter).where(
                RunParameter.run_id == data.run_id,
                RunParameter.key == key
            )
        )
        param = existing_param.scalar_one_or_none()
        
        if param:
            # Update existing
            param.value = str_value
            param.value_type = value_type
        else:
            # Create new
            param = RunParameter(
                id=uuid4(),
                run_id=data.run_id,
                key=key,
                value=str_value,
                value_type=value_type
            )
            db.add(param)
        
        logged.append(key)
    
    await db.commit()
    
    return {"logged": len(logged), "parameters": logged}


@router.post("/log/single", response_model=ParameterResponse, status_code=201)
async def log_single_parameter(
    run_id: UUID = Query(...),
    key: str = Query(..., max_length=256),
    value: str = Query(...),
    value_type: str = Query(default="string"),
    db: AsyncSession = Depends(get_db)
):
    """Log a single parameter."""
    # Verify run exists
    run_result = await db.execute(
        select(Run).where(Run.id == run_id)
    )
    if not run_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Run not found")
    
    # Check if parameter exists
    existing = await db.execute(
        select(RunParameter).where(
            RunParameter.run_id == run_id,
            RunParameter.key == key
        )
    )
    param = existing.scalar_one_or_none()
    
    if param:
        param.value = value
        param.value_type = value_type
    else:
        param = RunParameter(
            id=uuid4(),
            run_id=run_id,
            key=key,
            value=value,
            value_type=value_type
        )
        db.add(param)
    
    await db.commit()
    await db.refresh(param)
    
    return ParameterResponse(
        id=param.id,
        run_id=param.run_id,
        key=param.key,
        value=param.value,
        value_type=param.value_type
    )


@router.get("/run/{run_id}", response_model=List[ParameterResponse])
async def get_run_parameters(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get all parameters for a run."""
    result = await db.execute(
        select(RunParameter)
        .where(RunParameter.run_id == run_id)
        .order_by(RunParameter.key)
    )
    params = result.scalars().all()
    
    return [
        ParameterResponse(
            id=p.id,
            run_id=p.run_id,
            key=p.key,
            value=p.value,
            value_type=p.value_type
        )
        for p in params
    ]


@router.get("/run/{run_id}/dict")
async def get_run_parameters_dict(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get parameters as dictionary."""
    result = await db.execute(
        select(RunParameter)
        .where(RunParameter.run_id == run_id)
    )
    params = result.scalars().all()
    
    params_dict = {}
    for p in params:
        if p.value_type == "int":
            params_dict[p.key] = int(p.value)
        elif p.value_type == "float":
            params_dict[p.key] = float(p.value)
        elif p.value_type == "bool":
            params_dict[p.key] = p.value.lower() == "true"
        elif p.value_type == "json":
            import json
            params_dict[p.key] = json.loads(p.value)
        else:
            params_dict[p.key] = p.value
    
    return {"run_id": str(run_id), "parameters": params_dict}


@router.get("/run/{run_id}/{key}")
async def get_parameter(
    run_id: UUID = Path(...),
    key: str = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Get specific parameter."""
    result = await db.execute(
        select(RunParameter).where(
            RunParameter.run_id == run_id,
            RunParameter.key == key
        )
    )
    param = result.scalar_one_or_none()
    
    if not param:
        raise HTTPException(status_code=404, detail="Parameter not found")
    
    return {
        "key": param.key,
        "value": param.value,
        "value_type": param.value_type
    }


@router.delete("/run/{run_id}/{key}")
async def delete_parameter(
    run_id: UUID = Path(...),
    key: str = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete a parameter."""
    result = await db.execute(
        select(RunParameter).where(
            RunParameter.run_id == run_id,
            RunParameter.key == key
        )
    )
    param = result.scalar_one_or_none()
    
    if not param:
        raise HTTPException(status_code=404, detail="Parameter not found")
    
    await db.delete(param)
    await db.commit()
    
    return {"message": f"Parameter '{key}' deleted"}


@router.delete("/run/{run_id}")
async def delete_all_parameters(
    run_id: UUID = Path(...),
    db: AsyncSession = Depends(get_db)
):
    """Delete all parameters for a run."""
    await db.execute(
        delete(RunParameter).where(RunParameter.run_id == run_id)
    )
    await db.commit()
    
    return {"message": f"All parameters for run {run_id} deleted"}

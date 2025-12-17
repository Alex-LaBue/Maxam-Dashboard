"""
IQ-167 V5.0 ULTRA - Data Validation Service Rules Router

API endpoints for managing validation rules.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings, VALIDATION_RULE_TYPES, DATA_TYPES, ALERT_SEVERITY_LEVELS
from database import get_db
from models import ValidationRule, DataSchema

router = APIRouter()
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class RuleCreate(BaseModel):
    """Schema for creating a validation rule."""
    schema_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    rule_type: str = Field(..., description="Type of validation rule")
    column_name: Optional[str] = None
    parameters: Dict[str, Any] = {}
    severity: str = "error"
    is_enabled: bool = True
    stop_on_failure: bool = False
    error_message: Optional[str] = None
    remediation_hint: Optional[str] = None
    timeout_seconds: int = 60
    sample_size: Optional[int] = None
    tags: List[str] = []
    metadata: Dict[str, Any] = {}


class RuleUpdate(BaseModel):
    """Schema for updating a validation rule."""
    description: Optional[str] = None
    rule_type: Optional[str] = None
    column_name: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    severity: Optional[str] = None
    is_enabled: Optional[bool] = None
    stop_on_failure: Optional[bool] = None
    error_message: Optional[str] = None
    remediation_hint: Optional[str] = None
    timeout_seconds: Optional[int] = None
    sample_size: Optional[int] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class RuleResponse(BaseModel):
    """Validation rule response."""
    id: str
    schema_id: Optional[str]
    name: str
    description: Optional[str]
    rule_type: str
    column_name: Optional[str]
    parameters: Dict[str, Any]
    severity: str
    is_enabled: bool
    stop_on_failure: bool
    error_message: Optional[str]
    remediation_hint: Optional[str]
    timeout_seconds: int
    sample_size: Optional[int]
    tags: List[str]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RuleTestRequest(BaseModel):
    """Request to test a rule against sample data."""
    data: List[Dict[str, Any]] = Field(..., description="Sample data to test")
    column_name: Optional[str] = None


class RuleTestResponse(BaseModel):
    """Rule test response."""
    rule_id: str
    rule_type: str
    passed: bool
    total_records: int
    passed_records: int
    failed_records: int
    pass_rate: float
    failed_values: List[Any] = []
    execution_time_ms: float


class RuleBatchCreate(BaseModel):
    """Batch create rules."""
    schema_id: str
    rules: List[RuleCreate]


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=RuleResponse, status_code=201)
async def create_rule(
    rule_data: RuleCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new validation rule."""
    # Validate rule type
    if rule_data.rule_type not in VALIDATION_RULE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid rule type. Must be one of: {list(VALIDATION_RULE_TYPES.keys())}"
        )
    
    # Validate severity
    if rule_data.severity not in ALERT_SEVERITY_LEVELS and rule_data.severity not in ["error", "warning", "info"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid severity. Must be one of: critical, high, medium, low, info, error, warning"
        )
    
    # Validate schema exists if provided
    schema_uuid = None
    if rule_data.schema_id:
        try:
            schema_uuid = uuid.UUID(rule_data.schema_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid schema ID format")
        
        result = await db.execute(
            select(DataSchema).where(DataSchema.id == schema_uuid)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Schema not found")
        
        # Check rules limit per schema
        count_result = await db.execute(
            select(func.count(ValidationRule.id))
            .where(ValidationRule.schema_id == schema_uuid)
        )
        rule_count = count_result.scalar()
        
        if rule_count >= settings.MAX_RULES_PER_SCHEMA:
            raise HTTPException(
                status_code=400,
                detail=f"Maximum rules per schema ({settings.MAX_RULES_PER_SCHEMA}) reached"
            )
    
    # Validate required parameters for rule type
    rule_config = VALIDATION_RULE_TYPES[rule_data.rule_type]
    for param in rule_config.get("parameters", []):
        if param not in rule_data.parameters:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required parameter '{param}' for rule type '{rule_data.rule_type}'"
            )
    
    rule = ValidationRule(
        schema_id=schema_uuid,
        name=rule_data.name,
        description=rule_data.description,
        rule_type=rule_data.rule_type,
        column_name=rule_data.column_name,
        parameters=rule_data.parameters,
        severity=rule_data.severity,
        is_enabled=rule_data.is_enabled,
        stop_on_failure=rule_data.stop_on_failure,
        error_message=rule_data.error_message,
        remediation_hint=rule_data.remediation_hint,
        timeout_seconds=rule_data.timeout_seconds,
        sample_size=rule_data.sample_size,
        tags=rule_data.tags,
        metadata=rule_data.metadata
    )
    
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    
    return RuleResponse(
        id=str(rule.id),
        schema_id=str(rule.schema_id) if rule.schema_id else None,
        name=rule.name,
        description=rule.description,
        rule_type=rule.rule_type,
        column_name=rule.column_name,
        parameters=rule.parameters or {},
        severity=rule.severity,
        is_enabled=rule.is_enabled,
        stop_on_failure=rule.stop_on_failure,
        error_message=rule.error_message,
        remediation_hint=rule.remediation_hint,
        timeout_seconds=rule.timeout_seconds,
        sample_size=rule.sample_size,
        tags=rule.tags or [],
        metadata=rule.metadata or {},
        created_at=rule.created_at,
        updated_at=rule.updated_at
    )


@router.post("/batch", response_model=List[RuleResponse], status_code=201)
async def create_rules_batch(
    batch_data: RuleBatchCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create multiple validation rules."""
    try:
        schema_uuid = uuid.UUID(batch_data.schema_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    # Check schema exists
    result = await db.execute(
        select(DataSchema).where(DataSchema.id == schema_uuid)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Schema not found")
    
    # Check current count
    count_result = await db.execute(
        select(func.count(ValidationRule.id))
        .where(ValidationRule.schema_id == schema_uuid)
    )
    current_count = count_result.scalar()
    
    if current_count + len(batch_data.rules) > settings.MAX_RULES_PER_SCHEMA:
        raise HTTPException(
            status_code=400,
            detail=f"Would exceed maximum rules per schema ({settings.MAX_RULES_PER_SCHEMA})"
        )
    
    created_rules = []
    for rule_data in batch_data.rules:
        # Validate rule type
        if rule_data.rule_type not in VALIDATION_RULE_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid rule type '{rule_data.rule_type}'"
            )
        
        rule = ValidationRule(
            schema_id=schema_uuid,
            name=rule_data.name,
            description=rule_data.description,
            rule_type=rule_data.rule_type,
            column_name=rule_data.column_name,
            parameters=rule_data.parameters,
            severity=rule_data.severity,
            is_enabled=rule_data.is_enabled,
            stop_on_failure=rule_data.stop_on_failure,
            error_message=rule_data.error_message,
            remediation_hint=rule_data.remediation_hint,
            timeout_seconds=rule_data.timeout_seconds,
            sample_size=rule_data.sample_size,
            tags=rule_data.tags,
            metadata=rule_data.metadata
        )
        db.add(rule)
        created_rules.append(rule)
    
    await db.commit()
    
    # Refresh all rules
    for rule in created_rules:
        await db.refresh(rule)
    
    return [
        RuleResponse(
            id=str(rule.id),
            schema_id=str(rule.schema_id) if rule.schema_id else None,
            name=rule.name,
            description=rule.description,
            rule_type=rule.rule_type,
            column_name=rule.column_name,
            parameters=rule.parameters or {},
            severity=rule.severity,
            is_enabled=rule.is_enabled,
            stop_on_failure=rule.stop_on_failure,
            error_message=rule.error_message,
            remediation_hint=rule.remediation_hint,
            timeout_seconds=rule.timeout_seconds,
            sample_size=rule.sample_size,
            tags=rule.tags or [],
            metadata=rule.metadata or {},
            created_at=rule.created_at,
            updated_at=rule.updated_at
        )
        for rule in created_rules
    ]


@router.get("", response_model=List[RuleResponse])
async def list_rules(
    schema_id: Optional[str] = None,
    rule_type: Optional[str] = None,
    severity: Optional[str] = None,
    is_enabled: Optional[bool] = None,
    column_name: Optional[str] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List validation rules with filtering."""
    query = select(ValidationRule)
    
    conditions = []
    
    if schema_id:
        try:
            schema_uuid = uuid.UUID(schema_id)
            conditions.append(ValidationRule.schema_id == schema_uuid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    if rule_type:
        conditions.append(ValidationRule.rule_type == rule_type)
    if severity:
        conditions.append(ValidationRule.severity == severity)
    if is_enabled is not None:
        conditions.append(ValidationRule.is_enabled == is_enabled)
    if column_name:
        conditions.append(ValidationRule.column_name == column_name)
    if tag:
        conditions.append(ValidationRule.tags.contains([tag]))
    if search:
        conditions.append(
            or_(
                ValidationRule.name.ilike(f"%{search}%"),
                ValidationRule.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(ValidationRule.created_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    rules = result.scalars().all()
    
    return [
        RuleResponse(
            id=str(rule.id),
            schema_id=str(rule.schema_id) if rule.schema_id else None,
            name=rule.name,
            description=rule.description,
            rule_type=rule.rule_type,
            column_name=rule.column_name,
            parameters=rule.parameters or {},
            severity=rule.severity,
            is_enabled=rule.is_enabled,
            stop_on_failure=rule.stop_on_failure,
            error_message=rule.error_message,
            remediation_hint=rule.remediation_hint,
            timeout_seconds=rule.timeout_seconds,
            sample_size=rule.sample_size,
            tags=rule.tags or [],
            metadata=rule.metadata or {},
            created_at=rule.created_at,
            updated_at=rule.updated_at
        )
        for rule in rules
    ]


@router.get("/types")
async def list_rule_types():
    """List available validation rule types."""
    return VALIDATION_RULE_TYPES


@router.get("/severities")
async def list_severities():
    """List available severity levels."""
    return {
        "error": {"description": "Validation error - data fails validation"},
        "warning": {"description": "Validation warning - data may have issues"},
        "info": {"description": "Informational - logged but not flagged"}
    }


@router.get("/{rule_id}", response_model=RuleResponse)
async def get_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get rule by ID."""
    try:
        rule_uuid = uuid.UUID(rule_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid rule ID format")
    
    result = await db.execute(
        select(ValidationRule).where(ValidationRule.id == rule_uuid)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    return RuleResponse(
        id=str(rule.id),
        schema_id=str(rule.schema_id) if rule.schema_id else None,
        name=rule.name,
        description=rule.description,
        rule_type=rule.rule_type,
        column_name=rule.column_name,
        parameters=rule.parameters or {},
        severity=rule.severity,
        is_enabled=rule.is_enabled,
        stop_on_failure=rule.stop_on_failure,
        error_message=rule.error_message,
        remediation_hint=rule.remediation_hint,
        timeout_seconds=rule.timeout_seconds,
        sample_size=rule.sample_size,
        tags=rule.tags or [],
        metadata=rule.metadata or {},
        created_at=rule.created_at,
        updated_at=rule.updated_at
    )


@router.put("/{rule_id}", response_model=RuleResponse)
async def update_rule(
    rule_id: str,
    rule_data: RuleUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a validation rule."""
    try:
        rule_uuid = uuid.UUID(rule_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid rule ID format")
    
    result = await db.execute(
        select(ValidationRule).where(ValidationRule.id == rule_uuid)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    # Validate rule type if provided
    if rule_data.rule_type and rule_data.rule_type not in VALIDATION_RULE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid rule type. Must be one of: {list(VALIDATION_RULE_TYPES.keys())}"
        )
    
    update_data = rule_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(rule, field, value)
    
    await db.commit()
    await db.refresh(rule)
    
    return RuleResponse(
        id=str(rule.id),
        schema_id=str(rule.schema_id) if rule.schema_id else None,
        name=rule.name,
        description=rule.description,
        rule_type=rule.rule_type,
        column_name=rule.column_name,
        parameters=rule.parameters or {},
        severity=rule.severity,
        is_enabled=rule.is_enabled,
        stop_on_failure=rule.stop_on_failure,
        error_message=rule.error_message,
        remediation_hint=rule.remediation_hint,
        timeout_seconds=rule.timeout_seconds,
        sample_size=rule.sample_size,
        tags=rule.tags or [],
        metadata=rule.metadata or {},
        created_at=rule.created_at,
        updated_at=rule.updated_at
    )


@router.delete("/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a validation rule."""
    try:
        rule_uuid = uuid.UUID(rule_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid rule ID format")
    
    result = await db.execute(
        select(ValidationRule).where(ValidationRule.id == rule_uuid)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    await db.delete(rule)
    await db.commit()


@router.post("/{rule_id}/test", response_model=RuleTestResponse)
async def test_rule(
    rule_id: str,
    request: RuleTestRequest,
    db: AsyncSession = Depends(get_db)
):
    """Test a rule against sample data."""
    import time
    
    try:
        rule_uuid = uuid.UUID(rule_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid rule ID format")
    
    result = await db.execute(
        select(ValidationRule).where(ValidationRule.id == rule_uuid)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    start_time = time.time()
    
    total_records = len(request.data)
    passed_records = 0
    failed_values = []
    
    column_name = request.column_name or rule.column_name
    
    for record in request.data:
        value = record.get(column_name) if column_name else record
        passed = True
        
        # Apply rule based on type
        if rule.rule_type == "not_null":
            passed = value is not None
        elif rule.rule_type == "is_null":
            passed = value is None
        elif rule.rule_type == "min_value":
            min_val = rule.parameters.get("value", 0)
            passed = value is not None and float(value) >= min_val
        elif rule.rule_type == "max_value":
            max_val = rule.parameters.get("value", float("inf"))
            passed = value is not None and float(value) <= max_val
        elif rule.rule_type == "in_range":
            min_val = rule.parameters.get("min", float("-inf"))
            max_val = rule.parameters.get("max", float("inf"))
            passed = value is not None and min_val <= float(value) <= max_val
        elif rule.rule_type == "min_length":
            min_len = rule.parameters.get("length", 0)
            passed = value is not None and len(str(value)) >= min_len
        elif rule.rule_type == "max_length":
            max_len = rule.parameters.get("length", float("inf"))
            passed = value is not None and len(str(value)) <= max_len
        elif rule.rule_type == "regex":
            import re
            pattern = rule.parameters.get("pattern", ".*")
            passed = value is not None and re.match(pattern, str(value)) is not None
        elif rule.rule_type == "in_set":
            allowed = rule.parameters.get("values", [])
            passed = value in allowed
        elif rule.rule_type == "not_in_set":
            disallowed = rule.parameters.get("values", [])
            passed = value not in disallowed
        elif rule.rule_type == "positive":
            passed = value is not None and float(value) > 0
        elif rule.rule_type == "negative":
            passed = value is not None and float(value) < 0
        elif rule.rule_type == "email":
            import re
            email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            passed = value is not None and re.match(email_pattern, str(value)) is not None
        elif rule.rule_type == "url":
            import re
            url_pattern = r'^https?://[^\s/$.?#].[^\s]*$'
            passed = value is not None and re.match(url_pattern, str(value)) is not None
        
        if passed:
            passed_records += 1
        else:
            if len(failed_values) < 10:  # Limit to first 10 failures
                failed_values.append(value)
    
    execution_time_ms = (time.time() - start_time) * 1000
    
    return RuleTestResponse(
        rule_id=str(rule.id),
        rule_type=rule.rule_type,
        passed=passed_records == total_records,
        total_records=total_records,
        passed_records=passed_records,
        failed_records=total_records - passed_records,
        pass_rate=passed_records / total_records if total_records > 0 else 0,
        failed_values=failed_values,
        execution_time_ms=execution_time_ms
    )


@router.post("/{rule_id}/enable")
async def enable_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Enable a validation rule."""
    try:
        rule_uuid = uuid.UUID(rule_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid rule ID format")
    
    result = await db.execute(
        select(ValidationRule).where(ValidationRule.id == rule_uuid)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    rule.is_enabled = True
    await db.commit()
    
    return {"status": "success", "message": "Rule enabled"}


@router.post("/{rule_id}/disable")
async def disable_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Disable a validation rule."""
    try:
        rule_uuid = uuid.UUID(rule_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid rule ID format")
    
    result = await db.execute(
        select(ValidationRule).where(ValidationRule.id == rule_uuid)
    )
    rule = result.scalar_one_or_none()
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    rule.is_enabled = False
    await db.commit()
    
    return {"status": "success", "message": "Rule disabled"}

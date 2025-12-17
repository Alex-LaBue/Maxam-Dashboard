"""
IQ-167 V5.0 ULTRA - Data Validation Service Schemas Router

API endpoints for managing data schemas and column definitions.
"""

import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings, DATA_TYPES, VALIDATION_SOURCE_TYPES
from database import get_db
from models import DataSchema, SchemaColumn, ValidationRule

router = APIRouter()
settings = get_settings()


# =============================================================================
# Pydantic Schemas
# =============================================================================

class ColumnCreate(BaseModel):
    """Schema for creating a column."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    data_type: str = Field(..., description="Column data type")
    nullable: bool = True
    required: bool = False
    unique: bool = False
    primary_key: bool = False
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    pattern: Optional[str] = None
    allowed_values: Optional[List[str]] = None
    default_value: Optional[str] = None
    nested_schema: Optional[Dict[str, Any]] = None
    ordinal_position: int = 0
    metadata: Dict[str, Any] = {}


class ColumnUpdate(BaseModel):
    """Schema for updating a column."""
    description: Optional[str] = None
    data_type: Optional[str] = None
    nullable: Optional[bool] = None
    required: Optional[bool] = None
    unique: Optional[bool] = None
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    pattern: Optional[str] = None
    allowed_values: Optional[List[str]] = None
    default_value: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class ColumnResponse(BaseModel):
    """Schema column response."""
    id: str
    schema_id: str
    name: str
    description: Optional[str]
    data_type: str
    nullable: bool
    required: bool
    unique: bool
    primary_key: bool
    min_length: Optional[int]
    max_length: Optional[int]
    min_value: Optional[float]
    max_value: Optional[float]
    pattern: Optional[str]
    allowed_values: Optional[List[str]]
    default_value: Optional[str]
    ordinal_position: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SchemaCreate(BaseModel):
    """Schema for creating a data schema."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    version: str = "1.0.0"
    schema_type: str = "json_schema"
    schema_definition: Dict[str, Any] = {}
    source_type: Optional[str] = None
    source_config: Dict[str, Any] = {}
    strict_mode: bool = True
    allow_extra_fields: bool = False
    coerce_types: bool = False
    owner: Optional[str] = None
    tags: List[str] = []
    labels: Dict[str, str] = {}
    columns: List[ColumnCreate] = []


class SchemaUpdate(BaseModel):
    """Schema for updating a data schema."""
    description: Optional[str] = None
    version: Optional[str] = None
    schema_definition: Optional[Dict[str, Any]] = None
    source_type: Optional[str] = None
    source_config: Optional[Dict[str, Any]] = None
    strict_mode: Optional[bool] = None
    allow_extra_fields: Optional[bool] = None
    coerce_types: Optional[bool] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    labels: Optional[Dict[str, str]] = None
    is_active: Optional[bool] = None


class SchemaResponse(BaseModel):
    """Data schema response."""
    id: str
    name: str
    description: Optional[str]
    version: str
    schema_type: str
    schema_definition: Dict[str, Any]
    source_type: Optional[str]
    source_config: Dict[str, Any]
    strict_mode: bool
    allow_extra_fields: bool
    coerce_types: bool
    is_active: bool
    is_published: bool
    owner: Optional[str]
    tags: List[str]
    labels: Dict[str, str]
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime]

    class Config:
        from_attributes = True


class SchemaDetailResponse(SchemaResponse):
    """Detailed schema response with columns and rules."""
    columns: List[ColumnResponse] = []
    rule_count: int = 0


class SchemaValidateRequest(BaseModel):
    """Request to validate data against schema."""
    data: Dict[str, Any] = Field(..., description="Data to validate")
    strict: bool = True


class SchemaValidateResponse(BaseModel):
    """Schema validation response."""
    valid: bool
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    validated_fields: int = 0
    error_count: int = 0


# =============================================================================
# Endpoints
# =============================================================================

@router.post("", response_model=SchemaResponse, status_code=201)
async def create_schema(
    schema_data: SchemaCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new data schema."""
    # Check limit
    count_result = await db.execute(select(func.count(DataSchema.id)))
    total_schemas = count_result.scalar()
    
    if total_schemas >= settings.MAX_SCHEMAS:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum schemas limit ({settings.MAX_SCHEMAS}) reached"
        )
    
    # Check duplicate name
    existing = await db.execute(
        select(DataSchema).where(DataSchema.name == schema_data.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail=f"Schema with name '{schema_data.name}' already exists"
        )
    
    # Validate source type
    if schema_data.source_type and schema_data.source_type not in VALIDATION_SOURCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid source type. Must be one of: {list(VALIDATION_SOURCE_TYPES.keys())}"
        )
    
    # Create schema
    schema = DataSchema(
        name=schema_data.name,
        description=schema_data.description,
        version=schema_data.version,
        schema_type=schema_data.schema_type,
        schema_definition=schema_data.schema_definition,
        source_type=schema_data.source_type,
        source_config=schema_data.source_config,
        strict_mode=schema_data.strict_mode,
        allow_extra_fields=schema_data.allow_extra_fields,
        coerce_types=schema_data.coerce_types,
        owner=schema_data.owner,
        tags=schema_data.tags,
        labels=schema_data.labels
    )
    
    db.add(schema)
    await db.flush()
    
    # Create columns
    for i, col_data in enumerate(schema_data.columns):
        # Validate data type
        if col_data.data_type not in DATA_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid data type '{col_data.data_type}'. Must be one of: {list(DATA_TYPES.keys())}"
            )
        
        column = SchemaColumn(
            schema_id=schema.id,
            name=col_data.name,
            description=col_data.description,
            data_type=col_data.data_type,
            nullable=col_data.nullable,
            required=col_data.required,
            unique=col_data.unique,
            primary_key=col_data.primary_key,
            min_length=col_data.min_length,
            max_length=col_data.max_length,
            min_value=col_data.min_value,
            max_value=col_data.max_value,
            pattern=col_data.pattern,
            allowed_values=col_data.allowed_values,
            default_value=col_data.default_value,
            nested_schema=col_data.nested_schema,
            ordinal_position=col_data.ordinal_position or i,
            metadata=col_data.metadata
        )
        db.add(column)
    
    await db.commit()
    await db.refresh(schema)
    
    return SchemaResponse(
        id=str(schema.id),
        name=schema.name,
        description=schema.description,
        version=schema.version,
        schema_type=schema.schema_type,
        schema_definition=schema.schema_definition,
        source_type=schema.source_type,
        source_config=schema.source_config,
        strict_mode=schema.strict_mode,
        allow_extra_fields=schema.allow_extra_fields,
        coerce_types=schema.coerce_types,
        is_active=schema.is_active,
        is_published=schema.is_published,
        owner=schema.owner,
        tags=schema.tags or [],
        labels=schema.labels or {},
        created_at=schema.created_at,
        updated_at=schema.updated_at,
        published_at=schema.published_at
    )


@router.get("", response_model=List[SchemaResponse])
async def list_schemas(
    source_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    is_published: Optional[bool] = None,
    owner: Optional[str] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List data schemas with filtering."""
    query = select(DataSchema)
    
    # Apply filters
    conditions = []
    if source_type:
        conditions.append(DataSchema.source_type == source_type)
    if is_active is not None:
        conditions.append(DataSchema.is_active == is_active)
    if is_published is not None:
        conditions.append(DataSchema.is_published == is_published)
    if owner:
        conditions.append(DataSchema.owner == owner)
    if tag:
        conditions.append(DataSchema.tags.contains([tag]))
    if search:
        conditions.append(
            or_(
                DataSchema.name.ilike(f"%{search}%"),
                DataSchema.description.ilike(f"%{search}%")
            )
        )
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(DataSchema.created_at.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    schemas = result.scalars().all()
    
    return [
        SchemaResponse(
            id=str(s.id),
            name=s.name,
            description=s.description,
            version=s.version,
            schema_type=s.schema_type,
            schema_definition=s.schema_definition,
            source_type=s.source_type,
            source_config=s.source_config,
            strict_mode=s.strict_mode,
            allow_extra_fields=s.allow_extra_fields,
            coerce_types=s.coerce_types,
            is_active=s.is_active,
            is_published=s.is_published,
            owner=s.owner,
            tags=s.tags or [],
            labels=s.labels or {},
            created_at=s.created_at,
            updated_at=s.updated_at,
            published_at=s.published_at
        )
        for s in schemas
    ]


@router.get("/types")
async def list_data_types():
    """List available data types."""
    return DATA_TYPES


@router.get("/source-types")
async def list_source_types():
    """List available data source types."""
    return VALIDATION_SOURCE_TYPES


@router.get("/{schema_id}", response_model=SchemaDetailResponse)
async def get_schema(
    schema_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get schema by ID with columns and rule count."""
    try:
        schema_uuid = uuid.UUID(schema_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    result = await db.execute(
        select(DataSchema).where(DataSchema.id == schema_uuid)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    # Get columns
    columns_result = await db.execute(
        select(SchemaColumn)
        .where(SchemaColumn.schema_id == schema_uuid)
        .order_by(SchemaColumn.ordinal_position)
    )
    columns = columns_result.scalars().all()
    
    # Get rule count
    rule_count_result = await db.execute(
        select(func.count(ValidationRule.id))
        .where(ValidationRule.schema_id == schema_uuid)
    )
    rule_count = rule_count_result.scalar()
    
    return SchemaDetailResponse(
        id=str(schema.id),
        name=schema.name,
        description=schema.description,
        version=schema.version,
        schema_type=schema.schema_type,
        schema_definition=schema.schema_definition,
        source_type=schema.source_type,
        source_config=schema.source_config,
        strict_mode=schema.strict_mode,
        allow_extra_fields=schema.allow_extra_fields,
        coerce_types=schema.coerce_types,
        is_active=schema.is_active,
        is_published=schema.is_published,
        owner=schema.owner,
        tags=schema.tags or [],
        labels=schema.labels or {},
        created_at=schema.created_at,
        updated_at=schema.updated_at,
        published_at=schema.published_at,
        columns=[
            ColumnResponse(
                id=str(c.id),
                schema_id=str(c.schema_id),
                name=c.name,
                description=c.description,
                data_type=c.data_type,
                nullable=c.nullable,
                required=c.required,
                unique=c.unique,
                primary_key=c.primary_key,
                min_length=c.min_length,
                max_length=c.max_length,
                min_value=c.min_value,
                max_value=c.max_value,
                pattern=c.pattern,
                allowed_values=c.allowed_values,
                default_value=c.default_value,
                ordinal_position=c.ordinal_position,
                created_at=c.created_at,
                updated_at=c.updated_at
            )
            for c in columns
        ],
        rule_count=rule_count
    )


@router.put("/{schema_id}", response_model=SchemaResponse)
async def update_schema(
    schema_id: str,
    schema_data: SchemaUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a schema."""
    try:
        schema_uuid = uuid.UUID(schema_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    result = await db.execute(
        select(DataSchema).where(DataSchema.id == schema_uuid)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    # Validate source type if provided
    if schema_data.source_type and schema_data.source_type not in VALIDATION_SOURCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid source type. Must be one of: {list(VALIDATION_SOURCE_TYPES.keys())}"
        )
    
    # Update fields
    update_data = schema_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(schema, field, value)
    
    await db.commit()
    await db.refresh(schema)
    
    return SchemaResponse(
        id=str(schema.id),
        name=schema.name,
        description=schema.description,
        version=schema.version,
        schema_type=schema.schema_type,
        schema_definition=schema.schema_definition,
        source_type=schema.source_type,
        source_config=schema.source_config,
        strict_mode=schema.strict_mode,
        allow_extra_fields=schema.allow_extra_fields,
        coerce_types=schema.coerce_types,
        is_active=schema.is_active,
        is_published=schema.is_published,
        owner=schema.owner,
        tags=schema.tags or [],
        labels=schema.labels or {},
        created_at=schema.created_at,
        updated_at=schema.updated_at,
        published_at=schema.published_at
    )


@router.delete("/{schema_id}", status_code=204)
async def delete_schema(
    schema_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a schema."""
    try:
        schema_uuid = uuid.UUID(schema_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    result = await db.execute(
        select(DataSchema).where(DataSchema.id == schema_uuid)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    await db.delete(schema)
    await db.commit()


@router.post("/{schema_id}/publish", response_model=SchemaResponse)
async def publish_schema(
    schema_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Publish a schema."""
    try:
        schema_uuid = uuid.UUID(schema_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    result = await db.execute(
        select(DataSchema).where(DataSchema.id == schema_uuid)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    schema.is_published = True
    schema.published_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(schema)
    
    return SchemaResponse(
        id=str(schema.id),
        name=schema.name,
        description=schema.description,
        version=schema.version,
        schema_type=schema.schema_type,
        schema_definition=schema.schema_definition,
        source_type=schema.source_type,
        source_config=schema.source_config,
        strict_mode=schema.strict_mode,
        allow_extra_fields=schema.allow_extra_fields,
        coerce_types=schema.coerce_types,
        is_active=schema.is_active,
        is_published=schema.is_published,
        owner=schema.owner,
        tags=schema.tags or [],
        labels=schema.labels or {},
        created_at=schema.created_at,
        updated_at=schema.updated_at,
        published_at=schema.published_at
    )


@router.post("/{schema_id}/validate", response_model=SchemaValidateResponse)
async def validate_data_against_schema(
    schema_id: str,
    request: SchemaValidateRequest,
    db: AsyncSession = Depends(get_db)
):
    """Validate data against a schema."""
    try:
        schema_uuid = uuid.UUID(schema_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    result = await db.execute(
        select(DataSchema).where(DataSchema.id == schema_uuid)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    # Get columns for validation
    columns_result = await db.execute(
        select(SchemaColumn).where(SchemaColumn.schema_id == schema_uuid)
    )
    columns = columns_result.scalars().all()
    
    errors = []
    warnings = []
    validated_fields = 0
    
    column_map = {c.name: c for c in columns}
    
    # Check for required fields
    for col in columns:
        if col.required and col.name not in request.data:
            errors.append({
                "field": col.name,
                "error": "required_field_missing",
                "message": f"Required field '{col.name}' is missing"
            })
    
    # Validate each field
    for field_name, value in request.data.items():
        validated_fields += 1
        
        if field_name not in column_map:
            if not schema.allow_extra_fields:
                if request.strict:
                    errors.append({
                        "field": field_name,
                        "error": "unknown_field",
                        "message": f"Unknown field '{field_name}'"
                    })
                else:
                    warnings.append({
                        "field": field_name,
                        "warning": "unknown_field",
                        "message": f"Unknown field '{field_name}'"
                    })
            continue
        
        col = column_map[field_name]
        
        # Check null constraint
        if value is None:
            if not col.nullable:
                errors.append({
                    "field": field_name,
                    "error": "null_not_allowed",
                    "message": f"Field '{field_name}' cannot be null"
                })
            continue
        
        # Type validation
        expected_type = DATA_TYPES.get(col.data_type, {}).get("python_type")
        
        # String validations
        if col.data_type == "string" and isinstance(value, str):
            if col.min_length and len(value) < col.min_length:
                errors.append({
                    "field": field_name,
                    "error": "min_length_violation",
                    "message": f"String length {len(value)} is less than minimum {col.min_length}"
                })
            if col.max_length and len(value) > col.max_length:
                errors.append({
                    "field": field_name,
                    "error": "max_length_violation",
                    "message": f"String length {len(value)} exceeds maximum {col.max_length}"
                })
            if col.pattern:
                import re
                if not re.match(col.pattern, value):
                    errors.append({
                        "field": field_name,
                        "error": "pattern_mismatch",
                        "message": f"Value does not match pattern '{col.pattern}'"
                    })
        
        # Numeric validations
        if col.data_type in ("integer", "float", "decimal"):
            try:
                num_value = float(value)
                if col.min_value is not None and num_value < col.min_value:
                    errors.append({
                        "field": field_name,
                        "error": "min_value_violation",
                        "message": f"Value {num_value} is less than minimum {col.min_value}"
                    })
                if col.max_value is not None and num_value > col.max_value:
                    errors.append({
                        "field": field_name,
                        "error": "max_value_violation",
                        "message": f"Value {num_value} exceeds maximum {col.max_value}"
                    })
            except (TypeError, ValueError):
                errors.append({
                    "field": field_name,
                    "error": "type_error",
                    "message": f"Value cannot be converted to {col.data_type}"
                })
        
        # Allowed values validation
        if col.allowed_values and value not in col.allowed_values:
            errors.append({
                "field": field_name,
                "error": "not_in_allowed_values",
                "message": f"Value '{value}' not in allowed values: {col.allowed_values}"
            })
    
    return SchemaValidateResponse(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        validated_fields=validated_fields,
        error_count=len(errors)
    )


# =============================================================================
# Column Endpoints
# =============================================================================

@router.post("/{schema_id}/columns", response_model=ColumnResponse, status_code=201)
async def add_column(
    schema_id: str,
    column_data: ColumnCreate,
    db: AsyncSession = Depends(get_db)
):
    """Add a column to a schema."""
    try:
        schema_uuid = uuid.UUID(schema_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid schema ID format")
    
    # Check schema exists
    result = await db.execute(
        select(DataSchema).where(DataSchema.id == schema_uuid)
    )
    schema = result.scalar_one_or_none()
    
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    
    # Check data type
    if column_data.data_type not in DATA_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid data type. Must be one of: {list(DATA_TYPES.keys())}"
        )
    
    # Check duplicate column name
    existing = await db.execute(
        select(SchemaColumn).where(
            and_(
                SchemaColumn.schema_id == schema_uuid,
                SchemaColumn.name == column_data.name
            )
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail=f"Column '{column_data.name}' already exists in schema"
        )
    
    column = SchemaColumn(
        schema_id=schema_uuid,
        name=column_data.name,
        description=column_data.description,
        data_type=column_data.data_type,
        nullable=column_data.nullable,
        required=column_data.required,
        unique=column_data.unique,
        primary_key=column_data.primary_key,
        min_length=column_data.min_length,
        max_length=column_data.max_length,
        min_value=column_data.min_value,
        max_value=column_data.max_value,
        pattern=column_data.pattern,
        allowed_values=column_data.allowed_values,
        default_value=column_data.default_value,
        nested_schema=column_data.nested_schema,
        ordinal_position=column_data.ordinal_position,
        metadata=column_data.metadata
    )
    
    db.add(column)
    await db.commit()
    await db.refresh(column)
    
    return ColumnResponse(
        id=str(column.id),
        schema_id=str(column.schema_id),
        name=column.name,
        description=column.description,
        data_type=column.data_type,
        nullable=column.nullable,
        required=column.required,
        unique=column.unique,
        primary_key=column.primary_key,
        min_length=column.min_length,
        max_length=column.max_length,
        min_value=column.min_value,
        max_value=column.max_value,
        pattern=column.pattern,
        allowed_values=column.allowed_values,
        default_value=column.default_value,
        ordinal_position=column.ordinal_position,
        created_at=column.created_at,
        updated_at=column.updated_at
    )


@router.put("/{schema_id}/columns/{column_id}", response_model=ColumnResponse)
async def update_column(
    schema_id: str,
    column_id: str,
    column_data: ColumnUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a column."""
    try:
        schema_uuid = uuid.UUID(schema_id)
        column_uuid = uuid.UUID(column_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID format")
    
    result = await db.execute(
        select(SchemaColumn).where(
            and_(
                SchemaColumn.id == column_uuid,
                SchemaColumn.schema_id == schema_uuid
            )
        )
    )
    column = result.scalar_one_or_none()
    
    if not column:
        raise HTTPException(status_code=404, detail="Column not found")
    
    # Validate data type if provided
    if column_data.data_type and column_data.data_type not in DATA_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid data type. Must be one of: {list(DATA_TYPES.keys())}"
        )
    
    update_data = column_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(column, field, value)
    
    await db.commit()
    await db.refresh(column)
    
    return ColumnResponse(
        id=str(column.id),
        schema_id=str(column.schema_id),
        name=column.name,
        description=column.description,
        data_type=column.data_type,
        nullable=column.nullable,
        required=column.required,
        unique=column.unique,
        primary_key=column.primary_key,
        min_length=column.min_length,
        max_length=column.max_length,
        min_value=column.min_value,
        max_value=column.max_value,
        pattern=column.pattern,
        allowed_values=column.allowed_values,
        default_value=column.default_value,
        ordinal_position=column.ordinal_position,
        created_at=column.created_at,
        updated_at=column.updated_at
    )


@router.delete("/{schema_id}/columns/{column_id}", status_code=204)
async def delete_column(
    schema_id: str,
    column_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a column from a schema."""
    try:
        schema_uuid = uuid.UUID(schema_id)
        column_uuid = uuid.UUID(column_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID format")
    
    result = await db.execute(
        select(SchemaColumn).where(
            and_(
                SchemaColumn.id == column_uuid,
                SchemaColumn.schema_id == schema_uuid
            )
        )
    )
    column = result.scalar_one_or_none()
    
    if not column:
        raise HTTPException(status_code=404, detail="Column not found")
    
    await db.delete(column)
    await db.commit()

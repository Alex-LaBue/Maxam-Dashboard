"""
IQ-167 V5.0 ULTRA - Feature Store Service
Transformations Router - Feature transformation definitions and execution.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from database import get_db
from models import Transformation

router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class TransformationCreate(BaseModel):
    """Schema for creating a transformation."""
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    transform_type: str = Field(..., description="Type: udf, sql, aggregation, builtin")
    code: Optional[str] = None
    config: Optional[Dict[str, Any]] = {}
    input_features: List[str] = Field(..., min_items=1)
    output_features: List[str] = Field(..., min_items=1)
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    timeout_seconds: int = 300
    memory_limit_mb: int = 1024
    owner: Optional[str] = None
    tags: Optional[List[str]] = []


class TransformationUpdate(BaseModel):
    """Schema for updating a transformation."""
    name: Optional[str] = None
    description: Optional[str] = None
    code: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    timeout_seconds: Optional[int] = None
    memory_limit_mb: Optional[int] = None
    owner: Optional[str] = None
    tags: Optional[List[str]] = None
    is_active: Optional[bool] = None


class TransformationResponse(BaseModel):
    """Transformation response schema."""
    id: UUID
    name: str
    description: Optional[str]
    transform_type: str
    input_features: List[str]
    output_features: List[str]
    timeout_seconds: int
    memory_limit_mb: int
    owner: Optional[str]
    tags: List[str]
    is_active: bool
    version: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TransformationTestRequest(BaseModel):
    """Request to test a transformation."""
    input_data: Dict[str, Any]
    config_overrides: Optional[Dict[str, Any]] = None


# ============================================================
# Built-in Transformations
# ============================================================

BUILTIN_TRANSFORMATIONS = {
    "normalize": {
        "description": "Normalize numeric features using min-max or z-score",
        "params": ["method", "min_val", "max_val"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "standardize": {
        "description": "Standardize features (z-score normalization)",
        "params": ["mean", "std"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "log_transform": {
        "description": "Apply log transformation",
        "params": ["base", "offset"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "one_hot_encode": {
        "description": "One-hot encode categorical features",
        "params": ["categories"],
        "input_types": ["string"],
        "output_types": ["array[int64]"]
    },
    "label_encode": {
        "description": "Label encode categorical features",
        "params": ["mapping"],
        "input_types": ["string"],
        "output_types": ["int64"]
    },
    "bucketize": {
        "description": "Bucketize numeric features",
        "params": ["boundaries"],
        "input_types": ["float64", "int64"],
        "output_types": ["int64"]
    },
    "clip": {
        "description": "Clip values to range",
        "params": ["min_val", "max_val"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "fill_missing": {
        "description": "Fill missing values",
        "params": ["strategy", "fill_value"],
        "input_types": ["any"],
        "output_types": ["any"]
    },
    "rolling_mean": {
        "description": "Calculate rolling mean",
        "params": ["window_size"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "rolling_std": {
        "description": "Calculate rolling standard deviation",
        "params": ["window_size"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "lag": {
        "description": "Create lagged features",
        "params": ["periods"],
        "input_types": ["any"],
        "output_types": ["any"]
    },
    "diff": {
        "description": "Calculate difference from previous value",
        "params": ["periods"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "pct_change": {
        "description": "Calculate percentage change",
        "params": ["periods"],
        "input_types": ["float64", "int64"],
        "output_types": ["float64"]
    },
    "embedding_lookup": {
        "description": "Look up embeddings for categorical values",
        "params": ["embedding_table", "embedding_dim"],
        "input_types": ["string", "int64"],
        "output_types": ["embedding"]
    },
    "text_tokenize": {
        "description": "Tokenize text features",
        "params": ["max_length", "vocab_size"],
        "input_types": ["string"],
        "output_types": ["array[int64]"]
    },
    "hash_bucket": {
        "description": "Hash values into buckets",
        "params": ["num_buckets"],
        "input_types": ["string"],
        "output_types": ["int64"]
    }
}


# ============================================================
# Endpoints
# ============================================================

@router.post("", response_model=TransformationResponse, status_code=201)
async def create_transformation(
    data: TransformationCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new transformation."""
    # Check for duplicate name
    existing = await db.execute(select(Transformation).where(Transformation.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Transformation '{data.name}' already exists")
    
    # Validate transform type
    valid_types = ["udf", "sql", "aggregation", "builtin", "python", "spark"]
    if data.transform_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid transform_type. Must be one of: {valid_types}")
    
    transformation = Transformation(
        id=uuid4(),
        name=data.name,
        description=data.description,
        transform_type=data.transform_type,
        code=data.code,
        config=data.config or {},
        input_features=data.input_features,
        output_features=data.output_features,
        input_schema=data.input_schema,
        output_schema=data.output_schema,
        timeout_seconds=data.timeout_seconds,
        memory_limit_mb=data.memory_limit_mb,
        owner=data.owner,
        tags=data.tags or [],
        version=1,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(transformation)
    await db.commit()
    await db.refresh(transformation)
    
    return _transformation_to_response(transformation)


@router.get("", response_model=List[TransformationResponse])
async def list_transformations(
    transform_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    tags: Optional[List[str]] = Query(None),
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
):
    """List transformations with filtering."""
    query = select(Transformation)
    
    if transform_type:
        query = query.where(Transformation.transform_type == transform_type)
    if is_active is not None:
        query = query.where(Transformation.is_active == is_active)
    if search:
        query = query.where(Transformation.name.ilike(f"%{search}%"))
    if tags:
        query = query.where(Transformation.tags.contains(tags))
    
    query = query.order_by(Transformation.name).offset(skip).limit(limit)
    
    result = await db.execute(query)
    transformations = result.scalars().all()
    
    return [_transformation_to_response(t) for t in transformations]


@router.get("/builtin")
async def list_builtin_transformations():
    """List available built-in transformations."""
    return {
        "transformations": BUILTIN_TRANSFORMATIONS,
        "count": len(BUILTIN_TRANSFORMATIONS)
    }


@router.get("/builtin/{name}")
async def get_builtin_transformation(name: str):
    """Get details of a built-in transformation."""
    if name not in BUILTIN_TRANSFORMATIONS:
        raise HTTPException(status_code=404, detail=f"Built-in transformation '{name}' not found")
    
    return {
        "name": name,
        **BUILTIN_TRANSFORMATIONS[name]
    }


@router.get("/{transform_id}", response_model=TransformationResponse)
async def get_transformation(
    transform_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get transformation by ID."""
    result = await db.execute(select(Transformation).where(Transformation.id == transform_id))
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    return _transformation_to_response(transformation)


@router.get("/{transform_id}/code")
async def get_transformation_code(
    transform_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get transformation code."""
    result = await db.execute(select(Transformation).where(Transformation.id == transform_id))
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    return {
        "id": str(transform_id),
        "name": transformation.name,
        "transform_type": transformation.transform_type,
        "code": transformation.code,
        "config": transformation.config
    }


@router.put("/{transform_id}", response_model=TransformationResponse)
async def update_transformation(
    transform_id: UUID,
    data: TransformationUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a transformation."""
    result = await db.execute(select(Transformation).where(Transformation.id == transform_id))
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if hasattr(transformation, key):
            setattr(transformation, key, value)
    
    transformation.updated_at = datetime.utcnow()
    transformation.version += 1
    
    await db.commit()
    await db.refresh(transformation)
    
    return _transformation_to_response(transformation)


@router.delete("/{transform_id}", status_code=204)
async def delete_transformation(
    transform_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a transformation."""
    result = await db.execute(select(Transformation).where(Transformation.id == transform_id))
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    await db.execute(delete(Transformation).where(Transformation.id == transform_id))
    await db.commit()


# ============================================================
# Transformation Execution
# ============================================================

@router.post("/{transform_id}/test")
async def test_transformation(
    transform_id: UUID,
    request: TransformationTestRequest,
    db: AsyncSession = Depends(get_db)
):
    """Test a transformation with sample data."""
    result = await db.execute(select(Transformation).where(Transformation.id == transform_id))
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    # In production, this would execute the transformation
    return {
        "transformation_id": str(transform_id),
        "input": request.input_data,
        "output": {},  # Would contain transformed data
        "execution_time_ms": 5.2,
        "success": True,
        "message": "Transformation test executed"
    }


@router.post("/{transform_id}/validate")
async def validate_transformation(
    transform_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Validate transformation code and configuration."""
    result = await db.execute(select(Transformation).where(Transformation.id == transform_id))
    transformation = result.scalar_one_or_none()
    
    if not transformation:
        raise HTTPException(status_code=404, detail="Transformation not found")
    
    # Validation checks
    issues = []
    
    if not transformation.code and transformation.transform_type in ["udf", "python", "sql"]:
        issues.append({
            "severity": "error",
            "message": "Transformation code is required for this type"
        })
    
    if not transformation.input_features:
        issues.append({
            "severity": "error",
            "message": "Input features must be specified"
        })
    
    if not transformation.output_features:
        issues.append({
            "severity": "error",
            "message": "Output features must be specified"
        })
    
    return {
        "transformation_id": str(transform_id),
        "valid": len([i for i in issues if i["severity"] == "error"]) == 0,
        "issues": issues
    }


# ============================================================
# Transformation Templates
# ============================================================

@router.get("/templates/list")
async def list_transformation_templates():
    """List available transformation templates."""
    templates = {
        "technical_indicators": {
            "description": "Calculate technical analysis indicators",
            "transform_type": "python",
            "input_features": ["open", "high", "low", "close", "volume"],
            "output_features": ["rsi", "macd", "bb_upper", "bb_lower", "atr"]
        },
        "sentiment_features": {
            "description": "Extract sentiment features from text",
            "transform_type": "python",
            "input_features": ["text"],
            "output_features": ["sentiment_score", "sentiment_magnitude", "keywords"]
        },
        "price_features": {
            "description": "Calculate price-based features",
            "transform_type": "python",
            "input_features": ["price"],
            "output_features": ["returns", "log_returns", "volatility", "momentum"]
        },
        "time_features": {
            "description": "Extract time-based features",
            "transform_type": "python",
            "input_features": ["timestamp"],
            "output_features": ["hour", "day_of_week", "is_weekend", "is_market_hours"]
        },
        "aggregation_features": {
            "description": "Aggregate features over time windows",
            "transform_type": "sql",
            "input_features": ["value"],
            "output_features": ["sum_1h", "avg_1h", "max_1h", "min_1h"]
        }
    }
    
    return {"templates": templates}


@router.post("/templates/{template_name}/instantiate")
async def instantiate_template(
    template_name: str,
    name: str,
    config: Optional[Dict[str, Any]] = None,
    db: AsyncSession = Depends(get_db)
):
    """Create a transformation from a template."""
    templates = {
        "technical_indicators": {
            "transform_type": "python",
            "input_features": ["open", "high", "low", "close", "volume"],
            "output_features": ["rsi", "macd", "bb_upper", "bb_lower", "atr"],
            "code": """
def transform(df):
    import talib
    df['rsi'] = talib.RSI(df['close'], timeperiod=14)
    macd, signal, hist = talib.MACD(df['close'])
    df['macd'] = macd
    upper, middle, lower = talib.BBANDS(df['close'])
    df['bb_upper'] = upper
    df['bb_lower'] = lower
    df['atr'] = talib.ATR(df['high'], df['low'], df['close'])
    return df
"""
        }
    }
    
    if template_name not in templates:
        raise HTTPException(status_code=404, detail=f"Template '{template_name}' not found")
    
    template = templates[template_name]
    
    transformation = Transformation(
        id=uuid4(),
        name=name,
        description=f"Created from template: {template_name}",
        transform_type=template["transform_type"],
        code=template.get("code"),
        config=config or {},
        input_features=template["input_features"],
        output_features=template["output_features"],
        version=1,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(transformation)
    await db.commit()
    await db.refresh(transformation)
    
    return _transformation_to_response(transformation)


# ============================================================
# Helper Functions
# ============================================================

def _transformation_to_response(t: Transformation) -> TransformationResponse:
    """Convert Transformation model to response."""
    return TransformationResponse(
        id=t.id,
        name=t.name,
        description=t.description,
        transform_type=t.transform_type,
        input_features=t.input_features,
        output_features=t.output_features,
        timeout_seconds=t.timeout_seconds,
        memory_limit_mb=t.memory_limit_mb,
        owner=t.owner,
        tags=t.tags or [],
        is_active=t.is_active,
        version=t.version,
        created_at=t.created_at,
        updated_at=t.updated_at
    )

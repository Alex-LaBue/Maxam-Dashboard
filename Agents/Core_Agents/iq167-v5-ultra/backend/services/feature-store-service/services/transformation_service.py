"""
IQ-167 V5.0 ULTRA - Feature Store Service
Transformation Service - Feature transformations and computations.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional, Any, Callable
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from models import Transformation
from config import settings

logger = logging.getLogger(__name__)


# ================================================================
# Built-in Transformation Functions
# ================================================================

def normalize_zscore(values: List[float], mean: float, std: float) -> List[float]:
    """Z-score normalization."""
    if std == 0:
        return [0.0] * len(values)
    return [(v - mean) / std for v in values]


def normalize_minmax(values: List[float], min_val: float, max_val: float) -> List[float]:
    """Min-max normalization to [0, 1]."""
    range_val = max_val - min_val
    if range_val == 0:
        return [0.5] * len(values)
    return [(v - min_val) / range_val for v in values]


def log_transform(values: List[float], offset: float = 1.0) -> List[float]:
    """Log transformation with offset."""
    import math
    return [math.log(v + offset) for v in values]


def bucket_transform(value: float, boundaries: List[float]) -> int:
    """Bucket a value into discrete bins."""
    for i, boundary in enumerate(boundaries):
        if value < boundary:
            return i
    return len(boundaries)


def one_hot_encode(value: str, categories: List[str]) -> List[int]:
    """One-hot encode a categorical value."""
    return [1 if cat == value else 0 for cat in categories]


def lag_feature(values: List[float], lag: int) -> List[Optional[float]]:
    """Create lagged features."""
    return [None] * lag + values[:-lag] if lag < len(values) else [None] * len(values)


def rolling_mean(values: List[float], window: int) -> List[Optional[float]]:
    """Calculate rolling mean."""
    result = []
    for i in range(len(values)):
        if i < window - 1:
            result.append(None)
        else:
            result.append(sum(values[i - window + 1:i + 1]) / window)
    return result


def rolling_std(values: List[float], window: int) -> List[Optional[float]]:
    """Calculate rolling standard deviation."""
    import math
    result = []
    for i in range(len(values)):
        if i < window - 1:
            result.append(None)
        else:
            window_values = values[i - window + 1:i + 1]
            mean = sum(window_values) / window
            variance = sum((v - mean) ** 2 for v in window_values) / window
            result.append(math.sqrt(variance))
    return result


# ================================================================
# Transformation Registry
# ================================================================

BUILTIN_TRANSFORMATIONS = {
    "normalize_zscore": {
        "function": "normalize_zscore",
        "description": "Z-score normalization (mean=0, std=1)",
        "params": ["mean", "std"],
        "input_type": "float64",
        "output_type": "float64"
    },
    "normalize_minmax": {
        "function": "normalize_minmax",
        "description": "Min-max normalization to [0, 1]",
        "params": ["min_val", "max_val"],
        "input_type": "float64",
        "output_type": "float64"
    },
    "log_transform": {
        "function": "log_transform",
        "description": "Logarithmic transformation",
        "params": ["offset"],
        "input_type": "float64",
        "output_type": "float64"
    },
    "bucketize": {
        "function": "bucket_transform",
        "description": "Bucket continuous values into discrete bins",
        "params": ["boundaries"],
        "input_type": "float64",
        "output_type": "int64"
    },
    "one_hot": {
        "function": "one_hot_encode",
        "description": "One-hot encoding for categorical features",
        "params": ["categories"],
        "input_type": "string",
        "output_type": "array[int64]"
    },
    "lag": {
        "function": "lag_feature",
        "description": "Create lagged feature",
        "params": ["lag"],
        "input_type": "float64",
        "output_type": "float64"
    },
    "rolling_mean": {
        "function": "rolling_mean",
        "description": "Rolling window mean",
        "params": ["window"],
        "input_type": "float64",
        "output_type": "float64"
    },
    "rolling_std": {
        "function": "rolling_std",
        "description": "Rolling window standard deviation",
        "params": ["window"],
        "input_type": "float64",
        "output_type": "float64"
    }
}


class TransformationService:
    """Service for managing and applying feature transformations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self._builtin = BUILTIN_TRANSFORMATIONS
    
    # ================================================================
    # CRUD Operations
    # ================================================================
    
    async def create_transformation(
        self,
        name: str,
        transform_type: str,
        input_features: List[str],
        output_features: List[str],
        code: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        tags: Optional[List[str]] = None
    ) -> Transformation:
        """Create a new transformation."""
        # Check for duplicate name
        existing = await self.db.execute(
            select(Transformation).where(Transformation.name == name)
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"Transformation '{name}' already exists")
        
        transformation = Transformation(
            id=uuid4(),
            name=name,
            description=description,
            transform_type=transform_type,
            code=code,
            config=config or {},
            input_features=input_features,
            output_features=output_features,
            owner=owner,
            tags=tags or [],
            timeout_seconds=settings.TRANSFORMATION_TIMEOUT_SECONDS,
            memory_limit_mb=settings.TRANSFORMATION_MEMORY_LIMIT_MB,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.db.add(transformation)
        await self.db.commit()
        await self.db.refresh(transformation)
        
        return transformation
    
    async def get_transformation(self, transformation_id: UUID) -> Optional[Transformation]:
        """Get transformation by ID."""
        result = await self.db.execute(
            select(Transformation).where(Transformation.id == transformation_id)
        )
        return result.scalar_one_or_none()
    
    async def get_transformation_by_name(self, name: str) -> Optional[Transformation]:
        """Get transformation by name."""
        result = await self.db.execute(
            select(Transformation).where(Transformation.name == name)
        )
        return result.scalar_one_or_none()
    
    async def list_transformations(
        self,
        transform_type: Optional[str] = None,
        tags: Optional[List[str]] = None,
        is_active: Optional[bool] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Transformation]:
        """List transformations with filters."""
        query = select(Transformation)
        
        if transform_type:
            query = query.where(Transformation.transform_type == transform_type)
        if is_active is not None:
            query = query.where(Transformation.is_active == is_active)
        if tags:
            query = query.where(Transformation.tags.contains(tags))
        
        query = query.order_by(Transformation.name)
        query = query.offset(offset).limit(limit)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def update_transformation(
        self,
        transformation_id: UUID,
        updates: Dict[str, Any]
    ) -> Transformation:
        """Update a transformation."""
        transformation = await self.get_transformation(transformation_id)
        if not transformation:
            raise ValueError(f"Transformation {transformation_id} not found")
        
        for key, value in updates.items():
            if hasattr(transformation, key):
                setattr(transformation, key, value)
        
        transformation.updated_at = datetime.utcnow()
        transformation.version += 1
        
        await self.db.commit()
        await self.db.refresh(transformation)
        
        return transformation
    
    async def delete_transformation(self, transformation_id: UUID) -> bool:
        """Delete a transformation."""
        result = await self.db.execute(
            delete(Transformation).where(Transformation.id == transformation_id)
        )
        await self.db.commit()
        return result.rowcount > 0
    
    # ================================================================
    # Built-in Transformations
    # ================================================================
    
    def get_builtin_transformations(self) -> Dict[str, Dict[str, Any]]:
        """Get list of built-in transformations."""
        return self._builtin
    
    def get_builtin_transformation(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a specific built-in transformation."""
        return self._builtin.get(name)
    
    # ================================================================
    # Transformation Execution
    # ================================================================
    
    async def apply_transformation(
        self,
        transformation_id: UUID,
        data: Dict[str, List[Any]]
    ) -> Dict[str, List[Any]]:
        """Apply a transformation to input data."""
        transformation = await self.get_transformation(transformation_id)
        if not transformation:
            raise ValueError(f"Transformation {transformation_id} not found")
        
        # Validate input features are present
        for feature in transformation.input_features:
            if feature not in data:
                raise ValueError(f"Missing input feature: {feature}")
        
        # Apply based on type
        if transformation.transform_type == "builtin":
            return self._apply_builtin(transformation, data)
        elif transformation.transform_type == "sql":
            return await self._apply_sql(transformation, data)
        elif transformation.transform_type == "udf":
            return self._apply_udf(transformation, data)
        else:
            raise ValueError(f"Unknown transformation type: {transformation.transform_type}")
    
    def _apply_builtin(
        self,
        transformation: Transformation,
        data: Dict[str, List[Any]]
    ) -> Dict[str, List[Any]]:
        """Apply a built-in transformation."""
        config = transformation.config or {}
        builtin_name = config.get("builtin_name", transformation.name)
        
        if builtin_name not in self._builtin:
            raise ValueError(f"Unknown built-in transformation: {builtin_name}")
        
        result = {}
        
        # Get input values
        input_feature = transformation.input_features[0]
        values = data[input_feature]
        
        # Apply transformation based on type
        if builtin_name == "normalize_zscore":
            result[transformation.output_features[0]] = normalize_zscore(
                values,
                config.get("mean", 0),
                config.get("std", 1)
            )
        elif builtin_name == "normalize_minmax":
            result[transformation.output_features[0]] = normalize_minmax(
                values,
                config.get("min_val", 0),
                config.get("max_val", 1)
            )
        elif builtin_name == "log_transform":
            result[transformation.output_features[0]] = log_transform(
                values,
                config.get("offset", 1.0)
            )
        elif builtin_name == "rolling_mean":
            result[transformation.output_features[0]] = rolling_mean(
                values,
                config.get("window", 7)
            )
        elif builtin_name == "rolling_std":
            result[transformation.output_features[0]] = rolling_std(
                values,
                config.get("window", 7)
            )
        elif builtin_name == "lag":
            result[transformation.output_features[0]] = lag_feature(
                values,
                config.get("lag", 1)
            )
        else:
            # Pass through for unsupported
            result[transformation.output_features[0]] = values
        
        return result
    
    async def _apply_sql(
        self,
        transformation: Transformation,
        data: Dict[str, List[Any]]
    ) -> Dict[str, List[Any]]:
        """Apply a SQL-based transformation."""
        # In production, this would execute SQL against the data warehouse
        logger.info(f"Applying SQL transformation: {transformation.name}")
        return {f: [] for f in transformation.output_features}
    
    def _apply_udf(
        self,
        transformation: Transformation,
        data: Dict[str, List[Any]]
    ) -> Dict[str, List[Any]]:
        """Apply a user-defined function transformation."""
        if not transformation.code:
            raise ValueError("UDF transformation requires code")
        
        # In production, this would execute the code in a sandbox
        # For security, we just return a placeholder
        logger.info(f"Applying UDF transformation: {transformation.name}")
        return {f: [] for f in transformation.output_features}
    
    # ================================================================
    # Batch Transformations
    # ================================================================
    
    async def apply_transformation_chain(
        self,
        transformation_ids: List[UUID],
        data: Dict[str, List[Any]]
    ) -> Dict[str, List[Any]]:
        """Apply a chain of transformations in sequence."""
        current_data = data.copy()
        
        for t_id in transformation_ids:
            result = await self.apply_transformation(t_id, current_data)
            current_data.update(result)
        
        return current_data
    
    # ================================================================
    # Validation
    # ================================================================
    
    async def validate_transformation(
        self,
        transformation_id: UUID,
        sample_data: Optional[Dict[str, List[Any]]] = None
    ) -> Dict[str, Any]:
        """Validate a transformation definition."""
        transformation = await self.get_transformation(transformation_id)
        if not transformation:
            return {"valid": False, "error": "Transformation not found"}
        
        issues = []
        
        # Check input/output features
        if not transformation.input_features:
            issues.append("No input features defined")
        if not transformation.output_features:
            issues.append("No output features defined")
        
        # Check code for UDF
        if transformation.transform_type == "udf" and not transformation.code:
            issues.append("UDF transformation requires code")
        
        # Check builtin exists
        if transformation.transform_type == "builtin":
            builtin_name = transformation.config.get("builtin_name", transformation.name)
            if builtin_name not in self._builtin:
                issues.append(f"Unknown built-in: {builtin_name}")
        
        # Test with sample data if provided
        if sample_data and not issues:
            try:
                await self.apply_transformation(transformation_id, sample_data)
            except Exception as e:
                issues.append(f"Execution failed: {str(e)}")
        
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "transformation_id": str(transformation_id),
            "name": transformation.name
        }

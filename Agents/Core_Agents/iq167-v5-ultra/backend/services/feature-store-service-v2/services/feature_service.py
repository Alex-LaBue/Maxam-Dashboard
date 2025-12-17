"""
IQ-167 V5.0 ULTRA - Feature Store Service - Feature Service

Business logic for feature operations including validation, transformation, and versioning.
"""

import uuid
import json
import hashlib
from datetime import datetime
from typing import List, Optional, Dict, Any, Tuple
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from models import Feature, FeatureGroup, Transformation
from config import (
    get_settings,
    FEATURE_VALUE_TYPES,
    TRANSFORMATION_TYPES,
    AGGREGATION_TYPES,
    TIME_WINDOWS
)

settings = get_settings()


@dataclass
class ValidationResult:
    """Result of feature validation."""
    is_valid: bool
    errors: List[str]
    warnings: List[str]


@dataclass
class TransformationResult:
    """Result of applying a transformation."""
    values: List[Any]
    success_count: int
    error_count: int
    errors: List[str]


class FeatureService:
    """Service for feature business logic."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def validate_feature_definition(
        self,
        name: str,
        value_type: str,
        feature_group_id: str,
        source_column: Optional[str] = None,
        expression: Optional[str] = None,
        transformation_id: Optional[str] = None,
        aggregation_type: Optional[str] = None,
        aggregation_window: Optional[str] = None,
        validation_rules: Optional[Dict[str, Any]] = None
    ) -> ValidationResult:
        """
        Validate a feature definition before creation.
        
        Checks:
        - Value type validity
        - Name uniqueness within group
        - Source column or expression required
        - Transformation existence
        - Aggregation configuration
        - Validation rules syntax
        """
        errors = []
        warnings = []
        
        # Validate value type
        if value_type not in FEATURE_VALUE_TYPES:
            errors.append(f"Invalid value type: {value_type}. Must be one of: {list(FEATURE_VALUE_TYPES.keys())}")
        
        # Validate feature group
        try:
            fg_uuid = uuid.UUID(feature_group_id)
        except ValueError:
            errors.append("Invalid feature group ID format")
            return ValidationResult(is_valid=False, errors=errors, warnings=warnings)
        
        result = await self.db.execute(
            select(FeatureGroup).where(FeatureGroup.id == fg_uuid)
        )
        feature_group = result.scalar_one_or_none()
        
        if not feature_group:
            errors.append("Feature group not found")
            return ValidationResult(is_valid=False, errors=errors, warnings=warnings)
        
        # Check name uniqueness
        result = await self.db.execute(
            select(Feature).where(
                and_(Feature.feature_group_id == fg_uuid, Feature.name == name)
            )
        )
        if result.scalar_one_or_none():
            errors.append(f"Feature with name '{name}' already exists in this group")
        
        # Check source column or expression
        if not source_column and not expression:
            warnings.append("Neither source_column nor expression specified - feature may need manual configuration")
        
        # Validate transformation
        if transformation_id:
            try:
                t_uuid = uuid.UUID(transformation_id)
                result = await self.db.execute(
                    select(Transformation).where(Transformation.id == t_uuid)
                )
                transformation = result.scalar_one_or_none()
                if not transformation:
                    errors.append("Transformation not found")
                elif transformation.input_types and value_type not in transformation.input_types:
                    warnings.append(f"Value type {value_type} may not be compatible with transformation input types")
            except ValueError:
                errors.append("Invalid transformation ID format")
        
        # Validate aggregation
        if aggregation_type:
            if aggregation_type not in AGGREGATION_TYPES:
                errors.append(f"Invalid aggregation type: {aggregation_type}")
            if not aggregation_window:
                errors.append("Aggregation window required when aggregation type is specified")
        
        if aggregation_window and aggregation_window not in TIME_WINDOWS:
            errors.append(f"Invalid aggregation window: {aggregation_window}")
        
        # Validate validation rules
        if validation_rules:
            valid_rule_types = ["min", "max", "regex", "enum", "not_null", "unique"]
            for rule_type in validation_rules.keys():
                if rule_type not in valid_rule_types:
                    warnings.append(f"Unknown validation rule type: {rule_type}")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings
        )
    
    async def apply_transformation(
        self,
        transformation_id: str,
        values: List[Any],
        params: Optional[Dict[str, Any]] = None
    ) -> TransformationResult:
        """
        Apply a transformation to a list of values.
        """
        try:
            t_uuid = uuid.UUID(transformation_id)
        except ValueError:
            return TransformationResult(
                values=[],
                success_count=0,
                error_count=len(values),
                errors=["Invalid transformation ID format"]
            )
        
        result = await self.db.execute(
            select(Transformation).where(Transformation.id == t_uuid)
        )
        transformation = result.scalar_one_or_none()
        
        if not transformation:
            return TransformationResult(
                values=[],
                success_count=0,
                error_count=len(values),
                errors=["Transformation not found"]
            )
        
        # Merge parameters
        all_params = {**transformation.parameters, **transformation.fitted_params}
        if params:
            all_params.update(params)
        
        # Apply transformation
        transformed = []
        errors = []
        success_count = 0
        error_count = 0
        
        t_type = transformation.transformation_type
        
        for i, value in enumerate(values):
            try:
                result = self._apply_single_transform(value, t_type, all_params)
                transformed.append(result)
                success_count += 1
            except Exception as e:
                transformed.append(None)
                errors.append(f"Error at index {i}: {str(e)}")
                error_count += 1
        
        return TransformationResult(
            values=transformed,
            success_count=success_count,
            error_count=error_count,
            errors=errors
        )
    
    def _apply_single_transform(
        self,
        value: Any,
        transform_type: str,
        params: Dict[str, Any]
    ) -> Any:
        """Apply a single transformation to a value."""
        if value is None:
            return None
        
        import math
        
        if transform_type == "identity":
            return value
        
        elif transform_type == "standardize":
            mean = params.get("mean", 0)
            std = params.get("std", 1)
            return (float(value) - mean) / std if std != 0 else 0
        
        elif transform_type == "normalize":
            min_val = params.get("min", 0)
            max_val = params.get("max", 1)
            range_val = max_val - min_val
            return (float(value) - min_val) / range_val if range_val != 0 else 0
        
        elif transform_type == "log":
            offset = params.get("offset", 1)
            return math.log(float(value) + offset)
        
        elif transform_type == "log1p":
            return math.log1p(float(value))
        
        elif transform_type == "sqrt":
            return math.sqrt(max(0, float(value)))
        
        elif transform_type == "power":
            exponent = params.get("exponent", 2)
            return float(value) ** exponent
        
        elif transform_type == "clip":
            min_val = params.get("min", float("-inf"))
            max_val = params.get("max", float("inf"))
            return max(min_val, min(max_val, float(value)))
        
        elif transform_type == "bucket":
            boundaries = params.get("boundaries", [])
            labels = params.get("labels", None)
            
            val = float(value)
            bucket_idx = 0
            for i, boundary in enumerate(boundaries):
                if val >= boundary:
                    bucket_idx = i + 1
            
            if labels and bucket_idx < len(labels):
                return labels[bucket_idx]
            return bucket_idx
        
        elif transform_type == "onehot":
            categories = params.get("categories", [])
            str_val = str(value)
            return [1 if cat == str_val else 0 for cat in categories]
        
        elif transform_type == "hash":
            num_buckets = params.get("num_buckets", 1000)
            str_val = str(value)
            hash_val = int(hashlib.md5(str_val.encode()).hexdigest(), 16)
            return hash_val % num_buckets
        
        else:
            return value
    
    def validate_feature_value(
        self,
        value: Any,
        value_type: str,
        validation_rules: Optional[Dict[str, Any]] = None
    ) -> Tuple[bool, List[str]]:
        """
        Validate a feature value against its type and rules.
        """
        errors = []
        
        # Type validation
        type_info = FEATURE_VALUE_TYPES.get(value_type)
        if not type_info:
            errors.append(f"Unknown value type: {value_type}")
            return False, errors
        
        if value is None:
            if validation_rules and validation_rules.get("not_null"):
                errors.append("Value cannot be null")
            return len(errors) == 0, errors
        
        # Type coercion check
        try:
            if value_type in ("int32", "int64"):
                int(value)
            elif value_type in ("float32", "float64"):
                float(value)
            elif value_type == "bool":
                if not isinstance(value, bool):
                    bool(value)
            elif value_type == "string":
                str(value)
        except (ValueError, TypeError) as e:
            errors.append(f"Cannot convert value to {value_type}: {e}")
        
        # Validation rules
        if validation_rules:
            if "min" in validation_rules:
                try:
                    if float(value) < validation_rules["min"]:
                        errors.append(f"Value {value} is below minimum {validation_rules['min']}")
                except (ValueError, TypeError):
                    pass
            
            if "max" in validation_rules:
                try:
                    if float(value) > validation_rules["max"]:
                        errors.append(f"Value {value} is above maximum {validation_rules['max']}")
                except (ValueError, TypeError):
                    pass
            
            if "regex" in validation_rules:
                import re
                pattern = validation_rules["regex"]
                if not re.match(pattern, str(value)):
                    errors.append(f"Value does not match pattern {pattern}")
            
            if "enum" in validation_rules:
                allowed = validation_rules["enum"]
                if value not in allowed:
                    errors.append(f"Value not in allowed set: {allowed}")
        
        return len(errors) == 0, errors
    
    async def create_feature_version(
        self,
        feature_id: str,
        changes: Dict[str, Any]
    ) -> Optional[Feature]:
        """
        Create a new version of a feature.
        
        Archives the current version and creates a new one with changes.
        """
        try:
            f_uuid = uuid.UUID(feature_id)
        except ValueError:
            return None
        
        result = await self.db.execute(
            select(Feature).where(Feature.id == f_uuid)
        )
        current_feature = result.scalar_one_or_none()
        
        if not current_feature:
            return None
        
        # Mark current version as not current
        current_feature.is_current = False
        
        # Create new version
        new_feature = Feature(
            feature_group_id=current_feature.feature_group_id,
            name=current_feature.name,
            description=changes.get("description", current_feature.description),
            value_type=current_feature.value_type,  # Type cannot change
            default_value=changes.get("default_value", current_feature.default_value),
            source_column=changes.get("source_column", current_feature.source_column),
            expression=changes.get("expression", current_feature.expression),
            transformation_id=current_feature.transformation_id,
            transformation_params=changes.get("transformation_params", current_feature.transformation_params),
            aggregation_type=changes.get("aggregation_type", current_feature.aggregation_type),
            aggregation_window=changes.get("aggregation_window", current_feature.aggregation_window),
            validation_rules=changes.get("validation_rules", current_feature.validation_rules),
            is_nullable=changes.get("is_nullable", current_feature.is_nullable),
            enable_statistics=current_feature.enable_statistics,
            drift_detection_enabled=current_feature.drift_detection_enabled,
            drift_threshold=current_feature.drift_threshold,
            drift_method=current_feature.drift_method,
            version=current_feature.version + 1,
            is_current=True,
            tags=current_feature.tags,
            labels=current_feature.labels,
            metadata={
                **current_feature.metadata,
                "previous_version_id": str(current_feature.id),
                "version_created_at": datetime.utcnow().isoformat()
            }
        )
        
        self.db.add(new_feature)
        await self.db.commit()
        await self.db.refresh(new_feature)
        
        return new_feature
    
    def compute_feature_hash(self, feature: Feature) -> str:
        """Compute a hash of feature definition for change detection."""
        definition = {
            "name": feature.name,
            "value_type": feature.value_type,
            "source_column": feature.source_column,
            "expression": feature.expression,
            "transformation_id": str(feature.transformation_id) if feature.transformation_id else None,
            "transformation_params": feature.transformation_params,
            "aggregation_type": feature.aggregation_type,
            "aggregation_window": feature.aggregation_window,
            "validation_rules": feature.validation_rules
        }
        
        json_str = json.dumps(definition, sort_keys=True)
        return hashlib.sha256(json_str.encode()).hexdigest()[:16]

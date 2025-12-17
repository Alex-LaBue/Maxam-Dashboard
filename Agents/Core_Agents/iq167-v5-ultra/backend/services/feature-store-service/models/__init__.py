"""
IQ-167 V5.0 ULTRA - Feature Store Service
SQLAlchemy models for feature store entities.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import uuid4

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text,
    ForeignKey, Index, UniqueConstraint, JSON, Enum, BigInteger,
    LargeBinary, Table
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB
from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy.sql import func

from database import Base


# ============================================================
# Feature Definition Models
# ============================================================

class Feature(Base):
    """Individual feature definition."""
    __tablename__ = "features"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Feature type and configuration
    dtype: Mapped[str] = mapped_column(String(50), nullable=False)  # int64, float64, string, etc.
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)  # asset, user, protocol
    
    # Owner and source
    owner: Mapped[Optional[str]] = mapped_column(String(100))
    agent_type: Mapped[Optional[str]] = mapped_column(String(50))  # sentiment, technical, etc.
    source: Mapped[Optional[str]] = mapped_column(String(256))  # Data source
    
    # Value constraints
    default_value: Mapped[Optional[str]] = mapped_column(Text)  # JSON encoded
    min_value: Mapped[Optional[float]] = mapped_column(Float)
    max_value: Mapped[Optional[float]] = mapped_column(Float)
    allowed_values: Mapped[Optional[List]] = mapped_column(ARRAY(String))
    
    # Metadata
    tags: Mapped[Optional[List]] = mapped_column(ARRAY(String), default=[])
    labels: Mapped[Optional[Dict]] = mapped_column(JSONB, default={})
    documentation_url: Mapped[Optional[str]] = mapped_column(String(512))
    
    # Statistics
    null_percentage: Mapped[Optional[float]] = mapped_column(Float)
    cardinality: Mapped[Optional[int]] = mapped_column(BigInteger)
    mean_value: Mapped[Optional[float]] = mapped_column(Float)
    std_value: Mapped[Optional[float]] = mapped_column(Float)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_deprecated: Mapped[bool] = mapped_column(Boolean, default=False)
    deprecation_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
    replacement_feature_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True))
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    versions = relationship("FeatureVersion", back_populates="feature", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_features_agent_type", "agent_type"),
        Index("ix_features_entity_type", "entity_type"),
        Index("ix_features_tags", "tags", postgresql_using="gin"),
    )


class FeatureVersion(Base):
    """Feature version for tracking changes."""
    __tablename__ = "feature_versions"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    feature_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("features.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    
    # Version metadata
    description: Mapped[Optional[str]] = mapped_column(Text)
    changelog: Mapped[Optional[str]] = mapped_column(Text)
    
    # Schema at this version
    dtype: Mapped[str] = mapped_column(String(50), nullable=False)
    schema_definition: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Transformation at this version
    transformation_code: Mapped[Optional[str]] = mapped_column(Text)
    transformation_config: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Status
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    feature = relationship("Feature", back_populates="versions")
    
    __table_args__ = (
        UniqueConstraint("feature_id", "version", name="uq_feature_version"),
        Index("ix_feature_versions_feature_id", "feature_id"),
    )


# ============================================================
# Feature Set Models
# ============================================================

# Association table for feature set to feature many-to-many
feature_set_features = Table(
    "feature_set_features",
    Base.metadata,
    Column("feature_set_id", UUID(as_uuid=True), ForeignKey("feature_sets.id"), primary_key=True),
    Column("feature_id", UUID(as_uuid=True), ForeignKey("features.id"), primary_key=True),
    Column("position", Integer, default=0),
    Column("added_at", DateTime, default=datetime.utcnow)
)


class FeatureSet(Base):
    """Collection of features for a specific use case."""
    __tablename__ = "feature_sets"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Configuration
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    agent_type: Mapped[Optional[str]] = mapped_column(String(50))
    
    # Schema
    schema_definition: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Serving configuration
    online_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    offline_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    ttl_seconds: Mapped[Optional[int]] = mapped_column(Integer)
    
    # Metadata
    owner: Mapped[Optional[str]] = mapped_column(String(100))
    tags: Mapped[Optional[List]] = mapped_column(ARRAY(String), default=[])
    labels: Mapped[Optional[Dict]] = mapped_column(JSONB, default={})
    
    # Statistics
    feature_count: Mapped[int] = mapped_column(Integer, default=0)
    total_rows: Mapped[Optional[int]] = mapped_column(BigInteger)
    last_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    features = relationship("Feature", secondary=feature_set_features)
    views = relationship("FeatureView", back_populates="feature_set", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_feature_sets_agent_type", "agent_type"),
        Index("ix_feature_sets_entity_type", "entity_type"),
    )


# ============================================================
# Feature View Models
# ============================================================

class FeatureView(Base):
    """Feature view with transformations and serving configuration."""
    __tablename__ = "feature_views"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Source feature set
    feature_set_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("feature_sets.id"), nullable=False)
    
    # View configuration
    entity_columns: Mapped[List] = mapped_column(ARRAY(String), nullable=False)
    timestamp_column: Mapped[Optional[str]] = mapped_column(String(100))
    
    # Feature selection and transformation
    selected_features: Mapped[Optional[List]] = mapped_column(ARRAY(String))  # None = all
    transformations: Mapped[Optional[List]] = mapped_column(JSONB)  # List of transformation configs
    
    # Serving configuration
    online_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    offline_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    batch_source_config: Mapped[Optional[Dict]] = mapped_column(JSONB)
    stream_source_config: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Materialization
    materialize_online: Mapped[bool] = mapped_column(Boolean, default=True)
    materialization_interval_seconds: Mapped[Optional[int]] = mapped_column(Integer)
    last_materialized_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    
    # Metadata
    owner: Mapped[Optional[str]] = mapped_column(String(100))
    tags: Mapped[Optional[List]] = mapped_column(ARRAY(String), default=[])
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    feature_set = relationship("FeatureSet", back_populates="views")
    
    __table_args__ = (
        Index("ix_feature_views_feature_set_id", "feature_set_id"),
    )


# ============================================================
# Transformation Models
# ============================================================

class Transformation(Base):
    """Reusable feature transformation definition."""
    __tablename__ = "transformations"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Transformation type
    transform_type: Mapped[str] = mapped_column(String(50), nullable=False)  # udf, sql, aggregation, etc.
    
    # Implementation
    code: Mapped[Optional[str]] = mapped_column(Text)  # Python/SQL code
    config: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Input/Output schema
    input_features: Mapped[List] = mapped_column(ARRAY(String), nullable=False)
    output_features: Mapped[List] = mapped_column(ARRAY(String), nullable=False)
    input_schema: Mapped[Optional[Dict]] = mapped_column(JSONB)
    output_schema: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Execution settings
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=300)
    memory_limit_mb: Mapped[int] = mapped_column(Integer, default=1024)
    
    # Metadata
    owner: Mapped[Optional[str]] = mapped_column(String(100))
    tags: Mapped[Optional[List]] = mapped_column(ARRAY(String), default=[])
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("ix_transformations_type", "transform_type"),
    )


# ============================================================
# Materialization Models
# ============================================================

class MaterializationJob(Base):
    """Feature materialization job."""
    __tablename__ = "materialization_jobs"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Target
    feature_view_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("feature_views.id"), nullable=False)
    target_store: Mapped[str] = mapped_column(String(20), nullable=False)  # online, offline, both
    
    # Time range
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, running, completed, failed
    progress_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    
    # Metrics
    rows_processed: Mapped[int] = mapped_column(BigInteger, default=0)
    rows_written: Mapped[int] = mapped_column(BigInteger, default=0)
    bytes_written: Mapped[int] = mapped_column(BigInteger, default=0)
    
    # Execution details
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    
    # Configuration
    config: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("ix_materialization_jobs_feature_view_id", "feature_view_id"),
        Index("ix_materialization_jobs_status", "status"),
    )


# ============================================================
# Online Store Models
# ============================================================

class OnlineStoreEntry(Base):
    """Online store entry for quick lookups."""
    __tablename__ = "online_store"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Entity identification
    feature_view_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    entity_key: Mapped[str] = mapped_column(String(512), nullable=False)  # Composite key
    
    # Feature values
    feature_values: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)  # Serialized
    event_timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    
    __table_args__ = (
        UniqueConstraint("feature_view_id", "entity_key", name="uq_online_store_entity"),
        Index("ix_online_store_feature_view_entity", "feature_view_id", "entity_key"),
        Index("ix_online_store_expires", "expires_at"),
    )


# ============================================================
# Lineage Models
# ============================================================

class FeatureLineage(Base):
    """Feature lineage and dependency tracking."""
    __tablename__ = "feature_lineage"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Source and target
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)  # feature, data_source, transformation
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    source_name: Mapped[str] = mapped_column(String(256), nullable=False)
    
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_id: Mapped[str] = mapped_column(String(256), nullable=False)
    target_name: Mapped[str] = mapped_column(String(256), nullable=False)
    
    # Relationship
    relationship_type: Mapped[str] = mapped_column(String(50), nullable=False)  # derived_from, transforms, depends_on
    transformation_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("transformations.id"))
    
    # Metadata
    description: Mapped[Optional[str]] = mapped_column(Text)
    metadata: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("ix_lineage_source", "source_type", "source_id"),
        Index("ix_lineage_target", "target_type", "target_id"),
    )


# ============================================================
# Statistics Models
# ============================================================

class FeatureStatistics(Base):
    """Feature statistics snapshot."""
    __tablename__ = "feature_statistics"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    feature_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("features.id"), nullable=False)
    
    # Time window
    window_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    
    # Basic statistics
    count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    null_count: Mapped[int] = mapped_column(BigInteger, default=0)
    unique_count: Mapped[Optional[int]] = mapped_column(BigInteger)
    
    # Numeric statistics
    mean: Mapped[Optional[float]] = mapped_column(Float)
    std: Mapped[Optional[float]] = mapped_column(Float)
    min_value: Mapped[Optional[float]] = mapped_column(Float)
    max_value: Mapped[Optional[float]] = mapped_column(Float)
    percentile_25: Mapped[Optional[float]] = mapped_column(Float)
    percentile_50: Mapped[Optional[float]] = mapped_column(Float)
    percentile_75: Mapped[Optional[float]] = mapped_column(Float)
    percentile_95: Mapped[Optional[float]] = mapped_column(Float)
    percentile_99: Mapped[Optional[float]] = mapped_column(Float)
    
    # Distribution
    histogram: Mapped[Optional[Dict]] = mapped_column(JSONB)  # Bucket counts
    value_counts: Mapped[Optional[Dict]] = mapped_column(JSONB)  # For categorical
    
    # Data quality
    schema_violations: Mapped[int] = mapped_column(Integer, default=0)
    outlier_count: Mapped[int] = mapped_column(Integer, default=0)
    
    # Computed at
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("ix_feature_statistics_feature_window", "feature_id", "window_start"),
    )


class FeatureDriftAlert(Base):
    """Feature drift detection alerts."""
    __tablename__ = "feature_drift_alerts"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    feature_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("features.id"), nullable=False)
    
    # Drift detection
    drift_type: Mapped[str] = mapped_column(String(50), nullable=False)  # distribution, schema, null_rate, etc.
    drift_score: Mapped[float] = mapped_column(Float, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    
    # Details
    baseline_stats_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("feature_statistics.id"))
    current_stats_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("feature_statistics.id"))
    details: Mapped[Optional[Dict]] = mapped_column(JSONB)
    
    # Status
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # low, medium, high, critical
    status: Mapped[str] = mapped_column(String(20), default="active")  # active, acknowledged, resolved
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(100))
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    
    # Timestamps
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("ix_drift_alerts_feature_id", "feature_id"),
        Index("ix_drift_alerts_status", "status"),
    )


# ============================================================
# Data Source Models
# ============================================================

class DataSource(Base):
    """External data source definition."""
    __tablename__ = "data_sources"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Source type
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)  # kafka, api, database, file, etc.
    
    # Connection configuration
    connection_config: Mapped[Dict] = mapped_column(JSONB, nullable=False)
    
    # Schema
    schema_definition: Mapped[Optional[Dict]] = mapped_column(JSONB)
    timestamp_column: Mapped[Optional[str]] = mapped_column(String(100))
    entity_columns: Mapped[Optional[List]] = mapped_column(ARRAY(String))
    
    # Metadata
    owner: Mapped[Optional[str]] = mapped_column(String(100))
    tags: Mapped[Optional[List]] = mapped_column(ARRAY(String), default=[])
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ============================================================
# Entity Models
# ============================================================

class Entity(Base):
    """Entity type definition (e.g., asset, user, protocol)."""
    __tablename__ = "entities"
    
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Join keys
    join_keys: Mapped[List] = mapped_column(ARRAY(String), nullable=False)
    value_type: Mapped[str] = mapped_column(String(50), nullable=False)  # string, int64
    
    # Metadata
    owner: Mapped[Optional[str]] = mapped_column(String(100))
    tags: Mapped[Optional[List]] = mapped_column(ARRAY(String), default=[])
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# Export all models
__all__ = [
    "Feature",
    "FeatureVersion",
    "FeatureSet",
    "FeatureView",
    "Transformation",
    "MaterializationJob",
    "OnlineStoreEntry",
    "FeatureLineage",
    "FeatureStatistics",
    "FeatureDriftAlert",
    "DataSource",
    "Entity",
    "feature_set_features"
]

"""
IQ-167 V5.0 ULTRA - Feature Store Service Database Models

Defines all database models for feature definitions, feature groups,
data sources, transformations, materialization jobs, and statistics.
"""

import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy import (
    Column, String, Text, Integer, Float, Boolean, DateTime, JSON,
    ForeignKey, Index, Enum, BigInteger, ARRAY
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from database import Base


# =============================================================================
# DATA SOURCE MODELS
# =============================================================================

class DataSource(Base):
    """Data source configuration for feature computation."""
    
    __tablename__ = "data_sources"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text)
    source_type = Column(String(50), nullable=False)  # database, kafka, redis, s3, api, file
    
    # Connection configuration
    connection_config = Column(JSONB, nullable=False, default={})  # Encrypted credentials reference
    connection_string = Column(Text)  # For simple connections
    
    # Schema information
    schema_config = Column(JSONB, default={})  # Table/topic schema definitions
    timestamp_column = Column(String(255))  # Column to use for event time
    entity_columns = Column(JSONB, default=[])  # Columns that identify entities
    
    # Source options
    batch_source = Column(Boolean, default=True)  # Can be used for batch features
    stream_source = Column(Boolean, default=False)  # Can be used for streaming features
    
    # Health tracking
    is_active = Column(Boolean, default=True)
    last_health_check = Column(DateTime)
    health_status = Column(String(50), default="unknown")  # healthy, unhealthy, unknown
    
    # Metadata
    owner = Column(String(255))
    tags = Column(JSONB, default=[])
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    feature_groups = relationship("FeatureGroup", back_populates="data_source")
    
    __table_args__ = (
        Index("idx_data_sources_type", "source_type"),
        Index("idx_data_sources_active", "is_active"),
    )


# =============================================================================
# FEATURE GROUP MODELS
# =============================================================================

class FeatureGroup(Base):
    """Logical grouping of related features."""
    
    __tablename__ = "feature_groups"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text)
    
    # Group type
    group_type = Column(String(50), nullable=False, default="batch")  # batch, streaming, on_demand, precomputed
    
    # Entity configuration
    entity_type = Column(String(100), nullable=False)  # asset, protocol, wallet, pool, user
    entity_columns = Column(JSONB, default=[])  # Columns that identify the entity
    
    # Data source reference
    data_source_id = Column(UUID(as_uuid=True), ForeignKey("data_sources.id"), nullable=True)
    source_query = Column(Text)  # SQL or query definition for feature extraction
    
    # Time configuration
    event_timestamp_column = Column(String(255))  # Column for event time
    created_timestamp_column = Column(String(255))  # Column for creation time (optional)
    ttl_seconds = Column(Integer)  # Time-to-live for features
    
    # Online/offline configuration
    online_enabled = Column(Boolean, default=True)  # Store in online store
    offline_enabled = Column(Boolean, default=True)  # Store in offline store
    
    # Versioning
    version = Column(Integer, default=1)
    is_current = Column(Boolean, default=True)
    
    # Status
    status = Column(String(50), default="created")  # created, active, deprecated, archived
    
    # Metadata
    owner = Column(String(255))
    team = Column(String(255))
    tags = Column(JSONB, default=[])
    labels = Column(JSONB, default={})
    metadata = Column(JSONB, default={})
    
    # Statistics
    feature_count = Column(Integer, default=0)
    last_materialized_at = Column(DateTime)
    materialization_count = Column(Integer, default=0)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    data_source = relationship("DataSource", back_populates="feature_groups")
    features = relationship("Feature", back_populates="feature_group", cascade="all, delete-orphan")
    feature_views = relationship("FeatureViewSource", back_populates="feature_group")
    materialization_jobs = relationship("MaterializationJob", back_populates="feature_group")
    
    __table_args__ = (
        Index("idx_feature_groups_entity_type", "entity_type"),
        Index("idx_feature_groups_group_type", "group_type"),
        Index("idx_feature_groups_status", "status"),
        Index("idx_feature_groups_owner", "owner"),
    )


class Feature(Base):
    """Individual feature definition within a feature group."""
    
    __tablename__ = "features"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    feature_group_id = Column(UUID(as_uuid=True), ForeignKey("feature_groups.id"), nullable=False)
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    
    # Value type
    value_type = Column(String(50), nullable=False)  # int32, int64, float32, float64, string, bool, timestamp, array_float32, json
    default_value = Column(Text)  # JSON-encoded default value
    
    # Source configuration
    source_column = Column(String(255))  # Column name in source data
    expression = Column(Text)  # SQL/Python expression for derived features
    
    # Transformation
    transformation_id = Column(UUID(as_uuid=True), ForeignKey("transformations.id"), nullable=True)
    transformation_params = Column(JSONB, default={})
    
    # Aggregation (for time-window features)
    aggregation_type = Column(String(50))  # sum, mean, min, max, count, etc.
    aggregation_window = Column(String(50))  # 1h, 1d, 7d, etc.
    
    # Validation
    validation_rules = Column(JSONB, default={})  # min, max, allowed_values, etc.
    is_nullable = Column(Boolean, default=True)
    
    # Statistics tracking
    enable_statistics = Column(Boolean, default=True)
    statistics = Column(JSONB, default={})  # Latest computed statistics
    
    # Drift detection
    drift_detection_enabled = Column(Boolean, default=False)
    drift_threshold = Column(Float)
    drift_method = Column(String(50))  # ks_test, psi, chi_square, etc.
    
    # Versioning
    version = Column(Integer, default=1)
    is_current = Column(Boolean, default=True)
    deprecated_at = Column(DateTime)
    
    # Metadata
    tags = Column(JSONB, default=[])
    labels = Column(JSONB, default={})
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    feature_group = relationship("FeatureGroup", back_populates="features")
    transformation = relationship("Transformation")
    statistics_history = relationship("FeatureStatistics", back_populates="feature", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_features_group_id", "feature_group_id"),
        Index("idx_features_name", "name"),
        Index("idx_features_value_type", "value_type"),
        Index("idx_features_current", "is_current"),
    )


# =============================================================================
# TRANSFORMATION MODELS
# =============================================================================

class Transformation(Base):
    """Reusable feature transformation definition."""
    
    __tablename__ = "transformations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text)
    
    # Transformation type
    transformation_type = Column(String(50), nullable=False)  # standardize, normalize, log, clip, etc.
    
    # Parameters
    parameters = Column(JSONB, default={})  # Type-specific parameters
    
    # For custom transformations
    custom_function = Column(Text)  # Python function code
    module_path = Column(String(500))  # Module to import
    function_name = Column(String(255))  # Function name to call
    
    # Input/output types
    input_types = Column(JSONB, default=[])  # Compatible input types
    output_type = Column(String(50))  # Output type after transformation
    
    # Fitted parameters (for transformations that need to be fit)
    is_fitted = Column(Boolean, default=False)
    fitted_params = Column(JSONB, default={})  # mean, std, min, max, etc.
    fitted_at = Column(DateTime)
    
    # Versioning
    version = Column(Integer, default=1)
    is_current = Column(Boolean, default=True)
    
    # Metadata
    owner = Column(String(255))
    tags = Column(JSONB, default=[])
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    __table_args__ = (
        Index("idx_transformations_type", "transformation_type"),
    )


# =============================================================================
# FEATURE VIEW MODELS
# =============================================================================

class FeatureView(Base):
    """Logical view that combines features from multiple groups for serving."""
    
    __tablename__ = "feature_views"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text)
    
    # View type
    view_type = Column(String(50), default="standard")  # standard, on_demand, stream
    
    # Entity configuration
    entity_type = Column(String(100), nullable=False)
    entity_columns = Column(JSONB, default=[])
    
    # Online/offline configuration
    online = Column(Boolean, default=True)  # Available in online store
    ttl_seconds = Column(Integer)  # TTL for online serving
    
    # Feature selection (which features from which groups)
    feature_references = Column(JSONB, default=[])  # [{group_id, feature_names: [...]}]
    
    # On-demand transformation (applied at serving time)
    on_demand_transformations = Column(JSONB, default=[])
    
    # Versioning
    version = Column(Integer, default=1)
    is_current = Column(Boolean, default=True)
    
    # Status
    status = Column(String(50), default="created")  # created, active, deprecated
    
    # Metadata
    owner = Column(String(255))
    team = Column(String(255))
    tags = Column(JSONB, default=[])
    metadata = Column(JSONB, default={})
    
    # Usage statistics
    request_count = Column(BigInteger, default=0)
    last_accessed_at = Column(DateTime)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    sources = relationship("FeatureViewSource", back_populates="feature_view", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_feature_views_entity_type", "entity_type"),
        Index("idx_feature_views_status", "status"),
        Index("idx_feature_views_online", "online"),
    )


class FeatureViewSource(Base):
    """Mapping between feature views and feature groups."""
    
    __tablename__ = "feature_view_sources"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    feature_view_id = Column(UUID(as_uuid=True), ForeignKey("feature_views.id"), nullable=False)
    feature_group_id = Column(UUID(as_uuid=True), ForeignKey("feature_groups.id"), nullable=False)
    
    # Feature selection
    feature_names = Column(JSONB, default=[])  # Empty = all features from group
    feature_aliases = Column(JSONB, default={})  # Rename features: {original: alias}
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    feature_view = relationship("FeatureView", back_populates="sources")
    feature_group = relationship("FeatureGroup", back_populates="feature_views")
    
    __table_args__ = (
        Index("idx_fv_sources_view_id", "feature_view_id"),
        Index("idx_fv_sources_group_id", "feature_group_id"),
    )


# =============================================================================
# MATERIALIZATION MODELS
# =============================================================================

class MaterializationJob(Base):
    """Job for materializing features from offline to online store."""
    
    __tablename__ = "materialization_jobs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    feature_group_id = Column(UUID(as_uuid=True), ForeignKey("feature_groups.id"), nullable=False)
    
    # Job type
    job_type = Column(String(50), nullable=False, default="full")  # full, incremental, backfill
    
    # Time range (for incremental/backfill)
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    
    # Status
    status = Column(String(50), default="pending")  # pending, running, completed, failed, cancelled
    progress = Column(Float, default=0.0)  # 0.0 to 1.0
    
    # Timing
    scheduled_at = Column(DateTime)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    duration_seconds = Column(Float)
    
    # Results
    rows_processed = Column(BigInteger, default=0)
    rows_written = Column(BigInteger, default=0)
    entities_updated = Column(BigInteger, default=0)
    
    # Error handling
    error_message = Column(Text)
    error_traceback = Column(Text)
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    
    # Configuration
    config = Column(JSONB, default={})  # Job-specific configuration
    
    # Metadata
    triggered_by = Column(String(255))  # user, scheduler, api
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    feature_group = relationship("FeatureGroup", back_populates="materialization_jobs")
    
    __table_args__ = (
        Index("idx_mat_jobs_group_id", "feature_group_id"),
        Index("idx_mat_jobs_status", "status"),
        Index("idx_mat_jobs_created", "created_at"),
    )


# =============================================================================
# STATISTICS MODELS
# =============================================================================

class FeatureStatistics(Base):
    """Historical statistics for a feature."""
    
    __tablename__ = "feature_statistics"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    feature_id = Column(UUID(as_uuid=True), ForeignKey("features.id"), nullable=False)
    
    # Time period
    computed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    period_start = Column(DateTime)
    period_end = Column(DateTime)
    
    # Basic statistics
    count = Column(BigInteger)
    null_count = Column(BigInteger)
    null_ratio = Column(Float)
    unique_count = Column(BigInteger)
    unique_ratio = Column(Float)
    
    # Numerical statistics
    min_value = Column(Float)
    max_value = Column(Float)
    mean_value = Column(Float)
    std_value = Column(Float)
    median_value = Column(Float)
    p25_value = Column(Float)
    p75_value = Column(Float)
    p95_value = Column(Float)
    p99_value = Column(Float)
    
    # Categorical statistics
    top_values = Column(JSONB, default=[])  # [{value, count, percentage}]
    
    # Distribution
    histogram = Column(JSONB, default={})  # {bins: [], counts: []}
    
    # Drift metrics
    drift_score = Column(Float)
    drift_detected = Column(Boolean, default=False)
    baseline_statistics_id = Column(UUID(as_uuid=True))  # Reference to baseline stats
    
    # Metadata
    sample_size = Column(BigInteger)
    computation_time_ms = Column(Float)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    feature = relationship("Feature", back_populates="statistics_history")
    
    __table_args__ = (
        Index("idx_feat_stats_feature_id", "feature_id"),
        Index("idx_feat_stats_computed_at", "computed_at"),
    )


# =============================================================================
# ENTITY MODELS
# =============================================================================

class Entity(Base):
    """Entity type definition for features."""
    
    __tablename__ = "entities"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(Text)
    
    # Entity key configuration
    id_column = Column(String(255), nullable=False)  # Column name for entity ID
    id_type = Column(String(50), default="string")  # string, int64, uuid
    
    # Common features for this entity type
    common_features = Column(JSONB, default=[])
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


# =============================================================================
# TRAINING DATASET MODELS
# =============================================================================

class TrainingDataset(Base):
    """Definition for generating training datasets from features."""
    
    __tablename__ = "training_datasets"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text)
    
    # Entity configuration
    entity_type = Column(String(100), nullable=False)
    entity_source = Column(Text)  # SQL or reference to entity list
    
    # Feature selection
    feature_view_id = Column(UUID(as_uuid=True), ForeignKey("feature_views.id"), nullable=True)
    feature_references = Column(JSONB, default=[])  # Direct feature references
    
    # Time configuration
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    timestamp_column = Column(String(255))
    
    # Label configuration
    label_column = Column(String(255))
    label_source = Column(Text)  # SQL or reference to label data
    
    # Split configuration
    train_ratio = Column(Float, default=0.7)
    validation_ratio = Column(Float, default=0.15)
    test_ratio = Column(Float, default=0.15)
    split_method = Column(String(50), default="time")  # time, random, stratified
    
    # Output configuration
    output_format = Column(String(50), default="parquet")  # parquet, csv, tfrecord
    output_path = Column(String(500))
    
    # Status
    status = Column(String(50), default="created")  # created, generating, ready, failed
    generation_started_at = Column(DateTime)
    generation_completed_at = Column(DateTime)
    
    # Results
    row_count = Column(BigInteger)
    file_size_bytes = Column(BigInteger)
    storage_uri = Column(String(500))
    
    # Metadata
    owner = Column(String(255))
    experiment_id = Column(UUID(as_uuid=True))  # Link to experiment tracking
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    feature_view = relationship("FeatureView")
    
    __table_args__ = (
        Index("idx_training_datasets_status", "status"),
        Index("idx_training_datasets_entity_type", "entity_type"),
    )


# =============================================================================
# AUDIT MODELS
# =============================================================================

class FeatureAuditLog(Base):
    """Audit log for feature store operations."""
    
    __tablename__ = "feature_audit_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Operation details
    operation = Column(String(50), nullable=False)  # create, update, delete, materialize, serve
    entity_type = Column(String(50), nullable=False)  # feature_group, feature, feature_view, etc.
    entity_id = Column(UUID(as_uuid=True), nullable=False)
    entity_name = Column(String(255))
    
    # Changes
    old_value = Column(JSONB)
    new_value = Column(JSONB)
    
    # Context
    user_id = Column(String(255))
    user_name = Column(String(255))
    service_name = Column(String(255))
    request_id = Column(String(255))
    ip_address = Column(String(50))
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    __table_args__ = (
        Index("idx_audit_entity", "entity_type", "entity_id"),
        Index("idx_audit_operation", "operation"),
        Index("idx_audit_user", "user_id"),
    )


# =============================================================================
# SCHEDULED JOBS
# =============================================================================

class ScheduledJob(Base):
    """Scheduled job for feature materialization."""
    
    __tablename__ = "scheduled_jobs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text)
    
    # Target
    feature_group_id = Column(UUID(as_uuid=True), ForeignKey("feature_groups.id"), nullable=False)
    job_type = Column(String(50), default="incremental")  # full, incremental
    
    # Schedule (cron expression)
    schedule_cron = Column(String(100), nullable=False)  # e.g., "0 */15 * * *"
    timezone = Column(String(50), default="UTC")
    
    # Status
    is_enabled = Column(Boolean, default=True)
    last_run_at = Column(DateTime)
    next_run_at = Column(DateTime)
    last_run_status = Column(String(50))
    last_run_job_id = Column(UUID(as_uuid=True))
    
    # Configuration
    config = Column(JSONB, default={})
    
    # Metadata
    owner = Column(String(255))
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    feature_group = relationship("FeatureGroup")
    
    __table_args__ = (
        Index("idx_scheduled_jobs_enabled", "is_enabled"),
        Index("idx_scheduled_jobs_next_run", "next_run_at"),
    )

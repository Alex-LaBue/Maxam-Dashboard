"""
IQ-167 V5.0 ULTRA - Data Validation Service Models

SQLAlchemy models for schemas, rules, expectations, validation results,
anomaly detection, and quality metrics.
"""

import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    Column, String, Text, Boolean, Integer, Float, DateTime, JSON,
    ForeignKey, Index, Enum as SQLEnum, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base


# =============================================================================
# Schema Models
# =============================================================================

class DataSchema(Base):
    """Data schema definition for validation."""
    
    __tablename__ = "data_schemas"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text)
    version = Column(String(50), default="1.0.0")
    
    # Schema definition
    schema_type = Column(String(50), default="json_schema")  # json_schema, avro, protobuf
    schema_definition = Column(JSONB, nullable=False)
    
    # Source binding
    source_type = Column(String(50))  # database, kafka, api, s3
    source_config = Column(JSONB, default={})
    
    # Validation settings
    strict_mode = Column(Boolean, default=True)
    allow_extra_fields = Column(Boolean, default=False)
    coerce_types = Column(Boolean, default=False)
    
    # Status
    is_active = Column(Boolean, default=True)
    is_published = Column(Boolean, default=False)
    
    # Metadata
    owner = Column(String(255))
    tags = Column(ARRAY(String), default=[])
    labels = Column(JSONB, default={})
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    published_at = Column(DateTime(timezone=True))
    
    # Relationships
    columns = relationship("SchemaColumn", back_populates="schema", cascade="all, delete-orphan")
    rules = relationship("ValidationRule", back_populates="schema", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_schemas_source", "source_type"),
        Index("idx_schemas_active", "is_active"),
        Index("idx_schemas_tags", "tags", postgresql_using="gin"),
    )


class SchemaColumn(Base):
    """Column definition within a schema."""
    
    __tablename__ = "schema_columns"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="CASCADE"), nullable=False)
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    data_type = Column(String(50), nullable=False)  # string, integer, float, boolean, datetime, etc.
    
    # Constraints
    nullable = Column(Boolean, default=True)
    required = Column(Boolean, default=False)
    unique = Column(Boolean, default=False)
    primary_key = Column(Boolean, default=False)
    
    # Type-specific constraints
    min_length = Column(Integer)
    max_length = Column(Integer)
    min_value = Column(Float)
    max_value = Column(Float)
    pattern = Column(String(500))  # Regex pattern
    allowed_values = Column(ARRAY(String))
    default_value = Column(Text)
    
    # Nested schema for complex types
    nested_schema = Column(JSONB)
    
    # Position
    ordinal_position = Column(Integer, default=0)
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    schema = relationship("DataSchema", back_populates="columns")
    
    __table_args__ = (
        UniqueConstraint("schema_id", "name", name="uq_schema_column_name"),
        Index("idx_columns_schema", "schema_id"),
        Index("idx_columns_type", "data_type"),
    )


# =============================================================================
# Validation Rule Models
# =============================================================================

class ValidationRule(Base):
    """Individual validation rule."""
    
    __tablename__ = "validation_rules"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="CASCADE"))
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    
    # Rule definition
    rule_type = Column(String(100), nullable=False)  # not_null, min_value, regex, custom_sql, etc.
    column_name = Column(String(255))  # Target column (null for table-level rules)
    parameters = Column(JSONB, default={})
    
    # Rule behavior
    severity = Column(String(20), default="error")  # error, warning, info
    is_enabled = Column(Boolean, default=True)
    stop_on_failure = Column(Boolean, default=False)
    
    # Error handling
    error_message = Column(Text)
    remediation_hint = Column(Text)
    
    # Performance
    timeout_seconds = Column(Integer, default=60)
    sample_size = Column(Integer)  # Null = validate all
    
    # Metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    schema = relationship("DataSchema", back_populates="rules")
    
    __table_args__ = (
        Index("idx_rules_schema", "schema_id"),
        Index("idx_rules_type", "rule_type"),
        Index("idx_rules_enabled", "is_enabled"),
    )


# =============================================================================
# Expectation Suite Models (Great Expectations style)
# =============================================================================

class ExpectationSuite(Base):
    """Collection of expectations for a dataset."""
    
    __tablename__ = "expectation_suites"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text)
    
    # Binding
    data_asset_name = Column(String(255))
    data_source_type = Column(String(50))
    data_source_config = Column(JSONB, default={})
    
    # Suite settings
    run_name_template = Column(String(255))
    evaluation_parameters = Column(JSONB, default={})
    
    # Status
    is_active = Column(Boolean, default=True)
    
    # Metadata
    owner = Column(String(255))
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Statistics
    expectation_count = Column(Integer, default=0)
    last_run_at = Column(DateTime(timezone=True))
    last_run_success = Column(Boolean)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    expectations = relationship("Expectation", back_populates="suite", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_suites_data_asset", "data_asset_name"),
        Index("idx_suites_active", "is_active"),
    )


class Expectation(Base):
    """Individual expectation within a suite."""
    
    __tablename__ = "expectations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    suite_id = Column(UUID(as_uuid=True), ForeignKey("expectation_suites.id", ondelete="CASCADE"), nullable=False)
    
    # Expectation definition
    expectation_type = Column(String(100), nullable=False)  # expect_column_values_to_not_be_null, etc.
    kwargs = Column(JSONB, nullable=False, default={})  # Expectation parameters
    
    # Meta information
    meta = Column(JSONB, default={})
    notes = Column(Text)
    
    # Behavior
    is_enabled = Column(Boolean, default=True)
    catch_exceptions = Column(Boolean, default=True)
    
    # Results caching
    result_format = Column(String(50), default="SUMMARY")  # BOOLEAN_ONLY, BASIC, SUMMARY, COMPLETE
    include_config = Column(Boolean, default=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    suite = relationship("ExpectationSuite", back_populates="expectations")
    
    __table_args__ = (
        Index("idx_expectations_suite", "suite_id"),
        Index("idx_expectations_type", "expectation_type"),
    )


# =============================================================================
# Validation Job Models
# =============================================================================

class ValidationJob(Base):
    """Validation job execution."""
    
    __tablename__ = "validation_jobs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Job identification
    name = Column(String(255), nullable=False)
    job_type = Column(String(50), nullable=False)  # schema, expectations, rules, profiling, anomaly
    
    # Target
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    suite_id = Column(UUID(as_uuid=True), ForeignKey("expectation_suites.id", ondelete="SET NULL"))
    data_source_config = Column(JSONB, default={})
    
    # Execution
    status = Column(String(20), default="pending")  # pending, running, passed, failed, warning, error
    triggered_by = Column(String(50), default="manual")  # manual, scheduled, api, event
    
    # Configuration
    run_config = Column(JSONB, default={})
    sample_size = Column(Integer)
    timeout_seconds = Column(Integer, default=300)
    
    # Results
    result_summary = Column(JSONB, default={})
    total_expectations = Column(Integer, default=0)
    successful_expectations = Column(Integer, default=0)
    failed_expectations = Column(Integer, default=0)
    success_percent = Column(Float, default=0.0)
    
    # Timing
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    duration_seconds = Column(Float)
    
    # Error tracking
    error_message = Column(Text)
    error_traceback = Column(Text)
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    results = relationship("ValidationResult", back_populates="job", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_jobs_status", "status"),
        Index("idx_jobs_type", "job_type"),
        Index("idx_jobs_created", "created_at"),
        Index("idx_jobs_schema", "schema_id"),
        Index("idx_jobs_suite", "suite_id"),
    )


class ValidationResult(Base):
    """Individual validation result."""
    
    __tablename__ = "validation_results"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id = Column(UUID(as_uuid=True), ForeignKey("validation_jobs.id", ondelete="CASCADE"), nullable=False)
    
    # Result identification
    rule_id = Column(UUID(as_uuid=True), ForeignKey("validation_rules.id", ondelete="SET NULL"))
    expectation_id = Column(UUID(as_uuid=True), ForeignKey("expectations.id", ondelete="SET NULL"))
    
    # Result details
    expectation_type = Column(String(100))
    column_name = Column(String(255))
    
    # Outcome
    success = Column(Boolean, nullable=False)
    result = Column(JSONB, default={})
    
    # Statistics
    element_count = Column(Integer)
    unexpected_count = Column(Integer)
    unexpected_percent = Column(Float)
    partial_unexpected_list = Column(JSONB)  # Sample of failing values
    
    # Exception handling
    exception_info = Column(JSONB)
    raised_exception = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    job = relationship("ValidationJob", back_populates="results")
    
    __table_args__ = (
        Index("idx_results_job", "job_id"),
        Index("idx_results_success", "success"),
        Index("idx_results_column", "column_name"),
    )


# =============================================================================
# Data Profiling Models
# =============================================================================

class DataProfile(Base):
    """Data profiling results."""
    
    __tablename__ = "data_profiles"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Target
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    data_source_name = Column(String(255), nullable=False)
    data_source_config = Column(JSONB, default={})
    
    # Profile metadata
    profile_version = Column(String(50), default="1.0")
    row_count = Column(Integer)
    column_count = Column(Integer)
    
    # Overall statistics
    total_null_count = Column(Integer, default=0)
    total_null_percent = Column(Float, default=0.0)
    total_duplicate_rows = Column(Integer, default=0)
    duplicate_row_percent = Column(Float, default=0.0)
    
    # Sampling info
    sample_size = Column(Integer)
    sampling_method = Column(String(50))  # random, stratified, first_n
    
    # Status
    status = Column(String(20), default="completed")
    
    # Timing
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    duration_seconds = Column(Float)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    column_profiles = relationship("ColumnProfile", back_populates="profile", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_profiles_schema", "schema_id"),
        Index("idx_profiles_source", "data_source_name"),
        Index("idx_profiles_created", "created_at"),
    )


class ColumnProfile(Base):
    """Column-level profiling results."""
    
    __tablename__ = "column_profiles"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    profile_id = Column(UUID(as_uuid=True), ForeignKey("data_profiles.id", ondelete="CASCADE"), nullable=False)
    
    # Column identification
    column_name = Column(String(255), nullable=False)
    inferred_type = Column(String(50))
    
    # Completeness
    null_count = Column(Integer, default=0)
    null_percent = Column(Float, default=0.0)
    non_null_count = Column(Integer, default=0)
    
    # Uniqueness
    unique_count = Column(Integer)
    unique_percent = Column(Float)
    duplicate_count = Column(Integer)
    is_unique = Column(Boolean)
    
    # Numeric statistics (for numeric types)
    min_value = Column(Float)
    max_value = Column(Float)
    mean_value = Column(Float)
    median_value = Column(Float)
    std_value = Column(Float)
    variance_value = Column(Float)
    sum_value = Column(Float)
    
    # Percentiles
    p01 = Column(Float)
    p05 = Column(Float)
    p25 = Column(Float)
    p75 = Column(Float)
    p95 = Column(Float)
    p99 = Column(Float)
    
    # String statistics (for string types)
    min_length = Column(Integer)
    max_length = Column(Integer)
    avg_length = Column(Float)
    
    # Distribution
    histogram = Column(JSONB)  # Bin counts
    top_values = Column(JSONB)  # Most frequent values with counts
    bottom_values = Column(JSONB)  # Least frequent values
    
    # Pattern analysis
    patterns = Column(JSONB)  # Detected patterns with counts
    
    # Data quality indicators
    is_constant = Column(Boolean, default=False)
    has_outliers = Column(Boolean, default=False)
    outlier_count = Column(Integer)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    profile = relationship("DataProfile", back_populates="column_profiles")
    
    __table_args__ = (
        Index("idx_col_profiles_profile", "profile_id"),
        Index("idx_col_profiles_column", "column_name"),
    )


# =============================================================================
# Anomaly Detection Models
# =============================================================================

class AnomalyDetector(Base):
    """Anomaly detection configuration."""
    
    __tablename__ = "anomaly_detectors"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text)
    
    # Target
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    column_name = Column(String(255))  # Null for multivariate
    
    # Detection method
    method = Column(String(50), nullable=False)  # zscore, iqr, isolation_forest, etc.
    parameters = Column(JSONB, default={})
    
    # Training
    is_trained = Column(Boolean, default=False)
    trained_at = Column(DateTime(timezone=True))
    training_data_start = Column(DateTime(timezone=True))
    training_data_end = Column(DateTime(timezone=True))
    training_sample_size = Column(Integer)
    model_artifact = Column(JSONB)  # Serialized model or path
    
    # Thresholds
    threshold = Column(Float)
    sensitivity = Column(Float, default=1.0)  # Multiplier for threshold
    
    # Behavior
    is_enabled = Column(Boolean, default=True)
    auto_retrain = Column(Boolean, default=False)
    retrain_interval_hours = Column(Integer, default=168)  # Weekly
    
    # Status
    status = Column(String(20), default="created")  # created, training, active, disabled
    
    # Statistics
    total_checks = Column(Integer, default=0)
    total_anomalies = Column(Integer, default=0)
    last_check_at = Column(DateTime(timezone=True))
    last_anomaly_at = Column(DateTime(timezone=True))
    
    # Metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    anomalies = relationship("Anomaly", back_populates="detector", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_detectors_schema", "schema_id"),
        Index("idx_detectors_method", "method"),
        Index("idx_detectors_enabled", "is_enabled"),
    )


class Anomaly(Base):
    """Detected anomaly record."""
    
    __tablename__ = "anomalies"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    detector_id = Column(UUID(as_uuid=True), ForeignKey("anomaly_detectors.id", ondelete="CASCADE"), nullable=False)
    
    # Anomaly details
    column_name = Column(String(255))
    value = Column(Text)  # The anomalous value
    expected_range = Column(JSONB)  # Expected min/max or distribution
    
    # Scoring
    anomaly_score = Column(Float, nullable=False)
    threshold_used = Column(Float)
    severity = Column(String(20), default="medium")  # low, medium, high, critical
    
    # Context
    entity_id = Column(String(255))  # Which entity (asset, protocol, etc.)
    entity_type = Column(String(50))
    context = Column(JSONB, default={})  # Additional context data
    
    # Status
    status = Column(String(20), default="new")  # new, acknowledged, resolved, false_positive
    resolved_at = Column(DateTime(timezone=True))
    resolved_by = Column(String(255))
    resolution_notes = Column(Text)
    
    # Timestamps
    detected_at = Column(DateTime(timezone=True), server_default=func.now())
    data_timestamp = Column(DateTime(timezone=True))  # When the data was generated
    
    # Relationships
    detector = relationship("AnomalyDetector", back_populates="anomalies")
    
    __table_args__ = (
        Index("idx_anomalies_detector", "detector_id"),
        Index("idx_anomalies_status", "status"),
        Index("idx_anomalies_severity", "severity"),
        Index("idx_anomalies_detected", "detected_at"),
        Index("idx_anomalies_entity", "entity_type", "entity_id"),
    )


# =============================================================================
# Quality Metrics Models
# =============================================================================

class QualityMetric(Base):
    """Data quality metric definition."""
    
    __tablename__ = "quality_metrics"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text)
    
    # Metric definition
    dimension = Column(String(50), nullable=False)  # completeness, accuracy, consistency, timeliness, uniqueness
    calculation_type = Column(String(50), nullable=False)  # ratio, count, average, custom
    formula = Column(Text)  # Custom formula or SQL
    
    # Target
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    column_name = Column(String(255))  # Null for table-level metrics
    
    # Thresholds
    target_value = Column(Float, default=1.0)
    warning_threshold = Column(Float, default=0.8)
    critical_threshold = Column(Float, default=0.6)
    
    # Weight for composite scoring
    weight = Column(Float, default=1.0)
    
    # Status
    is_enabled = Column(Boolean, default=True)
    
    # Metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    measurements = relationship("QualityMeasurement", back_populates="metric", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_metrics_dimension", "dimension"),
        Index("idx_metrics_schema", "schema_id"),
        Index("idx_metrics_enabled", "is_enabled"),
    )


class QualityMeasurement(Base):
    """Quality metric measurement over time."""
    
    __tablename__ = "quality_measurements"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    metric_id = Column(UUID(as_uuid=True), ForeignKey("quality_metrics.id", ondelete="CASCADE"), nullable=False)
    
    # Measurement
    value = Column(Float, nullable=False)
    status = Column(String(20), nullable=False)  # passed, warning, critical
    
    # Context
    row_count = Column(Integer)
    sample_size = Column(Integer)
    
    # Comparison to previous
    previous_value = Column(Float)
    change_percent = Column(Float)
    trend = Column(String(20))  # improving, stable, degrading
    
    # Job reference
    job_id = Column(UUID(as_uuid=True), ForeignKey("validation_jobs.id", ondelete="SET NULL"))
    
    # Timestamps
    measured_at = Column(DateTime(timezone=True), server_default=func.now())
    data_timestamp = Column(DateTime(timezone=True))  # Timestamp of the data measured
    
    # Relationships
    metric = relationship("QualityMetric", back_populates="measurements")
    
    __table_args__ = (
        Index("idx_measurements_metric", "metric_id"),
        Index("idx_measurements_status", "status"),
        Index("idx_measurements_time", "measured_at"),
    )


class QualityScore(Base):
    """Composite quality score over time."""
    
    __tablename__ = "quality_scores"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Target
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    data_source_name = Column(String(255))
    
    # Composite score
    overall_score = Column(Float, nullable=False)
    status = Column(String(20), nullable=False)  # healthy, warning, critical
    
    # Dimension scores
    completeness_score = Column(Float)
    accuracy_score = Column(Float)
    consistency_score = Column(Float)
    timeliness_score = Column(Float)
    uniqueness_score = Column(Float)
    
    # Breakdown
    dimension_breakdown = Column(JSONB, default={})
    metric_breakdown = Column(JSONB, default={})
    
    # Issues
    issue_count = Column(Integer, default=0)
    critical_issues = Column(Integer, default=0)
    warning_issues = Column(Integer, default=0)
    
    # Timestamps
    calculated_at = Column(DateTime(timezone=True), server_default=func.now())
    data_timestamp = Column(DateTime(timezone=True))
    
    __table_args__ = (
        Index("idx_scores_schema", "schema_id"),
        Index("idx_scores_source", "data_source_name"),
        Index("idx_scores_status", "status"),
        Index("idx_scores_time", "calculated_at"),
    )


# =============================================================================
# Alert Models
# =============================================================================

class ValidationAlert(Base):
    """Validation alert for issues."""
    
    __tablename__ = "validation_alerts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Alert details
    alert_type = Column(String(50), nullable=False)  # validation_failed, anomaly_detected, quality_degraded
    severity = Column(String(20), nullable=False)  # critical, high, medium, low, info
    title = Column(String(500), nullable=False)
    message = Column(Text, nullable=False)
    
    # Source
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    job_id = Column(UUID(as_uuid=True), ForeignKey("validation_jobs.id", ondelete="SET NULL"))
    anomaly_id = Column(UUID(as_uuid=True), ForeignKey("anomalies.id", ondelete="SET NULL"))
    
    # Context
    context = Column(JSONB, default={})
    
    # Status
    status = Column(String(20), default="new")  # new, acknowledged, resolved, suppressed
    acknowledged_at = Column(DateTime(timezone=True))
    acknowledged_by = Column(String(255))
    resolved_at = Column(DateTime(timezone=True))
    resolved_by = Column(String(255))
    resolution_notes = Column(Text)
    
    # Notification tracking
    notifications_sent = Column(JSONB, default=[])  # List of channels notified
    
    # Deduplication
    fingerprint = Column(String(64), index=True)  # Hash for dedup
    occurrence_count = Column(Integer, default=1)
    first_occurrence = Column(DateTime(timezone=True))
    last_occurrence = Column(DateTime(timezone=True))
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_alerts_type", "alert_type"),
        Index("idx_alerts_severity", "severity"),
        Index("idx_alerts_status", "status"),
        Index("idx_alerts_created", "created_at"),
        Index("idx_alerts_schema", "schema_id"),
    )


# =============================================================================
# Scheduled Validation Models
# =============================================================================

class ScheduledValidation(Base):
    """Scheduled validation job configuration."""
    
    __tablename__ = "scheduled_validations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text)
    
    # Target
    schema_id = Column(UUID(as_uuid=True), ForeignKey("data_schemas.id", ondelete="CASCADE"))
    suite_id = Column(UUID(as_uuid=True), ForeignKey("expectation_suites.id", ondelete="CASCADE"))
    validation_type = Column(String(50), nullable=False)  # schema, expectations, profiling, anomaly
    
    # Schedule
    schedule_cron = Column(String(100), nullable=False)
    timezone = Column(String(50), default="UTC")
    
    # Execution settings
    run_config = Column(JSONB, default={})
    timeout_seconds = Column(Integer, default=300)
    retry_count = Column(Integer, default=3)
    
    # Status
    is_enabled = Column(Boolean, default=True)
    last_run_at = Column(DateTime(timezone=True))
    last_run_status = Column(String(20))
    last_run_job_id = Column(UUID(as_uuid=True))
    next_run_at = Column(DateTime(timezone=True))
    
    # Statistics
    total_runs = Column(Integer, default=0)
    successful_runs = Column(Integer, default=0)
    failed_runs = Column(Integer, default=0)
    
    # Alerting
    alert_on_failure = Column(Boolean, default=True)
    alert_channels = Column(ARRAY(String), default=["slack"])
    
    # Metadata
    owner = Column(String(255))
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_scheduled_enabled", "is_enabled"),
        Index("idx_scheduled_type", "validation_type"),
        Index("idx_scheduled_next_run", "next_run_at"),
    )


# =============================================================================
# Additional Models for Router Compatibility
# =============================================================================

class DataProfile(Base):
    """Data profiling results."""
    
    __tablename__ = "data_profiles"
    
    id = Column(String(36), primary_key=True)
    schema_id = Column(String(36), ForeignKey("data_schemas.id", ondelete="CASCADE"), nullable=False)
    
    record_count = Column(Integer, nullable=False)
    column_count = Column(Integer, nullable=False)
    quality_score = Column(Float, default=0.0)
    profile_data = Column(JSONB, default={})
    duration_ms = Column(Float, default=0.0)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationship
    schema = relationship("DataSchema")
    
    __table_args__ = (
        Index("idx_profiles_schema", "schema_id"),
        Index("idx_profiles_created", "created_at"),
    )


class AnomalyDetector(Base):
    """Anomaly detector configuration."""
    
    __tablename__ = "anomaly_detectors"
    
    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    schema_id = Column(String(36), ForeignKey("data_schemas.id", ondelete="CASCADE"), nullable=False)
    
    field = Column(String(255), nullable=False)
    method = Column(String(50), nullable=False)
    parameters = Column(JSONB, default={})
    threshold = Column(Float, default=3.0)
    
    enabled = Column(Boolean, default=True)
    alert_on_anomaly = Column(Boolean, default=True)
    anomalies_detected = Column(Integer, default=0)
    last_run_at = Column(DateTime(timezone=True))
    
    tags = Column(ARRAY(String), default=[])
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_detectors_schema", "schema_id"),
        Index("idx_detectors_enabled", "enabled"),
    )


class QualityRule(Base):
    """Quality rule definition."""
    
    __tablename__ = "quality_rules"
    
    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    schema_id = Column(String(36), ForeignKey("data_schemas.id", ondelete="CASCADE"), nullable=False)
    
    dimension = Column(String(50), nullable=False)
    rule_type = Column(String(50), nullable=False)
    field = Column(String(255))
    condition = Column(Text, nullable=False)
    threshold = Column(Float, default=0.9)
    severity = Column(String(20), default="warning")
    
    enabled = Column(Boolean, default=True)
    violations_count = Column(Integer, default=0)
    last_checked_at = Column(DateTime(timezone=True))
    
    tags = Column(ARRAY(String), default=[])
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_quality_rules_schema", "schema_id"),
        Index("idx_quality_rules_dimension", "dimension"),
    )


class QualitySLA(Base):
    """Quality SLA definition."""
    
    __tablename__ = "quality_slas"
    
    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    schema_id = Column(String(36), ForeignKey("data_schemas.id", ondelete="CASCADE"), nullable=False)
    
    dimension = Column(String(50), nullable=False)
    target_score = Column(Float, nullable=False)
    warning_threshold = Column(Float, nullable=False)
    critical_threshold = Column(Float, nullable=False)
    
    current_score = Column(Float)
    status = Column(String(20), default="unknown")
    evaluation_window_hours = Column(Integer, default=24)
    
    enabled = Column(Boolean, default=True)
    alert_on_breach = Column(Boolean, default=True)
    last_evaluated_at = Column(DateTime(timezone=True))
    breaches_count = Column(Integer, default=0)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_slas_schema", "schema_id"),
        Index("idx_slas_status", "status"),
    )


class AlertChannel(Base):
    """Alert notification channel."""
    
    __tablename__ = "alert_channels"
    
    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    channel_type = Column(String(50), nullable=False)  # slack, email, pagerduty, webhook, sms
    config = Column(JSONB, default={})
    
    enabled = Column(Boolean, default=True)
    alerts_sent = Column(Integer, default=0)
    last_alert_at = Column(DateTime(timezone=True))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_channels_type", "channel_type"),
        Index("idx_channels_enabled", "enabled"),
    )


class AlertRule(Base):
    """Alert rule definition."""
    
    __tablename__ = "alert_rules"
    
    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    alert_type = Column(String(50), nullable=False)
    schema_id = Column(String(36), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    
    condition = Column(Text, nullable=False)
    severity = Column(String(20), default="warning")
    cooldown_seconds = Column(Integer, default=300)
    channels = Column(ARRAY(String), default=[])
    
    enabled = Column(Boolean, default=True)
    triggered_count = Column(Integer, default=0)
    last_triggered_at = Column(DateTime(timezone=True))
    
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_alert_rules_type", "alert_type"),
        Index("idx_alert_rules_enabled", "enabled"),
    )


class Alert(Base):
    """Alert instance."""
    
    __tablename__ = "alerts"
    
    id = Column(String(36), primary_key=True)
    rule_id = Column(String(36), ForeignKey("alert_rules.id", ondelete="SET NULL"))
    alert_type = Column(String(50), nullable=False)
    
    title = Column(String(500), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(20), nullable=False)
    
    schema_id = Column(String(36), ForeignKey("data_schemas.id", ondelete="SET NULL"))
    source = Column(String(255))
    status = Column(String(20), default="active")  # active, acknowledged, resolved
    context = Column(JSONB, default={})
    
    acknowledged_at = Column(DateTime(timezone=True))
    acknowledged_by = Column(String(255))
    resolved_at = Column(DateTime(timezone=True))
    resolved_by = Column(String(255))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index("idx_alerts_type_new", "alert_type"),
        Index("idx_alerts_status_new", "status"),
        Index("idx_alerts_severity_new", "severity"),
        Index("idx_alerts_created_new", "created_at"),
    )


# Alias for compatibility with routers
ValidationSchema = DataSchema


# =============================================================================
# Exports
# =============================================================================

__all__ = [
    "DataSchema",
    "ValidationSchema",
    "SchemaColumn",
    "ValidationRule",
    "ExpectationSuite",
    "Expectation",
    "ValidationJob",
    "ValidationResult",
    "Anomaly",
    "AnomalyDetector",
    "DataProfile",
    "QualityMetric",
    "QualityMeasurement",
    "QualityScore",
    "QualityRule",
    "QualitySLA",
    "ValidationAlert",
    "AlertChannel",
    "AlertRule",
    "Alert",
    "ScheduledValidation",
]

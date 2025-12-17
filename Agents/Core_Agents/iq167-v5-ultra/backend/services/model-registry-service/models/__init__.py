"""
IQ-167 V5.0 ULTRA - Model Registry Service
SQLAlchemy database models.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import uuid4

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text,
    ForeignKey, Index, UniqueConstraint, Enum, LargeBinary,
    CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship

from database import Base


# ================================================================
# Registered Model
# ================================================================

class RegisteredModel(Base):
    """
    Registered model in the registry.
    Each registered model can have multiple versions.
    """
    __tablename__ = "registered_models"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(256), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    
    # Model metadata
    model_type = Column(String(64), nullable=False)  # classifier, regressor, etc.
    framework = Column(String(64), nullable=False)  # pytorch, tensorflow, etc.
    task = Column(String(128), nullable=True)  # e.g., "sentiment_analysis", "price_prediction"
    
    # Agent association
    agent_type = Column(String(32), nullable=True, index=True)  # sentiment, technical, etc.
    
    # Ownership and access
    owner = Column(String(128), nullable=True)
    team = Column(String(128), nullable=True)
    
    # Tags and labels
    tags = Column(ARRAY(String), default=list)
    labels = Column(JSONB, default=dict)
    
    # External references
    source_experiment_id = Column(String(128), nullable=True)
    source_run_id = Column(String(128), nullable=True)
    documentation_url = Column(String(512), nullable=True)
    
    # Status
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    versions = relationship("ModelVersion", back_populates="model", cascade="all, delete-orphan")
    deployments = relationship("ModelDeployment", back_populates="model")
    
    __table_args__ = (
        Index("idx_registered_model_agent_type", "agent_type"),
        Index("idx_registered_model_framework", "framework"),
        Index("idx_registered_model_tags", "tags", postgresql_using="gin"),
    )


# ================================================================
# Model Version
# ================================================================

class ModelVersion(Base):
    """
    Version of a registered model.
    Each version has associated artifacts and metrics.
    """
    __tablename__ = "model_versions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    model_id = Column(UUID(as_uuid=True), ForeignKey("registered_models.id"), nullable=False)
    version = Column(Integer, nullable=False)
    
    # Version metadata
    description = Column(Text, nullable=True)
    changelog = Column(Text, nullable=True)
    
    # Stage and status
    stage = Column(String(32), default="development")  # development, staging, canary, production, archived
    status = Column(String(32), default="pending")  # pending, ready, failed, deprecated
    
    # Model specification
    input_schema = Column(JSONB, nullable=True)  # Expected input format
    output_schema = Column(JSONB, nullable=True)  # Output format
    signature = Column(JSONB, nullable=True)  # Model signature (inputs/outputs)
    
    # Model configuration
    hyperparameters = Column(JSONB, default=dict)
    training_config = Column(JSONB, default=dict)
    feature_names = Column(ARRAY(String), default=list)
    feature_importance = Column(JSONB, nullable=True)
    
    # Artifact information
    artifact_uri = Column(String(1024), nullable=True)
    artifact_size_bytes = Column(Integer, nullable=True)
    artifact_hash = Column(String(128), nullable=True)  # SHA-256 hash
    
    # Training metadata
    training_dataset_id = Column(String(128), nullable=True)
    training_started_at = Column(DateTime, nullable=True)
    training_completed_at = Column(DateTime, nullable=True)
    training_duration_seconds = Column(Float, nullable=True)
    
    # Performance metrics
    metrics = Column(JSONB, default=dict)  # Dictionary of metric_name: value
    validation_metrics = Column(JSONB, default=dict)
    test_metrics = Column(JSONB, default=dict)
    
    # Model size and complexity
    model_size_mb = Column(Float, nullable=True)
    num_parameters = Column(Integer, nullable=True)
    inference_latency_ms = Column(Float, nullable=True)
    
    # Approval workflow
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approval_notes = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = Column(String(128), nullable=True)
    
    # Relationships
    model = relationship("RegisteredModel", back_populates="versions")
    artifacts = relationship("ModelArtifact", back_populates="version", cascade="all, delete-orphan")
    
    __table_args__ = (
        UniqueConstraint("model_id", "version", name="uq_model_version"),
        Index("idx_model_version_stage", "stage"),
        Index("idx_model_version_status", "status"),
    )


# ================================================================
# Model Artifact
# ================================================================

class ModelArtifact(Base):
    """
    Artifact files associated with a model version.
    Includes model weights, configs, preprocessors, etc.
    """
    __tablename__ = "model_artifacts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False)
    
    # Artifact metadata
    name = Column(String(256), nullable=False)  # e.g., "model.pt", "config.json"
    artifact_type = Column(String(64), nullable=False)  # model_weights, config, preprocessor, etc.
    description = Column(Text, nullable=True)
    
    # Storage information
    storage_path = Column(String(1024), nullable=False)  # S3 path or file path
    size_bytes = Column(Integer, nullable=False)
    content_type = Column(String(128), nullable=True)
    checksum = Column(String(128), nullable=True)  # SHA-256
    
    # Compression and encryption
    is_compressed = Column(Boolean, default=False)
    compression_type = Column(String(32), nullable=True)
    is_encrypted = Column(Boolean, default=False)
    
    # Metadata
    metadata = Column(JSONB, default=dict)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    uploaded_by = Column(String(128), nullable=True)
    
    # Relationships
    version = relationship("ModelVersion", back_populates="artifacts")
    
    __table_args__ = (
        Index("idx_artifact_version_type", "version_id", "artifact_type"),
    )


# ================================================================
# Model Deployment
# ================================================================

class ModelDeployment(Base):
    """
    Deployment configuration for a model.
    Tracks where and how models are deployed.
    """
    __tablename__ = "model_deployments"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    model_id = Column(UUID(as_uuid=True), ForeignKey("registered_models.id"), nullable=False)
    version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False)
    
    # Deployment metadata
    name = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    environment = Column(String(64), nullable=False)  # development, staging, production
    deployment_type = Column(String(64), nullable=False)  # realtime, batch, streaming
    
    # Status
    status = Column(String(32), default="pending")  # pending, deploying, active, failed, stopped
    is_active = Column(Boolean, default=False)
    
    # Resource configuration
    replicas = Column(Integer, default=2)
    cpu_request = Column(String(32), default="500m")
    cpu_limit = Column(String(32), default="2")
    memory_request = Column(String(32), default="1Gi")
    memory_limit = Column(String(32), default="4Gi")
    gpu_count = Column(Integer, default=0)
    
    # Scaling configuration
    min_replicas = Column(Integer, default=1)
    max_replicas = Column(Integer, default=10)
    autoscaling_enabled = Column(Boolean, default=True)
    target_cpu_utilization = Column(Integer, default=70)
    
    # Endpoint configuration
    endpoint_url = Column(String(512), nullable=True)
    endpoint_type = Column(String(64), nullable=True)  # rest, grpc
    
    # Traffic configuration
    traffic_percentage = Column(Float, default=100.0)
    
    # Health check
    health_check_path = Column(String(256), default="/health")
    health_check_interval_seconds = Column(Integer, default=30)
    
    # Deployment timeline
    deployed_at = Column(DateTime, nullable=True)
    deployed_by = Column(String(128), nullable=True)
    stopped_at = Column(DateTime, nullable=True)
    
    # Error tracking
    last_error = Column(Text, nullable=True)
    last_error_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    model = relationship("RegisteredModel", back_populates="deployments")
    
    __table_args__ = (
        Index("idx_deployment_environment", "environment"),
        Index("idx_deployment_status", "status"),
    )


# ================================================================
# Model Endpoint
# ================================================================

class ModelEndpoint(Base):
    """
    Serving endpoint for model inference.
    """
    __tablename__ = "model_endpoints"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    deployment_id = Column(UUID(as_uuid=True), ForeignKey("model_deployments.id"), nullable=False)
    
    # Endpoint metadata
    name = Column(String(256), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    
    # Endpoint configuration
    url = Column(String(512), nullable=False)
    protocol = Column(String(32), default="http")  # http, grpc
    port = Column(Integer, default=8080)
    path = Column(String(256), default="/predict")
    
    # Status
    status = Column(String(32), default="inactive")  # inactive, active, unhealthy
    is_public = Column(Boolean, default=False)
    
    # Rate limiting
    rate_limit_enabled = Column(Boolean, default=True)
    rate_limit_requests_per_minute = Column(Integer, default=1000)
    
    # Caching
    cache_enabled = Column(Boolean, default=False)
    cache_ttl_seconds = Column(Integer, default=60)
    
    # Metrics
    total_requests = Column(Integer, default=0)
    total_errors = Column(Integer, default=0)
    avg_latency_ms = Column(Float, default=0.0)
    last_request_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_endpoint_status", "status"),
    )


# ================================================================
# A/B Test
# ================================================================

class ABTest(Base):
    """
    A/B test configuration for comparing model versions.
    """
    __tablename__ = "ab_tests"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(256), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    
    # Model versions being compared
    control_version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False)
    treatment_version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False)
    
    # Traffic split
    control_traffic_percent = Column(Float, default=50.0)
    treatment_traffic_percent = Column(Float, default=50.0)
    
    # Test configuration
    metric_name = Column(String(128), nullable=False)  # Primary metric to compare
    secondary_metrics = Column(ARRAY(String), default=list)
    min_sample_size = Column(Integer, default=1000)
    confidence_level = Column(Float, default=0.95)
    
    # Status
    status = Column(String(32), default="draft")  # draft, running, paused, completed, cancelled
    
    # Timeline
    scheduled_start = Column(DateTime, nullable=True)
    scheduled_end = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    
    # Results
    winner = Column(String(32), nullable=True)  # control, treatment, inconclusive
    control_metric_value = Column(Float, nullable=True)
    treatment_metric_value = Column(Float, nullable=True)
    relative_improvement = Column(Float, nullable=True)
    p_value = Column(Float, nullable=True)
    is_significant = Column(Boolean, nullable=True)
    
    # Sample sizes
    control_sample_size = Column(Integer, default=0)
    treatment_sample_size = Column(Integer, default=0)
    
    # Ownership
    created_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_ab_test_status", "status"),
        CheckConstraint(
            "control_traffic_percent + treatment_traffic_percent <= 100",
            name="chk_traffic_total"
        ),
    )


# ================================================================
# Model Metrics History
# ================================================================

class ModelMetricsHistory(Base):
    """
    Historical metrics for model performance tracking.
    """
    __tablename__ = "model_metrics_history"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False)
    
    # Metric details
    metric_name = Column(String(128), nullable=False)
    metric_value = Column(Float, nullable=False)
    metric_type = Column(String(64), nullable=True)  # training, validation, test, production
    
    # Context
    dataset_id = Column(String(128), nullable=True)
    sample_size = Column(Integer, nullable=True)
    
    # Timestamp
    recorded_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_metrics_version_name", "version_id", "metric_name"),
        Index("idx_metrics_recorded_at", "recorded_at"),
    )


# ================================================================
# Model Lineage
# ================================================================

class ModelLineage(Base):
    """
    Tracks model lineage and provenance.
    """
    __tablename__ = "model_lineage"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Source
    source_type = Column(String(64), nullable=False)  # model, dataset, feature_set, experiment
    source_id = Column(String(128), nullable=False)
    source_name = Column(String(256), nullable=True)
    source_version = Column(String(64), nullable=True)
    
    # Target
    target_type = Column(String(64), nullable=False)  # model, endpoint, prediction
    target_id = Column(String(128), nullable=False)
    target_name = Column(String(256), nullable=True)
    target_version = Column(String(64), nullable=True)
    
    # Relationship
    relationship_type = Column(String(64), nullable=False)  # trained_on, derived_from, used_by
    
    # Metadata
    description = Column(Text, nullable=True)
    metadata = Column(JSONB, default=dict)
    
    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_lineage_source", "source_type", "source_id"),
        Index("idx_lineage_target", "target_type", "target_id"),
    )


# ================================================================
# Inference Log
# ================================================================

class InferenceLog(Base):
    """
    Log of inference requests for monitoring and debugging.
    """
    __tablename__ = "inference_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    endpoint_id = Column(UUID(as_uuid=True), ForeignKey("model_endpoints.id"), nullable=False)
    version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False)
    
    # Request details
    request_id = Column(String(128), nullable=False, unique=True)
    input_hash = Column(String(64), nullable=True)  # Hash of input for caching
    
    # Response details
    status_code = Column(Integer, nullable=False)
    latency_ms = Column(Float, nullable=False)
    
    # Error tracking
    is_error = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)
    error_type = Column(String(128), nullable=True)
    
    # Prediction tracking
    prediction_hash = Column(String(64), nullable=True)
    confidence_score = Column(Float, nullable=True)
    
    # Ground truth (for later feedback)
    ground_truth = Column(JSONB, nullable=True)
    feedback_received_at = Column(DateTime, nullable=True)
    
    # Metadata
    user_id = Column(String(128), nullable=True)
    metadata = Column(JSONB, default=dict)
    
    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_inference_endpoint", "endpoint_id"),
        Index("idx_inference_created_at", "created_at"),
        Index("idx_inference_is_error", "is_error"),
    )


# ================================================================
# Model Alert
# ================================================================

class ModelAlert(Base):
    """
    Alerts and notifications for model issues.
    """
    __tablename__ = "model_alerts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Alert target
    model_id = Column(UUID(as_uuid=True), ForeignKey("registered_models.id"), nullable=True)
    version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=True)
    deployment_id = Column(UUID(as_uuid=True), ForeignKey("model_deployments.id"), nullable=True)
    endpoint_id = Column(UUID(as_uuid=True), ForeignKey("model_endpoints.id"), nullable=True)
    
    # Alert details
    alert_type = Column(String(64), nullable=False)  # drift, performance, latency, error_rate
    severity = Column(String(32), nullable=False)  # low, medium, high, critical
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    
    # Alert data
    metric_name = Column(String(128), nullable=True)
    metric_value = Column(Float, nullable=True)
    threshold_value = Column(Float, nullable=True)
    
    # Status
    status = Column(String(32), default="active")  # active, acknowledged, resolved
    
    # Resolution
    acknowledged_by = Column(String(128), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(128), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolution_notes = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_alert_status", "status"),
        Index("idx_alert_severity", "severity"),
        Index("idx_alert_type", "alert_type"),
    )


# ================================================================
# Model Tag
# ================================================================

class ModelTag(Base):
    """
    Tags for organizing and searching models.
    """
    __tablename__ = "model_tags"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(128), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    color = Column(String(7), nullable=True)  # Hex color code
    
    # Usage count (denormalized for performance)
    usage_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String(128), nullable=True)


# ================================================================
# Model Comparison
# ================================================================

class ModelComparison(Base):
    """
    Saved model comparisons for analysis.
    """
    __tablename__ = "model_comparisons"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    
    # Versions being compared
    version_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False)
    
    # Comparison configuration
    metrics = Column(ARRAY(String), nullable=False)
    dataset_id = Column(String(128), nullable=True)
    
    # Results
    results = Column(JSONB, default=dict)
    winner_version_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Ownership
    created_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_comparison_created_at", "created_at"),
    )

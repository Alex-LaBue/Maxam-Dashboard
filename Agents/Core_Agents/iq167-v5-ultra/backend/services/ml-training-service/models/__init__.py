"""
IQ-167 V5.0 ULTRA - ML Training Service Database Models
SQLAlchemy models for experiments, training jobs, models, and features.
"""

import enum
from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import uuid4

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text,
    ForeignKey, Enum, JSON, Index, UniqueConstraint, Numeric,
    BigInteger, LargeBinary
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB
from sqlalchemy.orm import relationship

from database import Base


# ============================================================
# Enums
# ============================================================

class ExperimentStatus(enum.Enum):
    """Experiment lifecycle status."""
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class RunStatus(enum.Enum):
    """Experiment run status."""
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class JobStatus(enum.Enum):
    """Training job status."""
    PENDING = "pending"
    QUEUED = "queued"
    INITIALIZING = "initializing"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class JobType(enum.Enum):
    """Training job type."""
    TRAINING = "training"
    HPO = "hpo"
    DISTRIBUTED = "distributed"
    FINE_TUNING = "fine_tuning"
    EVALUATION = "evaluation"
    INFERENCE = "inference"


class ModelStage(enum.Enum):
    """Model lifecycle stage."""
    NONE = "none"
    STAGING = "staging"
    PRODUCTION = "production"
    ARCHIVED = "archived"


class ModelFramework(enum.Enum):
    """Supported ML frameworks."""
    PYTORCH = "pytorch"
    TENSORFLOW = "tensorflow"
    SKLEARN = "sklearn"
    XGBOOST = "xgboost"
    LIGHTGBM = "lightgbm"
    CATBOOST = "catboost"
    TRANSFORMERS = "transformers"
    PROPHET = "prophet"
    ONNX = "onnx"
    CUSTOM = "custom"


class ModelType(enum.Enum):
    """Model type classification."""
    CLASSIFIER = "classifier"
    REGRESSOR = "regressor"
    FORECASTER = "forecaster"
    RECOMMENDER = "recommender"
    CLUSTERING = "clustering"
    ANOMALY_DETECTION = "anomaly_detection"
    REINFORCEMENT = "reinforcement"
    GENERATIVE = "generative"
    EMBEDDING = "embedding"
    CUSTOM = "custom"


class FeatureType(enum.Enum):
    """Feature data type."""
    NUMERIC = "numeric"
    CATEGORICAL = "categorical"
    BOOLEAN = "boolean"
    TIMESTAMP = "timestamp"
    EMBEDDING = "embedding"
    TEXT = "text"
    IMAGE = "image"
    ARRAY = "array"


class FeatureStatus(enum.Enum):
    """Feature status."""
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    EXPERIMENTAL = "experimental"


class DeploymentStatus(enum.Enum):
    """Model deployment status."""
    PENDING = "pending"
    DEPLOYING = "deploying"
    RUNNING = "running"
    FAILED = "failed"
    STOPPED = "stopped"
    SCALING = "scaling"


class ABTestStatus(enum.Enum):
    """A/B test status."""
    DRAFT = "draft"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


# ============================================================
# Experiment Models
# ============================================================

class Experiment(Base):
    """Experiment for organizing related training runs."""
    __tablename__ = "experiments"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False, unique=True)
    description = Column(Text)
    status = Column(Enum(ExperimentStatus), default=ExperimentStatus.ACTIVE)
    
    # Experiment configuration
    objective = Column(String(100))  # minimize, maximize
    primary_metric = Column(String(100))  # e.g., "val_loss", "accuracy"
    
    # Tags and metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Ownership
    owner_id = Column(UUID(as_uuid=True))
    team_id = Column(UUID(as_uuid=True))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    runs = relationship("ExperimentRun", back_populates="experiment", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index('idx_experiments_status', 'status'),
        Index('idx_experiments_owner', 'owner_id'),
    )


class ExperimentRun(Base):
    """Individual training run within an experiment."""
    __tablename__ = "experiment_runs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    experiment_id = Column(UUID(as_uuid=True), ForeignKey("experiments.id"), nullable=False)
    run_name = Column(String(200))
    run_number = Column(Integer)
    
    # Status
    status = Column(Enum(RunStatus), default=RunStatus.QUEUED)
    
    # Configuration
    hyperparameters = Column(JSONB, default={})
    config = Column(JSONB, default={})
    
    # Metrics
    metrics = Column(JSONB, default={})  # Final metrics
    metric_history = Column(JSONB, default={})  # Time series of metrics
    
    # Artifacts
    artifacts = Column(JSONB, default={})  # Artifact paths
    
    # Resource usage
    cpu_hours = Column(Float)
    gpu_hours = Column(Float)
    memory_gb_hours = Column(Float)
    
    # Error info
    error_message = Column(Text)
    error_traceback = Column(Text)
    
    # Parent run for nested runs (HPO trials)
    parent_run_id = Column(UUID(as_uuid=True), ForeignKey("experiment_runs.id"))
    
    # Source info
    source_type = Column(String(50))  # git, local, notebook
    source_name = Column(String(500))  # git repo or file path
    source_version = Column(String(100))  # git commit hash
    
    # Tags
    tags = Column(ARRAY(String), default=[])
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime)
    ended_at = Column(DateTime)
    
    # Relationships
    experiment = relationship("Experiment", back_populates="runs")
    job = relationship("TrainingJob", back_populates="run", uselist=False)
    model_versions = relationship("ModelVersion", back_populates="run")
    
    __table_args__ = (
        Index('idx_runs_experiment', 'experiment_id'),
        Index('idx_runs_status', 'status'),
        Index('idx_runs_created', 'created_at'),
    )


# ============================================================
# Training Job Models
# ============================================================

class TrainingJob(Base):
    """Training job execution details."""
    __tablename__ = "training_jobs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    job_name = Column(String(200), nullable=False)
    job_type = Column(Enum(JobType), default=JobType.TRAINING)
    status = Column(Enum(JobStatus), default=JobStatus.PENDING)
    
    # Run association
    run_id = Column(UUID(as_uuid=True), ForeignKey("experiment_runs.id"))
    
    # Job configuration
    framework = Column(Enum(ModelFramework))
    entry_point = Column(String(500))  # Script or module to run
    arguments = Column(JSONB, default={})
    environment = Column(JSONB, default={})  # Env variables
    
    # Resource configuration
    cpu_request = Column(Float, default=1.0)
    cpu_limit = Column(Float, default=4.0)
    memory_request_gb = Column(Float, default=4.0)
    memory_limit_gb = Column(Float, default=16.0)
    gpu_count = Column(Integer, default=0)
    gpu_type = Column(String(50))  # nvidia-tesla-v100, nvidia-a100, etc.
    
    # Distributed training
    is_distributed = Column(Boolean, default=False)
    num_workers = Column(Integer, default=1)
    worker_config = Column(JSONB, default={})
    
    # HPO configuration
    is_hpo = Column(Boolean, default=False)
    hpo_config = Column(JSONB, default={})  # Search space, algorithm, etc.
    
    # Progress tracking
    progress = Column(Float, default=0.0)  # 0-100
    current_epoch = Column(Integer)
    total_epochs = Column(Integer)
    current_step = Column(BigInteger)
    total_steps = Column(BigInteger)
    
    # Execution details
    node_name = Column(String(200))
    pod_name = Column(String(200))
    container_id = Column(String(100))
    
    # Logs and output
    log_path = Column(String(500))
    output_path = Column(String(500))
    checkpoint_path = Column(String(500))
    
    # Error handling
    error_message = Column(Text)
    error_code = Column(String(50))
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    
    # Timeout
    timeout_seconds = Column(Integer, default=86400)  # 24 hours
    
    # Heartbeat
    last_heartbeat = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    queued_at = Column(DateTime)
    started_at = Column(DateTime)
    ended_at = Column(DateTime)
    
    # Relationships
    run = relationship("ExperimentRun", back_populates="job")
    
    __table_args__ = (
        Index('idx_jobs_status', 'status'),
        Index('idx_jobs_type', 'job_type'),
        Index('idx_jobs_created', 'created_at'),
    )


# ============================================================
# Model Registry Models
# ============================================================

class Model(Base):
    """Registered model in the model registry."""
    __tablename__ = "models"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False, unique=True)
    description = Column(Text)
    
    # Model classification
    model_type = Column(Enum(ModelType))
    framework = Column(Enum(ModelFramework))
    
    # Tags and metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Ownership
    owner_id = Column(UUID(as_uuid=True))
    team_id = Column(UUID(as_uuid=True))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    versions = relationship("ModelVersion", back_populates="model", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index('idx_models_type', 'model_type'),
        Index('idx_models_owner', 'owner_id'),
    )


class ModelVersion(Base):
    """Specific version of a registered model."""
    __tablename__ = "model_versions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    model_id = Column(UUID(as_uuid=True), ForeignKey("models.id"), nullable=False)
    version = Column(Integer, nullable=False)
    
    # Stage
    stage = Column(Enum(ModelStage), default=ModelStage.NONE)
    
    # Source
    run_id = Column(UUID(as_uuid=True), ForeignKey("experiment_runs.id"))
    
    # Artifacts
    artifact_path = Column(String(500), nullable=False)
    artifact_size_bytes = Column(BigInteger)
    artifact_hash = Column(String(64))  # SHA-256
    
    # Model signature
    input_schema = Column(JSONB)  # Input feature schema
    output_schema = Column(JSONB)  # Output schema
    
    # Performance metrics
    metrics = Column(JSONB, default={})
    
    # Requirements
    requirements = Column(JSONB, default={})  # pip requirements
    conda_env = Column(JSONB, default={})  # Conda environment
    
    # Metadata
    description = Column(Text)
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Approval
    approved_by = Column(UUID(as_uuid=True))
    approved_at = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    model = relationship("Model", back_populates="versions")
    run = relationship("ExperimentRun", back_populates="model_versions")
    deployments = relationship("Deployment", back_populates="model_version")
    
    __table_args__ = (
        UniqueConstraint('model_id', 'version', name='uq_model_version'),
        Index('idx_versions_model', 'model_id'),
        Index('idx_versions_stage', 'stage'),
    )


# ============================================================
# Feature Store Models
# ============================================================

class FeatureSet(Base):
    """Collection of related features."""
    __tablename__ = "feature_sets"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False, unique=True)
    description = Column(Text)
    
    # Entity
    entity_name = Column(String(100), nullable=False)  # e.g., "user", "asset", "market"
    entity_id_column = Column(String(100), default="entity_id")
    
    # Time configuration
    timestamp_column = Column(String(100), default="event_timestamp")
    ttl_days = Column(Integer)
    
    # Source
    source_type = Column(String(50))  # batch, stream, request
    source_config = Column(JSONB, default={})
    
    # Computation
    computation_mode = Column(String(50), default="batch")  # batch, stream, on_demand
    schedule = Column(String(50))  # Cron expression
    
    # Tags and metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Ownership
    owner_id = Column(UUID(as_uuid=True))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    features = relationship("Feature", back_populates="feature_set", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index('idx_feature_sets_entity', 'entity_name'),
    )


class Feature(Base):
    """Individual feature definition."""
    __tablename__ = "features"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    feature_set_id = Column(UUID(as_uuid=True), ForeignKey("feature_sets.id"), nullable=False)
    
    name = Column(String(200), nullable=False)
    description = Column(Text)
    
    # Type
    dtype = Column(Enum(FeatureType), default=FeatureType.NUMERIC)
    status = Column(Enum(FeatureStatus), default=FeatureStatus.ACTIVE)
    
    # Value constraints
    nullable = Column(Boolean, default=True)
    default_value = Column(String(200))
    
    # For categorical features
    categories = Column(ARRAY(String))
    
    # For numeric features
    min_value = Column(Float)
    max_value = Column(Float)
    
    # For embedding features
    embedding_dim = Column(Integer)
    
    # Transformation
    transformation = Column(JSONB)  # Feature transformation config
    
    # Statistics
    statistics = Column(JSONB, default={})  # mean, std, min, max, etc.
    
    # Tags and metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    feature_set = relationship("FeatureSet", back_populates="features")
    
    __table_args__ = (
        UniqueConstraint('feature_set_id', 'name', name='uq_feature_name'),
        Index('idx_features_status', 'status'),
    )


class FeatureValue(Base):
    """Materialized feature values (for online serving)."""
    __tablename__ = "feature_values"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    feature_set_id = Column(UUID(as_uuid=True), nullable=False)
    entity_id = Column(String(200), nullable=False)
    
    # Values
    values = Column(JSONB, nullable=False)  # {feature_name: value}
    
    # Timestamp
    event_timestamp = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index('idx_feature_values_entity', 'feature_set_id', 'entity_id'),
        Index('idx_feature_values_timestamp', 'event_timestamp'),
    )


# ============================================================
# Deployment Models
# ============================================================

class Deployment(Base):
    """Model deployment instance."""
    __tablename__ = "deployments"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False, unique=True)
    
    # Model
    model_version_id = Column(UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False)
    
    # Status
    status = Column(Enum(DeploymentStatus), default=DeploymentStatus.PENDING)
    
    # Configuration
    endpoint_url = Column(String(500))
    replicas = Column(Integer, default=1)
    min_replicas = Column(Integer, default=1)
    max_replicas = Column(Integer, default=5)
    
    # Resources per replica
    cpu_request = Column(Float, default=0.5)
    cpu_limit = Column(Float, default=2.0)
    memory_request_gb = Column(Float, default=1.0)
    memory_limit_gb = Column(Float, default=4.0)
    gpu_count = Column(Integer, default=0)
    
    # Autoscaling
    autoscale_enabled = Column(Boolean, default=True)
    autoscale_metric = Column(String(50), default="cpu")
    autoscale_target = Column(Integer, default=70)
    
    # Traffic
    traffic_percent = Column(Integer, default=100)
    
    # Health check
    health_endpoint = Column(String(100), default="/health")
    health_interval_seconds = Column(Integer, default=30)
    
    # Environment
    environment = Column(JSONB, default={})
    
    # Metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Error info
    error_message = Column(Text)
    
    # Ownership
    owner_id = Column(UUID(as_uuid=True))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    deployed_at = Column(DateTime)
    
    # Relationships
    model_version = relationship("ModelVersion", back_populates="deployments")
    
    __table_args__ = (
        Index('idx_deployments_status', 'status'),
        Index('idx_deployments_model', 'model_version_id'),
    )


# ============================================================
# A/B Testing Models
# ============================================================

class ABTest(Base):
    """A/B test for comparing model versions."""
    __tablename__ = "ab_tests"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    
    # Status
    status = Column(Enum(ABTestStatus), default=ABTestStatus.DRAFT)
    
    # Control and treatment
    control_deployment_id = Column(UUID(as_uuid=True), ForeignKey("deployments.id"), nullable=False)
    treatment_deployment_id = Column(UUID(as_uuid=True), ForeignKey("deployments.id"), nullable=False)
    
    # Traffic split
    treatment_traffic_percent = Column(Integer, default=50)
    
    # Success metric
    primary_metric = Column(String(100), nullable=False)
    secondary_metrics = Column(ARRAY(String), default=[])
    
    # Statistical configuration
    min_sample_size = Column(Integer, default=1000)
    confidence_level = Column(Float, default=0.95)
    minimum_detectable_effect = Column(Float, default=0.05)
    
    # Duration
    max_duration_days = Column(Integer, default=30)
    
    # Results
    results = Column(JSONB, default={})
    winner = Column(String(50))  # control, treatment, inconclusive
    
    # Ownership
    owner_id = Column(UUID(as_uuid=True))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime)
    ended_at = Column(DateTime)
    
    __table_args__ = (
        Index('idx_ab_tests_status', 'status'),
    )


class ABTestMetric(Base):
    """Metrics collected during A/B test."""
    __tablename__ = "ab_test_metrics"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    ab_test_id = Column(UUID(as_uuid=True), ForeignKey("ab_tests.id"), nullable=False)
    
    # Variant
    variant = Column(String(50), nullable=False)  # control, treatment
    
    # Metric
    metric_name = Column(String(100), nullable=False)
    metric_value = Column(Float, nullable=False)
    
    # Context
    request_id = Column(UUID(as_uuid=True))
    user_id = Column(UUID(as_uuid=True))
    
    # Timestamp
    recorded_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index('idx_ab_metrics_test', 'ab_test_id'),
        Index('idx_ab_metrics_variant', 'ab_test_id', 'variant'),
    )


# ============================================================
# Audit and History
# ============================================================

class MLAuditLog(Base):
    """Audit log for ML operations."""
    __tablename__ = "ml_audit_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Action
    action = Column(String(100), nullable=False)
    resource_type = Column(String(50), nullable=False)  # experiment, model, deployment, etc.
    resource_id = Column(UUID(as_uuid=True))
    
    # Details
    description = Column(Text)
    old_value = Column(JSONB)
    new_value = Column(JSONB)
    
    # User
    user_id = Column(UUID(as_uuid=True))
    user_email = Column(String(255))
    
    # Request context
    ip_address = Column(String(50))
    user_agent = Column(String(500))
    
    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index('idx_audit_resource', 'resource_type', 'resource_id'),
        Index('idx_audit_created', 'created_at'),
    )


# Export all models
__all__ = [
    # Enums
    "ExperimentStatus", "RunStatus", "JobStatus", "JobType",
    "ModelStage", "ModelFramework", "ModelType",
    "FeatureType", "FeatureStatus", "DeploymentStatus", "ABTestStatus",
    # Models
    "Experiment", "ExperimentRun", "TrainingJob",
    "Model", "ModelVersion",
    "FeatureSet", "Feature", "FeatureValue",
    "Deployment", "ABTest", "ABTestMetric",
    "MLAuditLog"
]

"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Database Models.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Column, String, Text, Integer, Float, Boolean, DateTime,
    ForeignKey, Index, JSON, BigInteger, Enum, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, ARRAY, JSONB
from sqlalchemy.orm import relationship

from database import Base


# ================================================================
# Project Model
# ================================================================

class Project(Base):
    """Project containing experiments."""
    __tablename__ = "projects"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(256), unique=True, nullable=False, index=True)
    description = Column(Text)
    owner = Column(String(128))
    team = Column(String(128))
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    is_active = Column(Boolean, default=True)
    
    # Statistics
    experiment_count = Column(Integer, default=0)
    run_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    experiments = relationship("Experiment", back_populates="project", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_projects_owner", "owner"),
        Index("idx_projects_team", "team"),
    )


# ================================================================
# Experiment Model
# ================================================================

class Experiment(Base):
    """Experiment grouping related runs."""
    __tablename__ = "experiments"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id = Column(PGUUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(256), nullable=False, index=True)
    description = Column(Text)
    experiment_type = Column(String(64), default="training")
    
    # Configuration
    hypothesis = Column(Text)
    objective_metric = Column(String(128))
    objective_direction = Column(String(16), default="minimize")
    
    # Ownership
    owner = Column(String(128))
    tags = Column(ARRAY(String), default=[])
    labels = Column(JSONB, default={})
    metadata = Column(JSONB, default={})
    
    # Status
    status = Column(String(32), default="active")
    is_archived = Column(Boolean, default=False)
    
    # Statistics
    run_count = Column(Integer, default=0)
    completed_runs = Column(Integer, default=0)
    best_run_id = Column(PGUUID(as_uuid=True))
    best_metric_value = Column(Float)
    
    # External Integrations
    mlflow_experiment_id = Column(String(64))
    wandb_project = Column(String(128))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="experiments")
    runs = relationship("Run", back_populates="experiment", cascade="all, delete-orphan")
    
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_experiment_project_name"),
        Index("idx_experiments_project", "project_id"),
        Index("idx_experiments_type", "experiment_type"),
        Index("idx_experiments_status", "status"),
    )


# ================================================================
# Run Model
# ================================================================

class Run(Base):
    """Individual experiment run."""
    __tablename__ = "runs"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    experiment_id = Column(PGUUID(as_uuid=True), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False)
    run_name = Column(String(256), index=True)
    run_number = Column(Integer)
    
    # Status
    status = Column(String(32), default="scheduled")
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    duration_seconds = Column(Float)
    
    # Configuration
    source_type = Column(String(32))  # notebook, script, job, etc.
    source_name = Column(String(256))
    source_version = Column(String(64))
    entry_point = Column(String(256))
    
    # User Info
    user_id = Column(String(128))
    user_name = Column(String(128))
    
    # Git Info
    git_commit = Column(String(64))
    git_branch = Column(String(128))
    git_repo_url = Column(String(512))
    git_is_dirty = Column(Boolean)
    
    # Environment
    python_version = Column(String(16))
    platform = Column(String(64))
    hostname = Column(String(256))
    
    # Tags and Metadata
    tags = Column(ARRAY(String), default=[])
    notes = Column(Text)
    metadata = Column(JSONB, default={})
    
    # Error Info
    error_message = Column(Text)
    error_traceback = Column(Text)
    
    # External Integrations
    mlflow_run_id = Column(String(64))
    wandb_run_id = Column(String(64))
    
    # Parent Run (for nested runs)
    parent_run_id = Column(PGUUID(as_uuid=True), ForeignKey("runs.id"))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    experiment = relationship("Experiment", back_populates="runs")
    parameters = relationship("RunParameter", back_populates="run", cascade="all, delete-orphan")
    metrics = relationship("RunMetric", back_populates="run", cascade="all, delete-orphan")
    artifacts = relationship("RunArtifact", back_populates="run", cascade="all, delete-orphan")
    child_runs = relationship("Run", backref="parent_run", remote_side=[id])
    
    __table_args__ = (
        Index("idx_runs_experiment", "experiment_id"),
        Index("idx_runs_status", "status"),
        Index("idx_runs_start_time", "start_time"),
        Index("idx_runs_user", "user_id"),
    )


# ================================================================
# Run Parameter Model
# ================================================================

class RunParameter(Base):
    """Parameters logged for a run."""
    __tablename__ = "run_parameters"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id = Column(PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    key = Column(String(256), nullable=False)
    value = Column(Text, nullable=False)
    value_type = Column(String(32), default="string")
    
    # Relationships
    run = relationship("Run", back_populates="parameters")
    
    __table_args__ = (
        UniqueConstraint("run_id", "key", name="uq_run_parameter"),
        Index("idx_run_parameters_run", "run_id"),
        Index("idx_run_parameters_key", "key"),
    )


# ================================================================
# Run Metric Model
# ================================================================

class RunMetric(Base):
    """Metrics logged for a run."""
    __tablename__ = "run_metrics"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id = Column(PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    key = Column(String(256), nullable=False)
    value = Column(Float, nullable=False)
    step = Column(Integer)
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    run = relationship("Run", back_populates="metrics")
    
    __table_args__ = (
        Index("idx_run_metrics_run", "run_id"),
        Index("idx_run_metrics_key", "key"),
        Index("idx_run_metrics_step", "step"),
        Index("idx_run_metrics_run_key", "run_id", "key"),
    )


# ================================================================
# Run Artifact Model
# ================================================================

class RunArtifact(Base):
    """Artifacts associated with a run."""
    __tablename__ = "run_artifacts"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id = Column(PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    path = Column(String(512), nullable=False)
    filename = Column(String(256), nullable=False)
    artifact_type = Column(String(64))
    size_bytes = Column(BigInteger)
    checksum = Column(String(64))
    storage_uri = Column(String(1024))
    content_type = Column(String(128))
    metadata = Column(JSONB, default={})
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    run = relationship("Run", back_populates="artifacts")
    
    __table_args__ = (
        Index("idx_run_artifacts_run", "run_id"),
        Index("idx_run_artifacts_type", "artifact_type"),
    )


# ================================================================
# Hyperparameter Study Model
# ================================================================

class HyperparameterStudy(Base):
    """Hyperparameter optimization study."""
    __tablename__ = "hyperparameter_studies"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    experiment_id = Column(PGUUID(as_uuid=True), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(256), nullable=False)
    description = Column(Text)
    
    # Optimization Configuration
    objective_metric = Column(String(128), nullable=False)
    direction = Column(String(16), default="minimize")
    search_algorithm = Column(String(32), default="bayesian")
    
    # Search Space
    search_space = Column(JSONB, nullable=False)
    
    # Limits
    max_trials = Column(Integer, default=100)
    max_concurrent_trials = Column(Integer, default=5)
    timeout_hours = Column(Float)
    
    # Pruning Configuration
    pruning_enabled = Column(Boolean, default=True)
    pruning_strategy = Column(String(32), default="median")
    pruning_warmup_steps = Column(Integer, default=10)
    
    # Status
    status = Column(String(32), default="created")
    
    # Results
    trial_count = Column(Integer, default=0)
    completed_trials = Column(Integer, default=0)
    best_trial_id = Column(PGUUID(as_uuid=True))
    best_value = Column(Float)
    best_params = Column(JSONB)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    
    # Relationships
    trials = relationship("Trial", back_populates="study", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_studies_experiment", "experiment_id"),
        Index("idx_studies_status", "status"),
    )


# ================================================================
# Trial Model
# ================================================================

class Trial(Base):
    """Individual trial in a hyperparameter study."""
    __tablename__ = "trials"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    study_id = Column(PGUUID(as_uuid=True), ForeignKey("hyperparameter_studies.id", ondelete="CASCADE"), nullable=False)
    run_id = Column(PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL"))
    trial_number = Column(Integer, nullable=False)
    
    # Parameters
    params = Column(JSONB, nullable=False)
    
    # Status
    status = Column(String(32), default="waiting")
    
    # Results
    objective_value = Column(Float)
    intermediate_values = Column(JSONB, default=[])
    user_attrs = Column(JSONB, default={})
    system_attrs = Column(JSONB, default={})
    
    # Pruning
    is_pruned = Column(Boolean, default=False)
    pruned_step = Column(Integer)
    
    # Timing
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    duration_seconds = Column(Float)
    
    # Error Info
    error_message = Column(Text)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    study = relationship("HyperparameterStudy", back_populates="trials")
    
    __table_args__ = (
        UniqueConstraint("study_id", "trial_number", name="uq_trial_number"),
        Index("idx_trials_study", "study_id"),
        Index("idx_trials_status", "status"),
    )


# ================================================================
# Comparison Model
# ================================================================

class Comparison(Base):
    """Saved run comparison."""
    __tablename__ = "comparisons"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(256), nullable=False)
    description = Column(Text)
    experiment_id = Column(PGUUID(as_uuid=True), ForeignKey("experiments.id", ondelete="CASCADE"))
    
    # Run IDs to compare
    run_ids = Column(ARRAY(PGUUID(as_uuid=True)), nullable=False)
    
    # Configuration
    metrics_to_compare = Column(ARRAY(String), default=[])
    params_to_compare = Column(ARRAY(String), default=[])
    
    # Creator
    created_by = Column(String(128))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    __table_args__ = (
        Index("idx_comparisons_experiment", "experiment_id"),
    )


# ================================================================
# Notification Model
# ================================================================

class Notification(Base):
    """Notification configuration."""
    __tablename__ = "notifications"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(256), nullable=False)
    entity_type = Column(String(32), nullable=False)  # experiment, run, study
    entity_id = Column(PGUUID(as_uuid=True), nullable=False)
    
    # Trigger Configuration
    trigger_event = Column(String(64), nullable=False)  # run_completed, run_failed, study_completed
    condition = Column(JSONB)  # Optional condition
    
    # Channel Configuration
    channel_type = Column(String(32), nullable=False)  # slack, email, webhook
    channel_config = Column(JSONB, nullable=False)
    
    # Status
    is_enabled = Column(Boolean, default=True)
    last_triggered_at = Column(DateTime)
    trigger_count = Column(Integer, default=0)
    
    # Creator
    created_by = Column(String(128))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_notifications_entity", "entity_type", "entity_id"),
    )


# ================================================================
# Checkpoint Model
# ================================================================

class Checkpoint(Base):
    """Model checkpoint saved during training."""
    __tablename__ = "checkpoints"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id = Column(PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    
    # Checkpoint Info
    name = Column(String(256))
    step = Column(Integer)
    epoch = Column(Integer)
    
    # Metrics at Checkpoint
    metrics = Column(JSONB, default={})
    
    # Storage
    storage_uri = Column(String(1024), nullable=False)
    size_bytes = Column(BigInteger)
    checksum = Column(String(64))
    
    # Flags
    is_best = Column(Boolean, default=False)
    is_final = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    __table_args__ = (
        Index("idx_checkpoints_run", "run_id"),
        Index("idx_checkpoints_step", "step"),
    )


# ================================================================
# Tag Model
# ================================================================

class Tag(Base):
    """Reusable tags."""
    __tablename__ = "tags"
    
    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(128), unique=True, nullable=False, index=True)
    description = Column(Text)
    color = Column(String(7))  # Hex color
    usage_count = Column(Integer, default=0)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


# Export all models
__all__ = [
    "Project",
    "Experiment",
    "Run",
    "RunParameter",
    "RunMetric",
    "RunArtifact",
    "HyperparameterStudy",
    "Trial",
    "Comparison",
    "Notification",
    "Checkpoint",
    "Tag"
]

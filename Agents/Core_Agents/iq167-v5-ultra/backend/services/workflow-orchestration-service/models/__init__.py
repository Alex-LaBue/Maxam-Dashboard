"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Models

SQLAlchemy models for workflows, tasks, DAGs, schedules, and execution history.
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
# Workflow Definition Models
# =============================================================================

class WorkflowDefinition(Base):
    """Workflow definition template."""
    
    __tablename__ = "workflow_definitions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text)
    version = Column(String(50), default="1.0.0")
    
    # Workflow type and category
    workflow_type = Column(String(50), nullable=False)
    category = Column(String(50))
    
    # DAG definition
    dag_definition = Column(JSONB, nullable=False)
    
    # Default configuration
    default_params = Column(JSONB, default={})
    default_timeout_seconds = Column(Integer, default=3600)
    default_priority = Column(String(20), default="medium")
    
    # Concurrency control
    concurrency_policy = Column(String(20), default="allow")
    max_concurrent_runs = Column(Integer, default=10)
    
    # Retry configuration
    retry_strategy = Column(String(20), default="exponential")
    max_retries = Column(Integer, default=3)
    retry_delay_seconds = Column(Integer, default=30)
    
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
    tasks = relationship("TaskDefinition", back_populates="workflow", cascade="all, delete-orphan")
    runs = relationship("WorkflowRun", back_populates="definition")
    schedules = relationship("WorkflowSchedule", back_populates="workflow")
    
    __table_args__ = (
        Index("idx_workflow_def_type", "workflow_type"),
        Index("idx_workflow_def_category", "category"),
        Index("idx_workflow_def_active", "is_active"),
        Index("idx_workflow_def_tags", "tags", postgresql_using="gin"),
    )


class TaskDefinition(Base):
    """Task definition within a workflow."""
    
    __tablename__ = "task_definitions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_id = Column(String(36), ForeignKey("workflow_definitions.id", ondelete="CASCADE"), nullable=False)
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    
    # Task type and configuration
    task_type = Column(String(50), nullable=False)
    executor_type = Column(String(50), nullable=False)
    
    # Execution configuration
    config = Column(JSONB, default={})
    input_schema = Column(JSONB, default={})
    output_schema = Column(JSONB, default={})
    
    # Dependencies (task IDs this depends on)
    dependencies = Column(ARRAY(String), default=[])
    
    # Timeout and retry
    timeout_seconds = Column(Integer, default=300)
    retry_count = Column(Integer, default=3)
    retry_delay_seconds = Column(Integer, default=30)
    
    # Conditional execution
    run_condition = Column(Text)  # Expression for conditional execution
    skip_on_failure = Column(Boolean, default=False)
    
    # Position in DAG
    position_x = Column(Integer, default=0)
    position_y = Column(Integer, default=0)
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    workflow = relationship("WorkflowDefinition", back_populates="tasks")
    
    __table_args__ = (
        UniqueConstraint("workflow_id", "name", name="uq_task_workflow_name"),
        Index("idx_task_def_workflow", "workflow_id"),
        Index("idx_task_def_type", "task_type"),
    )


# =============================================================================
# Workflow Execution Models
# =============================================================================

class WorkflowRun(Base):
    """Workflow execution instance."""
    
    __tablename__ = "workflow_runs"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    definition_id = Column(String(36), ForeignKey("workflow_definitions.id", ondelete="SET NULL"))
    
    # Run identification
    run_number = Column(Integer, nullable=False)
    run_key = Column(String(255), index=True)  # External correlation ID
    
    # Workflow snapshot (copy of definition at run time)
    workflow_name = Column(String(255), nullable=False)
    workflow_version = Column(String(50))
    dag_snapshot = Column(JSONB)
    
    # Status
    status = Column(String(20), nullable=False, default="pending")
    
    # Trigger information
    trigger_type = Column(String(50), nullable=False)
    triggered_by = Column(String(255))
    trigger_params = Column(JSONB, default={})
    
    # Execution parameters
    params = Column(JSONB, default={})
    priority = Column(String(20), default="medium")
    
    # Timing
    scheduled_at = Column(DateTime(timezone=True))
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    duration_seconds = Column(Float)
    
    # Progress tracking
    total_tasks = Column(Integer, default=0)
    completed_tasks = Column(Integer, default=0)
    failed_tasks = Column(Integer, default=0)
    skipped_tasks = Column(Integer, default=0)
    
    # Error information
    error_message = Column(Text)
    error_details = Column(JSONB)
    
    # State and context
    context = Column(JSONB, default={})
    state = Column(JSONB, default={})
    
    # Retry information
    attempt_number = Column(Integer, default=1)
    max_attempts = Column(Integer, default=3)
    parent_run_id = Column(String(36))  # If this is a retry
    
    # Metadata
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    definition = relationship("WorkflowDefinition", back_populates="runs")
    task_runs = relationship("TaskRun", back_populates="workflow_run", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_workflow_run_def", "definition_id"),
        Index("idx_workflow_run_status", "status"),
        Index("idx_workflow_run_trigger", "trigger_type"),
        Index("idx_workflow_run_scheduled", "scheduled_at"),
        Index("idx_workflow_run_started", "started_at"),
        Index("idx_workflow_run_created", "created_at"),
    )


class TaskRun(Base):
    """Task execution instance."""
    
    __tablename__ = "task_runs"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_run_id = Column(String(36), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False)
    task_definition_id = Column(String(36), ForeignKey("task_definitions.id", ondelete="SET NULL"))
    
    # Task identification
    task_name = Column(String(255), nullable=False)
    task_type = Column(String(50), nullable=False)
    executor_type = Column(String(50), nullable=False)
    
    # Status
    status = Column(String(20), nullable=False, default="pending")
    
    # Execution
    config = Column(JSONB, default={})
    input_data = Column(JSONB, default={})
    output_data = Column(JSONB, default={})
    
    # Timing
    queued_at = Column(DateTime(timezone=True))
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    duration_seconds = Column(Float)
    
    # Retry information
    attempt_number = Column(Integer, default=1)
    max_attempts = Column(Integer, default=3)
    
    # Error information
    error_message = Column(Text)
    error_details = Column(JSONB)
    error_traceback = Column(Text)
    
    # Executor information
    executor_id = Column(String(255))
    worker_id = Column(String(255))
    
    # Logs and metrics
    logs = Column(JSONB, default=[])
    metrics = Column(JSONB, default={})
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    workflow_run = relationship("WorkflowRun", back_populates="task_runs")
    
    __table_args__ = (
        Index("idx_task_run_workflow", "workflow_run_id"),
        Index("idx_task_run_status", "status"),
        Index("idx_task_run_type", "task_type"),
        Index("idx_task_run_started", "started_at"),
    )


# =============================================================================
# Scheduling Models
# =============================================================================

class WorkflowSchedule(Base):
    """Scheduled workflow configuration."""
    
    __tablename__ = "workflow_schedules"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_id = Column(String(36), ForeignKey("workflow_definitions.id", ondelete="CASCADE"), nullable=False)
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    
    # Schedule configuration
    cron_expression = Column(String(100), nullable=False)
    timezone = Column(String(50), default="UTC")
    
    # Execution parameters
    params = Column(JSONB, default={})
    priority = Column(String(20), default="medium")
    
    # Status
    is_enabled = Column(Boolean, default=True)
    is_paused = Column(Boolean, default=False)
    
    # Timing
    start_date = Column(DateTime(timezone=True))
    end_date = Column(DateTime(timezone=True))
    next_run_at = Column(DateTime(timezone=True))
    last_run_at = Column(DateTime(timezone=True))
    last_run_status = Column(String(20))
    
    # Statistics
    total_runs = Column(Integer, default=0)
    successful_runs = Column(Integer, default=0)
    failed_runs = Column(Integer, default=0)
    
    # Failure handling
    max_consecutive_failures = Column(Integer, default=5)
    consecutive_failures = Column(Integer, default=0)
    auto_disable_on_failure = Column(Boolean, default=True)
    
    # Catchup configuration
    catchup_enabled = Column(Boolean, default=False)
    max_catchup_runs = Column(Integer, default=10)
    
    # Metadata
    owner = Column(String(255))
    tags = Column(ARRAY(String), default=[])
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    workflow = relationship("WorkflowDefinition", back_populates="schedules")
    
    __table_args__ = (
        Index("idx_schedule_workflow", "workflow_id"),
        Index("idx_schedule_enabled", "is_enabled"),
        Index("idx_schedule_next_run", "next_run_at"),
    )


# =============================================================================
# Trigger Models
# =============================================================================

class WorkflowTrigger(Base):
    """Workflow trigger configuration."""
    
    __tablename__ = "workflow_triggers"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_id = Column(String(36), ForeignKey("workflow_definitions.id", ondelete="CASCADE"), nullable=False)
    
    name = Column(String(255), nullable=False)
    description = Column(Text)
    
    # Trigger type and configuration
    trigger_type = Column(String(50), nullable=False)
    config = Column(JSONB, default={})
    
    # Event trigger specific
    event_source = Column(String(255))
    event_type = Column(String(255))
    event_filter = Column(JSONB, default={})
    
    # Webhook trigger specific
    webhook_path = Column(String(500))
    webhook_secret = Column(String(255))
    
    # Execution parameters
    params = Column(JSONB, default={})
    priority = Column(String(20), default="medium")
    
    # Status
    is_enabled = Column(Boolean, default=True)
    
    # Statistics
    trigger_count = Column(Integer, default=0)
    last_triggered_at = Column(DateTime(timezone=True))
    
    # Rate limiting
    rate_limit_per_minute = Column(Integer)
    rate_limit_per_hour = Column(Integer)
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index("idx_trigger_workflow", "workflow_id"),
        Index("idx_trigger_type", "trigger_type"),
        Index("idx_trigger_enabled", "is_enabled"),
        Index("idx_trigger_webhook", "webhook_path"),
    )


# =============================================================================
# Event Models
# =============================================================================

class WorkflowEvent(Base):
    """Workflow execution events."""
    
    __tablename__ = "workflow_events"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # References
    workflow_run_id = Column(String(36), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False)
    task_run_id = Column(String(36), ForeignKey("task_runs.id", ondelete="CASCADE"))
    
    # Event details
    event_type = Column(String(100), nullable=False)
    event_name = Column(String(255), nullable=False)
    severity = Column(String(20), default="info")  # debug, info, warning, error, critical
    
    # Event data
    message = Column(Text)
    data = Column(JSONB, default={})
    
    # Source
    source = Column(String(255))
    source_type = Column(String(50))
    
    # Timestamp
    occurred_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index("idx_event_workflow_run", "workflow_run_id"),
        Index("idx_event_task_run", "task_run_id"),
        Index("idx_event_type", "event_type"),
        Index("idx_event_severity", "severity"),
        Index("idx_event_occurred", "occurred_at"),
    )


# =============================================================================
# Artifact Models
# =============================================================================

class WorkflowArtifact(Base):
    """Workflow artifacts (files, data) produced during execution."""
    
    __tablename__ = "workflow_artifacts"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # References
    workflow_run_id = Column(String(36), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False)
    task_run_id = Column(String(36), ForeignKey("task_runs.id", ondelete="CASCADE"))
    
    # Artifact details
    name = Column(String(255), nullable=False)
    artifact_type = Column(String(50), nullable=False)  # file, data, model, report
    
    # Storage
    storage_type = Column(String(50), nullable=False)  # s3, database, redis
    storage_path = Column(String(1000))
    storage_config = Column(JSONB, default={})
    
    # Size and format
    size_bytes = Column(Integer)
    content_type = Column(String(255))
    checksum = Column(String(64))
    
    # Inline data (for small artifacts)
    inline_data = Column(JSONB)
    
    # Expiry
    expires_at = Column(DateTime(timezone=True))
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index("idx_artifact_workflow_run", "workflow_run_id"),
        Index("idx_artifact_task_run", "task_run_id"),
        Index("idx_artifact_type", "artifact_type"),
    )


# =============================================================================
# Lock Models
# =============================================================================

class WorkflowLock(Base):
    """Distributed locks for workflow execution."""
    
    __tablename__ = "workflow_locks"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    lock_key = Column(String(500), nullable=False, unique=True)
    lock_type = Column(String(50), nullable=False)  # workflow, task, resource
    
    # Owner
    owner_id = Column(String(255), nullable=False)
    owner_type = Column(String(50))  # worker, scheduler, api
    
    # Lock status
    acquired_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    __table_args__ = (
        Index("idx_lock_key", "lock_key"),
        Index("idx_lock_expires", "expires_at"),
    )


# =============================================================================
# Metric Models
# =============================================================================

class WorkflowMetric(Base):
    """Workflow execution metrics."""
    
    __tablename__ = "workflow_metrics"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # References
    workflow_definition_id = Column(String(36), ForeignKey("workflow_definitions.id", ondelete="CASCADE"))
    workflow_run_id = Column(String(36), ForeignKey("workflow_runs.id", ondelete="CASCADE"))
    
    # Metric details
    metric_name = Column(String(255), nullable=False)
    metric_type = Column(String(50), nullable=False)  # counter, gauge, histogram, summary
    
    # Values
    value = Column(Float, nullable=False)
    unit = Column(String(50))
    
    # Labels/dimensions
    labels = Column(JSONB, default={})
    
    # Timestamp
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index("idx_metric_workflow_def", "workflow_definition_id"),
        Index("idx_metric_workflow_run", "workflow_run_id"),
        Index("idx_metric_name", "metric_name"),
        Index("idx_metric_recorded", "recorded_at"),
    )


# =============================================================================
# Queue Models
# =============================================================================

class TaskQueue(Base):
    """Task execution queue."""
    
    __tablename__ = "task_queue"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Task reference
    task_run_id = Column(String(36), ForeignKey("task_runs.id", ondelete="CASCADE"), nullable=False)
    workflow_run_id = Column(String(36), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False)
    
    # Queue configuration
    queue_name = Column(String(100), default="default")
    priority = Column(Integer, default=3)  # 1=critical, 4=low
    
    # Status
    status = Column(String(20), default="pending")
    
    # Timing
    queued_at = Column(DateTime(timezone=True), server_default=func.now())
    visible_at = Column(DateTime(timezone=True), server_default=func.now())
    claimed_at = Column(DateTime(timezone=True))
    expires_at = Column(DateTime(timezone=True))
    
    # Worker info
    claimed_by = Column(String(255))
    
    # Retry
    attempt_number = Column(Integer, default=1)
    
    __table_args__ = (
        Index("idx_queue_status", "status"),
        Index("idx_queue_priority", "priority"),
        Index("idx_queue_visible", "visible_at"),
        Index("idx_queue_name", "queue_name"),
    )


# =============================================================================
# Exports
# =============================================================================

__all__ = [
    "WorkflowDefinition",
    "TaskDefinition",
    "WorkflowRun",
    "TaskRun",
    "WorkflowSchedule",
    "WorkflowTrigger",
    "WorkflowEvent",
    "WorkflowArtifact",
    "WorkflowLock",
    "WorkflowMetric",
    "TaskQueue",
]

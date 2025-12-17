"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Configuration

Comprehensive configuration for workflow definitions, task execution,
DAG management, and pipeline orchestration.
"""

import os
from typing import Dict, List, Any, Optional
from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Workflow orchestration service settings."""
    
    # ==========================================================================
    # Service Configuration
    # ==========================================================================
    SERVICE_NAME: str = "workflow-orchestration-service"
    SERVICE_VERSION: str = "5.0.0"
    SERVICE_PORT: int = 8023
    METRICS_PORT: int = 9123
    DEBUG: bool = Field(default=False)
    ENVIRONMENT: str = Field(default="development")
    
    # ==========================================================================
    # Database Configuration
    # ==========================================================================
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://iq167:iq167pass@localhost:5432/iq167_workflow"
    )
    DATABASE_POOL_SIZE: int = Field(default=20)
    DATABASE_MAX_OVERFLOW: int = Field(default=10)
    DATABASE_POOL_TIMEOUT: int = Field(default=30)
    DATABASE_ECHO: bool = Field(default=False)
    
    # ==========================================================================
    # Redis Configuration
    # ==========================================================================
    REDIS_URL: str = Field(default="redis://localhost:6379/15")
    REDIS_POOL_SIZE: int = Field(default=20)
    REDIS_TIMEOUT: int = Field(default=10)
    
    # ==========================================================================
    # Kafka Configuration
    # ==========================================================================
    KAFKA_BOOTSTRAP_SERVERS: str = Field(default="localhost:9092")
    KAFKA_CONSUMER_GROUP: str = Field(default="workflow-orchestration-service")
    KAFKA_WORKFLOW_TOPIC: str = Field(default="iq167.workflows")
    KAFKA_TASK_TOPIC: str = Field(default="iq167.tasks")
    KAFKA_EVENT_TOPIC: str = Field(default="iq167.workflow.events")
    
    # ==========================================================================
    # Workflow Engine Configuration
    # ==========================================================================
    MAX_CONCURRENT_WORKFLOWS: int = Field(default=100)
    MAX_CONCURRENT_TASKS: int = Field(default=500)
    WORKFLOW_TIMEOUT_SECONDS: int = Field(default=3600)
    TASK_TIMEOUT_SECONDS: int = Field(default=300)
    TASK_RETRY_COUNT: int = Field(default=3)
    TASK_RETRY_DELAY_SECONDS: int = Field(default=30)
    TASK_HEARTBEAT_INTERVAL: int = Field(default=30)
    WORKFLOW_LOCK_TIMEOUT: int = Field(default=60)
    
    # ==========================================================================
    # Scheduler Configuration
    # ==========================================================================
    SCHEDULER_ENABLED: bool = Field(default=True)
    SCHEDULER_INTERVAL_SECONDS: int = Field(default=10)
    SCHEDULER_MAX_LOOKAHEAD_MINUTES: int = Field(default=60)
    SCHEDULER_BATCH_SIZE: int = Field(default=50)
    
    # ==========================================================================
    # Executor Configuration
    # ==========================================================================
    EXECUTOR_POOL_SIZE: int = Field(default=10)
    EXECUTOR_QUEUE_SIZE: int = Field(default=1000)
    EXECUTOR_DRAIN_TIMEOUT: int = Field(default=60)
    
    # ==========================================================================
    # DAG Configuration
    # ==========================================================================
    DAG_MAX_DEPTH: int = Field(default=50)
    DAG_MAX_NODES: int = Field(default=500)
    DAG_PARALLELISM: int = Field(default=16)
    DAG_CYCLE_CHECK_ENABLED: bool = Field(default=True)
    
    # ==========================================================================
    # State Management
    # ==========================================================================
    STATE_BACKEND: str = Field(default="redis")  # redis, database
    STATE_TTL_SECONDS: int = Field(default=86400)
    STATE_CHECKPOINT_INTERVAL: int = Field(default=60)
    
    # ==========================================================================
    # Monitoring Configuration
    # ==========================================================================
    METRICS_ENABLED: bool = Field(default=True)
    TRACING_ENABLED: bool = Field(default=True)
    JAEGER_HOST: str = Field(default="localhost")
    JAEGER_PORT: int = Field(default=6831)
    
    # ==========================================================================
    # Logging Configuration
    # ==========================================================================
    LOG_LEVEL: str = Field(default="INFO")
    LOG_FORMAT: str = Field(default="json")
    LOG_FILE: Optional[str] = Field(default=None)
    
    # ==========================================================================
    # Security Configuration
    # ==========================================================================
    API_KEY_HEADER: str = Field(default="X-API-Key")
    JWT_SECRET: str = Field(default="workflow-orchestration-secret-key")
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_EXPIRY_HOURS: int = Field(default=24)
    
    # ==========================================================================
    # External Services
    # ==========================================================================
    NOTIFICATION_SERVICE_URL: str = Field(default="http://localhost:8024")
    AGENT_SERVICE_URL: str = Field(default="http://localhost:8006")
    EXECUTION_SERVICE_URL: str = Field(default="http://localhost:8014")
    
    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# =============================================================================
# Workflow Types
# =============================================================================

WORKFLOW_TYPES: Dict[str, Dict[str, Any]] = {
    "trading_pipeline": {
        "name": "Trading Pipeline",
        "description": "End-to-end trading workflow from signal to execution",
        "category": "trading",
        "default_timeout": 300,
        "max_retries": 3,
        "priority": "high",
        "tasks": [
            "data_ingestion",
            "signal_generation",
            "risk_assessment",
            "order_creation",
            "execution",
            "settlement"
        ]
    },
    "data_pipeline": {
        "name": "Data Pipeline",
        "description": "Data ingestion and processing workflow",
        "category": "data",
        "default_timeout": 600,
        "max_retries": 3,
        "priority": "medium",
        "tasks": [
            "data_fetch",
            "data_validation",
            "data_transformation",
            "data_enrichment",
            "data_storage"
        ]
    },
    "agent_pipeline": {
        "name": "Agent Pipeline",
        "description": "Multi-agent analysis and decision workflow",
        "category": "ai",
        "default_timeout": 180,
        "max_retries": 2,
        "priority": "high",
        "tasks": [
            "sentiment_analysis",
            "technical_analysis",
            "fundamental_analysis",
            "liquidity_analysis",
            "risk_analysis",
            "signal_synthesis"
        ]
    },
    "risk_assessment": {
        "name": "Risk Assessment Pipeline",
        "description": "Comprehensive risk evaluation workflow",
        "category": "risk",
        "default_timeout": 120,
        "max_retries": 2,
        "priority": "critical",
        "tasks": [
            "position_analysis",
            "var_calculation",
            "stress_testing",
            "limit_checking",
            "report_generation"
        ]
    },
    "rebalancing": {
        "name": "Portfolio Rebalancing",
        "description": "Portfolio rebalancing and optimization workflow",
        "category": "portfolio",
        "default_timeout": 600,
        "max_retries": 3,
        "priority": "high",
        "tasks": [
            "target_calculation",
            "deviation_analysis",
            "trade_generation",
            "cost_analysis",
            "execution_planning"
        ]
    },
    "backtesting": {
        "name": "Backtesting Pipeline",
        "description": "Strategy backtesting and analysis workflow",
        "category": "research",
        "default_timeout": 3600,
        "max_retries": 1,
        "priority": "low",
        "tasks": [
            "data_preparation",
            "strategy_execution",
            "performance_calculation",
            "risk_metrics",
            "report_generation"
        ]
    },
    "ml_training": {
        "name": "ML Training Pipeline",
        "description": "Machine learning model training workflow",
        "category": "ml",
        "default_timeout": 7200,
        "max_retries": 2,
        "priority": "medium",
        "tasks": [
            "feature_extraction",
            "data_splitting",
            "model_training",
            "hyperparameter_tuning",
            "model_evaluation",
            "model_registration"
        ]
    },
    "scheduled_report": {
        "name": "Scheduled Report",
        "description": "Automated report generation workflow",
        "category": "reporting",
        "default_timeout": 300,
        "max_retries": 3,
        "priority": "low",
        "tasks": [
            "data_collection",
            "metric_calculation",
            "report_generation",
            "distribution"
        ]
    }
}


# =============================================================================
# Task Types
# =============================================================================

TASK_TYPES: Dict[str, Dict[str, Any]] = {
    # Data Tasks
    "data_fetch": {
        "name": "Data Fetch",
        "category": "data",
        "executor": "http",
        "timeout": 60,
        "retries": 3,
        "idempotent": True
    },
    "data_validation": {
        "name": "Data Validation",
        "category": "data",
        "executor": "python",
        "timeout": 30,
        "retries": 2,
        "idempotent": True
    },
    "data_transformation": {
        "name": "Data Transformation",
        "category": "data",
        "executor": "python",
        "timeout": 120,
        "retries": 2,
        "idempotent": True
    },
    "data_enrichment": {
        "name": "Data Enrichment",
        "category": "data",
        "executor": "python",
        "timeout": 60,
        "retries": 2,
        "idempotent": True
    },
    "data_storage": {
        "name": "Data Storage",
        "category": "data",
        "executor": "database",
        "timeout": 30,
        "retries": 3,
        "idempotent": False
    },
    
    # Trading Tasks
    "signal_generation": {
        "name": "Signal Generation",
        "category": "trading",
        "executor": "agent",
        "timeout": 30,
        "retries": 2,
        "idempotent": True
    },
    "risk_assessment": {
        "name": "Risk Assessment",
        "category": "trading",
        "executor": "agent",
        "timeout": 20,
        "retries": 2,
        "idempotent": True
    },
    "order_creation": {
        "name": "Order Creation",
        "category": "trading",
        "executor": "http",
        "timeout": 10,
        "retries": 1,
        "idempotent": False
    },
    "execution": {
        "name": "Order Execution",
        "category": "trading",
        "executor": "http",
        "timeout": 30,
        "retries": 3,
        "idempotent": False
    },
    "settlement": {
        "name": "Settlement",
        "category": "trading",
        "executor": "http",
        "timeout": 60,
        "retries": 3,
        "idempotent": True
    },
    
    # Agent Tasks
    "sentiment_analysis": {
        "name": "Sentiment Analysis",
        "category": "agent",
        "executor": "agent",
        "timeout": 30,
        "retries": 2,
        "idempotent": True
    },
    "technical_analysis": {
        "name": "Technical Analysis",
        "category": "agent",
        "executor": "agent",
        "timeout": 30,
        "retries": 2,
        "idempotent": True
    },
    "fundamental_analysis": {
        "name": "Fundamental Analysis",
        "category": "agent",
        "executor": "agent",
        "timeout": 30,
        "retries": 2,
        "idempotent": True
    },
    "liquidity_analysis": {
        "name": "Liquidity Analysis",
        "category": "agent",
        "executor": "agent",
        "timeout": 20,
        "retries": 2,
        "idempotent": True
    },
    "risk_analysis": {
        "name": "Risk Analysis",
        "category": "agent",
        "executor": "agent",
        "timeout": 20,
        "retries": 2,
        "idempotent": True
    },
    "signal_synthesis": {
        "name": "Signal Synthesis",
        "category": "agent",
        "executor": "agent",
        "timeout": 15,
        "retries": 2,
        "idempotent": True
    },
    
    # ML Tasks
    "feature_extraction": {
        "name": "Feature Extraction",
        "category": "ml",
        "executor": "python",
        "timeout": 300,
        "retries": 2,
        "idempotent": True
    },
    "model_training": {
        "name": "Model Training",
        "category": "ml",
        "executor": "python",
        "timeout": 3600,
        "retries": 1,
        "idempotent": False
    },
    "model_evaluation": {
        "name": "Model Evaluation",
        "category": "ml",
        "executor": "python",
        "timeout": 300,
        "retries": 2,
        "idempotent": True
    },
    "model_registration": {
        "name": "Model Registration",
        "category": "ml",
        "executor": "http",
        "timeout": 30,
        "retries": 3,
        "idempotent": True
    },
    
    # Utility Tasks
    "notification": {
        "name": "Notification",
        "category": "utility",
        "executor": "http",
        "timeout": 10,
        "retries": 3,
        "idempotent": True
    },
    "report_generation": {
        "name": "Report Generation",
        "category": "utility",
        "executor": "python",
        "timeout": 120,
        "retries": 2,
        "idempotent": True
    },
    "cleanup": {
        "name": "Cleanup",
        "category": "utility",
        "executor": "python",
        "timeout": 60,
        "retries": 1,
        "idempotent": True
    }
}


# =============================================================================
# Executor Types
# =============================================================================

EXECUTOR_TYPES: Dict[str, Dict[str, Any]] = {
    "python": {
        "name": "Python Executor",
        "description": "Execute Python functions",
        "supported_languages": ["python"],
        "requires_sandbox": True,
        "max_memory_mb": 2048,
        "max_cpu_percent": 100
    },
    "http": {
        "name": "HTTP Executor",
        "description": "Make HTTP requests to services",
        "supported_methods": ["GET", "POST", "PUT", "DELETE", "PATCH"],
        "timeout_seconds": 60,
        "retry_on_5xx": True
    },
    "agent": {
        "name": "Agent Executor",
        "description": "Execute AI agent tasks",
        "supported_agents": [
            "sentiment",
            "technical",
            "fundamental",
            "liquidity",
            "risk",
            "portfolio",
            "master"
        ],
        "async_mode": True
    },
    "database": {
        "name": "Database Executor",
        "description": "Execute database operations",
        "supported_databases": ["postgresql", "redis", "timescaledb"],
        "transaction_support": True
    },
    "kafka": {
        "name": "Kafka Executor",
        "description": "Publish/consume Kafka messages",
        "supported_operations": ["publish", "consume"],
        "batch_support": True
    },
    "shell": {
        "name": "Shell Executor",
        "description": "Execute shell commands",
        "supported_shells": ["bash", "sh"],
        "requires_sandbox": True,
        "max_execution_time": 300
    }
}


# =============================================================================
# Workflow Statuses
# =============================================================================

WORKFLOW_STATUSES: Dict[str, Dict[str, Any]] = {
    "pending": {
        "name": "Pending",
        "description": "Workflow is queued for execution",
        "is_terminal": False,
        "can_transition_to": ["running", "cancelled"]
    },
    "running": {
        "name": "Running",
        "description": "Workflow is currently executing",
        "is_terminal": False,
        "can_transition_to": ["completed", "failed", "cancelled", "paused"]
    },
    "paused": {
        "name": "Paused",
        "description": "Workflow is paused",
        "is_terminal": False,
        "can_transition_to": ["running", "cancelled"]
    },
    "completed": {
        "name": "Completed",
        "description": "Workflow completed successfully",
        "is_terminal": True,
        "can_transition_to": []
    },
    "failed": {
        "name": "Failed",
        "description": "Workflow failed with error",
        "is_terminal": True,
        "can_transition_to": ["pending"]  # Can retry
    },
    "cancelled": {
        "name": "Cancelled",
        "description": "Workflow was cancelled",
        "is_terminal": True,
        "can_transition_to": ["pending"]  # Can restart
    },
    "timed_out": {
        "name": "Timed Out",
        "description": "Workflow exceeded timeout",
        "is_terminal": True,
        "can_transition_to": ["pending"]
    }
}


# =============================================================================
# Task Statuses
# =============================================================================

TASK_STATUSES: Dict[str, Dict[str, Any]] = {
    "pending": {
        "name": "Pending",
        "description": "Task is waiting to be executed",
        "is_terminal": False
    },
    "queued": {
        "name": "Queued",
        "description": "Task is in execution queue",
        "is_terminal": False
    },
    "running": {
        "name": "Running",
        "description": "Task is currently executing",
        "is_terminal": False
    },
    "completed": {
        "name": "Completed",
        "description": "Task completed successfully",
        "is_terminal": True
    },
    "failed": {
        "name": "Failed",
        "description": "Task failed with error",
        "is_terminal": True
    },
    "skipped": {
        "name": "Skipped",
        "description": "Task was skipped",
        "is_terminal": True
    },
    "cancelled": {
        "name": "Cancelled",
        "description": "Task was cancelled",
        "is_terminal": True
    },
    "retrying": {
        "name": "Retrying",
        "description": "Task is being retried",
        "is_terminal": False
    }
}


# =============================================================================
# Trigger Types
# =============================================================================

TRIGGER_TYPES: Dict[str, Dict[str, Any]] = {
    "manual": {
        "name": "Manual",
        "description": "Manually triggered workflow",
        "requires_params": False
    },
    "schedule": {
        "name": "Schedule",
        "description": "Cron-based scheduled trigger",
        "requires_params": True,
        "params": ["cron_expression", "timezone"]
    },
    "event": {
        "name": "Event",
        "description": "Event-driven trigger",
        "requires_params": True,
        "params": ["event_type", "event_source", "filter"]
    },
    "webhook": {
        "name": "Webhook",
        "description": "HTTP webhook trigger",
        "requires_params": True,
        "params": ["webhook_path", "auth_required"]
    },
    "dependency": {
        "name": "Dependency",
        "description": "Triggered by another workflow completion",
        "requires_params": True,
        "params": ["parent_workflow_id", "condition"]
    },
    "api": {
        "name": "API",
        "description": "API call trigger",
        "requires_params": False
    }
}


# =============================================================================
# Priority Levels
# =============================================================================

PRIORITY_LEVELS: Dict[str, Dict[str, Any]] = {
    "critical": {
        "name": "Critical",
        "value": 1,
        "description": "Highest priority, immediate execution",
        "max_queue_time_seconds": 5
    },
    "high": {
        "name": "High",
        "value": 2,
        "description": "High priority execution",
        "max_queue_time_seconds": 30
    },
    "medium": {
        "name": "Medium",
        "value": 3,
        "description": "Normal priority",
        "max_queue_time_seconds": 300
    },
    "low": {
        "name": "Low",
        "value": 4,
        "description": "Low priority, batch processing",
        "max_queue_time_seconds": 3600
    }
}


# =============================================================================
# Concurrency Policies
# =============================================================================

CONCURRENCY_POLICIES: Dict[str, Dict[str, Any]] = {
    "allow": {
        "name": "Allow",
        "description": "Allow concurrent workflow instances"
    },
    "forbid": {
        "name": "Forbid",
        "description": "Only one instance can run at a time"
    },
    "queue": {
        "name": "Queue",
        "description": "Queue new instances while one is running"
    },
    "replace": {
        "name": "Replace",
        "description": "Cancel running instance and start new one"
    }
}


# =============================================================================
# Retry Strategies
# =============================================================================

RETRY_STRATEGIES: Dict[str, Dict[str, Any]] = {
    "fixed": {
        "name": "Fixed Delay",
        "description": "Fixed delay between retries",
        "default_delay_seconds": 30
    },
    "exponential": {
        "name": "Exponential Backoff",
        "description": "Exponentially increasing delay",
        "base_delay_seconds": 10,
        "max_delay_seconds": 300,
        "multiplier": 2
    },
    "linear": {
        "name": "Linear Backoff",
        "description": "Linearly increasing delay",
        "base_delay_seconds": 10,
        "increment_seconds": 30
    },
    "immediate": {
        "name": "Immediate",
        "description": "Retry immediately",
        "delay_seconds": 0
    }
}


# =============================================================================
# DAG Templates
# =============================================================================

DAG_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "sequential": {
        "name": "Sequential",
        "description": "Tasks execute one after another",
        "structure": "A -> B -> C -> D"
    },
    "parallel": {
        "name": "Parallel",
        "description": "All tasks execute in parallel",
        "structure": "[A, B, C, D]"
    },
    "fan_out": {
        "name": "Fan Out",
        "description": "One task triggers multiple parallel tasks",
        "structure": "A -> [B, C, D]"
    },
    "fan_in": {
        "name": "Fan In",
        "description": "Multiple tasks converge to one",
        "structure": "[A, B, C] -> D"
    },
    "diamond": {
        "name": "Diamond",
        "description": "Fan out then fan in",
        "structure": "A -> [B, C] -> D"
    },
    "conditional": {
        "name": "Conditional",
        "description": "Branch based on condition",
        "structure": "A -> (B if cond else C) -> D"
    }
}

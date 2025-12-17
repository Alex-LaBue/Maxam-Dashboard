"""
IQ-167 V5.0 ULTRA - Admin Dashboard Service Configuration

Administrative management console with comprehensive settings for
system monitoring, user management, configuration, and reporting.
"""

from functools import lru_cache
from typing import Dict, List, Optional, Any
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Admin dashboard service configuration settings."""
    
    # ==========================================================================
    # Service Configuration
    # ==========================================================================
    service_name: str = "admin-dashboard-service"
    service_version: str = "5.0.0"
    service_port: int = 8025
    metrics_port: int = 9125
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    
    # ==========================================================================
    # Database Configuration
    # ==========================================================================
    database_url: str = "postgresql+asyncpg://iq167:iq167pass@localhost:5432/iq167_admin"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    database_pool_timeout: int = 30
    database_pool_recycle: int = 1800
    database_echo: bool = False
    
    # ==========================================================================
    # Redis Configuration
    # ==========================================================================
    redis_url: str = "redis://localhost:6379/17"
    redis_max_connections: int = 20
    redis_socket_timeout: int = 5
    
    # ==========================================================================
    # Authentication Configuration
    # ==========================================================================
    jwt_secret_key: str = "admin-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 7
    
    # Admin credentials (development only)
    admin_username: str = "admin"
    admin_password: str = "admin123"
    admin_email: str = "admin@maxamcapital.com"
    
    # Session settings
    session_timeout_minutes: int = 120
    max_concurrent_sessions: int = 5
    
    # ==========================================================================
    # Service Discovery Configuration
    # ==========================================================================
    api_gateway_url: str = "http://localhost:8000"
    auth_service_url: str = "http://localhost:8001"
    user_service_url: str = "http://localhost:8002"
    market_data_service_url: str = "http://localhost:8003"
    signal_service_url: str = "http://localhost:8004"
    risk_service_url: str = "http://localhost:8005"
    order_service_url: str = "http://localhost:8006"
    execution_service_url: str = "http://localhost:8007"
    portfolio_service_url: str = "http://localhost:8008"
    position_service_url: str = "http://localhost:8009"
    pnl_service_url: str = "http://localhost:8010"
    reporting_service_url: str = "http://localhost:8011"
    backtesting_service_url: str = "http://localhost:8012"
    agent_orchestration_url: str = "http://localhost:8013"
    sentiment_service_url: str = "http://localhost:8014"
    technical_service_url: str = "http://localhost:8015"
    fundamental_service_url: str = "http://localhost:8016"
    liquidity_service_url: str = "http://localhost:8017"
    risk_analysis_service_url: str = "http://localhost:8018"
    signal_synthesis_url: str = "http://localhost:8019"
    model_registry_url: str = "http://localhost:8020"
    data_validation_url: str = "http://localhost:8022"
    workflow_orchestration_url: str = "http://localhost:8023"
    notification_service_url: str = "http://localhost:8024"
    
    # ==========================================================================
    # Monitoring Configuration
    # ==========================================================================
    prometheus_url: str = "http://localhost:9090"
    grafana_url: str = "http://localhost:3000"
    alertmanager_url: str = "http://localhost:9093"
    
    # Health check settings
    health_check_interval: int = 30
    health_check_timeout: int = 10
    unhealthy_threshold: int = 3
    
    # ==========================================================================
    # Audit Configuration
    # ==========================================================================
    audit_enabled: bool = True
    audit_retention_days: int = 365
    audit_sensitive_fields: List[str] = [
        "password", "token", "secret", "api_key", "private_key"
    ]
    
    # ==========================================================================
    # Rate Limiting
    # ==========================================================================
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = 100
    rate_limit_burst: int = 20
    
    # ==========================================================================
    # Feature Flags
    # ==========================================================================
    feature_user_management: bool = True
    feature_system_config: bool = True
    feature_audit_logs: bool = True
    feature_service_monitoring: bool = True
    feature_database_admin: bool = True
    feature_api_management: bool = True
    feature_report_generation: bool = True
    feature_backup_restore: bool = True
    
    # ==========================================================================
    # Backup Configuration
    # ==========================================================================
    backup_enabled: bool = True
    backup_path: str = "/var/backups/iq167"
    backup_retention_days: int = 30
    backup_schedule: str = "0 2 * * *"  # 2 AM daily
    
    # ==========================================================================
    # Report Configuration
    # ==========================================================================
    report_output_path: str = "/tmp/reports"
    report_formats: List[str] = ["pdf", "xlsx", "csv", "json"]
    report_max_rows: int = 100000
    
    class Config:
        env_file = ".env"
        env_prefix = "ADMIN_"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# =============================================================================
# Service Registry
# =============================================================================

SERVICE_REGISTRY: Dict[str, Dict[str, Any]] = {
    "api-gateway": {
        "name": "API Gateway",
        "port": 8000,
        "description": "Central API gateway and routing",
        "category": "core",
        "critical": True
    },
    "auth-service": {
        "name": "Authentication Service",
        "port": 8001,
        "description": "User authentication and authorization",
        "category": "core",
        "critical": True
    },
    "user-service": {
        "name": "User Management Service",
        "port": 8002,
        "description": "User profile and account management",
        "category": "core",
        "critical": True
    },
    "market-data-service": {
        "name": "Market Data Service",
        "port": 8003,
        "description": "Real-time and historical market data",
        "category": "data",
        "critical": True
    },
    "signal-service": {
        "name": "Signal Generation Service",
        "port": 8004,
        "description": "Trading signal generation",
        "category": "trading",
        "critical": True
    },
    "risk-service": {
        "name": "Risk Management Service",
        "port": 8005,
        "description": "Risk monitoring and limits",
        "category": "trading",
        "critical": True
    },
    "order-service": {
        "name": "Order Management Service",
        "port": 8006,
        "description": "Order lifecycle management",
        "category": "trading",
        "critical": True
    },
    "execution-service": {
        "name": "Execution Service",
        "port": 8007,
        "description": "Order execution and routing",
        "category": "trading",
        "critical": True
    },
    "portfolio-service": {
        "name": "Portfolio Management Service",
        "port": 8008,
        "description": "Portfolio tracking and allocation",
        "category": "trading",
        "critical": True
    },
    "position-service": {
        "name": "Position Tracking Service",
        "port": 8009,
        "description": "Real-time position tracking",
        "category": "trading",
        "critical": True
    },
    "pnl-service": {
        "name": "P&L Calculation Service",
        "port": 8010,
        "description": "Profit and loss calculations",
        "category": "trading",
        "critical": True
    },
    "reporting-service": {
        "name": "Reporting Service",
        "port": 8011,
        "description": "Report generation and analytics",
        "category": "analytics",
        "critical": False
    },
    "backtesting-service": {
        "name": "Backtesting Service",
        "port": 8012,
        "description": "Strategy backtesting engine",
        "category": "analytics",
        "critical": False
    },
    "agent-orchestration": {
        "name": "Agent Orchestration Service",
        "port": 8013,
        "description": "AI agent coordination",
        "category": "ai",
        "critical": True
    },
    "sentiment-service": {
        "name": "Sentiment Analysis Service",
        "port": 8014,
        "description": "Market sentiment analysis",
        "category": "ai",
        "critical": False
    },
    "technical-service": {
        "name": "Technical Analysis Service",
        "port": 8015,
        "description": "Technical indicator analysis",
        "category": "ai",
        "critical": False
    },
    "fundamental-service": {
        "name": "Fundamental Analysis Service",
        "port": 8016,
        "description": "Fundamental data analysis",
        "category": "ai",
        "critical": False
    },
    "liquidity-service": {
        "name": "Liquidity Analysis Service",
        "port": 8017,
        "description": "Market liquidity analysis",
        "category": "ai",
        "critical": False
    },
    "risk-analysis-service": {
        "name": "Risk Analysis Service",
        "port": 8018,
        "description": "Advanced risk analytics",
        "category": "ai",
        "critical": False
    },
    "signal-synthesis": {
        "name": "Signal Synthesis Service",
        "port": 8019,
        "description": "Multi-agent signal synthesis",
        "category": "ai",
        "critical": True
    },
    "model-registry": {
        "name": "Model Registry Service",
        "port": 8020,
        "description": "ML model management",
        "category": "ai",
        "critical": False
    },
    "data-validation": {
        "name": "Data Validation Service",
        "port": 8022,
        "description": "Data quality validation",
        "category": "data",
        "critical": False
    },
    "workflow-orchestration": {
        "name": "Workflow Orchestration Service",
        "port": 8023,
        "description": "Workflow and task management",
        "category": "infrastructure",
        "critical": False
    },
    "notification-service": {
        "name": "Notification Service",
        "port": 8024,
        "description": "Multi-channel notifications",
        "category": "infrastructure",
        "critical": False
    },
    "admin-dashboard": {
        "name": "Admin Dashboard Service",
        "port": 8025,
        "description": "Administrative console",
        "category": "infrastructure",
        "critical": False
    }
}


# =============================================================================
# Service Categories
# =============================================================================

SERVICE_CATEGORIES: Dict[str, Dict[str, Any]] = {
    "core": {
        "name": "Core Services",
        "description": "Essential platform services",
        "icon": "🏛️",
        "priority": 1
    },
    "trading": {
        "name": "Trading Services",
        "description": "Order and execution services",
        "icon": "📈",
        "priority": 2
    },
    "data": {
        "name": "Data Services",
        "description": "Data management and validation",
        "icon": "📊",
        "priority": 3
    },
    "ai": {
        "name": "AI/ML Services",
        "description": "Artificial intelligence agents",
        "icon": "🤖",
        "priority": 4
    },
    "analytics": {
        "name": "Analytics Services",
        "description": "Reporting and analysis",
        "icon": "📉",
        "priority": 5
    },
    "infrastructure": {
        "name": "Infrastructure Services",
        "description": "Platform infrastructure",
        "icon": "⚙️",
        "priority": 6
    }
}


# =============================================================================
# Admin Roles and Permissions
# =============================================================================

ADMIN_ROLES: Dict[str, Dict[str, Any]] = {
    "super_admin": {
        "name": "Super Administrator",
        "description": "Full system access",
        "permissions": ["*"],
        "level": 100
    },
    "admin": {
        "name": "Administrator",
        "description": "System administration",
        "permissions": [
            "users.read", "users.write",
            "config.read", "config.write",
            "services.read", "services.manage",
            "audit.read",
            "reports.read", "reports.generate",
            "api_keys.read", "api_keys.manage"
        ],
        "level": 80
    },
    "operator": {
        "name": "Operator",
        "description": "System operations",
        "permissions": [
            "users.read",
            "config.read",
            "services.read", "services.manage",
            "audit.read",
            "reports.read"
        ],
        "level": 60
    },
    "analyst": {
        "name": "Analyst",
        "description": "View and analyze data",
        "permissions": [
            "users.read",
            "config.read",
            "services.read",
            "audit.read",
            "reports.read", "reports.generate"
        ],
        "level": 40
    },
    "viewer": {
        "name": "Viewer",
        "description": "Read-only access",
        "permissions": [
            "services.read",
            "audit.read",
            "reports.read"
        ],
        "level": 20
    }
}


# =============================================================================
# Permission Definitions
# =============================================================================

PERMISSIONS: Dict[str, Dict[str, Any]] = {
    "users.read": {
        "name": "View Users",
        "description": "View user accounts and profiles"
    },
    "users.write": {
        "name": "Manage Users",
        "description": "Create, update, and delete users"
    },
    "config.read": {
        "name": "View Configuration",
        "description": "View system configuration"
    },
    "config.write": {
        "name": "Manage Configuration",
        "description": "Modify system configuration"
    },
    "services.read": {
        "name": "View Services",
        "description": "View service status and health"
    },
    "services.manage": {
        "name": "Manage Services",
        "description": "Start, stop, restart services"
    },
    "audit.read": {
        "name": "View Audit Logs",
        "description": "View audit trail and logs"
    },
    "reports.read": {
        "name": "View Reports",
        "description": "View generated reports"
    },
    "reports.generate": {
        "name": "Generate Reports",
        "description": "Create new reports"
    },
    "api_keys.read": {
        "name": "View API Keys",
        "description": "View API key information"
    },
    "api_keys.manage": {
        "name": "Manage API Keys",
        "description": "Create, revoke API keys"
    },
    "backup.manage": {
        "name": "Manage Backups",
        "description": "Create and restore backups"
    },
    "database.admin": {
        "name": "Database Admin",
        "description": "Database administration"
    }
}


# =============================================================================
# Audit Event Types
# =============================================================================

AUDIT_EVENT_TYPES: Dict[str, Dict[str, Any]] = {
    # Authentication events
    "auth.login": {"category": "auth", "severity": "info"},
    "auth.logout": {"category": "auth", "severity": "info"},
    "auth.login_failed": {"category": "auth", "severity": "warning"},
    "auth.password_changed": {"category": "auth", "severity": "info"},
    "auth.mfa_enabled": {"category": "auth", "severity": "info"},
    "auth.session_expired": {"category": "auth", "severity": "info"},
    
    # User management events
    "user.created": {"category": "user", "severity": "info"},
    "user.updated": {"category": "user", "severity": "info"},
    "user.deleted": {"category": "user", "severity": "warning"},
    "user.role_changed": {"category": "user", "severity": "warning"},
    "user.locked": {"category": "user", "severity": "warning"},
    "user.unlocked": {"category": "user", "severity": "info"},
    
    # Configuration events
    "config.updated": {"category": "config", "severity": "warning"},
    "config.feature_toggled": {"category": "config", "severity": "info"},
    
    # Service events
    "service.started": {"category": "service", "severity": "info"},
    "service.stopped": {"category": "service", "severity": "warning"},
    "service.restarted": {"category": "service", "severity": "warning"},
    "service.health_changed": {"category": "service", "severity": "warning"},
    
    # API key events
    "api_key.created": {"category": "api_key", "severity": "info"},
    "api_key.revoked": {"category": "api_key", "severity": "warning"},
    "api_key.used": {"category": "api_key", "severity": "info"},
    
    # Data events
    "backup.created": {"category": "backup", "severity": "info"},
    "backup.restored": {"category": "backup", "severity": "warning"},
    "data.exported": {"category": "data", "severity": "info"},
    "data.imported": {"category": "data", "severity": "warning"},
    
    # Security events
    "security.suspicious_activity": {"category": "security", "severity": "critical"},
    "security.rate_limit_exceeded": {"category": "security", "severity": "warning"},
    "security.unauthorized_access": {"category": "security", "severity": "critical"}
}


# =============================================================================
# System Metrics Configuration
# =============================================================================

SYSTEM_METRICS: Dict[str, Dict[str, Any]] = {
    "cpu_usage": {
        "name": "CPU Usage",
        "unit": "percent",
        "warning_threshold": 70,
        "critical_threshold": 90
    },
    "memory_usage": {
        "name": "Memory Usage",
        "unit": "percent",
        "warning_threshold": 75,
        "critical_threshold": 90
    },
    "disk_usage": {
        "name": "Disk Usage",
        "unit": "percent",
        "warning_threshold": 80,
        "critical_threshold": 95
    },
    "network_in": {
        "name": "Network In",
        "unit": "bytes_per_second",
        "warning_threshold": None,
        "critical_threshold": None
    },
    "network_out": {
        "name": "Network Out",
        "unit": "bytes_per_second",
        "warning_threshold": None,
        "critical_threshold": None
    },
    "active_connections": {
        "name": "Active Connections",
        "unit": "count",
        "warning_threshold": 1000,
        "critical_threshold": 5000
    },
    "request_rate": {
        "name": "Request Rate",
        "unit": "requests_per_second",
        "warning_threshold": 1000,
        "critical_threshold": 5000
    },
    "error_rate": {
        "name": "Error Rate",
        "unit": "percent",
        "warning_threshold": 1,
        "critical_threshold": 5
    },
    "latency_p99": {
        "name": "P99 Latency",
        "unit": "milliseconds",
        "warning_threshold": 500,
        "critical_threshold": 1000
    }
}


# =============================================================================
# Dashboard Widgets
# =============================================================================

DASHBOARD_WIDGETS: Dict[str, Dict[str, Any]] = {
    "service_health": {
        "name": "Service Health",
        "type": "status_grid",
        "refresh_interval": 30,
        "size": "large"
    },
    "system_metrics": {
        "name": "System Metrics",
        "type": "metrics_chart",
        "refresh_interval": 10,
        "size": "medium"
    },
    "active_users": {
        "name": "Active Users",
        "type": "counter",
        "refresh_interval": 60,
        "size": "small"
    },
    "request_volume": {
        "name": "Request Volume",
        "type": "line_chart",
        "refresh_interval": 10,
        "size": "medium"
    },
    "error_rate": {
        "name": "Error Rate",
        "type": "gauge",
        "refresh_interval": 10,
        "size": "small"
    },
    "recent_alerts": {
        "name": "Recent Alerts",
        "type": "list",
        "refresh_interval": 30,
        "size": "medium"
    },
    "trading_summary": {
        "name": "Trading Summary",
        "type": "stats_card",
        "refresh_interval": 60,
        "size": "medium"
    },
    "audit_log": {
        "name": "Audit Log",
        "type": "table",
        "refresh_interval": 30,
        "size": "large"
    }
}


# =============================================================================
# Report Templates
# =============================================================================

REPORT_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "daily_summary": {
        "name": "Daily Summary Report",
        "description": "Daily system and trading summary",
        "schedule": "0 6 * * *",
        "format": "pdf"
    },
    "weekly_performance": {
        "name": "Weekly Performance Report",
        "description": "Weekly trading performance analysis",
        "schedule": "0 6 * * 1",
        "format": "pdf"
    },
    "monthly_audit": {
        "name": "Monthly Audit Report",
        "description": "Monthly audit trail summary",
        "schedule": "0 6 1 * *",
        "format": "pdf"
    },
    "user_activity": {
        "name": "User Activity Report",
        "description": "User login and activity patterns",
        "schedule": None,
        "format": "xlsx"
    },
    "service_uptime": {
        "name": "Service Uptime Report",
        "description": "Service availability and uptime",
        "schedule": None,
        "format": "pdf"
    },
    "risk_compliance": {
        "name": "Risk Compliance Report",
        "description": "Risk limit compliance summary",
        "schedule": "0 18 * * *",
        "format": "pdf"
    }
}


# =============================================================================
# Alert Severity Levels
# =============================================================================

ALERT_SEVERITIES: Dict[str, Dict[str, Any]] = {
    "critical": {
        "name": "Critical",
        "color": "#dc3545",
        "icon": "🔴",
        "priority": 1,
        "notify_immediately": True
    },
    "warning": {
        "name": "Warning",
        "color": "#ffc107",
        "icon": "🟡",
        "priority": 2,
        "notify_immediately": True
    },
    "info": {
        "name": "Info",
        "color": "#17a2b8",
        "icon": "🔵",
        "priority": 3,
        "notify_immediately": False
    },
    "success": {
        "name": "Success",
        "color": "#28a745",
        "icon": "🟢",
        "priority": 4,
        "notify_immediately": False
    }
}

-- =============================================================================
-- IQ-167 V5.0 ULTRA - Admin Dashboard Service Database Initialization
-- =============================================================================

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- =============================================================================
-- Admin Users Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS admin_users (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    display_name VARCHAR(200),
    avatar_url VARCHAR(500),
    role VARCHAR(50) DEFAULT 'viewer',
    permissions TEXT[] DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    is_verified BOOLEAN DEFAULT FALSE,
    is_locked BOOLEAN DEFAULT FALSE,
    lock_reason VARCHAR(500),
    mfa_enabled BOOLEAN DEFAULT FALSE,
    mfa_secret VARCHAR(255),
    failed_login_attempts INTEGER DEFAULT 0,
    last_failed_login TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    last_login_ip VARCHAR(45),
    last_activity_at TIMESTAMPTZ,
    password_changed_at TIMESTAMPTZ,
    password_expires_at TIMESTAMPTZ,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_admin_users_username ON admin_users(username);
CREATE INDEX idx_admin_users_email ON admin_users(email);
CREATE INDEX idx_admin_users_role ON admin_users(role);
CREATE INDEX idx_admin_users_active ON admin_users(is_active);

-- =============================================================================
-- Admin Sessions Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS admin_sessions (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES admin_users(id) ON DELETE CASCADE,
    token_hash VARCHAR(255) NOT NULL UNIQUE,
    refresh_token_hash VARCHAR(255),
    ip_address VARCHAR(45),
    user_agent VARCHAR(500),
    device_info JSONB,
    is_active BOOLEAN DEFAULT TRUE,
    expires_at TIMESTAMPTZ NOT NULL,
    last_activity_at TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_admin_sessions_user ON admin_sessions(user_id);
CREATE INDEX idx_admin_sessions_active ON admin_sessions(is_active);
CREATE INDEX idx_admin_sessions_expires ON admin_sessions(expires_at);

-- =============================================================================
-- Audit Logs Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS audit_logs (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    event_type VARCHAR(100) NOT NULL,
    category VARCHAR(50) NOT NULL,
    severity VARCHAR(20) DEFAULT 'info',
    actor_id VARCHAR(36),
    actor_type VARCHAR(50) DEFAULT 'user',
    actor_name VARCHAR(200),
    target_type VARCHAR(100),
    target_id VARCHAR(36),
    target_name VARCHAR(200),
    action VARCHAR(100) NOT NULL,
    description TEXT,
    old_values JSONB,
    new_values JSONB,
    ip_address VARCHAR(45),
    user_agent VARCHAR(500),
    request_id VARCHAR(100),
    session_id VARCHAR(36),
    status VARCHAR(20) DEFAULT 'success',
    error_message TEXT,
    metadata JSONB DEFAULT '{}',
    tags TEXT[] DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_audit_event_type ON audit_logs(event_type);
CREATE INDEX idx_audit_category ON audit_logs(category);
CREATE INDEX idx_audit_severity ON audit_logs(severity);
CREATE INDEX idx_audit_actor ON audit_logs(actor_id);
CREATE INDEX idx_audit_target ON audit_logs(target_type, target_id);
CREATE INDEX idx_audit_created ON audit_logs(created_at DESC);
CREATE INDEX idx_audit_actor_time ON audit_logs(actor_id, created_at);

-- =============================================================================
-- System Configuration Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS system_configs (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    key VARCHAR(200) NOT NULL UNIQUE,
    value TEXT NOT NULL,
    value_type VARCHAR(50) DEFAULT 'string',
    category VARCHAR(100) DEFAULT 'general',
    description TEXT,
    validation_schema JSONB,
    allowed_values JSONB,
    is_sensitive BOOLEAN DEFAULT FALSE,
    is_editable BOOLEAN DEFAULT TRUE,
    required_permission VARCHAR(100),
    version INTEGER DEFAULT 1,
    updated_by VARCHAR(36),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_system_configs_key ON system_configs(key);
CREATE INDEX idx_system_configs_category ON system_configs(category);

-- =============================================================================
-- Service Health Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS service_health (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    service_id VARCHAR(100) NOT NULL UNIQUE,
    service_name VARCHAR(200) NOT NULL,
    status VARCHAR(20) DEFAULT 'unknown',
    last_check_at TIMESTAMPTZ DEFAULT NOW(),
    response_time_ms FLOAT,
    cpu_usage FLOAT,
    memory_usage FLOAT,
    disk_usage FLOAT,
    active_connections INTEGER,
    request_rate FLOAT,
    error_rate FLOAT,
    version VARCHAR(50),
    endpoint VARCHAR(500),
    port INTEGER,
    health_details JSONB,
    last_error TEXT,
    error_count_24h INTEGER DEFAULT 0,
    uptime_percent_24h FLOAT,
    uptime_percent_7d FLOAT,
    uptime_percent_30d FLOAT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_service_health_service ON service_health(service_id);
CREATE INDEX idx_service_health_status ON service_health(status);

-- =============================================================================
-- Service Health History Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS service_health_history (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    service_id VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL,
    response_time_ms FLOAT,
    cpu_usage FLOAT,
    memory_usage FLOAT,
    error_rate FLOAT,
    error_message TEXT,
    recorded_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_health_history_service ON service_health_history(service_id);
CREATE INDEX idx_health_history_time ON service_health_history(recorded_at DESC);
CREATE INDEX idx_health_history_service_time ON service_health_history(service_id, recorded_at);

-- =============================================================================
-- API Keys Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS api_keys (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    key_prefix VARCHAR(10) NOT NULL,
    key_hash VARCHAR(255) NOT NULL UNIQUE,
    created_by VARCHAR(36) NOT NULL REFERENCES admin_users(id),
    permissions TEXT[] DEFAULT '{}',
    scopes TEXT[] DEFAULT '{}',
    allowed_ips TEXT[],
    allowed_origins TEXT[],
    rate_limit_per_minute INTEGER DEFAULT 60,
    rate_limit_per_hour INTEGER DEFAULT 1000,
    is_active BOOLEAN DEFAULT TRUE,
    expires_at TIMESTAMPTZ,
    last_used_at TIMESTAMPTZ,
    last_used_ip VARCHAR(45),
    usage_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_api_keys_prefix ON api_keys(key_prefix);
CREATE INDEX idx_api_keys_active ON api_keys(is_active);
CREATE INDEX idx_api_keys_created_by ON api_keys(created_by);

-- =============================================================================
-- System Alerts Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS system_alerts (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    title VARCHAR(500) NOT NULL,
    message TEXT NOT NULL,
    severity VARCHAR(20) DEFAULT 'info',
    category VARCHAR(50) DEFAULT 'system',
    source_service VARCHAR(100),
    source_component VARCHAR(100),
    status VARCHAR(20) DEFAULT 'active',
    assigned_to VARCHAR(36),
    acknowledged_by VARCHAR(36),
    acknowledged_at TIMESTAMPTZ,
    resolved_by VARCHAR(36),
    resolved_at TIMESTAMPTZ,
    resolution_notes TEXT,
    metadata JSONB DEFAULT '{}',
    tags TEXT[] DEFAULT '{}',
    related_alert_ids TEXT[],
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_alerts_severity ON system_alerts(severity);
CREATE INDEX idx_alerts_status ON system_alerts(status);
CREATE INDEX idx_alerts_category ON system_alerts(category);
CREATE INDEX idx_alerts_created ON system_alerts(created_at DESC);

-- =============================================================================
-- Scheduled Tasks Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS scheduled_tasks (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    task_type VARCHAR(50) NOT NULL,
    schedule VARCHAR(100) NOT NULL,
    timezone VARCHAR(50) DEFAULT 'UTC',
    config JSONB DEFAULT '{}',
    is_enabled BOOLEAN DEFAULT TRUE,
    last_run_at TIMESTAMPTZ,
    last_run_status VARCHAR(20),
    last_run_duration_ms INTEGER,
    last_run_error TEXT,
    next_run_at TIMESTAMPTZ,
    total_runs INTEGER DEFAULT 0,
    successful_runs INTEGER DEFAULT 0,
    failed_runs INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_scheduled_tasks_enabled ON scheduled_tasks(is_enabled);
CREATE INDEX idx_scheduled_tasks_next_run ON scheduled_tasks(next_run_at);

-- =============================================================================
-- Reports Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS reports (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    name VARCHAR(200) NOT NULL,
    template VARCHAR(100) NOT NULL,
    parameters JSONB DEFAULT '{}',
    format VARCHAR(20) DEFAULT 'pdf',
    file_path VARCHAR(500),
    file_size INTEGER,
    status VARCHAR(20) DEFAULT 'pending',
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    requested_by VARCHAR(36),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_reports_status ON reports(status);
CREATE INDEX idx_reports_template ON reports(template);
CREATE INDEX idx_reports_created ON reports(created_at DESC);

-- =============================================================================
-- Feature Flags Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS feature_flags (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    key VARCHAR(100) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    is_enabled BOOLEAN DEFAULT FALSE,
    enabled_for_users TEXT[],
    enabled_for_roles TEXT[],
    rollout_percentage INTEGER DEFAULT 100,
    config JSONB DEFAULT '{}',
    updated_by VARCHAR(36),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_feature_flags_key ON feature_flags(key);
CREATE INDEX idx_feature_flags_enabled ON feature_flags(is_enabled);

-- =============================================================================
-- Backup Records Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS backup_records (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    name VARCHAR(200) NOT NULL,
    backup_type VARCHAR(50) NOT NULL,
    databases TEXT[] DEFAULT '{}',
    services TEXT[] DEFAULT '{}',
    file_path VARCHAR(500) NOT NULL,
    file_size BIGINT NOT NULL,
    checksum VARCHAR(64) NOT NULL,
    status VARCHAR(20) DEFAULT 'completed',
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ NOT NULL,
    duration_seconds INTEGER NOT NULL,
    expires_at TIMESTAMPTZ,
    created_by VARCHAR(36),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_backup_records_type ON backup_records(backup_type);
CREATE INDEX idx_backup_records_status ON backup_records(status);
CREATE INDEX idx_backup_records_created ON backup_records(created_at DESC);

-- =============================================================================
-- Dashboard Layouts Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS dashboard_layouts (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES admin_users(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    is_default BOOLEAN DEFAULT FALSE,
    widgets JSONB DEFAULT '[]',
    columns INTEGER DEFAULT 3,
    theme VARCHAR(50) DEFAULT 'light',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, name)
);

CREATE INDEX idx_dashboard_layouts_user ON dashboard_layouts(user_id);

-- =============================================================================
-- Trigger Functions
-- =============================================================================

-- Update timestamp trigger
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply update triggers
CREATE TRIGGER update_admin_users_updated_at
    BEFORE UPDATE ON admin_users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_system_configs_updated_at
    BEFORE UPDATE ON system_configs
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_service_health_updated_at
    BEFORE UPDATE ON service_health
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_api_keys_updated_at
    BEFORE UPDATE ON api_keys
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_system_alerts_updated_at
    BEFORE UPDATE ON system_alerts
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_scheduled_tasks_updated_at
    BEFORE UPDATE ON scheduled_tasks
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_feature_flags_updated_at
    BEFORE UPDATE ON feature_flags
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_dashboard_layouts_updated_at
    BEFORE UPDATE ON dashboard_layouts
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- =============================================================================
-- Default Data
-- =============================================================================

-- Insert default admin user (password: admin123)
INSERT INTO admin_users (id, username, email, password_hash, first_name, last_name, role, permissions, is_active, is_verified)
VALUES (
    'admin-default-001',
    'admin',
    'admin@maxamcapital.com',
    'a3c9f8e7b2d1:8f4e2a6c1d3b5e7f9a1c3d5e7f9b1d3e5f7a9c1d3e5f7b9a1c3d5e7f9b1d3e5f7',
    'System',
    'Administrator',
    'super_admin',
    ARRAY['*'],
    TRUE,
    TRUE
) ON CONFLICT (username) DO NOTHING;

-- Insert default feature flags
INSERT INTO feature_flags (key, name, description, is_enabled)
VALUES 
    ('new_dashboard', 'New Dashboard UI', 'Enable the redesigned admin dashboard', TRUE),
    ('audit_export', 'Audit Log Export', 'Allow exporting audit logs', TRUE),
    ('multi_factor_auth', 'Multi-Factor Authentication', 'Require MFA for admin users', FALSE),
    ('api_rate_limiting', 'API Rate Limiting', 'Enable rate limiting for API keys', TRUE)
ON CONFLICT (key) DO NOTHING;

-- Insert default system configurations
INSERT INTO system_configs (key, value, value_type, category, description, is_editable)
VALUES 
    ('session.timeout_minutes', '120', 'int', 'security', 'Session timeout in minutes', TRUE),
    ('session.max_concurrent', '5', 'int', 'security', 'Maximum concurrent sessions per user', TRUE),
    ('password.min_length', '8', 'int', 'security', 'Minimum password length', TRUE),
    ('password.require_special', 'true', 'bool', 'security', 'Require special characters in password', TRUE),
    ('audit.retention_days', '365', 'int', 'audit', 'Audit log retention in days', TRUE),
    ('backup.enabled', 'true', 'bool', 'backup', 'Enable automatic backups', TRUE),
    ('backup.retention_days', '30', 'int', 'backup', 'Backup retention in days', TRUE)
ON CONFLICT (key) DO NOTHING;

-- =============================================================================
-- Maintenance Functions
-- =============================================================================

-- Cleanup old audit logs
CREATE OR REPLACE FUNCTION cleanup_old_audit_logs(retention_days INTEGER DEFAULT 365)
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM audit_logs
    WHERE created_at < NOW() - (retention_days || ' days')::INTERVAL;
    
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- Cleanup old health history
CREATE OR REPLACE FUNCTION cleanup_old_health_history(retention_days INTEGER DEFAULT 30)
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM service_health_history
    WHERE recorded_at < NOW() - (retention_days || ' days')::INTERVAL;
    
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- Cleanup expired sessions
CREATE OR REPLACE FUNCTION cleanup_expired_sessions()
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM admin_sessions
    WHERE expires_at < NOW() OR is_active = FALSE;
    
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- Grant permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO iq167;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO iq167;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO iq167;

-- =============================================================================
-- Performance Tuning
-- =============================================================================

-- Table statistics
ALTER TABLE audit_logs SET (autovacuum_vacuum_scale_factor = 0.01);
ALTER TABLE audit_logs SET (autovacuum_analyze_scale_factor = 0.005);

ALTER TABLE service_health_history SET (autovacuum_vacuum_scale_factor = 0.01);
ALTER TABLE service_health_history SET (autovacuum_analyze_scale_factor = 0.005);

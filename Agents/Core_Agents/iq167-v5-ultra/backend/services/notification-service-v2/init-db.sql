-- =============================================================================
-- IQ-167 V5.0 ULTRA - Notification Service Database Initialization
-- =============================================================================

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- =============================================================================
-- Custom Types
-- =============================================================================

-- Notification status enum
DO $$ BEGIN
    CREATE TYPE notification_status AS ENUM (
        'pending', 'scheduled', 'processing', 'sent', 
        'delivered', 'failed', 'bounced', 'rejected', 
        'expired', 'cancelled', 'suppressed'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Notification priority enum
DO $$ BEGIN
    CREATE TYPE notification_priority AS ENUM (
        'critical', 'high', 'medium', 'low'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Notification channel enum
DO $$ BEGIN
    CREATE TYPE notification_channel AS ENUM (
        'email', 'sms', 'push', 'webhook', 'slack', 
        'discord', 'telegram', 'teams', 'in_app'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Device type enum
DO $$ BEGIN
    CREATE TYPE device_type AS ENUM (
        'ios', 'android', 'web'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Push provider enum
DO $$ BEGIN
    CREATE TYPE push_provider AS ENUM (
        'fcm', 'apns', 'webpush'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Webhook auth type enum
DO $$ BEGIN
    CREATE TYPE webhook_auth_type AS ENUM (
        'none', 'basic', 'bearer', 'hmac', 'api_key'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- =============================================================================
-- Notifications Table (Partitioned by created_at)
-- =============================================================================

CREATE TABLE IF NOT EXISTS notifications (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    notification_type VARCHAR(100) NOT NULL,
    category VARCHAR(50) NOT NULL,
    title VARCHAR(500) NOT NULL,
    body TEXT NOT NULL,
    html_body TEXT,
    template_id VARCHAR(36),
    template_data JSONB DEFAULT '{}',
    user_id VARCHAR(36),
    recipient_email VARCHAR(255),
    recipient_phone VARCHAR(50),
    recipient_device_id VARCHAR(255),
    recipient_channel_id VARCHAR(255),
    recipients TEXT[] DEFAULT '{}',
    channels TEXT[] DEFAULT '{}',
    primary_channel VARCHAR(50) NOT NULL,
    priority VARCHAR(20) DEFAULT 'medium',
    scheduled_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(20) DEFAULT 'pending',
    sent_at TIMESTAMP WITH TIME ZONE,
    delivered_at TIMESTAMP WITH TIME ZONE,
    read_at TIMESTAMP WITH TIME ZONE,
    clicked_at TIMESTAMP WITH TIME ZONE,
    attempt_count INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 3,
    last_attempt_at TIMESTAMP WITH TIME ZONE,
    next_retry_at TIMESTAMP WITH TIME ZONE,
    error_message TEXT,
    error_code VARCHAR(100),
    error_details JSONB,
    source_service VARCHAR(100),
    source_event VARCHAR(100),
    correlation_id VARCHAR(100),
    attachments JSONB,
    actions JSONB,
    metadata JSONB DEFAULT '{}',
    tags TEXT[] DEFAULT '{}',
    dedup_key VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
) PARTITION BY RANGE (created_at);

-- Create partitions for notifications (monthly)
CREATE TABLE IF NOT EXISTS notifications_2025_01 PARTITION OF notifications
    FOR VALUES FROM ('2025-01-01') TO ('2025-02-01');
CREATE TABLE IF NOT EXISTS notifications_2025_02 PARTITION OF notifications
    FOR VALUES FROM ('2025-02-01') TO ('2025-03-01');
CREATE TABLE IF NOT EXISTS notifications_2025_03 PARTITION OF notifications
    FOR VALUES FROM ('2025-03-01') TO ('2025-04-01');
CREATE TABLE IF NOT EXISTS notifications_2025_04 PARTITION OF notifications
    FOR VALUES FROM ('2025-04-01') TO ('2025-05-01');
CREATE TABLE IF NOT EXISTS notifications_2025_05 PARTITION OF notifications
    FOR VALUES FROM ('2025-05-01') TO ('2025-06-01');
CREATE TABLE IF NOT EXISTS notifications_2025_06 PARTITION OF notifications
    FOR VALUES FROM ('2025-06-01') TO ('2025-07-01');
CREATE TABLE IF NOT EXISTS notifications_2025_07 PARTITION OF notifications
    FOR VALUES FROM ('2025-07-01') TO ('2025-08-01');
CREATE TABLE IF NOT EXISTS notifications_2025_08 PARTITION OF notifications
    FOR VALUES FROM ('2025-08-01') TO ('2025-09-01');
CREATE TABLE IF NOT EXISTS notifications_2025_09 PARTITION OF notifications
    FOR VALUES FROM ('2025-09-01') TO ('2025-10-01');
CREATE TABLE IF NOT EXISTS notifications_2025_10 PARTITION OF notifications
    FOR VALUES FROM ('2025-10-01') TO ('2025-11-01');
CREATE TABLE IF NOT EXISTS notifications_2025_11 PARTITION OF notifications
    FOR VALUES FROM ('2025-11-01') TO ('2025-12-01');
CREATE TABLE IF NOT EXISTS notifications_2025_12 PARTITION OF notifications
    FOR VALUES FROM ('2025-12-01') TO ('2026-01-01');
CREATE TABLE IF NOT EXISTS notifications_2026_01 PARTITION OF notifications
    FOR VALUES FROM ('2026-01-01') TO ('2026-02-01');

-- Create indexes on notifications
CREATE INDEX IF NOT EXISTS ix_notifications_user_id ON notifications(user_id);
CREATE INDEX IF NOT EXISTS ix_notifications_type ON notifications(notification_type);
CREATE INDEX IF NOT EXISTS ix_notifications_status ON notifications(status);
CREATE INDEX IF NOT EXISTS ix_notifications_priority ON notifications(priority);
CREATE INDEX IF NOT EXISTS ix_notifications_primary_channel ON notifications(primary_channel);
CREATE INDEX IF NOT EXISTS ix_notifications_correlation ON notifications(correlation_id);
CREATE INDEX IF NOT EXISTS ix_notifications_dedup ON notifications(dedup_key);
CREATE INDEX IF NOT EXISTS ix_notifications_scheduled ON notifications(scheduled_at, status);
CREATE INDEX IF NOT EXISTS ix_notifications_user_status ON notifications(user_id, status);

-- =============================================================================
-- Notification Templates Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS notification_templates (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    notification_type VARCHAR(100) NOT NULL,
    category VARCHAR(50) NOT NULL,
    version INTEGER DEFAULT 1,
    default_title VARCHAR(500) NOT NULL,
    default_body TEXT NOT NULL,
    default_html_body TEXT,
    email_subject VARCHAR(500),
    email_body TEXT,
    email_html TEXT,
    sms_body VARCHAR(1600),
    push_title VARCHAR(100),
    push_body VARCHAR(500),
    push_data JSONB,
    slack_message TEXT,
    slack_blocks JSONB,
    discord_message TEXT,
    discord_embed JSONB,
    telegram_message TEXT,
    teams_message TEXT,
    teams_card JSONB,
    webhook_payload JSONB,
    variables_schema JSONB,
    required_variables TEXT[] DEFAULT '{}',
    default_priority VARCHAR(20) DEFAULT 'medium',
    default_channels TEXT[] DEFAULT '{}',
    default_ttl_seconds INTEGER,
    is_active BOOLEAN DEFAULT true,
    is_system BOOLEAN DEFAULT false,
    owner VARCHAR(100),
    metadata JSONB DEFAULT '{}',
    tags TEXT[] DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_templates_slug ON notification_templates(slug);
CREATE INDEX IF NOT EXISTS ix_templates_type ON notification_templates(notification_type);
CREATE INDEX IF NOT EXISTS ix_templates_category ON notification_templates(category);
CREATE INDEX IF NOT EXISTS ix_templates_active ON notification_templates(is_active);

-- =============================================================================
-- Notification Deliveries Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS notification_deliveries (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    notification_id VARCHAR(36) NOT NULL,
    channel VARCHAR(50) NOT NULL,
    provider VARCHAR(50) NOT NULL,
    recipient VARCHAR(500) NOT NULL,
    recipient_type VARCHAR(50) DEFAULT 'email',
    status VARCHAR(20) DEFAULT 'pending',
    queued_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMP WITH TIME ZONE,
    delivered_at TIMESTAMP WITH TIME ZONE,
    provider_message_id VARCHAR(255),
    provider_response JSONB,
    attempt_number INTEGER DEFAULT 1,
    max_attempts INTEGER DEFAULT 3,
    next_retry_at TIMESTAMP WITH TIME ZONE,
    error_message TEXT,
    error_code VARCHAR(100),
    opened_at TIMESTAMP WITH TIME ZONE,
    clicked_at TIMESTAMP WITH TIME ZONE,
    click_count INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_deliveries_notification ON notification_deliveries(notification_id);
CREATE INDEX IF NOT EXISTS ix_deliveries_channel ON notification_deliveries(channel);
CREATE INDEX IF NOT EXISTS ix_deliveries_status ON notification_deliveries(status);
CREATE INDEX IF NOT EXISTS ix_deliveries_retry ON notification_deliveries(status, next_retry_at);

-- =============================================================================
-- User Subscriptions Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS user_subscriptions (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL,
    notification_type VARCHAR(100),
    category VARCHAR(50),
    channel VARCHAR(50) NOT NULL,
    is_enabled BOOLEAN DEFAULT true,
    email_address VARCHAR(255),
    phone_number VARCHAR(50),
    device_token VARCHAR(500),
    webhook_url VARCHAR(500),
    slack_channel VARCHAR(100),
    discord_channel_id VARCHAR(100),
    telegram_chat_id VARCHAR(100),
    is_verified BOOLEAN DEFAULT false,
    verified_at TIMESTAMP WITH TIME ZONE,
    verification_token VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, notification_type, category, channel)
);

CREATE INDEX IF NOT EXISTS ix_subscriptions_user ON user_subscriptions(user_id);
CREATE INDEX IF NOT EXISTS ix_subscriptions_channel ON user_subscriptions(channel);

-- =============================================================================
-- User Preferences Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS user_preferences (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL UNIQUE,
    notifications_enabled BOOLEAN DEFAULT true,
    quiet_hours_enabled BOOLEAN DEFAULT false,
    quiet_hours_start VARCHAR(10),
    quiet_hours_end VARCHAR(10),
    quiet_hours_timezone VARCHAR(50) DEFAULT 'UTC',
    quiet_hours_bypass_critical BOOLEAN DEFAULT true,
    preferred_channels TEXT[] DEFAULT '{}',
    fallback_channels TEXT[] DEFAULT '{}',
    enabled_categories TEXT[] DEFAULT '{}',
    disabled_categories TEXT[] DEFAULT '{}',
    digest_enabled BOOLEAN DEFAULT false,
    digest_frequency VARCHAR(20) DEFAULT 'daily',
    digest_time VARCHAR(10),
    min_priority VARCHAR(20) DEFAULT 'low',
    language VARCHAR(10) DEFAULT 'en',
    locale VARCHAR(20) DEFAULT 'en-US',
    timezone VARCHAR(50) DEFAULT 'UTC',
    primary_email VARCHAR(255),
    primary_phone VARCHAR(50),
    settings JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_preferences_user ON user_preferences(user_id);

-- =============================================================================
-- Device Registrations Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS device_registrations (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL,
    device_id VARCHAR(255) NOT NULL,
    device_name VARCHAR(255),
    device_type VARCHAR(50) NOT NULL,
    push_token VARCHAR(500) NOT NULL,
    push_provider VARCHAR(50) NOT NULL,
    is_active BOOLEAN DEFAULT true,
    app_version VARCHAR(50),
    os_version VARCHAR(50),
    last_seen_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, device_id, push_provider)
);

CREATE INDEX IF NOT EXISTS ix_devices_user ON device_registrations(user_id);
CREATE INDEX IF NOT EXISTS ix_devices_token ON device_registrations(push_token);

-- =============================================================================
-- Webhook Endpoints Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS webhook_endpoints (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    url VARCHAR(500) NOT NULL,
    method VARCHAR(10) DEFAULT 'POST',
    auth_type VARCHAR(50),
    auth_config JSONB,
    secret VARCHAR(255),
    custom_headers JSONB,
    notification_types TEXT[] DEFAULT '{}',
    categories TEXT[] DEFAULT '{}',
    is_enabled BOOLEAN DEFAULT true,
    last_success_at TIMESTAMP WITH TIME ZONE,
    last_failure_at TIMESTAMP WITH TIME ZONE,
    consecutive_failures INTEGER DEFAULT 0,
    rate_limit_per_minute INTEGER DEFAULT 60,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_webhooks_user ON webhook_endpoints(user_id);
CREATE INDEX IF NOT EXISTS ix_webhooks_enabled ON webhook_endpoints(is_enabled);

-- =============================================================================
-- Notification Queue Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS notification_queue (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    notification_id VARCHAR(36) NOT NULL,
    delivery_id VARCHAR(36),
    queue_name VARCHAR(50) DEFAULT 'default',
    priority INTEGER DEFAULT 3,
    status VARCHAR(20) DEFAULT 'pending',
    queued_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    visible_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    claimed_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,
    claimed_by VARCHAR(100),
    attempt_number INTEGER DEFAULT 1
);

CREATE INDEX IF NOT EXISTS ix_queue_pending ON notification_queue(status, visible_at, priority);
CREATE INDEX IF NOT EXISTS ix_queue_notification ON notification_queue(notification_id);

-- =============================================================================
-- Notification Metrics Table (Partitioned)
-- =============================================================================

CREATE TABLE IF NOT EXISTS notification_metrics (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    metric_name VARCHAR(100) NOT NULL,
    metric_type VARCHAR(50) NOT NULL,
    channel VARCHAR(50),
    notification_type VARCHAR(100),
    category VARCHAR(50),
    status VARCHAR(20),
    value DOUBLE PRECISION NOT NULL,
    count INTEGER DEFAULT 1,
    period_start TIMESTAMP WITH TIME ZONE NOT NULL,
    period_end TIMESTAMP WITH TIME ZONE NOT NULL,
    granularity VARCHAR(20) DEFAULT 'hour',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
) PARTITION BY RANGE (period_start);

-- Create monthly partitions for metrics
CREATE TABLE IF NOT EXISTS notification_metrics_2025_01 PARTITION OF notification_metrics
    FOR VALUES FROM ('2025-01-01') TO ('2025-02-01');
CREATE TABLE IF NOT EXISTS notification_metrics_2025_02 PARTITION OF notification_metrics
    FOR VALUES FROM ('2025-02-01') TO ('2025-03-01');
CREATE TABLE IF NOT EXISTS notification_metrics_2025_03 PARTITION OF notification_metrics
    FOR VALUES FROM ('2025-03-01') TO ('2025-04-01');
CREATE TABLE IF NOT EXISTS notification_metrics_2025_04 PARTITION OF notification_metrics
    FOR VALUES FROM ('2025-04-01') TO ('2025-05-01');
CREATE TABLE IF NOT EXISTS notification_metrics_2025_05 PARTITION OF notification_metrics
    FOR VALUES FROM ('2025-05-01') TO ('2025-06-01');
CREATE TABLE IF NOT EXISTS notification_metrics_2025_06 PARTITION OF notification_metrics
    FOR VALUES FROM ('2025-06-01') TO ('2025-07-01');

CREATE INDEX IF NOT EXISTS ix_metrics_period ON notification_metrics(period_start, metric_name);
CREATE INDEX IF NOT EXISTS ix_metrics_channel ON notification_metrics(channel, period_start);

-- =============================================================================
-- Unsubscribe Tokens Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS unsubscribe_tokens (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    token VARCHAR(100) NOT NULL UNIQUE,
    user_id VARCHAR(36) NOT NULL,
    notification_type VARCHAR(100),
    category VARCHAR(50),
    channel VARCHAR(50),
    is_used BOOLEAN DEFAULT false,
    used_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_unsubscribe_token ON unsubscribe_tokens(token);
CREATE INDEX IF NOT EXISTS ix_unsubscribe_user ON unsubscribe_tokens(user_id);

-- =============================================================================
-- Notification Batches Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS notification_batches (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    template_id VARCHAR(36),
    notification_type VARCHAR(100) NOT NULL,
    title VARCHAR(500) NOT NULL,
    body TEXT NOT NULL,
    channels TEXT[] DEFAULT '{}',
    scheduled_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(20) DEFAULT 'draft',
    total_recipients INTEGER DEFAULT 0,
    sent_count INTEGER DEFAULT 0,
    delivered_count INTEGER DEFAULT 0,
    failed_count INTEGER DEFAULT 0,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    created_by VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_batches_status ON notification_batches(status);

-- =============================================================================
-- Audit Log Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS notification_audit_log (
    id BIGSERIAL PRIMARY KEY,
    table_name VARCHAR(100) NOT NULL,
    record_id VARCHAR(36) NOT NULL,
    action VARCHAR(20) NOT NULL,
    old_data JSONB,
    new_data JSONB,
    changed_by VARCHAR(100),
    changed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_audit_table ON notification_audit_log(table_name, record_id);
CREATE INDEX IF NOT EXISTS ix_audit_timestamp ON notification_audit_log(changed_at);

-- =============================================================================
-- Functions
-- =============================================================================

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Apply updated_at trigger to tables
CREATE TRIGGER update_notifications_updated_at BEFORE UPDATE ON notifications
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_templates_updated_at BEFORE UPDATE ON notification_templates
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_deliveries_updated_at BEFORE UPDATE ON notification_deliveries
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_subscriptions_updated_at BEFORE UPDATE ON user_subscriptions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_preferences_updated_at BEFORE UPDATE ON user_preferences
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_devices_updated_at BEFORE UPDATE ON device_registrations
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_webhooks_updated_at BEFORE UPDATE ON webhook_endpoints
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_batches_updated_at BEFORE UPDATE ON notification_batches
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Function to clean up old notifications
CREATE OR REPLACE FUNCTION cleanup_old_notifications(retention_days INTEGER DEFAULT 90)
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM notifications
    WHERE created_at < NOW() - (retention_days || ' days')::INTERVAL
    AND status IN ('delivered', 'failed', 'cancelled', 'expired');
    
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- Function to get delivery statistics
CREATE OR REPLACE FUNCTION get_delivery_stats(p_hours INTEGER DEFAULT 24)
RETURNS TABLE (
    channel VARCHAR,
    total_count BIGINT,
    delivered_count BIGINT,
    failed_count BIGINT,
    success_rate NUMERIC
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        d.channel::VARCHAR,
        COUNT(*)::BIGINT as total_count,
        COUNT(*) FILTER (WHERE d.status = 'delivered')::BIGINT as delivered_count,
        COUNT(*) FILTER (WHERE d.status = 'failed')::BIGINT as failed_count,
        ROUND(
            COUNT(*) FILTER (WHERE d.status = 'delivered')::NUMERIC / 
            NULLIF(COUNT(*), 0) * 100, 2
        ) as success_rate
    FROM notification_deliveries d
    WHERE d.created_at >= NOW() - (p_hours || ' hours')::INTERVAL
    GROUP BY d.channel;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- Performance Tuning
-- =============================================================================

-- Optimize for notification workloads
ALTER SYSTEM SET work_mem = '128MB';
ALTER SYSTEM SET maintenance_work_mem = '256MB';
ALTER SYSTEM SET effective_cache_size = '1GB';
ALTER SYSTEM SET random_page_cost = 1.1;

-- Log slow queries
ALTER SYSTEM SET log_min_duration_statement = 1000;

-- Autovacuum settings for high-write tables
ALTER TABLE notifications SET (autovacuum_vacuum_scale_factor = 0.05);
ALTER TABLE notification_deliveries SET (autovacuum_vacuum_scale_factor = 0.05);
ALTER TABLE notification_queue SET (autovacuum_vacuum_scale_factor = 0.02);

-- =============================================================================
-- Insert Default Templates
-- =============================================================================

INSERT INTO notification_templates (id, name, slug, notification_type, category, default_title, default_body, default_channels, is_system)
VALUES 
    (uuid_generate_v4()::text, 'Trade Executed', 'trade_executed', 'trade_executed', 'trading', 
     '{{side}} {{quantity}} {{symbol}} @ {{price}}', 
     'Your {{side}} order for {{quantity}} {{symbol}} has been executed at {{price}}. Total value: {{total_value}}',
     ARRAY['email', 'push', 'in_app'], true),
    
    (uuid_generate_v4()::text, 'Risk Alert', 'risk_alert', 'risk_alert', 'risk',
     '⚠️ Risk Alert: {{risk_level}}',
     'Risk threshold breached. Current value: {{current_value}}, Threshold: {{threshold}}. Please review your positions.',
     ARRAY['email', 'sms', 'push', 'slack'], true),
    
    (uuid_generate_v4()::text, 'Price Alert', 'price_alert', 'price_alert', 'market',
     '📊 {{symbol}} Price Alert',
     '{{symbol}} has reached your target price of {{price}}.',
     ARRAY['push', 'in_app'], true),
    
    (uuid_generate_v4()::text, 'System Alert', 'system_alert', 'system_alert', 'system',
     '🚨 System Alert: {{service_name}}',
     '{{error_message}}',
     ARRAY['email', 'slack'], true)
ON CONFLICT (slug) DO NOTHING;

-- Grant permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO iq167;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO iq167;

-- IQ-167 V5.0 ULTRA - Workflow Orchestration Service
-- Database Initialization Script

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- =============================================================================
-- Custom Types
-- =============================================================================

-- Workflow status enum
DO $$ BEGIN
    CREATE TYPE workflow_status AS ENUM (
        'pending', 'running', 'paused', 'completed', 'failed', 'cancelled', 'timed_out'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Task status enum
DO $$ BEGIN
    CREATE TYPE task_status AS ENUM (
        'pending', 'queued', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'retrying'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Priority enum
DO $$ BEGIN
    CREATE TYPE priority_level AS ENUM (
        'critical', 'high', 'medium', 'low'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Trigger type enum
DO $$ BEGIN
    CREATE TYPE trigger_type AS ENUM (
        'manual', 'schedule', 'event', 'webhook', 'dependency', 'api'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- =============================================================================
-- Partitioned Tables for Historical Data
-- =============================================================================

-- Create partitioned table for workflow events (high volume)
CREATE TABLE IF NOT EXISTS workflow_events_archive (
    id VARCHAR(36) NOT NULL,
    workflow_run_id VARCHAR(36) NOT NULL,
    task_run_id VARCHAR(36),
    event_type VARCHAR(100) NOT NULL,
    event_name VARCHAR(255) NOT NULL,
    severity VARCHAR(20) DEFAULT 'info',
    message TEXT,
    data JSONB DEFAULT '{}',
    source VARCHAR(255),
    source_type VARCHAR(50),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, occurred_at)
) PARTITION BY RANGE (occurred_at);

-- Create monthly partitions for the next 12 months
DO $$
DECLARE
    start_date DATE := DATE_TRUNC('month', CURRENT_DATE);
    partition_date DATE;
    partition_name TEXT;
    start_range TEXT;
    end_range TEXT;
BEGIN
    FOR i IN 0..11 LOOP
        partition_date := start_date + (i || ' months')::INTERVAL;
        partition_name := 'workflow_events_archive_' || TO_CHAR(partition_date, 'YYYY_MM');
        start_range := TO_CHAR(partition_date, 'YYYY-MM-DD');
        end_range := TO_CHAR(partition_date + '1 month'::INTERVAL, 'YYYY-MM-DD');
        
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF workflow_events_archive
             FOR VALUES FROM (%L) TO (%L)',
            partition_name, start_range, end_range
        );
    END LOOP;
END $$;

-- Create partitioned table for metrics
CREATE TABLE IF NOT EXISTS workflow_metrics_archive (
    id VARCHAR(36) NOT NULL,
    workflow_definition_id VARCHAR(36),
    workflow_run_id VARCHAR(36),
    metric_name VARCHAR(255) NOT NULL,
    metric_type VARCHAR(50) NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    unit VARCHAR(50),
    labels JSONB DEFAULT '{}',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, recorded_at)
) PARTITION BY RANGE (recorded_at);

-- Create monthly partitions for metrics
DO $$
DECLARE
    start_date DATE := DATE_TRUNC('month', CURRENT_DATE);
    partition_date DATE;
    partition_name TEXT;
    start_range TEXT;
    end_range TEXT;
BEGIN
    FOR i IN 0..11 LOOP
        partition_date := start_date + (i || ' months')::INTERVAL;
        partition_name := 'workflow_metrics_archive_' || TO_CHAR(partition_date, 'YYYY_MM');
        start_range := TO_CHAR(partition_date, 'YYYY-MM-DD');
        end_range := TO_CHAR(partition_date + '1 month'::INTERVAL, 'YYYY-MM-DD');
        
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF workflow_metrics_archive
             FOR VALUES FROM (%L) TO (%L)',
            partition_name, start_range, end_range
        );
    END LOOP;
END $$;

-- =============================================================================
-- Materialized Views
-- =============================================================================

-- Workflow run summary (hourly aggregation)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_workflow_run_summary AS
SELECT
    DATE_TRUNC('hour', created_at) AS hour,
    definition_id,
    workflow_name,
    status,
    COUNT(*) AS run_count,
    AVG(duration_seconds) AS avg_duration,
    MIN(duration_seconds) AS min_duration,
    MAX(duration_seconds) AS max_duration,
    SUM(total_tasks) AS total_tasks,
    SUM(completed_tasks) AS completed_tasks,
    SUM(failed_tasks) AS failed_tasks
FROM workflow_runs
WHERE created_at >= NOW() - INTERVAL '7 days'
GROUP BY DATE_TRUNC('hour', created_at), definition_id, workflow_name, status
WITH DATA;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_workflow_summary 
ON mv_workflow_run_summary(hour, definition_id, status);

-- Task performance summary
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_task_performance AS
SELECT
    DATE_TRUNC('hour', created_at) AS hour,
    task_type,
    executor_type,
    status,
    COUNT(*) AS task_count,
    AVG(duration_seconds) AS avg_duration,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY duration_seconds) AS p50_duration,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_seconds) AS p95_duration,
    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY duration_seconds) AS p99_duration
FROM task_runs
WHERE created_at >= NOW() - INTERVAL '7 days'
GROUP BY DATE_TRUNC('hour', created_at), task_type, executor_type, status
WITH DATA;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_task_performance 
ON mv_task_performance(hour, task_type, executor_type, status);

-- =============================================================================
-- Functions
-- =============================================================================

-- Refresh materialized views
CREATE OR REPLACE FUNCTION refresh_workflow_views()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_workflow_run_summary;
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_task_performance;
END;
$$ LANGUAGE plpgsql;

-- Calculate workflow success rate
CREATE OR REPLACE FUNCTION calculate_workflow_success_rate(
    p_workflow_id VARCHAR(36),
    p_days INTEGER DEFAULT 7
)
RETURNS NUMERIC AS $$
DECLARE
    completed_count INTEGER;
    failed_count INTEGER;
BEGIN
    SELECT 
        COUNT(*) FILTER (WHERE status = 'completed'),
        COUNT(*) FILTER (WHERE status = 'failed')
    INTO completed_count, failed_count
    FROM workflow_runs
    WHERE definition_id = p_workflow_id
      AND created_at >= NOW() - (p_days || ' days')::INTERVAL;
    
    IF completed_count + failed_count = 0 THEN
        RETURN NULL;
    END IF;
    
    RETURN ROUND(completed_count::NUMERIC / (completed_count + failed_count) * 100, 2);
END;
$$ LANGUAGE plpgsql;

-- Get next scheduled runs
CREATE OR REPLACE FUNCTION get_upcoming_schedule_runs(
    p_hours INTEGER DEFAULT 24
)
RETURNS TABLE (
    schedule_id VARCHAR(36),
    schedule_name VARCHAR(255),
    workflow_id VARCHAR(36),
    next_run_at TIMESTAMPTZ,
    cron_expression VARCHAR(100)
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        ws.id,
        ws.name,
        ws.workflow_id,
        ws.next_run_at,
        ws.cron_expression
    FROM workflow_schedules ws
    WHERE ws.is_enabled = true
      AND ws.is_paused = false
      AND ws.next_run_at <= NOW() + (p_hours || ' hours')::INTERVAL
      AND ws.next_run_at >= NOW()
    ORDER BY ws.next_run_at;
END;
$$ LANGUAGE plpgsql;

-- Cleanup old data
CREATE OR REPLACE FUNCTION cleanup_old_workflow_data(
    p_retention_days INTEGER DEFAULT 90
)
RETURNS TABLE (
    table_name TEXT,
    deleted_count BIGINT
) AS $$
DECLARE
    v_cutoff TIMESTAMPTZ := NOW() - (p_retention_days || ' days')::INTERVAL;
    v_count BIGINT;
BEGIN
    -- Cleanup workflow events
    DELETE FROM workflow_events WHERE occurred_at < v_cutoff;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    table_name := 'workflow_events';
    deleted_count := v_count;
    RETURN NEXT;
    
    -- Cleanup metrics
    DELETE FROM workflow_metrics WHERE recorded_at < v_cutoff;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    table_name := 'workflow_metrics';
    deleted_count := v_count;
    RETURN NEXT;
    
    -- Cleanup artifacts
    DELETE FROM workflow_artifacts WHERE created_at < v_cutoff;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    table_name := 'workflow_artifacts';
    deleted_count := v_count;
    RETURN NEXT;
    
    -- Cleanup task runs (only for completed workflows)
    DELETE FROM task_runs 
    WHERE workflow_run_id IN (
        SELECT id FROM workflow_runs 
        WHERE status IN ('completed', 'failed', 'cancelled')
          AND created_at < v_cutoff
    );
    GET DIAGNOSTICS v_count = ROW_COUNT;
    table_name := 'task_runs';
    deleted_count := v_count;
    RETURN NEXT;
    
    -- Cleanup workflow runs
    DELETE FROM workflow_runs 
    WHERE status IN ('completed', 'failed', 'cancelled')
      AND created_at < v_cutoff;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    table_name := 'workflow_runs';
    deleted_count := v_count;
    RETURN NEXT;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- Scheduled Jobs Table (for pg_cron if available)
-- =============================================================================

CREATE TABLE IF NOT EXISTS scheduled_jobs (
    id SERIAL PRIMARY KEY,
    job_name VARCHAR(255) UNIQUE NOT NULL,
    schedule VARCHAR(100) NOT NULL,
    command TEXT NOT NULL,
    is_enabled BOOLEAN DEFAULT true,
    last_run_at TIMESTAMPTZ,
    last_status VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Insert default jobs
INSERT INTO scheduled_jobs (job_name, schedule, command) VALUES
    ('refresh_views', '0 * * * *', 'SELECT refresh_workflow_views()'),
    ('cleanup_data', '0 3 * * *', 'SELECT cleanup_old_workflow_data(90)')
ON CONFLICT (job_name) DO NOTHING;

-- =============================================================================
-- Audit Logging
-- =============================================================================

CREATE TABLE IF NOT EXISTS workflow_audit_log (
    id SERIAL PRIMARY KEY,
    table_name VARCHAR(100) NOT NULL,
    operation VARCHAR(10) NOT NULL,
    record_id VARCHAR(36) NOT NULL,
    old_data JSONB,
    new_data JSONB,
    changed_by VARCHAR(255),
    changed_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_table ON workflow_audit_log(table_name);
CREATE INDEX IF NOT EXISTS idx_audit_record ON workflow_audit_log(record_id);
CREATE INDEX IF NOT EXISTS idx_audit_time ON workflow_audit_log(changed_at);

-- Audit trigger function
CREATE OR REPLACE FUNCTION workflow_audit_trigger()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO workflow_audit_log (table_name, operation, record_id, new_data)
        VALUES (TG_TABLE_NAME, 'INSERT', NEW.id, to_jsonb(NEW));
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO workflow_audit_log (table_name, operation, record_id, old_data, new_data)
        VALUES (TG_TABLE_NAME, 'UPDATE', NEW.id, to_jsonb(OLD), to_jsonb(NEW));
    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO workflow_audit_log (table_name, operation, record_id, old_data)
        VALUES (TG_TABLE_NAME, 'DELETE', OLD.id, to_jsonb(OLD));
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- Performance Tuning
-- =============================================================================

-- Set optimal configuration for workflow processing
ALTER SYSTEM SET work_mem = '256MB';
ALTER SYSTEM SET maintenance_work_mem = '512MB';
ALTER SYSTEM SET random_page_cost = 1.1;
ALTER SYSTEM SET effective_cache_size = '2GB';
ALTER SYSTEM SET max_parallel_workers_per_gather = 2;
ALTER SYSTEM SET max_parallel_workers = 4;

-- Grant permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO iq167;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO iq167;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO iq167;

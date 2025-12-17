-- IQ-167 V5.0 ULTRA - Data Validation Service Database Init
-- PostgreSQL 15+ initialization script

-- =============================================================================
-- Extensions
-- =============================================================================
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- =============================================================================
-- Custom Types
-- =============================================================================
DO $$ BEGIN
    CREATE TYPE schema_type AS ENUM ('json_schema', 'avro', 'protobuf', 'custom');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE validation_status AS ENUM ('pending', 'running', 'completed', 'failed', 'cancelled');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE severity_level AS ENUM ('info', 'warning', 'error', 'critical');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE alert_status AS ENUM ('active', 'acknowledged', 'resolved', 'suppressed');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE quality_dimension AS ENUM ('completeness', 'accuracy', 'consistency', 'timeliness', 'uniqueness');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- =============================================================================
-- Validation Results Partitioned Table (for high volume)
-- =============================================================================
CREATE TABLE IF NOT EXISTS validation_results_archive (
    id UUID DEFAULT uuid_generate_v4(),
    job_id UUID NOT NULL,
    schema_id UUID,
    rule_id UUID,
    rule_name VARCHAR(255),
    
    status VARCHAR(20) NOT NULL,
    severity VARCHAR(20),
    error_message TEXT,
    
    record_index INTEGER,
    field_name VARCHAR(255),
    field_value TEXT,
    expected_value TEXT,
    
    context JSONB DEFAULT '{}',
    
    validated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    PRIMARY KEY (id, validated_at)
) PARTITION BY RANGE (validated_at);

-- Create partitions for the next 12 months
DO $$
DECLARE
    start_date DATE := DATE_TRUNC('month', CURRENT_DATE);
    end_date DATE;
    partition_name TEXT;
BEGIN
    FOR i IN 0..11 LOOP
        end_date := start_date + INTERVAL '1 month';
        partition_name := 'validation_results_archive_' || TO_CHAR(start_date, 'YYYY_MM');
        
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF validation_results_archive
             FOR VALUES FROM (%L) TO (%L)',
            partition_name, start_date, end_date
        );
        
        start_date := end_date;
    END LOOP;
END $$;

-- =============================================================================
-- Indexes for Performance
-- =============================================================================

-- Validation results indexes
CREATE INDEX IF NOT EXISTS idx_results_archive_job ON validation_results_archive(job_id);
CREATE INDEX IF NOT EXISTS idx_results_archive_schema ON validation_results_archive(schema_id);
CREATE INDEX IF NOT EXISTS idx_results_archive_status ON validation_results_archive(status);
CREATE INDEX IF NOT EXISTS idx_results_archive_time ON validation_results_archive(validated_at DESC);

-- =============================================================================
-- Materialized Views for Analytics
-- =============================================================================

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_validation_summary AS
SELECT 
    DATE_TRUNC('hour', validated_at) as hour,
    schema_id,
    status,
    COUNT(*) as count,
    COUNT(DISTINCT job_id) as job_count
FROM validation_results_archive
WHERE validated_at > NOW() - INTERVAL '7 days'
GROUP BY 1, 2, 3;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_validation_summary 
ON mv_validation_summary(hour, schema_id, status);

-- =============================================================================
-- Functions
-- =============================================================================

-- Function to refresh validation summary
CREATE OR REPLACE FUNCTION refresh_validation_summary()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_validation_summary;
END;
$$ LANGUAGE plpgsql;

-- Function to calculate quality score
CREATE OR REPLACE FUNCTION calculate_quality_score(
    p_completeness FLOAT,
    p_accuracy FLOAT,
    p_consistency FLOAT,
    p_timeliness FLOAT,
    p_uniqueness FLOAT
) RETURNS FLOAT AS $$
BEGIN
    RETURN (
        COALESCE(p_completeness, 0) * 0.25 +
        COALESCE(p_accuracy, 0) * 0.25 +
        COALESCE(p_consistency, 0) * 0.20 +
        COALESCE(p_timeliness, 0) * 0.15 +
        COALESCE(p_uniqueness, 0) * 0.15
    );
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- Function to detect anomalies using z-score
CREATE OR REPLACE FUNCTION detect_zscore_anomaly(
    p_value FLOAT,
    p_mean FLOAT,
    p_stddev FLOAT,
    p_threshold FLOAT DEFAULT 3.0
) RETURNS BOOLEAN AS $$
BEGIN
    IF p_stddev = 0 THEN
        RETURN FALSE;
    END IF;
    RETURN ABS((p_value - p_mean) / p_stddev) > p_threshold;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- =============================================================================
-- Scheduled Jobs Support
-- =============================================================================

CREATE TABLE IF NOT EXISTS cron_jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL UNIQUE,
    schedule VARCHAR(100) NOT NULL,
    command TEXT NOT NULL,
    enabled BOOLEAN DEFAULT TRUE,
    last_run_at TIMESTAMP WITH TIME ZONE,
    next_run_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Insert default cron jobs
INSERT INTO cron_jobs (name, schedule, command, enabled) VALUES
    ('refresh_validation_summary', '0 * * * *', 'SELECT refresh_validation_summary()', TRUE),
    ('cleanup_old_results', '0 0 * * *', 'DELETE FROM validation_results_archive WHERE validated_at < NOW() - INTERVAL ''90 days''', TRUE)
ON CONFLICT (name) DO NOTHING;

-- =============================================================================
-- Audit Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS validation_audit_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    table_name VARCHAR(100) NOT NULL,
    operation VARCHAR(20) NOT NULL,
    record_id UUID,
    old_data JSONB,
    new_data JSONB,
    changed_by VARCHAR(255),
    changed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_table ON validation_audit_log(table_name);
CREATE INDEX IF NOT EXISTS idx_audit_time ON validation_audit_log(changed_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_record ON validation_audit_log(record_id);

-- =============================================================================
-- Performance Tuning
-- =============================================================================

-- Optimize for validation workloads
ALTER SYSTEM SET work_mem = '256MB';
ALTER SYSTEM SET maintenance_work_mem = '512MB';
ALTER SYSTEM SET random_page_cost = 1.1;
ALTER SYSTEM SET effective_cache_size = '2GB';
ALTER SYSTEM SET max_parallel_workers_per_gather = 4;

-- =============================================================================
-- Grants
-- =============================================================================

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO iq167;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO iq167;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO iq167;

-- =============================================================================
-- Completion Message
-- =============================================================================

DO $$
BEGIN
    RAISE NOTICE 'Data Validation Service database initialized successfully';
END $$;

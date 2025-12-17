-- =============================================================================
-- IQ-167 V5.0 ULTRA - Feature Store Service Database Initialization
-- =============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- =============================================================================
-- Custom Types
-- =============================================================================

DO $$ BEGIN
    CREATE TYPE data_source_type AS ENUM (
        'database', 'kafka', 'redis', 's3', 'api', 'file', 'clickhouse', 'timescaledb'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE feature_group_type AS ENUM (
        'batch', 'streaming', 'on_demand', 'precomputed'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE entity_type AS ENUM (
        'asset', 'protocol', 'wallet', 'pool', 'user', 'order', 'position'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE feature_value_type AS ENUM (
        'int32', 'int64', 'float32', 'float64', 'string', 'bool', 
        'timestamp', 'array_float32', 'array_float64', 'json'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE materialization_status AS ENUM (
        'pending', 'running', 'completed', 'failed', 'cancelled'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE feature_view_type AS ENUM (
        'standard', 'on_demand', 'stream'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE health_status AS ENUM (
        'healthy', 'unhealthy', 'unknown'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE group_status AS ENUM (
        'created', 'active', 'deprecated', 'archived'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- =============================================================================
-- Tables (created by SQLAlchemy, but we add performance optimizations)
-- =============================================================================

-- Feature values time-series table (optional - for historical feature storage)
CREATE TABLE IF NOT EXISTS feature_values_ts (
    time TIMESTAMPTZ NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    feature_group_id UUID NOT NULL,
    feature_name TEXT NOT NULL,
    value_int64 BIGINT,
    value_float64 DOUBLE PRECISION,
    value_string TEXT,
    value_bool BOOLEAN,
    value_json JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Convert to hypertable for time-series optimization
SELECT create_hypertable('feature_values_ts', 'time', 
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Create indexes for common queries
CREATE INDEX IF NOT EXISTS idx_feature_values_ts_entity 
    ON feature_values_ts (entity_type, entity_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_feature_values_ts_feature 
    ON feature_values_ts (feature_group_id, feature_name, time DESC);
CREATE INDEX IF NOT EXISTS idx_feature_values_ts_entity_feature 
    ON feature_values_ts (entity_type, entity_id, feature_name, time DESC);

-- Enable compression on older chunks
ALTER TABLE feature_values_ts SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'entity_type, entity_id, feature_name'
);

-- Add compression policy (compress chunks older than 7 days)
SELECT add_compression_policy('feature_values_ts', INTERVAL '7 days', if_not_exists => TRUE);

-- Add retention policy (drop chunks older than 365 days)
SELECT add_retention_policy('feature_values_ts', INTERVAL '365 days', if_not_exists => TRUE);

-- =============================================================================
-- Performance Tuning
-- =============================================================================

-- Increase work_mem for complex queries
ALTER SYSTEM SET work_mem = '256MB';

-- Increase maintenance_work_mem for faster index creation
ALTER SYSTEM SET maintenance_work_mem = '512MB';

-- Optimize for SSDs
ALTER SYSTEM SET random_page_cost = 1.1;

-- Increase effective_cache_size
ALTER SYSTEM SET effective_cache_size = '2GB';

-- Enable parallel query execution
ALTER SYSTEM SET max_parallel_workers_per_gather = 4;

-- Reload configuration
SELECT pg_reload_conf();

-- =============================================================================
-- Audit Log Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS feature_audit_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    operation TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id UUID,
    entity_name TEXT,
    old_value JSONB,
    new_value JSONB,
    user_id TEXT,
    user_name TEXT,
    service_name TEXT,
    request_id TEXT,
    ip_address TEXT,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Index for audit log queries
CREATE INDEX IF NOT EXISTS idx_audit_log_entity ON feature_audit_log (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_time ON feature_audit_log (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_user ON feature_audit_log (user_id);

-- =============================================================================
-- Grants
-- =============================================================================

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO iq167;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO iq167;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO iq167;

-- =============================================================================
-- Seed Default Entity Types
-- =============================================================================

-- This will be handled by the application on startup

COMMIT;

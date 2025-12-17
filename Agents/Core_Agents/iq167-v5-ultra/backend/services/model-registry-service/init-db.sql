-- IQ-167 V5.0 ULTRA - Model Registry Service
-- Database Initialization Script

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create custom types
DO $$ BEGIN
    CREATE TYPE model_stage AS ENUM ('development', 'staging', 'production', 'archived', 'deleted');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE deployment_status AS ENUM ('pending', 'deploying', 'running', 'updating', 'stopping', 'stopped', 'failed', 'rolling_back');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE alert_severity AS ENUM ('low', 'medium', 'high', 'critical');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE alert_status AS ENUM ('active', 'acknowledged', 'resolved');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE ab_test_status AS ENUM ('draft', 'running', 'paused', 'completed', 'cancelled');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Create MLflow database if needed
CREATE DATABASE mlflow WITH OWNER postgres;

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE iq167_models TO postgres;

-- Set default configurations
ALTER DATABASE iq167_models SET timezone TO 'UTC';

-- Performance tuning for development
ALTER SYSTEM SET shared_buffers = '256MB';
ALTER SYSTEM SET effective_cache_size = '768MB';
ALTER SYSTEM SET work_mem = '16MB';
ALTER SYSTEM SET maintenance_work_mem = '128MB';
ALTER SYSTEM SET max_wal_size = '4GB';

-- Log settings for development
ALTER SYSTEM SET log_statement = 'all';
ALTER SYSTEM SET log_duration = on;

-- Notify completion
DO $$
BEGIN
    RAISE NOTICE 'Model Registry database initialized successfully';
END $$;

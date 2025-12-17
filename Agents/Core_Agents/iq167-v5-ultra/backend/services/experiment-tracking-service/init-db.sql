-- IQ-167 V5.0 ULTRA - Experiment Tracking Service
-- Database Initialization Script

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create experiment status enum
DO $$ BEGIN
    CREATE TYPE experiment_status AS ENUM ('active', 'paused', 'completed', 'archived');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Create run status enum
DO $$ BEGIN
    CREATE TYPE run_status AS ENUM ('scheduled', 'running', 'completed', 'failed', 'killed', 'timeout');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Create trial status enum
DO $$ BEGIN
    CREATE TYPE trial_status AS ENUM ('waiting', 'running', 'completed', 'pruned', 'failed');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Create study status enum
DO $$ BEGIN
    CREATE TYPE study_status AS ENUM ('created', 'running', 'paused', 'completed', 'failed');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Create MLflow database
CREATE DATABASE mlflow;

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE iq167_experiments TO postgres;
GRANT ALL PRIVILEGES ON DATABASE mlflow TO postgres;

-- Set default timezone
SET timezone = 'UTC';

-- Configure for performance
ALTER SYSTEM SET shared_buffers = '256MB';
ALTER SYSTEM SET effective_cache_size = '768MB';
ALTER SYSTEM SET work_mem = '16MB';
ALTER SYSTEM SET maintenance_work_mem = '128MB';
ALTER SYSTEM SET max_wal_size = '4GB';

-- Enable query logging for development
ALTER SYSTEM SET log_statement = 'all';
ALTER SYSTEM SET log_duration = on;

-- Create indexes for common queries (will be created by SQLAlchemy, but good to document)
-- CREATE INDEX IF NOT EXISTS idx_experiments_project_id ON experiments(project_id);
-- CREATE INDEX IF NOT EXISTS idx_runs_experiment_id ON runs(experiment_id);
-- CREATE INDEX IF NOT EXISTS idx_run_metrics_run_id ON run_metrics(run_id);
-- CREATE INDEX IF NOT EXISTS idx_trials_study_id ON trials(study_id);

-- Output success message
DO $$
BEGIN
    RAISE NOTICE 'Database initialization completed successfully';
END $$;

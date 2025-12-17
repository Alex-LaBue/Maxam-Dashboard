-- IQ-167 V5.0 ULTRA - ML Training Service Database Initialization

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create custom types
DO $$ BEGIN
    CREATE TYPE model_stage AS ENUM ('development', 'staging', 'canary', 'production', 'archived');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE training_status AS ENUM ('pending', 'queued', 'running', 'completed', 'failed', 'cancelled');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE agent_type AS ENUM ('sentiment', 'fundamental', 'technical', 'liquidity', 'portfolio', 'risk', 'master');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE iq167_ml TO postgres;

-- Create MLflow tables (if not using MLflow backend)
-- MLflow will create its own tables when needed

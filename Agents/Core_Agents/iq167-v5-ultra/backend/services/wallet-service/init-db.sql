-- IQ-167 V5.0 ULTRA - Wallet Service Database Initialization
-- This script runs when the PostgreSQL container starts for the first time

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create database if not exists (handled by Docker env)
-- CREATE DATABASE iq167_wallet;

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE iq167_wallet TO postgres;

-- Create custom types (if needed before SQLAlchemy migrations)
DO $$ 
BEGIN
    -- WalletType enum
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'wallettype') THEN
        CREATE TYPE wallettype AS ENUM ('hot', 'warm', 'cold', 'custody', 'trading', 'reserve');
    END IF;
    
    -- WalletStatus enum
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'walletstatus') THEN
        CREATE TYPE walletstatus AS ENUM ('active', 'inactive', 'locked', 'suspended', 'archived');
    END IF;
    
    -- ChainType enum
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'chaintype') THEN
        CREATE TYPE chaintype AS ENUM ('solana', 'ethereum', 'bitcoin', 'polygon', 'arbitrum', 'optimism', 'bnb');
    END IF;
END $$;

-- Create indexes for common queries (optional, SQLAlchemy will create these)
-- CREATE INDEX IF NOT EXISTS idx_wallets_status ON wallets(status);
-- CREATE INDEX IF NOT EXISTS idx_addresses_chain ON addresses(chain);
-- CREATE INDEX IF NOT EXISTS idx_transactions_status ON transactions(status);

-- Insert default policies (optional seed data)
-- These will be created by the application if needed

-- Log completion
DO $$ 
BEGIN
    RAISE NOTICE 'IQ-167 Wallet Service database initialized successfully';
END $$;

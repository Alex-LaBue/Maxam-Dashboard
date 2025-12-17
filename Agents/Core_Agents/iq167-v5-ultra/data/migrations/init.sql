-- =============================================================================
-- IQ-167 V5.0 ULTRA - PostgreSQL Database Schema
-- =============================================================================
-- © 2024-2025 Maxam Capital Management LLC
-- Primary database schema for transactional data
-- =============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- =============================================================================
-- SCHEMAS
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS auth;
CREATE SCHEMA IF NOT EXISTS users;
CREATE SCHEMA IF NOT EXISTS portfolio;
CREATE SCHEMA IF NOT EXISTS trading;
CREATE SCHEMA IF NOT EXISTS risk;
CREATE SCHEMA IF NOT EXISTS audit;
CREATE SCHEMA IF NOT EXISTS agents;

-- =============================================================================
-- ENUM TYPES
-- =============================================================================

-- User roles (10 roles as per SRS)
CREATE TYPE users.user_role AS ENUM (
    'owner',
    'admin',
    'portfolio_manager',
    'trader',
    'analyst',
    'risk_officer',
    'security_admin',
    'system_admin',
    'investor',
    'readonly'
);

-- User status
CREATE TYPE users.user_status AS ENUM (
    'pending',
    'active',
    'suspended',
    'deactivated'
);

-- MFA types
CREATE TYPE auth.mfa_type AS ENUM (
    'totp',
    'sms',
    'hardware_key',
    'email'
);

-- Asset classes (17+ as per SRS)
CREATE TYPE portfolio.asset_class AS ENUM (
    'crypto_l1',
    'crypto_l2',
    'crypto_defi',
    'crypto_stablecoin',
    'crypto_meme',
    'equity',
    'equity_etf',
    'fixed_income',
    'fixed_income_etf',
    'commodity',
    'commodity_etf',
    'forex',
    'derivative_futures',
    'derivative_options',
    'derivative_perp',
    'reit',
    'alternative'
);

-- Order types
CREATE TYPE trading.order_type AS ENUM (
    'market',
    'limit',
    'stop_loss',
    'stop_limit',
    'take_profit',
    'trailing_stop',
    'twap',
    'vwap',
    'iceberg'
);

-- Order status
CREATE TYPE trading.order_status AS ENUM (
    'pending',
    'submitted',
    'partial_fill',
    'filled',
    'cancelled',
    'rejected',
    'expired'
);

-- Order side
CREATE TYPE trading.order_side AS ENUM (
    'buy',
    'sell'
);

-- Position status
CREATE TYPE portfolio.position_status AS ENUM (
    'open',
    'closed',
    'liquidated'
);

-- Transaction types
CREATE TYPE portfolio.transaction_type AS ENUM (
    'deposit',
    'withdrawal',
    'buy',
    'sell',
    'transfer_in',
    'transfer_out',
    'fee',
    'dividend',
    'interest',
    'staking_reward',
    'airdrop'
);

-- Notification types
CREATE TYPE users.notification_type AS ENUM (
    'email',
    'sms',
    'push',
    'slack',
    'telegram',
    'webhook'
);

-- Alert severity
CREATE TYPE risk.alert_severity AS ENUM (
    'info',
    'warning',
    'critical',
    'emergency'
);

-- Agent types (19 agents)
CREATE TYPE agents.agent_type AS ENUM (
    'sentiment',
    'technical',
    'fundamental',
    'liquidity',
    'portfolio',
    'risk',
    'macro',
    'onchain',
    'news',
    'social',
    'momentum',
    'reversion',
    'arbitrage',
    'volatility',
    'market_making',
    'execution',
    'regulatory',
    'hedging',
    'master'
);

-- Agent signal action
CREATE TYPE agents.signal_action AS ENUM (
    'strong_buy',
    'buy',
    'hold',
    'sell',
    'strong_sell',
    'no_action'
);

-- =============================================================================
-- AUTH SCHEMA - Authentication & Authorization
-- =============================================================================

-- API Keys
CREATE TABLE auth.api_keys (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL,
    name VARCHAR(100) NOT NULL,
    key_hash VARCHAR(255) NOT NULL,
    key_prefix VARCHAR(20) NOT NULL,
    permissions JSONB DEFAULT '[]',
    rate_limit_per_minute INTEGER DEFAULT 1000,
    rate_limit_per_hour INTEGER DEFAULT 10000,
    is_active BOOLEAN DEFAULT true,
    last_used_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Refresh Tokens
CREATE TABLE auth.refresh_tokens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL,
    token_hash VARCHAR(255) NOT NULL,
    device_info JSONB,
    ip_address INET,
    user_agent TEXT,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- MFA Configurations
CREATE TABLE auth.mfa_configs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL UNIQUE,
    mfa_type auth.mfa_type NOT NULL,
    secret_encrypted TEXT,
    phone_number VARCHAR(20),
    backup_codes_hash TEXT[],
    is_enabled BOOLEAN DEFAULT false,
    verified_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Login Attempts (security tracking)
CREATE TABLE auth.login_attempts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID,
    email VARCHAR(255),
    ip_address INET NOT NULL,
    user_agent TEXT,
    success BOOLEAN NOT NULL,
    failure_reason VARCHAR(100),
    mfa_used BOOLEAN DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- USERS SCHEMA - User Management
-- =============================================================================

-- Users
CREATE TABLE users.users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    phone VARCHAR(20),
    role users.user_role NOT NULL DEFAULT 'readonly',
    status users.user_status NOT NULL DEFAULT 'pending',
    email_verified BOOLEAN DEFAULT false,
    email_verified_at TIMESTAMP WITH TIME ZONE,
    mfa_enabled BOOLEAN DEFAULT false,
    failed_login_attempts INTEGER DEFAULT 0,
    locked_until TIMESTAMP WITH TIME ZONE,
    last_login_at TIMESTAMP WITH TIME ZONE,
    last_login_ip INET,
    password_changed_at TIMESTAMP WITH TIME ZONE,
    preferences JSONB DEFAULT '{}',
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    deleted_at TIMESTAMP WITH TIME ZONE
);

-- Permissions
CREATE TABLE users.permissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    category VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Role Permissions
CREATE TABLE users.role_permissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    role users.user_role NOT NULL,
    permission_id UUID NOT NULL REFERENCES users.permissions(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(role, permission_id)
);

-- Sessions
CREATE TABLE users.sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users.users(id),
    token_hash VARCHAR(255) NOT NULL,
    device_type VARCHAR(50),
    device_name VARCHAR(100),
    browser VARCHAR(50),
    os VARCHAR(50),
    ip_address INET,
    location JSONB,
    is_active BOOLEAN DEFAULT true,
    last_activity_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Notification Preferences
CREATE TABLE users.notification_preferences (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users.users(id),
    notification_type users.notification_type NOT NULL,
    enabled BOOLEAN DEFAULT true,
    categories JSONB DEFAULT '["all"]',
    quiet_hours_start TIME,
    quiet_hours_end TIME,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(user_id, notification_type)
);

-- =============================================================================
-- PORTFOLIO SCHEMA - Portfolio & Position Management
-- =============================================================================

-- Assets (17+ asset types)
CREATE TABLE portfolio.assets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    symbol VARCHAR(20) NOT NULL,
    name VARCHAR(100) NOT NULL,
    asset_class portfolio.asset_class NOT NULL,
    chain VARCHAR(50),
    contract_address VARCHAR(100),
    decimals INTEGER DEFAULT 18,
    is_active BOOLEAN DEFAULT true,
    logo_url TEXT,
    coingecko_id VARCHAR(100),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(symbol, chain)
);

-- Funds
CREATE TABLE portfolio.funds (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    base_currency VARCHAR(10) DEFAULT 'USD',
    inception_date DATE,
    management_fee_bps INTEGER DEFAULT 200,
    performance_fee_bps INTEGER DEFAULT 2000,
    high_water_mark DECIMAL(20, 8) DEFAULT 0,
    current_nav DECIMAL(20, 8),
    total_aum DECIMAL(20, 2),
    is_active BOOLEAN DEFAULT true,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Fund NAV History
CREATE TABLE portfolio.fund_nav (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    nav_date DATE NOT NULL,
    nav_per_share DECIMAL(20, 8) NOT NULL,
    total_shares DECIMAL(20, 8) NOT NULL,
    total_aum DECIMAL(20, 2) NOT NULL,
    daily_return DECIMAL(10, 6),
    mtd_return DECIMAL(10, 6),
    ytd_return DECIMAL(10, 6),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(fund_id, nav_date)
);

-- Positions
CREATE TABLE portfolio.positions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    asset_id UUID NOT NULL REFERENCES portfolio.assets(id),
    quantity DECIMAL(30, 18) NOT NULL DEFAULT 0,
    average_cost DECIMAL(30, 18) NOT NULL DEFAULT 0,
    cost_basis DECIMAL(20, 8) NOT NULL DEFAULT 0,
    unrealized_pnl DECIMAL(20, 8),
    realized_pnl DECIMAL(20, 8) DEFAULT 0,
    current_price DECIMAL(30, 18),
    current_value DECIMAL(20, 8),
    weight_pct DECIMAL(10, 6),
    status portfolio.position_status DEFAULT 'open',
    opened_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    closed_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(fund_id, asset_id, status) WHERE status = 'open'
);

-- Transactions
CREATE TABLE portfolio.transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    asset_id UUID NOT NULL REFERENCES portfolio.assets(id),
    transaction_type portfolio.transaction_type NOT NULL,
    quantity DECIMAL(30, 18) NOT NULL,
    price DECIMAL(30, 18) NOT NULL,
    total_value DECIMAL(20, 8) NOT NULL,
    fee DECIMAL(20, 8) DEFAULT 0,
    fee_currency VARCHAR(10),
    reference_id VARCHAR(100),
    external_id VARCHAR(100),
    metadata JSONB DEFAULT '{}',
    executed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Tax Lots (FIFO/LIFO cost basis tracking)
CREATE TABLE portfolio.tax_lots (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    asset_id UUID NOT NULL REFERENCES portfolio.assets(id),
    transaction_id UUID REFERENCES portfolio.transactions(id),
    quantity DECIMAL(30, 18) NOT NULL,
    remaining_quantity DECIMAL(30, 18) NOT NULL,
    cost_per_unit DECIMAL(30, 18) NOT NULL,
    acquired_at TIMESTAMP WITH TIME ZONE NOT NULL,
    is_closed BOOLEAN DEFAULT false,
    closed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- TRADING SCHEMA - Order Management
-- =============================================================================

-- Trading Venues
CREATE TABLE trading.venues (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    venue_type VARCHAR(50) NOT NULL,
    api_type VARCHAR(50) NOT NULL,
    is_active BOOLEAN DEFAULT true,
    supported_assets JSONB,
    fee_structure JSONB,
    rate_limits JSONB,
    credentials_encrypted TEXT,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Orders
CREATE TABLE trading.orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    asset_id UUID NOT NULL REFERENCES portfolio.assets(id),
    venue_id UUID REFERENCES trading.venues(id),
    client_order_id VARCHAR(100) NOT NULL UNIQUE,
    external_order_id VARCHAR(100),
    order_type trading.order_type NOT NULL,
    side trading.order_side NOT NULL,
    quantity DECIMAL(30, 18) NOT NULL,
    filled_quantity DECIMAL(30, 18) DEFAULT 0,
    price DECIMAL(30, 18),
    stop_price DECIMAL(30, 18),
    average_fill_price DECIMAL(30, 18),
    status trading.order_status DEFAULT 'pending',
    time_in_force VARCHAR(10) DEFAULT 'GTC',
    expire_at TIMESTAMP WITH TIME ZONE,
    algo_type VARCHAR(50),
    algo_params JSONB,
    parent_order_id UUID REFERENCES trading.orders(id),
    agent_id VARCHAR(50),
    agent_confidence DECIMAL(5, 4),
    agent_signals JSONB,
    risk_checked BOOLEAN DEFAULT false,
    risk_check_result JSONB,
    error_message TEXT,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    submitted_at TIMESTAMP WITH TIME ZONE,
    filled_at TIMESTAMP WITH TIME ZONE,
    cancelled_at TIMESTAMP WITH TIME ZONE,
    created_by UUID REFERENCES users.users(id)
);

-- Order Fills
CREATE TABLE trading.fills (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID NOT NULL REFERENCES trading.orders(id),
    venue_id UUID REFERENCES trading.venues(id),
    external_fill_id VARCHAR(100),
    quantity DECIMAL(30, 18) NOT NULL,
    price DECIMAL(30, 18) NOT NULL,
    total_value DECIMAL(20, 8) NOT NULL,
    fee DECIMAL(20, 8),
    fee_currency VARCHAR(10),
    fee_type VARCHAR(20),
    liquidity_type VARCHAR(10),
    venue_timestamp TIMESTAMP WITH TIME ZONE,
    executed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Order Events (Audit Trail)
CREATE TABLE trading.order_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID NOT NULL REFERENCES trading.orders(id),
    event_type VARCHAR(50) NOT NULL,
    previous_status VARCHAR(20),
    new_status VARCHAR(20),
    details JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- RISK SCHEMA - Risk Management
-- =============================================================================

-- Risk Limits
CREATE TABLE risk.limits (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    limit_type VARCHAR(50) NOT NULL,
    limit_name VARCHAR(100) NOT NULL,
    limit_value DECIMAL(20, 8) NOT NULL,
    warning_threshold DECIMAL(5, 4) DEFAULT 0.8,
    current_value DECIMAL(20, 8),
    current_utilization DECIMAL(5, 4),
    is_active BOOLEAN DEFAULT true,
    breach_action VARCHAR(50) DEFAULT 'alert',
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(fund_id, limit_type, limit_name)
);

-- Risk Metrics Snapshots
CREATE TABLE risk.metrics_snapshots (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    snapshot_time TIMESTAMP WITH TIME ZONE NOT NULL,
    var_95 DECIMAL(20, 8),
    var_99 DECIMAL(20, 8),
    cvar_95 DECIMAL(20, 8),
    cvar_99 DECIMAL(20, 8),
    sharpe_ratio DECIMAL(10, 6),
    sortino_ratio DECIMAL(10, 6),
    max_drawdown DECIMAL(10, 6),
    current_drawdown DECIMAL(10, 6),
    beta_to_btc DECIMAL(10, 6),
    beta_to_spy DECIMAL(10, 6),
    correlation_matrix JSONB,
    exposure_by_class JSONB,
    exposure_by_venue JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Risk Alerts
CREATE TABLE risk.alerts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    alert_type VARCHAR(50) NOT NULL,
    severity risk.alert_severity NOT NULL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    details JSONB,
    is_acknowledged BOOLEAN DEFAULT false,
    acknowledged_by UUID REFERENCES users.users(id),
    acknowledged_at TIMESTAMP WITH TIME ZONE,
    resolved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- AGENTS SCHEMA - AI Agent System
-- =============================================================================

-- Agent Configurations
CREATE TABLE agents.configurations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_type agents.agent_type NOT NULL,
    name VARCHAR(100) NOT NULL,
    version VARCHAR(20) NOT NULL,
    is_active BOOLEAN DEFAULT true,
    config JSONB NOT NULL DEFAULT '{}',
    model_version VARCHAR(50),
    weights JSONB,
    thresholds JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(agent_type, version)
);

-- Agent Signals
CREATE TABLE agents.signals (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_type agents.agent_type NOT NULL,
    asset_id UUID REFERENCES portfolio.assets(id),
    fund_id UUID REFERENCES portfolio.funds(id),
    signal_action agents.signal_action NOT NULL,
    confidence DECIMAL(5, 4) NOT NULL,
    score DECIMAL(10, 4),
    reasoning TEXT,
    input_data JSONB,
    metadata JSONB,
    valid_until TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Agent Performance
CREATE TABLE agents.performance (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_type agents.agent_type NOT NULL,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    total_signals INTEGER DEFAULT 0,
    correct_signals INTEGER DEFAULT 0,
    accuracy DECIMAL(5, 4),
    avg_confidence DECIMAL(5, 4),
    sharpe_contribution DECIMAL(10, 6),
    pnl_contribution DECIMAL(20, 8),
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(agent_type, period_start, period_end)
);

-- Master Agent Decisions
CREATE TABLE agents.master_decisions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fund_id UUID NOT NULL REFERENCES portfolio.funds(id),
    asset_id UUID REFERENCES portfolio.assets(id),
    final_action agents.signal_action NOT NULL,
    final_confidence DECIMAL(5, 4) NOT NULL,
    component_signals JSONB NOT NULL,
    conflict_resolution JSONB,
    risk_override BOOLEAN DEFAULT false,
    risk_override_reason TEXT,
    order_id UUID REFERENCES trading.orders(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- AUDIT SCHEMA - Audit Logging
-- =============================================================================

-- Audit Logs
CREATE TABLE audit.logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID,
    session_id UUID,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    resource_id UUID,
    old_values JSONB,
    new_values JSONB,
    ip_address INET,
    user_agent TEXT,
    request_id VARCHAR(100),
    success BOOLEAN DEFAULT true,
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- INDEXES
-- =============================================================================

-- Users indexes
CREATE INDEX idx_users_email ON users.users(email);
CREATE INDEX idx_users_role ON users.users(role);
CREATE INDEX idx_users_status ON users.users(status);
CREATE INDEX idx_sessions_user_id ON users.sessions(user_id);
CREATE INDEX idx_sessions_expires_at ON users.sessions(expires_at);

-- Auth indexes
CREATE INDEX idx_api_keys_user_id ON auth.api_keys(user_id);
CREATE INDEX idx_api_keys_prefix ON auth.api_keys(key_prefix);
CREATE INDEX idx_refresh_tokens_user_id ON auth.refresh_tokens(user_id);
CREATE INDEX idx_login_attempts_email ON auth.login_attempts(email);
CREATE INDEX idx_login_attempts_ip ON auth.login_attempts(ip_address);
CREATE INDEX idx_login_attempts_created_at ON auth.login_attempts(created_at);

-- Portfolio indexes
CREATE INDEX idx_positions_fund_id ON portfolio.positions(fund_id);
CREATE INDEX idx_positions_asset_id ON portfolio.positions(asset_id);
CREATE INDEX idx_positions_status ON portfolio.positions(status);
CREATE INDEX idx_transactions_fund_id ON portfolio.transactions(fund_id);
CREATE INDEX idx_transactions_asset_id ON portfolio.transactions(asset_id);
CREATE INDEX idx_transactions_executed_at ON portfolio.transactions(executed_at);
CREATE INDEX idx_fund_nav_fund_date ON portfolio.fund_nav(fund_id, nav_date);

-- Trading indexes
CREATE INDEX idx_orders_fund_id ON trading.orders(fund_id);
CREATE INDEX idx_orders_asset_id ON trading.orders(asset_id);
CREATE INDEX idx_orders_status ON trading.orders(status);
CREATE INDEX idx_orders_created_at ON trading.orders(created_at);
CREATE INDEX idx_orders_client_order_id ON trading.orders(client_order_id);
CREATE INDEX idx_fills_order_id ON trading.fills(order_id);
CREATE INDEX idx_fills_executed_at ON trading.fills(executed_at);
CREATE INDEX idx_order_events_order_id ON trading.order_events(order_id);

-- Risk indexes
CREATE INDEX idx_risk_alerts_fund_id ON risk.alerts(fund_id);
CREATE INDEX idx_risk_alerts_severity ON risk.alerts(severity);
CREATE INDEX idx_risk_alerts_created_at ON risk.alerts(created_at);
CREATE INDEX idx_risk_metrics_fund_time ON risk.metrics_snapshots(fund_id, snapshot_time);

-- Agent indexes
CREATE INDEX idx_agent_signals_type ON agents.signals(agent_type);
CREATE INDEX idx_agent_signals_asset ON agents.signals(asset_id);
CREATE INDEX idx_agent_signals_created ON agents.signals(created_at);
CREATE INDEX idx_master_decisions_fund ON agents.master_decisions(fund_id);
CREATE INDEX idx_master_decisions_created ON agents.master_decisions(created_at);

-- Audit indexes
CREATE INDEX idx_audit_user_id ON audit.logs(user_id);
CREATE INDEX idx_audit_action ON audit.logs(action);
CREATE INDEX idx_audit_resource ON audit.logs(resource_type, resource_id);
CREATE INDEX idx_audit_created_at ON audit.logs(created_at);

-- =============================================================================
-- TRIGGERS
-- =============================================================================

-- Update timestamp trigger function
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply triggers
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users.users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER update_positions_updated_at BEFORE UPDATE ON portfolio.positions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER update_orders_updated_at BEFORE UPDATE ON trading.orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER update_limits_updated_at BEFORE UPDATE ON risk.limits
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER update_agent_configs_updated_at BEFORE UPDATE ON agents.configurations
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- =============================================================================
-- SEED DATA - Permissions
-- =============================================================================

INSERT INTO users.permissions (name, description, category) VALUES
-- User Management
('users.view', 'View user list and details', 'users'),
('users.create', 'Create new users', 'users'),
('users.edit', 'Edit user details', 'users'),
('users.delete', 'Delete/deactivate users', 'users'),
('users.manage_roles', 'Assign and manage user roles', 'users'),

-- Portfolio Management
('portfolio.view', 'View portfolio and positions', 'portfolio'),
('portfolio.trade', 'Execute trades', 'portfolio'),
('portfolio.rebalance', 'Rebalance portfolio', 'portfolio'),
('portfolio.manage_funds', 'Create and manage funds', 'portfolio'),

-- Trading Operations
('trading.view_orders', 'View order history', 'trading'),
('trading.create_orders', 'Create new orders', 'trading'),
('trading.cancel_orders', 'Cancel pending orders', 'trading'),
('trading.kill_switch', 'Activate emergency kill switch', 'trading'),
('trading.manage_venues', 'Configure trading venues', 'trading'),

-- Risk Management
('risk.view', 'View risk metrics and alerts', 'risk'),
('risk.manage_limits', 'Configure risk limits', 'risk'),
('risk.acknowledge_alerts', 'Acknowledge risk alerts', 'risk'),
('risk.override', 'Override risk checks', 'risk'),

-- Analytics
('analytics.view', 'View analytics and reports', 'analytics'),
('analytics.create_reports', 'Create custom reports', 'analytics'),
('analytics.export', 'Export data', 'analytics'),

-- System Administration
('system.view_config', 'View system configuration', 'system'),
('system.edit_config', 'Edit system configuration', 'system'),
('system.view_logs', 'View audit logs', 'system'),
('system.manage_api_keys', 'Manage API keys', 'system'),

-- Agent Management
('agents.view', 'View agent status and signals', 'agents'),
('agents.configure', 'Configure agent parameters', 'agents'),
('agents.override', 'Override agent decisions', 'agents'),

-- Security
('security.view_audit', 'View security audit logs', 'security'),
('security.manage_access', 'Manage access controls', 'security'),
('security.incident_response', 'Handle security incidents', 'security');

-- =============================================================================
-- SEED DATA - Role Permissions
-- =============================================================================

-- Owner has all permissions
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'owner', id FROM users.permissions;

-- Admin has most permissions except some security overrides
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'admin', id FROM users.permissions 
WHERE name NOT IN ('risk.override', 'security.incident_response');

-- Portfolio Manager
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'portfolio_manager', id FROM users.permissions 
WHERE category IN ('portfolio', 'trading', 'risk', 'analytics', 'agents')
   OR name IN ('users.view');

-- Trader
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'trader', id FROM users.permissions 
WHERE name IN ('portfolio.view', 'portfolio.trade', 'trading.view_orders', 
               'trading.create_orders', 'trading.cancel_orders', 'risk.view',
               'analytics.view', 'agents.view');

-- Analyst
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'analyst', id FROM users.permissions 
WHERE name IN ('portfolio.view', 'trading.view_orders', 'risk.view',
               'analytics.view', 'analytics.create_reports', 'analytics.export',
               'agents.view');

-- Risk Officer
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'risk_officer', id FROM users.permissions 
WHERE category = 'risk' OR name IN ('portfolio.view', 'trading.view_orders',
               'analytics.view', 'agents.view', 'trading.kill_switch');

-- Security Admin
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'security_admin', id FROM users.permissions 
WHERE category = 'security' OR name IN ('users.view', 'system.view_logs');

-- System Admin
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'system_admin', id FROM users.permissions 
WHERE category = 'system' OR name IN ('users.view', 'trading.manage_venues');

-- Investor (read-only investor portal)
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'investor', id FROM users.permissions 
WHERE name IN ('portfolio.view', 'analytics.view');

-- Readonly
INSERT INTO users.role_permissions (role, permission_id)
SELECT 'readonly', id FROM users.permissions 
WHERE name LIKE '%.view';

-- =============================================================================
-- SEED DATA - Default Assets (17+ asset classes)
-- =============================================================================

INSERT INTO portfolio.assets (symbol, name, asset_class, chain, decimals, is_active) VALUES
-- Crypto L1
('SOL', 'Solana', 'crypto_l1', 'solana', 9, true),
('BTC', 'Bitcoin', 'crypto_l1', 'bitcoin', 8, true),
('ETH', 'Ethereum', 'crypto_l1', 'ethereum', 18, true),
('ADA', 'Cardano', 'crypto_l1', 'cardano', 6, true),
('AVAX', 'Avalanche', 'crypto_l1', 'avalanche', 18, true),

-- Crypto L2/DeFi
('ARB', 'Arbitrum', 'crypto_l2', 'arbitrum', 18, true),
('OP', 'Optimism', 'crypto_l2', 'optimism', 18, true),
('MATIC', 'Polygon', 'crypto_l2', 'polygon', 18, true),
('UNI', 'Uniswap', 'crypto_defi', 'ethereum', 18, true),
('AAVE', 'Aave', 'crypto_defi', 'ethereum', 18, true),

-- Stablecoins
('USDC', 'USD Coin', 'crypto_stablecoin', 'ethereum', 6, true),
('USDT', 'Tether', 'crypto_stablecoin', 'ethereum', 6, true),

-- Equities ETF
('SPY', 'SPDR S&P 500 ETF', 'equity_etf', NULL, 2, true),
('QQQ', 'Invesco QQQ Trust', 'equity_etf', NULL, 2, true),
('IWM', 'iShares Russell 2000 ETF', 'equity_etf', NULL, 2, true),

-- Fixed Income ETF
('TLT', 'iShares 20+ Year Treasury Bond ETF', 'fixed_income_etf', NULL, 2, true),
('AGG', 'iShares Core U.S. Aggregate Bond ETF', 'fixed_income_etf', NULL, 2, true),
('HYG', 'iShares iBoxx High Yield Corporate Bond ETF', 'fixed_income_etf', NULL, 2, true),

-- Commodities
('GLD', 'SPDR Gold Shares', 'commodity_etf', NULL, 2, true),
('SLV', 'iShares Silver Trust', 'commodity_etf', NULL, 2, true),
('USO', 'United States Oil Fund', 'commodity_etf', NULL, 2, true),

-- REITs
('VNQ', 'Vanguard Real Estate ETF', 'reit', NULL, 2, true);

-- =============================================================================
-- SEED DATA - Trading Venues
-- =============================================================================

INSERT INTO trading.venues (name, venue_type, api_type, is_active, fee_structure) VALUES
-- Crypto DEX (Solana)
('Jupiter', 'dex', 'rest', true, '{"maker": 0, "taker": 0.0025}'),
('Raydium', 'dex', 'rpc', true, '{"maker": 0.0025, "taker": 0.0025}'),
('Orca', 'dex', 'rpc', true, '{"maker": 0.003, "taker": 0.003}'),
('Phoenix', 'dex', 'rpc', true, '{"maker": 0, "taker": 0.001}'),

-- Crypto DEX (EVM)
('Uniswap', 'dex', 'rpc', true, '{"maker": 0.003, "taker": 0.003}'),
('Curve', 'dex', 'rpc', true, '{"maker": 0.0004, "taker": 0.0004}'),

-- Crypto CEX
('Binance', 'cex', 'rest', true, '{"maker": 0.001, "taker": 0.001}'),
('Coinbase', 'cex', 'rest', true, '{"maker": 0.004, "taker": 0.006}'),
('Kraken', 'cex', 'rest', true, '{"maker": 0.0016, "taker": 0.0026}'),
('OKX', 'cex', 'rest', true, '{"maker": 0.0008, "taker": 0.001}'),

-- Traditional Brokers
('Interactive Brokers', 'broker', 'fix', true, '{"commission": 0.0005}'),
('Charles Schwab', 'broker', 'rest', true, '{"commission": 0}'),
('Fidelity', 'broker', 'rest', true, '{"commission": 0}'),

-- Derivatives
('Deribit', 'derivatives', 'rest', true, '{"maker": 0.0002, "taker": 0.0005}'),
('CME', 'derivatives', 'fix', true, '{"per_contract": 1.25}');

-- =============================================================================
-- SEED DATA - Default Fund
-- =============================================================================

INSERT INTO portfolio.funds (name, description, base_currency, inception_date, management_fee_bps, performance_fee_bps)
VALUES ('Maxam Capital Fund I', 'Flagship multi-asset algorithmic trading fund', 'USD', '2026-01-01', 200, 2000);

-- =============================================================================
-- SEED DATA - Agent Configurations (19 agents)
-- =============================================================================

INSERT INTO agents.configurations (agent_type, name, version, is_active, config) VALUES
('sentiment', 'Sentiment Analysis Agent', '1.0.0', true, '{"sources": ["twitter", "reddit", "news"], "update_interval_sec": 60}'),
('technical', 'Technical Analysis Agent', '1.0.0', true, '{"indicators": ["RSI", "MACD", "BB", "EMA"], "timeframes": ["1m", "5m", "1h", "4h", "1d"]}'),
('fundamental', 'Fundamental Analysis Agent', '1.0.0', true, '{"metrics": ["TVL", "revenue", "P/E", "P/B"], "update_interval_sec": 3600}'),
('liquidity', 'Liquidity Analysis Agent', '1.0.0', true, '{"min_depth_usd": 100000, "max_slippage_bps": 50}'),
('portfolio', 'Portfolio Optimization Agent', '1.0.0', true, '{"optimization_method": "mean_variance", "rebalance_threshold": 0.05}'),
('risk', 'Risk Management Agent', '1.0.0', true, '{"var_confidence": 0.95, "max_drawdown": 0.15, "veto_enabled": true}'),
('macro', 'Macro Economic Agent', '1.0.0', true, '{"indicators": ["GDP", "CPI", "unemployment", "fed_funds"], "sources": ["FRED", "BLS"]}'),
('onchain', 'On-Chain Analytics Agent', '1.0.0', true, '{"metrics": ["whale_txns", "exchange_flows", "active_addresses"]}'),
('news', 'News & Events Agent', '1.0.0', true, '{"sources": ["bloomberg", "reuters", "coindesk"], "sentiment_threshold": 0.7}'),
('social', 'Social Intelligence Agent', '1.0.0', true, '{"platforms": ["twitter", "discord", "telegram"], "influencer_tracking": true}'),
('momentum', 'Momentum Trading Agent', '1.0.0', true, '{"lookback_periods": [7, 14, 30], "signal_threshold": 0.6}'),
('reversion', 'Mean Reversion Agent', '1.0.0', true, '{"z_score_threshold": 2.0, "lookback_period": 20}'),
('arbitrage', 'Arbitrage Detection Agent', '1.0.0', true, '{"min_spread_bps": 10, "venues": ["binance", "coinbase", "jupiter"]}'),
('volatility', 'Volatility Trading Agent', '1.0.0', true, '{"vol_regime_thresholds": [0.2, 0.4, 0.6], "term_structure_weight": 0.3}'),
('market_making', 'Market Making Agent', '1.0.0', true, '{"spread_multiplier": 1.5, "inventory_skew": true, "max_position": 100000}'),
('execution', 'Execution Optimization Agent', '1.0.0', true, '{"algo_types": ["twap", "vwap", "iceberg"], "urgency_levels": 3}'),
('regulatory', 'Regulatory Compliance Agent', '1.0.0', true, '{"sanctions_check": true, "wash_trade_detection": true}'),
('hedging', 'Hedging Strategy Agent', '1.0.0', true, '{"hedge_ratio_method": "minimum_variance", "rehedge_threshold": 0.1}'),
('master', 'Master Integration Agent', '1.0.0', true, '{"agent_weights": {}, "conflict_resolution": "weighted_average", "min_consensus": 0.6}');

-- =============================================================================
-- SEED DATA - Default Risk Limits
-- =============================================================================

INSERT INTO risk.limits (fund_id, limit_type, limit_name, limit_value, warning_threshold, breach_action)
SELECT 
    f.id,
    limit_type,
    limit_name,
    limit_value,
    warning_threshold,
    breach_action
FROM portfolio.funds f
CROSS JOIN (VALUES
    ('position', 'max_single_asset_pct', 15, 0.8, 'alert'),
    ('position', 'max_asset_class_pct', 40, 0.8, 'alert'),
    ('exposure', 'max_gross_leverage', 3, 0.8, 'alert'),
    ('exposure', 'max_net_leverage', 2, 0.8, 'alert'),
    ('exposure', 'max_venue_exposure_pct', 25, 0.8, 'alert'),
    ('loss', 'max_daily_loss_pct', 2.5, 0.8, 'reduce_exposure'),
    ('loss', 'max_drawdown_pct', 15, 0.8, 'reduce_exposure'),
    ('risk', 'max_var_95_pct', 5, 0.8, 'alert'),
    ('risk', 'max_cvar_95_pct', 7, 0.8, 'alert'),
    ('order', 'max_order_notional', 10000000, 0.9, 'reject')
) AS limits(limit_type, limit_name, limit_value, warning_threshold, breach_action)
WHERE f.name = 'Maxam Capital Fund I';

-- =============================================================================
-- COMPLETED
-- =============================================================================

SELECT 'IQ-167 V5.0 ULTRA Database Schema Initialized Successfully' AS status;

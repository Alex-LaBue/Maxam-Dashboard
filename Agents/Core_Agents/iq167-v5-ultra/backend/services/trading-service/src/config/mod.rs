//! Configuration module for Trading Service
//! 
//! Handles loading and validation of all service configuration from
//! environment variables and configuration files.

use config::{Config, ConfigError, Environment, File};
use serde::Deserialize;
use std::time::Duration;

/// Main settings structure containing all configuration
#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    pub server: ServerConfig,
    pub database: DatabaseConfig,
    pub redis: RedisConfig,
    pub kafka: KafkaConfig,
    pub jwt: JwtConfig,
    pub venues: VenuesConfig,
    pub execution: ExecutionConfig,
    pub risk: RiskConfig,
    pub websocket: WebSocketConfig,
    pub metrics: MetricsConfig,
}

#[derive(Debug, Clone, Deserialize)]
pub struct ServerConfig {
    #[serde(default = "default_port")]
    pub port: u16,
    #[serde(default = "default_host")]
    pub host: String,
    #[serde(default = "default_workers")]
    pub workers: usize,
    #[serde(with = "humantime_serde", default = "default_request_timeout")]
    pub request_timeout: Duration,
    #[serde(with = "humantime_serde", default = "default_shutdown_timeout")]
    pub shutdown_timeout: Duration,
}

#[derive(Debug, Clone, Deserialize)]
pub struct DatabaseConfig {
    pub url: String,
    #[serde(default = "default_max_connections")]
    pub max_connections: u32,
    #[serde(default = "default_min_connections")]
    pub min_connections: u32,
    #[serde(with = "humantime_serde", default = "default_connect_timeout")]
    pub connect_timeout: Duration,
    #[serde(with = "humantime_serde", default = "default_idle_timeout")]
    pub idle_timeout: Duration,
    #[serde(with = "humantime_serde", default = "default_max_lifetime")]
    pub max_lifetime: Duration,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RedisConfig {
    pub url: String,
    #[serde(default = "default_redis_pool_size")]
    pub pool_size: usize,
    #[serde(with = "humantime_serde", default = "default_cache_ttl")]
    pub cache_ttl: Duration,
}

#[derive(Debug, Clone, Deserialize)]
pub struct KafkaConfig {
    pub brokers: String,
    #[serde(default = "default_kafka_group_id")]
    pub group_id: String,
    pub order_topic: String,
    pub fill_topic: String,
    pub position_topic: String,
    pub event_topic: String,
    #[serde(default)]
    pub security_protocol: Option<String>,
    #[serde(default)]
    pub sasl_mechanism: Option<String>,
    #[serde(default)]
    pub sasl_username: Option<String>,
    #[serde(default)]
    pub sasl_password: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct JwtConfig {
    pub secret: String,
    #[serde(default = "default_jwt_issuer")]
    pub issuer: String,
    #[serde(default = "default_jwt_audience")]
    pub audience: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct VenuesConfig {
    pub solana: SolanaVenueConfig,
    pub binance: BinanceVenueConfig,
    pub coinbase: CoinbaseVenueConfig,
    pub tradfi: TradFiVenueConfig,
}

#[derive(Debug, Clone, Deserialize)]
pub struct SolanaVenueConfig {
    pub enabled: bool,
    pub rpc_url: String,
    pub ws_url: String,
    #[serde(default)]
    pub private_key: Option<String>,
    pub jupiter_api_url: String,
    pub raydium_program_id: String,
    pub orca_program_id: String,
    #[serde(default = "default_slippage_bps")]
    pub default_slippage_bps: u16,
    #[serde(with = "humantime_serde", default = "default_tx_timeout")]
    pub tx_timeout: Duration,
    #[serde(default = "default_max_retries")]
    pub max_retries: u8,
    #[serde(default = "default_priority_fee")]
    pub priority_fee_lamports: u64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct BinanceVenueConfig {
    pub enabled: bool,
    pub api_url: String,
    pub ws_url: String,
    #[serde(default)]
    pub api_key: Option<String>,
    #[serde(default)]
    pub api_secret: Option<String>,
    #[serde(default)]
    pub testnet: bool,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CoinbaseVenueConfig {
    pub enabled: bool,
    pub api_url: String,
    pub ws_url: String,
    #[serde(default)]
    pub api_key: Option<String>,
    #[serde(default)]
    pub api_secret: Option<String>,
    #[serde(default)]
    pub passphrase: Option<String>,
    #[serde(default)]
    pub sandbox: bool,
}

#[derive(Debug, Clone, Deserialize)]
pub struct TradFiVenueConfig {
    pub enabled: bool,
    pub ibkr_enabled: bool,
    pub ibkr_gateway_host: String,
    pub ibkr_gateway_port: u16,
    pub ibkr_client_id: i32,
    #[serde(default)]
    pub ibkr_account: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct ExecutionConfig {
    #[serde(default = "default_max_order_value")]
    pub max_order_value_usd: f64,
    #[serde(default = "default_max_position_value")]
    pub max_position_value_usd: f64,
    #[serde(default = "default_max_slippage_bps")]
    pub max_slippage_bps: u16,
    #[serde(default = "default_smart_routing")]
    pub smart_routing_enabled: bool,
    #[serde(default = "default_retry_failed_orders")]
    pub retry_failed_orders: bool,
    #[serde(default = "default_max_retries")]
    pub max_order_retries: u8,
    #[serde(with = "humantime_serde", default = "default_order_timeout")]
    pub order_timeout: Duration,
    #[serde(default = "default_min_liquidity")]
    pub min_liquidity_usd: f64,
    #[serde(default = "default_max_impact_bps")]
    pub max_market_impact_bps: u16,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RiskConfig {
    #[serde(default = "default_max_daily_loss")]
    pub max_daily_loss_pct: f64,
    #[serde(default = "default_max_position_pct")]
    pub max_position_pct: f64,
    #[serde(default = "default_max_concentration")]
    pub max_asset_concentration_pct: f64,
    #[serde(default = "default_max_leverage")]
    pub max_leverage: f64,
    #[serde(default = "default_var_limit")]
    pub var_limit_pct: f64,
    #[serde(default = "default_stop_loss_pct")]
    pub default_stop_loss_pct: f64,
    #[serde(default = "default_take_profit_pct")]
    pub default_take_profit_pct: f64,
    #[serde(default = "default_risk_check_interval")]
    pub risk_check_interval_secs: u64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct WebSocketConfig {
    #[serde(default = "default_ws_heartbeat")]
    pub heartbeat_interval_secs: u64,
    #[serde(default = "default_ws_timeout")]
    pub connection_timeout_secs: u64,
    #[serde(default = "default_max_connections")]
    pub max_connections: usize,
    #[serde(default = "default_max_subscriptions")]
    pub max_subscriptions_per_connection: usize,
}

#[derive(Debug, Clone, Deserialize)]
pub struct MetricsConfig {
    #[serde(default = "default_metrics_enabled")]
    pub enabled: bool,
    #[serde(default = "default_metrics_port")]
    pub port: u16,
}

// Default value functions
fn default_port() -> u16 { 8003 }
fn default_host() -> String { "0.0.0.0".to_string() }
fn default_workers() -> usize { num_cpus::get() }
fn default_request_timeout() -> Duration { Duration::from_secs(30) }
fn default_shutdown_timeout() -> Duration { Duration::from_secs(30) }
fn default_max_connections() -> u32 { 25 }
fn default_min_connections() -> u32 { 5 }
fn default_connect_timeout() -> Duration { Duration::from_secs(10) }
fn default_idle_timeout() -> Duration { Duration::from_secs(600) }
fn default_max_lifetime() -> Duration { Duration::from_secs(3600) }
fn default_redis_pool_size() -> usize { 10 }
fn default_cache_ttl() -> Duration { Duration::from_secs(300) }
fn default_kafka_group_id() -> String { "trading-service".to_string() }
fn default_jwt_issuer() -> String { "maxam-capital".to_string() }
fn default_jwt_audience() -> String { "iq167-api".to_string() }
fn default_slippage_bps() -> u16 { 50 }
fn default_tx_timeout() -> Duration { Duration::from_secs(60) }
fn default_max_retries() -> u8 { 3 }
fn default_priority_fee() -> u64 { 100_000 }
fn default_max_order_value() -> f64 { 1_000_000.0 }
fn default_max_position_value() -> f64 { 10_000_000.0 }
fn default_max_slippage_bps() -> u16 { 100 }
fn default_smart_routing() -> bool { true }
fn default_retry_failed_orders() -> bool { true }
fn default_order_timeout() -> Duration { Duration::from_secs(120) }
fn default_min_liquidity() -> f64 { 10_000.0 }
fn default_max_impact_bps() -> u16 { 50 }
fn default_max_daily_loss() -> f64 { 5.0 }
fn default_max_position_pct() -> f64 { 15.0 }
fn default_max_concentration() -> f64 { 25.0 }
fn default_max_leverage() -> f64 { 3.0 }
fn default_var_limit() -> f64 { 5.0 }
fn default_stop_loss_pct() -> f64 { 5.0 }
fn default_take_profit_pct() -> f64 { 10.0 }
fn default_risk_check_interval() -> u64 { 60 }
fn default_ws_heartbeat() -> u64 { 30 }
fn default_ws_timeout() -> u64 { 60 }
fn default_max_subscriptions() -> usize { 100 }
fn default_metrics_enabled() -> bool { true }
fn default_metrics_port() -> u16 { 9103 }

impl Settings {
    /// Load settings from environment and config files
    pub fn new() -> Result<Self, ConfigError> {
        let run_mode = std::env::var("RUN_MODE").unwrap_or_else(|_| "development".into());
        
        let s = Config::builder()
            // Start with default values
            .set_default("server.port", 8003)?
            .set_default("server.host", "0.0.0.0")?
            
            // Load base config
            .add_source(File::with_name("config/default").required(false))
            
            // Load environment-specific config
            .add_source(File::with_name(&format!("config/{}", run_mode)).required(false))
            
            // Load local overrides
            .add_source(File::with_name("config/local").required(false))
            
            // Override with environment variables
            .add_source(
                Environment::default()
                    .prefix("TRADING")
                    .separator("__")
            )
            
            .build()?;
        
        s.try_deserialize()
    }
    
    /// Validate critical configuration
    pub fn validate(&self) -> Result<(), ConfigError> {
        // Validate JWT secret length
        if self.jwt.secret.len() < 32 {
            return Err(ConfigError::Message(
                "JWT secret must be at least 32 characters".into()
            ));
        }
        
        // Validate risk limits
        if self.risk.max_daily_loss_pct <= 0.0 || self.risk.max_daily_loss_pct > 100.0 {
            return Err(ConfigError::Message(
                "max_daily_loss_pct must be between 0 and 100".into()
            ));
        }
        
        // Validate execution limits
        if self.execution.max_slippage_bps > 1000 {
            return Err(ConfigError::Message(
                "max_slippage_bps cannot exceed 10% (1000 bps)".into()
            ));
        }
        
        Ok(())
    }
}

/// Module for humantime serialization
mod humantime_serde {
    use serde::{self, Deserialize, Deserializer, Serializer};
    use std::time::Duration;
    
    pub fn serialize<S>(duration: &Duration, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: Serializer,
    {
        serializer.serialize_str(&humantime::format_duration(*duration).to_string())
    }
    
    pub fn deserialize<'de, D>(deserializer: D) -> Result<Duration, D::Error>
    where
        D: Deserializer<'de>,
    {
        let s = String::deserialize(deserializer)?;
        humantime::parse_duration(&s).map_err(serde::de::Error::custom)
    }
}

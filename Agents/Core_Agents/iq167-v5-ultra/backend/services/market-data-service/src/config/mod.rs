//! Configuration Module
//!
//! Handles loading and validation of service configuration from files and environment.

use anyhow::{Result, Context};
use serde::Deserialize;
use std::time::Duration;

/// Main settings structure
#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    pub server: ServerConfig,
    pub database: DatabaseConfig,
    pub redis: RedisConfig,
    pub kafka: KafkaConfig,
    pub jwt: JwtConfig,
    pub providers: ProvidersConfig,
    pub cache: CacheConfig,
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
}

fn default_port() -> u16 { 8004 }
fn default_host() -> String { "0.0.0.0".to_string() }
fn default_workers() -> usize { num_cpus::get() }
fn default_request_timeout() -> Duration { Duration::from_secs(30) }

#[derive(Debug, Clone, Deserialize)]
pub struct DatabaseConfig {
    pub url: String,
    #[serde(default = "default_max_connections")]
    pub max_connections: u32,
    #[serde(default = "default_min_connections")]
    pub min_connections: u32,
    #[serde(with = "humantime_serde", default = "default_connect_timeout")]
    pub connect_timeout: Duration,
}

fn default_max_connections() -> u32 { 25 }
fn default_min_connections() -> u32 { 5 }
fn default_connect_timeout() -> Duration { Duration::from_secs(10) }

#[derive(Debug, Clone, Deserialize)]
pub struct RedisConfig {
    pub url: String,
    #[serde(default = "default_pool_size")]
    pub pool_size: usize,
}

fn default_pool_size() -> usize { 10 }

#[derive(Debug, Clone, Deserialize)]
pub struct KafkaConfig {
    pub brokers: String,
    #[serde(default = "default_group_id")]
    pub group_id: String,
    pub price_topic: Option<String>,
    pub ohlcv_topic: Option<String>,
    pub trade_topic: Option<String>,
}

fn default_group_id() -> String { "market-data-service".to_string() }

#[derive(Debug, Clone, Deserialize)]
pub struct JwtConfig {
    pub secret: String,
    #[serde(default = "default_issuer")]
    pub issuer: String,
    #[serde(default = "default_audience")]
    pub audience: String,
}

fn default_issuer() -> String { "maxam-capital".to_string() }
fn default_audience() -> String { "iq167-api".to_string() }

#[derive(Debug, Clone, Deserialize)]
pub struct ProvidersConfig {
    pub binance: BinanceProviderConfig,
    pub coinbase: CoinbaseProviderConfig,
    pub jupiter: JupiterProviderConfig,
    pub coingecko: CoingeckoProviderConfig,
    pub tradingview: TradingViewConfig,
}

#[derive(Debug, Clone, Deserialize)]
pub struct BinanceProviderConfig {
    #[serde(default)]
    pub enabled: bool,
    #[serde(default = "default_binance_api")]
    pub api_url: String,
    #[serde(default = "default_binance_ws")]
    pub ws_url: String,
    pub api_key: Option<String>,
    pub api_secret: Option<String>,
    #[serde(default)]
    pub testnet: bool,
}

fn default_binance_api() -> String { "https://api.binance.com".to_string() }
fn default_binance_ws() -> String { "wss://stream.binance.com:9443".to_string() }

#[derive(Debug, Clone, Deserialize)]
pub struct CoinbaseProviderConfig {
    #[serde(default)]
    pub enabled: bool,
    #[serde(default = "default_coinbase_api")]
    pub api_url: String,
    #[serde(default = "default_coinbase_ws")]
    pub ws_url: String,
    pub api_key: Option<String>,
    pub api_secret: Option<String>,
    pub passphrase: Option<String>,
}

fn default_coinbase_api() -> String { "https://api.exchange.coinbase.com".to_string() }
fn default_coinbase_ws() -> String { "wss://ws-feed.exchange.coinbase.com".to_string() }

#[derive(Debug, Clone, Deserialize)]
pub struct JupiterProviderConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    #[serde(default = "default_jupiter_api")]
    pub api_url: String,
    #[serde(default = "default_jupiter_price_api")]
    pub price_api_url: String,
    #[serde(default = "default_solana_rpc")]
    pub solana_rpc_url: String,
}

fn default_true() -> bool { true }
fn default_jupiter_api() -> String { "https://quote-api.jup.ag/v6".to_string() }
fn default_jupiter_price_api() -> String { "https://price.jup.ag/v4".to_string() }
fn default_solana_rpc() -> String { "https://api.mainnet-beta.solana.com".to_string() }

#[derive(Debug, Clone, Deserialize)]
pub struct CoingeckoProviderConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    #[serde(default = "default_coingecko_api")]
    pub api_url: String,
    pub api_key: Option<String>,
    #[serde(default = "default_rate_limit")]
    pub rate_limit_per_minute: u32,
}

fn default_coingecko_api() -> String { "https://api.coingecko.com/api/v3".to_string() }
fn default_rate_limit() -> u32 { 50 }

#[derive(Debug, Clone, Deserialize)]
pub struct TradingViewConfig {
    #[serde(default)]
    pub enabled: bool,
    pub api_url: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CacheConfig {
    #[serde(default = "default_price_ttl")]
    pub price_ttl_secs: u64,
    #[serde(default = "default_ohlcv_ttl")]
    pub ohlcv_ttl_secs: u64,
    #[serde(default = "default_orderbook_ttl")]
    pub orderbook_ttl_secs: u64,
    #[serde(default = "default_ticker_ttl")]
    pub ticker_ttl_secs: u64,
    #[serde(default = "default_asset_ttl")]
    pub asset_ttl_secs: u64,
}

fn default_price_ttl() -> u64 { 5 }     // 5 seconds
fn default_ohlcv_ttl() -> u64 { 60 }    // 1 minute
fn default_orderbook_ttl() -> u64 { 2 } // 2 seconds
fn default_ticker_ttl() -> u64 { 10 }   // 10 seconds
fn default_asset_ttl() -> u64 { 3600 }  // 1 hour

#[derive(Debug, Clone, Deserialize)]
pub struct WebSocketConfig {
    #[serde(default = "default_heartbeat_interval")]
    pub heartbeat_interval_secs: u64,
    #[serde(default = "default_connection_timeout")]
    pub connection_timeout_secs: u64,
    #[serde(default = "default_max_connections")]
    pub max_connections: usize,
    #[serde(default = "default_max_subscriptions")]
    pub max_subscriptions_per_connection: usize,
}

fn default_heartbeat_interval() -> u64 { 30 }
fn default_connection_timeout() -> u64 { 60 }
fn default_max_connections() -> usize { 1000 }
fn default_max_subscriptions() -> usize { 100 }

#[derive(Debug, Clone, Deserialize)]
pub struct MetricsConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    #[serde(default = "default_metrics_port")]
    pub port: u16,
}

fn default_metrics_port() -> u16 { 9104 }

impl Settings {
    /// Load settings from configuration files and environment
    pub fn load() -> Result<Self> {
        let run_mode = std::env::var("RUN_MODE").unwrap_or_else(|_| "development".to_string());
        
        let config = config::Config::builder()
            .add_source(config::File::with_name("config/default").required(false))
            .add_source(config::File::with_name(&format!("config/{}", run_mode)).required(false))
            .add_source(config::File::with_name("config/local").required(false))
            .add_source(
                config::Environment::with_prefix("MARKET_DATA")
                    .separator("__")
                    .try_parsing(true),
            )
            .build()
            .context("Failed to build configuration")?;
        
        let settings: Settings = config
            .try_deserialize()
            .context("Failed to deserialize configuration")?;
        
        settings.validate()?;
        
        Ok(settings)
    }
    
    /// Validate configuration
    fn validate(&self) -> Result<()> {
        // Validate JWT secret length
        if self.jwt.secret.len() < 32 {
            anyhow::bail!("JWT secret must be at least 32 characters");
        }
        
        // Validate at least one provider is enabled
        let providers_enabled = self.providers.binance.enabled
            || self.providers.coinbase.enabled
            || self.providers.jupiter.enabled
            || self.providers.coingecko.enabled;
        
        if !providers_enabled {
            tracing::warn!("No data providers enabled - service will have limited functionality");
        }
        
        Ok(())
    }
}

/// Human-readable duration parsing
mod humantime_serde {
    use serde::{self, Deserialize, Deserializer};
    use std::time::Duration;

    pub fn deserialize<'de, D>(deserializer: D) -> Result<Duration, D::Error>
    where
        D: Deserializer<'de>,
    {
        let s = String::deserialize(deserializer)?;
        humantime::parse_duration(&s).map_err(serde::de::Error::custom)
    }
}

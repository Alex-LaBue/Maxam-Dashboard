//! Venues Module - Trading venue adapters and management
//!
//! Handles connections to DEXs, CEXs, and traditional brokers.

use anyhow::{Result, bail};
use async_trait::async_trait;
use chrono::Utc;
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use std::collections::HashMap;
use std::sync::Arc;
use tokio::sync::RwLock;
use tracing::{info, warn, error};

use crate::config::Settings;
use crate::domain::{Order, OrderSide, VenueType};
use crate::services::VenueQuote;

/// Venue adapter trait - implement for each trading venue
#[async_trait]
pub trait VenueAdapter: Send + Sync {
    /// Get venue ID
    fn id(&self) -> &str;
    
    /// Get venue type
    fn venue_type(&self) -> VenueType;
    
    /// Check if connected
    fn is_connected(&self) -> bool;
    
    /// Connect to venue
    async fn connect(&mut self) -> Result<()>;
    
    /// Disconnect from venue
    async fn disconnect(&mut self) -> Result<()>;
    
    /// Submit order to venue
    async fn submit_order(&self, order: &Order) -> Result<String>;
    
    /// Cancel order at venue
    async fn cancel_order(&self, order: &Order) -> Result<()>;
    
    /// Get quote for a symbol
    async fn get_quote(&self, symbol: &str, side: OrderSide, quantity: Decimal) -> Result<VenueQuote>;
    
    /// Get supported assets
    fn supported_assets(&self) -> Vec<String>;
}

/// Manages all trading venue connections
pub struct VenueManager {
    venues: RwLock<HashMap<String, Arc<dyn VenueAdapter>>>,
    settings: Arc<Settings>,
}

impl VenueManager {
    /// Create a new venue manager and initialize venues
    pub async fn new(settings: &Settings) -> Result<Self> {
        let mut venues: HashMap<String, Arc<dyn VenueAdapter>> = HashMap::new();
        
        // Initialize Solana DEX venues
        if settings.venues.solana.enabled {
            let jupiter = JupiterAdapter::new(&settings.venues.solana);
            venues.insert("jupiter".to_string(), Arc::new(jupiter));
            
            let raydium = RaydiumAdapter::new(&settings.venues.solana);
            venues.insert("raydium".to_string(), Arc::new(raydium));
            
            let orca = OrcaAdapter::new(&settings.venues.solana);
            venues.insert("orca".to_string(), Arc::new(orca));
            
            info!("Solana DEX venues initialized");
        }
        
        // Initialize CEX venues
        if settings.venues.binance.enabled {
            let binance = BinanceAdapter::new(&settings.venues.binance);
            venues.insert("binance".to_string(), Arc::new(binance));
            info!("Binance adapter initialized");
        }
        
        if settings.venues.coinbase.enabled {
            let coinbase = CoinbaseAdapter::new(&settings.venues.coinbase);
            venues.insert("coinbase".to_string(), Arc::new(coinbase));
            info!("Coinbase adapter initialized");
        }
        
        // Initialize TradFi venues
        if settings.venues.tradfi.enabled && settings.venues.tradfi.ibkr_enabled {
            let ibkr = IbkrAdapter::new(&settings.venues.tradfi);
            venues.insert("ibkr".to_string(), Arc::new(ibkr));
            info!("IBKR adapter initialized");
        }
        
        Ok(Self {
            venues: RwLock::new(venues),
            settings: Arc::new(settings.clone()),
        })
    }
    
    /// Get number of configured venues
    pub fn venue_count(&self) -> usize {
        // Return expected count based on settings
        let mut count = 0;
        if self.settings.venues.solana.enabled { count += 3; }
        if self.settings.venues.binance.enabled { count += 1; }
        if self.settings.venues.coinbase.enabled { count += 1; }
        if self.settings.venues.tradfi.ibkr_enabled { count += 1; }
        count
    }
    
    /// Get connection status (connected, total)
    pub async fn get_connection_status(&self) -> (i32, i32) {
        let venues = self.venues.read().await;
        let total = venues.len() as i32;
        let connected = venues.values().filter(|v| v.is_connected()).count() as i32;
        (connected, total)
    }
    
    /// Get venues that support a specific asset
    pub async fn get_venues_for_asset(&self, symbol: &str) -> Vec<String> {
        let venues = self.venues.read().await;
        venues
            .iter()
            .filter(|(_, v)| {
                v.supported_assets().iter().any(|a| {
                    symbol.to_uppercase().contains(&a.to_uppercase())
                })
            })
            .map(|(id, _)| id.clone())
            .collect()
    }
    
    /// Submit order to a specific venue
    pub async fn submit_order(&self, venue_id: &str, order: &Order) -> Result<String> {
        let venues = self.venues.read().await;
        let venue = venues.get(venue_id)
            .ok_or_else(|| anyhow::anyhow!("Venue not found: {}", venue_id))?;
        
        if !venue.is_connected() {
            bail!("Venue {} is not connected", venue_id);
        }
        
        venue.submit_order(order).await
    }
    
    /// Cancel order at a specific venue
    pub async fn cancel_order(&self, venue_id: &str, order: &Order) -> Result<()> {
        let venues = self.venues.read().await;
        let venue = venues.get(venue_id)
            .ok_or_else(|| anyhow::anyhow!("Venue not found: {}", venue_id))?;
        
        venue.cancel_order(order).await
    }
    
    /// Get quote from a specific venue
    pub async fn get_quote(
        &self,
        venue_id: &str,
        symbol: &str,
        side: OrderSide,
        quantity: Decimal,
    ) -> Result<VenueQuote> {
        let venues = self.venues.read().await;
        let venue = venues.get(venue_id)
            .ok_or_else(|| anyhow::anyhow!("Venue not found: {}", venue_id))?;
        
        venue.get_quote(symbol, side, quantity).await
    }
}

// ============================================================================
// Jupiter Adapter (Solana DEX Aggregator)
// ============================================================================

use crate::config::SolanaVenueConfig;

pub struct JupiterAdapter {
    config: SolanaVenueConfig,
    connected: bool,
}

impl JupiterAdapter {
    pub fn new(config: &SolanaVenueConfig) -> Self {
        Self {
            config: config.clone(),
            connected: true, // Assume connected for now
        }
    }
}

#[async_trait]
impl VenueAdapter for JupiterAdapter {
    fn id(&self) -> &str { "jupiter" }
    fn venue_type(&self) -> VenueType { VenueType::Dex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn submit_order(&self, order: &Order) -> Result<String> {
        // TODO: Implement actual Jupiter swap
        info!(
            order_id = %order.id,
            symbol = %order.symbol,
            "Submitting order to Jupiter"
        );
        
        // Return mock venue order ID
        Ok(format!("jup_{}", uuid::Uuid::new_v4()))
    }
    
    async fn cancel_order(&self, order: &Order) -> Result<()> {
        // Jupiter swaps are atomic, cannot be cancelled
        warn!(order_id = %order.id, "Jupiter orders cannot be cancelled");
        Ok(())
    }
    
    async fn get_quote(&self, symbol: &str, side: OrderSide, quantity: Decimal) -> Result<VenueQuote> {
        // TODO: Implement actual Jupiter quote API call
        Ok(VenueQuote {
            venue_id: "jupiter".to_string(),
            symbol: symbol.to_string(),
            side,
            quantity,
            price: dec!(150.50), // Mock price
            estimated_fee: quantity * dec!(0.0025), // 0.25%
            estimated_slippage_bps: dec!(10),
            available_liquidity: dec!(1000000),
            confidence: 0.95,
            valid_until: Utc::now() + chrono::Duration::seconds(30),
        })
    }
    
    fn supported_assets(&self) -> Vec<String> {
        vec![
            "SOL".to_string(),
            "USDC".to_string(),
            "USDT".to_string(),
            "RAY".to_string(),
            "ORCA".to_string(),
            "JUP".to_string(),
            "BONK".to_string(),
            "WIF".to_string(),
        ]
    }
}

// ============================================================================
// Raydium Adapter (Solana AMM)
// ============================================================================

pub struct RaydiumAdapter {
    config: SolanaVenueConfig,
    connected: bool,
}

impl RaydiumAdapter {
    pub fn new(config: &SolanaVenueConfig) -> Self {
        Self {
            config: config.clone(),
            connected: true,
        }
    }
}

#[async_trait]
impl VenueAdapter for RaydiumAdapter {
    fn id(&self) -> &str { "raydium" }
    fn venue_type(&self) -> VenueType { VenueType::Dex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn submit_order(&self, order: &Order) -> Result<String> {
        info!(order_id = %order.id, "Submitting order to Raydium");
        Ok(format!("ray_{}", uuid::Uuid::new_v4()))
    }
    
    async fn cancel_order(&self, _order: &Order) -> Result<()> {
        Ok(())
    }
    
    async fn get_quote(&self, symbol: &str, side: OrderSide, quantity: Decimal) -> Result<VenueQuote> {
        Ok(VenueQuote {
            venue_id: "raydium".to_string(),
            symbol: symbol.to_string(),
            side,
            quantity,
            price: dec!(150.45),
            estimated_fee: quantity * dec!(0.0025),
            estimated_slippage_bps: dec!(15),
            available_liquidity: dec!(500000),
            confidence: 0.90,
            valid_until: Utc::now() + chrono::Duration::seconds(30),
        })
    }
    
    fn supported_assets(&self) -> Vec<String> {
        vec!["SOL".to_string(), "USDC".to_string(), "RAY".to_string()]
    }
}

// ============================================================================
// Orca Adapter (Solana AMM)
// ============================================================================

pub struct OrcaAdapter {
    config: SolanaVenueConfig,
    connected: bool,
}

impl OrcaAdapter {
    pub fn new(config: &SolanaVenueConfig) -> Self {
        Self {
            config: config.clone(),
            connected: true,
        }
    }
}

#[async_trait]
impl VenueAdapter for OrcaAdapter {
    fn id(&self) -> &str { "orca" }
    fn venue_type(&self) -> VenueType { VenueType::Dex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn submit_order(&self, order: &Order) -> Result<String> {
        info!(order_id = %order.id, "Submitting order to Orca");
        Ok(format!("orca_{}", uuid::Uuid::new_v4()))
    }
    
    async fn cancel_order(&self, _order: &Order) -> Result<()> {
        Ok(())
    }
    
    async fn get_quote(&self, symbol: &str, side: OrderSide, quantity: Decimal) -> Result<VenueQuote> {
        Ok(VenueQuote {
            venue_id: "orca".to_string(),
            symbol: symbol.to_string(),
            side,
            quantity,
            price: dec!(150.48),
            estimated_fee: quantity * dec!(0.003),
            estimated_slippage_bps: dec!(12),
            available_liquidity: dec!(750000),
            confidence: 0.92,
            valid_until: Utc::now() + chrono::Duration::seconds(30),
        })
    }
    
    fn supported_assets(&self) -> Vec<String> {
        vec!["SOL".to_string(), "USDC".to_string(), "ORCA".to_string()]
    }
}

// ============================================================================
// Binance Adapter (CEX)
// ============================================================================

use crate::config::BinanceVenueConfig;

pub struct BinanceAdapter {
    config: BinanceVenueConfig,
    connected: bool,
}

impl BinanceAdapter {
    pub fn new(config: &BinanceVenueConfig) -> Self {
        Self {
            config: config.clone(),
            connected: config.api_key.is_some(),
        }
    }
}

#[async_trait]
impl VenueAdapter for BinanceAdapter {
    fn id(&self) -> &str { "binance" }
    fn venue_type(&self) -> VenueType { VenueType::Cex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        // TODO: Implement actual Binance connection
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn submit_order(&self, order: &Order) -> Result<String> {
        info!(order_id = %order.id, "Submitting order to Binance");
        Ok(format!("binance_{}", uuid::Uuid::new_v4()))
    }
    
    async fn cancel_order(&self, order: &Order) -> Result<()> {
        info!(order_id = %order.id, "Cancelling order at Binance");
        Ok(())
    }
    
    async fn get_quote(&self, symbol: &str, side: OrderSide, quantity: Decimal) -> Result<VenueQuote> {
        Ok(VenueQuote {
            venue_id: "binance".to_string(),
            symbol: symbol.to_string(),
            side,
            quantity,
            price: dec!(150.52),
            estimated_fee: quantity * dec!(0.001),
            estimated_slippage_bps: dec!(5),
            available_liquidity: dec!(5000000),
            confidence: 0.98,
            valid_until: Utc::now() + chrono::Duration::seconds(10),
        })
    }
    
    fn supported_assets(&self) -> Vec<String> {
        vec![
            "BTC".to_string(), "ETH".to_string(), "SOL".to_string(),
            "BNB".to_string(), "XRP".to_string(), "ADA".to_string(),
        ]
    }
}

// ============================================================================
// Coinbase Adapter (CEX)
// ============================================================================

use crate::config::CoinbaseVenueConfig;

pub struct CoinbaseAdapter {
    config: CoinbaseVenueConfig,
    connected: bool,
}

impl CoinbaseAdapter {
    pub fn new(config: &CoinbaseVenueConfig) -> Self {
        Self {
            config: config.clone(),
            connected: config.api_key.is_some(),
        }
    }
}

#[async_trait]
impl VenueAdapter for CoinbaseAdapter {
    fn id(&self) -> &str { "coinbase" }
    fn venue_type(&self) -> VenueType { VenueType::Cex }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn submit_order(&self, order: &Order) -> Result<String> {
        info!(order_id = %order.id, "Submitting order to Coinbase");
        Ok(format!("cb_{}", uuid::Uuid::new_v4()))
    }
    
    async fn cancel_order(&self, order: &Order) -> Result<()> {
        info!(order_id = %order.id, "Cancelling order at Coinbase");
        Ok(())
    }
    
    async fn get_quote(&self, symbol: &str, side: OrderSide, quantity: Decimal) -> Result<VenueQuote> {
        Ok(VenueQuote {
            venue_id: "coinbase".to_string(),
            symbol: symbol.to_string(),
            side,
            quantity,
            price: dec!(150.55),
            estimated_fee: quantity * dec!(0.006),
            estimated_slippage_bps: dec!(8),
            available_liquidity: dec!(2000000),
            confidence: 0.95,
            valid_until: Utc::now() + chrono::Duration::seconds(10),
        })
    }
    
    fn supported_assets(&self) -> Vec<String> {
        vec!["BTC".to_string(), "ETH".to_string(), "SOL".to_string()]
    }
}

// ============================================================================
// IBKR Adapter (Traditional Broker)
// ============================================================================

use crate::config::TradFiVenueConfig;

pub struct IbkrAdapter {
    config: TradFiVenueConfig,
    connected: bool,
}

impl IbkrAdapter {
    pub fn new(config: &TradFiVenueConfig) -> Self {
        Self {
            config: config.clone(),
            connected: false, // IBKR requires explicit connection
        }
    }
}

#[async_trait]
impl VenueAdapter for IbkrAdapter {
    fn id(&self) -> &str { "ibkr" }
    fn venue_type(&self) -> VenueType { VenueType::Broker }
    fn is_connected(&self) -> bool { self.connected }
    
    async fn connect(&mut self) -> Result<()> {
        // TODO: Implement actual IBKR TWS/Gateway connection
        self.connected = true;
        Ok(())
    }
    
    async fn disconnect(&mut self) -> Result<()> {
        self.connected = false;
        Ok(())
    }
    
    async fn submit_order(&self, order: &Order) -> Result<String> {
        info!(order_id = %order.id, "Submitting order to IBKR");
        Ok(format!("ibkr_{}", uuid::Uuid::new_v4()))
    }
    
    async fn cancel_order(&self, order: &Order) -> Result<()> {
        info!(order_id = %order.id, "Cancelling order at IBKR");
        Ok(())
    }
    
    async fn get_quote(&self, symbol: &str, side: OrderSide, quantity: Decimal) -> Result<VenueQuote> {
        Ok(VenueQuote {
            venue_id: "ibkr".to_string(),
            symbol: symbol.to_string(),
            side,
            quantity,
            price: dec!(450.25),
            estimated_fee: dec!(1.00), // Fixed commission
            estimated_slippage_bps: dec!(2),
            available_liquidity: dec!(10000000),
            confidence: 0.99,
            valid_until: Utc::now() + chrono::Duration::seconds(5),
        })
    }
    
    fn supported_assets(&self) -> Vec<String> {
        vec![
            "SPY".to_string(), "QQQ".to_string(), "IWM".to_string(),
            "TLT".to_string(), "GLD".to_string(), "VNQ".to_string(),
        ]
    }
}

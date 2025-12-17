//! Execution Algorithms - TWAP, VWAP, Iceberg implementations

use chrono::{DateTime, Utc};
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use uuid::Uuid;

use crate::domain::{Order, OrderSide, OrderType, AlgoParams};

/// TWAP (Time-Weighted Average Price) execution algorithm
pub struct TwapExecutor {
    order_id: Uuid,
    total_quantity: Decimal,
    duration_secs: u64,
    interval_secs: u64,
    slices: u32,
    executed_quantity: Decimal,
    start_time: DateTime<Utc>,
}

impl TwapExecutor {
    /// Create a new TWAP executor
    pub fn new(order: &Order, params: &AlgoParams) -> Self {
        let duration = params.duration_secs.unwrap_or(3600);
        let slices = params.slices.unwrap_or(10);
        let interval = duration / slices as u64;
        
        Self {
            order_id: order.id,
            total_quantity: order.quantity,
            duration_secs: duration,
            interval_secs: interval,
            slices,
            executed_quantity: dec!(0),
            start_time: Utc::now(),
        }
    }
    
    /// Get the next slice to execute
    pub fn next_slice(&self) -> Option<Decimal> {
        if self.executed_quantity >= self.total_quantity {
            return None;
        }
        
        let remaining = self.total_quantity - self.executed_quantity;
        let remaining_slices = self.slices - (self.executed_quantity / (self.total_quantity / Decimal::from(self.slices))).floor().to_u32().unwrap_or(0);
        
        if remaining_slices == 0 {
            return Some(remaining);
        }
        
        Some(remaining / Decimal::from(remaining_slices))
    }
    
    /// Record execution of a slice
    pub fn record_execution(&mut self, quantity: Decimal) {
        self.executed_quantity += quantity;
    }
    
    /// Check if execution is complete
    pub fn is_complete(&self) -> bool {
        self.executed_quantity >= self.total_quantity
    }
    
    /// Get progress percentage
    pub fn progress(&self) -> Decimal {
        if self.total_quantity == dec!(0) {
            return dec!(100);
        }
        (self.executed_quantity / self.total_quantity * dec!(100)).round_dp(2)
    }
}

/// VWAP (Volume-Weighted Average Price) execution algorithm
pub struct VwapExecutor {
    order_id: Uuid,
    total_quantity: Decimal,
    participation_rate: f64,
    executed_quantity: Decimal,
    total_volume_seen: Decimal,
}

impl VwapExecutor {
    /// Create a new VWAP executor
    pub fn new(order: &Order, params: &AlgoParams) -> Self {
        Self {
            order_id: order.id,
            total_quantity: order.quantity,
            participation_rate: params.participation_rate.unwrap_or(0.1), // 10% of market volume
            executed_quantity: dec!(0),
            total_volume_seen: dec!(0),
        }
    }
    
    /// Calculate quantity to execute based on market volume
    pub fn calculate_slice(&self, market_volume: Decimal) -> Decimal {
        let target = market_volume * Decimal::try_from(self.participation_rate).unwrap_or(dec!(0.1));
        let remaining = self.total_quantity - self.executed_quantity;
        
        target.min(remaining)
    }
    
    /// Record market volume and execution
    pub fn record_execution(&mut self, quantity: Decimal, market_volume: Decimal) {
        self.executed_quantity += quantity;
        self.total_volume_seen += market_volume;
    }
    
    /// Check if execution is complete
    pub fn is_complete(&self) -> bool {
        self.executed_quantity >= self.total_quantity
    }
}

/// Iceberg order execution algorithm
pub struct IcebergExecutor {
    order_id: Uuid,
    total_quantity: Decimal,
    display_quantity: Decimal,
    variance_pct: f64,
    executed_quantity: Decimal,
    current_display: Decimal,
}

impl IcebergExecutor {
    /// Create a new Iceberg executor
    pub fn new(order: &Order, params: &AlgoParams) -> Self {
        let display = params.display_quantity.unwrap_or(order.quantity / dec!(10));
        
        Self {
            order_id: order.id,
            total_quantity: order.quantity,
            display_quantity: display,
            variance_pct: params.variance_pct.unwrap_or(0.0),
            executed_quantity: dec!(0),
            current_display: display,
        }
    }
    
    /// Get the current display quantity (visible on order book)
    pub fn current_display_quantity(&self) -> Decimal {
        let remaining = self.total_quantity - self.executed_quantity;
        self.current_display.min(remaining)
    }
    
    /// Record a fill and refresh display quantity
    pub fn record_fill(&mut self, quantity: Decimal) {
        self.executed_quantity += quantity;
        
        // Refresh display quantity with optional variance
        if self.variance_pct > 0.0 {
            let variance = Decimal::try_from(self.variance_pct).unwrap_or(dec!(0));
            let random_factor = dec!(1) + (variance * dec!(0.5)); // Simplified random
            self.current_display = (self.display_quantity * random_factor).round_dp(8);
        } else {
            self.current_display = self.display_quantity;
        }
    }
    
    /// Check if execution is complete
    pub fn is_complete(&self) -> bool {
        self.executed_quantity >= self.total_quantity
    }
    
    /// Get hidden quantity
    pub fn hidden_quantity(&self) -> Decimal {
        self.total_quantity - self.executed_quantity - self.current_display_quantity()
    }
}

/// Smart Order Router - finds best execution venue
pub struct SmartRouter {
    max_slippage_bps: u16,
    min_liquidity_usd: Decimal,
}

impl SmartRouter {
    pub fn new(max_slippage_bps: u16, min_liquidity_usd: Decimal) -> Self {
        Self {
            max_slippage_bps,
            min_liquidity_usd,
        }
    }
    
    /// Score a venue for order execution
    pub fn score_venue(
        &self,
        available_liquidity: Decimal,
        estimated_slippage_bps: Decimal,
        fee_bps: Decimal,
        latency_ms: u64,
    ) -> f64 {
        // Higher score is better
        let mut score = 100.0;
        
        // Liquidity score (0-30 points)
        let liquidity_ratio = (available_liquidity / self.min_liquidity_usd)
            .to_f64()
            .unwrap_or(1.0)
            .min(10.0);
        score += liquidity_ratio * 3.0;
        
        // Slippage penalty (0-30 points deduction)
        let slippage_penalty = (estimated_slippage_bps.to_f64().unwrap_or(0.0) / 10.0).min(30.0);
        score -= slippage_penalty;
        
        // Fee penalty (0-20 points deduction)
        let fee_penalty = (fee_bps.to_f64().unwrap_or(0.0) / 5.0).min(20.0);
        score -= fee_penalty;
        
        // Latency penalty (0-20 points deduction)
        let latency_penalty = (latency_ms as f64 / 50.0).min(20.0);
        score -= latency_penalty;
        
        score.max(0.0)
    }
}

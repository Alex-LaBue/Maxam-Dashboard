//! Position Service - Position management and P&L tracking
//!
//! Handles position lifecycle, P&L calculations, and position analytics.

use anyhow::{Result, bail, anyhow};
use chrono::Utc;
use rust_decimal::Decimal;
use rust_decimal_macros::dec;
use tracing::{info, warn, instrument};
use uuid::Uuid;

use crate::db::Database;
use crate::domain::*;
use crate::models::*;

/// Position Service handles all position-related business logic
pub struct PositionService {
    db: Database,
}

impl PositionService {
    pub fn new(db: Database) -> Self {
        Self { db }
    }
    
    /// Get position by ID
    pub async fn get_position(&self, id: Uuid) -> Result<Option<Position>> {
        self.db.get_position(id).await
    }
    
    /// Get position by symbol
    pub async fn get_position_by_symbol(
        &self,
        fund_id: Uuid,
        symbol: &str,
    ) -> Result<Option<Position>> {
        self.db.get_position_by_symbol(fund_id, symbol).await
    }
    
    /// List all positions
    pub async fn list_positions(
        &self,
        fund_id: Uuid,
        query: &PositionQuery,
    ) -> Result<PositionListResponse> {
        let include_closed = query.include_closed.unwrap_or(false);
        let positions = self.db.list_positions(fund_id, include_closed).await?;
        
        // Calculate summary
        let summary = self.calculate_summary(&positions);
        
        // Convert to responses
        let position_responses: Vec<PositionResponse> = positions
            .into_iter()
            .filter(|p| {
                // Apply filters
                if let Some(ref symbol) = query.symbol {
                    if &p.symbol != symbol {
                        return false;
                    }
                }
                if let Some(ref side) = query.side {
                    if &p.side != side {
                        return false;
                    }
                }
                if let Some(ref asset_class) = query.asset_class {
                    if &p.asset_class != asset_class {
                        return false;
                    }
                }
                true
            })
            .map(|p| self.position_to_response(p))
            .collect();
        
        let total = position_responses.len() as i64;
        
        Ok(PositionListResponse {
            positions: position_responses,
            total,
            summary,
        })
    }
    
    /// Get positions summary
    pub async fn get_summary(&self, fund_id: Uuid) -> Result<PositionSummary> {
        let positions = self.db.list_positions(fund_id, false).await?;
        Ok(self.calculate_summary(&positions))
    }
    
    /// Process a fill and update position
    #[instrument(skip(self, fill), fields(fill_id = %fill.id, symbol = %fill.symbol))]
    pub async fn process_fill(&self, fill: &Fill) -> Result<Position> {
        // Get or create position
        let mut position = self.db.get_or_create_position(
            fill.fund_id,
            &fill.symbol,
            &fill.base_asset,
            &fill.quote_asset,
            AssetClass::Crypto,  // Would be determined from order
        ).await?;
        
        // Update position with fill
        position = self.db.update_position_from_fill(position.id, fill).await?;
        
        info!(
            position_id = %position.id,
            symbol = %position.symbol,
            side = ?position.side,
            quantity = %position.quantity,
            "Position updated from fill"
        );
        
        // Check if position should be closed (zero quantity)
        if position.quantity == dec!(0) && position.side == PositionSide::Flat {
            info!(position_id = %position.id, "Position closed");
        }
        
        Ok(position)
    }
    
    /// Close a position
    #[instrument(skip(self), fields(position_id = %id))]
    pub async fn close_position(
        &self,
        id: Uuid,
        fund_id: Uuid,
        _req: ClosePositionRequest,
    ) -> Result<Position> {
        // Get position
        let position = self.db.get_position(id).await?
            .ok_or_else(|| anyhow!("Position not found: {}", id))?;
        
        // Verify ownership
        if position.fund_id != fund_id {
            bail!("Position does not belong to this fund");
        }
        
        // Check if already closed
        if position.side == PositionSide::Flat || position.closed_at.is_some() {
            bail!("Position is already closed");
        }
        
        // In a full implementation, this would:
        // 1. Create a market order to close the position
        // 2. Wait for the order to be filled
        // 3. Update the position status
        
        // For now, just mark as closed
        let closed_position = self.db.close_position(id).await?;
        
        info!(
            position_id = %id,
            symbol = %position.symbol,
            final_pnl = %position.unrealized_pnl,
            "Position closed"
        );
        
        Ok(closed_position)
    }
    
    /// Update position with current price
    pub async fn update_price(
        &self,
        fund_id: Uuid,
        symbol: &str,
        current_price: Decimal,
    ) -> Result<Option<Position>> {
        if let Some(position) = self.db.get_position_by_symbol(fund_id, symbol).await? {
            // Calculate unrealized P&L
            let unrealized_pnl = match position.side {
                PositionSide::Long => {
                    (current_price - position.avg_entry_price) * position.quantity
                }
                PositionSide::Short => {
                    (position.avg_entry_price - current_price) * position.quantity.abs()
                }
                PositionSide::Flat => dec!(0),
            };
            
            // Would update position in DB with new price and unrealized P&L
            // For now, return position as-is
            Ok(Some(position))
        } else {
            Ok(None)
        }
    }
    
    /// Convert position to response DTO
    pub fn position_to_response(&self, position: Position) -> PositionResponse {
        let market_value = position.quantity.abs() * position.current_price;
        
        let total_pnl = position.realized_pnl + position.unrealized_pnl;
        
        let total_pnl_pct = if position.cost_basis > dec!(0) {
            (total_pnl / position.cost_basis * dec!(100)).round_dp(2)
        } else {
            dec!(0)
        };
        
        let price_change_pct = if position.avg_entry_price > dec!(0) {
            ((position.current_price - position.avg_entry_price) / position.avg_entry_price * dec!(100)).round_dp(2)
        } else {
            dec!(0)
        };
        
        PositionResponse {
            id: position.id,
            symbol: position.symbol,
            base_asset: position.base_asset,
            quote_asset: position.quote_asset,
            asset_class: position.asset_class,
            
            side: position.side,
            quantity: position.quantity,
            market_value,
            
            avg_entry_price: position.avg_entry_price,
            current_price: position.current_price,
            price_change_pct,
            
            cost_basis: position.cost_basis,
            realized_pnl: position.realized_pnl,
            unrealized_pnl: position.unrealized_pnl,
            total_pnl,
            total_pnl_pct,
            total_fees_paid: position.total_fees_paid,
            
            stop_loss_price: position.stop_loss_price,
            take_profit_price: position.take_profit_price,
            liquidation_price: position.liquidation_price,
            leverage: position.leverage,
            
            strategy_id: position.strategy_id,
            agent_id: position.agent_id,
            
            opened_at: position.opened_at,
            last_updated_at: position.last_updated_at,
            closed_at: position.closed_at,
        }
    }
    
    /// Calculate summary statistics for positions
    fn calculate_summary(&self, positions: &[Position]) -> PositionSummary {
        let mut total_market_value = dec!(0);
        let mut total_cost_basis = dec!(0);
        let mut total_unrealized_pnl = dec!(0);
        let mut total_realized_pnl = dec!(0);
        let mut long_positions = 0i64;
        let mut short_positions = 0i64;
        
        let mut pnl_list: Vec<(String, PositionSide, Decimal, Decimal)> = Vec::new();
        
        for pos in positions {
            if pos.side == PositionSide::Flat || pos.closed_at.is_some() {
                continue;
            }
            
            let market_value = pos.quantity.abs() * pos.current_price;
            total_market_value += market_value;
            total_cost_basis += pos.cost_basis;
            total_unrealized_pnl += pos.unrealized_pnl;
            total_realized_pnl += pos.realized_pnl;
            
            match pos.side {
                PositionSide::Long => long_positions += 1,
                PositionSide::Short => short_positions += 1,
                _ => {}
            }
            
            let pnl_pct = if pos.cost_basis > dec!(0) {
                (pos.unrealized_pnl / pos.cost_basis * dec!(100)).round_dp(2)
            } else {
                dec!(0)
            };
            
            pnl_list.push((
                pos.symbol.clone(),
                pos.side,
                pos.unrealized_pnl,
                pnl_pct,
            ));
        }
        
        // Sort by P&L for top gainers/losers
        pnl_list.sort_by(|a, b| b.2.partial_cmp(&a.2).unwrap_or(std::cmp::Ordering::Equal));
        
        let top_gainers: Vec<PositionBrief> = pnl_list.iter()
            .filter(|(_, _, pnl, _)| *pnl > dec!(0))
            .take(5)
            .map(|(symbol, side, pnl, pnl_pct)| PositionBrief {
                symbol: symbol.clone(),
                side: *side,
                pnl: *pnl,
                pnl_pct: *pnl_pct,
            })
            .collect();
        
        let top_losers: Vec<PositionBrief> = pnl_list.iter()
            .rev()
            .filter(|(_, _, pnl, _)| *pnl < dec!(0))
            .take(5)
            .map(|(symbol, side, pnl, pnl_pct)| PositionBrief {
                symbol: symbol.clone(),
                side: *side,
                pnl: *pnl,
                pnl_pct: *pnl_pct,
            })
            .collect();
        
        let total_pnl = total_realized_pnl + total_unrealized_pnl;
        let total_pnl_pct = if total_cost_basis > dec!(0) {
            (total_pnl / total_cost_basis * dec!(100)).round_dp(2)
        } else {
            dec!(0)
        };
        
        PositionSummary {
            total_positions: long_positions + short_positions,
            long_positions,
            short_positions,
            total_market_value,
            total_cost_basis,
            total_unrealized_pnl,
            total_realized_pnl,
            total_pnl,
            total_pnl_pct,
            top_gainers,
            top_losers,
        }
    }
}

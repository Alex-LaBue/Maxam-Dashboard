"""
VaR Calculator

Value at Risk and Conditional VaR calculations using multiple methods:
- Parametric (Variance-Covariance)
- Historical Simulation
- Monte Carlo Simulation
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

import numpy as np
from scipy import stats
import structlog

from src.core.config import settings
from src.models import (
    Position,
    PositionRisk,
    VaRBreakdown,
    VaRResult,
)

logger = structlog.get_logger(__name__)


class VaRCalculator:
    """
    Value at Risk Calculator.
    
    Supports parametric, historical, and Monte Carlo methods.
    """
    
    def __init__(self):
        self.confidence_level = settings.var_confidence_level
        self.holding_period = settings.var_holding_period_days
        self.lookback_days = settings.var_lookback_days
        self.mc_simulations = settings.var_monte_carlo_simulations
    
    async def calculate_var(
        self,
        portfolio_id: str,
        positions: List[Position],
        returns_data: Dict[str, np.ndarray],
        method: str = "parametric",
        confidence_level: Optional[float] = None,
        holding_period: Optional[int] = None,
    ) -> VaRResult:
        """
        Calculate VaR using specified method.
        
        Args:
            portfolio_id: Portfolio identifier
            positions: List of positions
            returns_data: Historical returns by symbol
            method: Calculation method (parametric, historical, monte_carlo)
            confidence_level: VaR confidence level (default 95%)
            holding_period: Holding period in days (default 1)
        
        Returns:
            VaRResult with calculated metrics
        """
        confidence = confidence_level or self.confidence_level
        holding = holding_period or self.holding_period
        
        # Calculate portfolio value and weights
        portfolio_value = sum(pos.market_value for pos in positions)
        weights = np.array([
            float(pos.market_value / portfolio_value) 
            for pos in positions
        ])
        
        # Align returns data
        symbols = [pos.symbol for pos in positions]
        returns_matrix = self._align_returns(symbols, returns_data)
        
        # Calculate based on method
        if method == "parametric":
            var_pct, cvar_pct = self._parametric_var(
                returns_matrix, weights, confidence
            )
        elif method == "historical":
            var_pct, cvar_pct = self._historical_var(
                returns_matrix, weights, confidence
            )
        elif method == "monte_carlo":
            var_pct, cvar_pct = await self._monte_carlo_var(
                returns_matrix, weights, confidence
            )
        else:
            raise ValueError(f"Unknown VaR method: {method}")
        
        # Adjust for holding period (square root of time)
        var_pct *= np.sqrt(holding)
        cvar_pct *= np.sqrt(holding)
        
        # Calculate absolute values
        var_amount = Decimal(str(float(portfolio_value) * var_pct))
        cvar_amount = Decimal(str(float(portfolio_value) * cvar_pct))
        
        # Calculate portfolio volatility
        portfolio_vol = self._calculate_portfolio_volatility(
            returns_matrix, weights
        )
        
        # Calculate position contributions
        contributions = await self._calculate_contributions(
            positions, returns_matrix, weights, var_pct, portfolio_value
        )
        
        return VaRResult(
            id=uuid4(),
            portfolio_id=portfolio_id,
            calculation_method=method,
            confidence_level=confidence,
            holding_period_days=holding,
            var_amount=var_amount,
            var_pct=var_pct,
            cvar_amount=cvar_amount,
            cvar_pct=cvar_pct,
            expected_shortfall=cvar_amount,
            portfolio_volatility=portfolio_vol,
            portfolio_value=portfolio_value,
            position_contributions=contributions,
            lookback_days=self.lookback_days,
            data_points=returns_matrix.shape[0] if returns_matrix.size > 0 else 0,
            calculated_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(minutes=5),
        )
    
    def _parametric_var(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        confidence: float,
    ) -> Tuple[float, float]:
        """
        Calculate parametric VaR using variance-covariance method.
        
        Assumes returns are normally distributed.
        """
        if returns.size == 0:
            return 0.0, 0.0
        
        # Calculate portfolio returns
        portfolio_returns = returns @ weights
        
        # Calculate mean and std
        mu = np.mean(portfolio_returns)
        sigma = np.std(portfolio_returns)
        
        # Z-score for confidence level
        z_score = stats.norm.ppf(1 - confidence)
        
        # VaR = -mu + z * sigma (negative because it's a loss)
        var = -(mu + z_score * sigma)
        
        # CVaR (Expected Shortfall) for normal distribution
        # CVaR = mu - sigma * phi(z) / (1 - confidence)
        phi_z = stats.norm.pdf(z_score)
        cvar = -(mu + sigma * phi_z / (1 - confidence))
        
        return max(0, var), max(0, cvar)
    
    def _historical_var(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        confidence: float,
    ) -> Tuple[float, float]:
        """
        Calculate historical VaR using empirical distribution.
        
        No distributional assumptions.
        """
        if returns.size == 0:
            return 0.0, 0.0
        
        # Calculate portfolio returns
        portfolio_returns = returns @ weights
        
        # Sort returns (worst to best)
        sorted_returns = np.sort(portfolio_returns)
        
        # VaR at percentile
        var_index = int((1 - confidence) * len(sorted_returns))
        var = -sorted_returns[var_index]
        
        # CVaR is average of returns worse than VaR
        cvar = -np.mean(sorted_returns[:var_index + 1])
        
        return max(0, var), max(0, cvar)
    
    async def _monte_carlo_var(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        confidence: float,
    ) -> Tuple[float, float]:
        """
        Calculate VaR using Monte Carlo simulation.
        
        Simulates portfolio returns using historical covariance.
        """
        if returns.size == 0:
            return 0.0, 0.0
        
        # Calculate mean and covariance
        mean_returns = np.mean(returns, axis=0)
        cov_matrix = np.cov(returns.T)
        
        # Handle single asset case
        if cov_matrix.ndim == 0:
            cov_matrix = np.array([[cov_matrix]])
        
        # Run simulation in chunks to avoid memory issues
        chunk_size = 10000
        all_portfolio_returns = []
        
        for _ in range(self.mc_simulations // chunk_size):
            # Generate correlated random returns
            simulated_returns = np.random.multivariate_normal(
                mean_returns, cov_matrix, chunk_size
            )
            
            # Calculate portfolio returns
            portfolio_returns = simulated_returns @ weights
            all_portfolio_returns.extend(portfolio_returns)
        
        # Convert to numpy array
        all_portfolio_returns = np.array(all_portfolio_returns)
        
        # Calculate VaR and CVaR
        sorted_returns = np.sort(all_portfolio_returns)
        var_index = int((1 - confidence) * len(sorted_returns))
        
        var = -sorted_returns[var_index]
        cvar = -np.mean(sorted_returns[:var_index + 1])
        
        return max(0, var), max(0, cvar)
    
    def _calculate_portfolio_volatility(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
    ) -> float:
        """Calculate annualized portfolio volatility."""
        if returns.size == 0:
            return 0.0
        
        portfolio_returns = returns @ weights
        daily_vol = np.std(portfolio_returns)
        
        # Annualize (assuming 252 trading days)
        annual_vol = daily_vol * np.sqrt(252)
        
        return float(annual_vol)
    
    async def _calculate_contributions(
        self,
        positions: List[Position],
        returns: np.ndarray,
        weights: np.ndarray,
        portfolio_var: float,
        portfolio_value: Decimal,
    ) -> List[PositionRisk]:
        """Calculate each position's contribution to VaR."""
        contributions = []
        
        if returns.size == 0:
            return contributions
        
        # Calculate covariance matrix
        cov_matrix = np.cov(returns.T)
        if cov_matrix.ndim == 0:
            cov_matrix = np.array([[cov_matrix]])
        
        # Portfolio variance
        portfolio_variance = weights @ cov_matrix @ weights
        
        for i, pos in enumerate(positions):
            # Marginal VaR contribution
            marginal_var = (cov_matrix[i, :] @ weights) / np.sqrt(portfolio_variance)
            var_contribution = weights[i] * marginal_var * portfolio_var
            
            # Position metrics
            position_returns = returns[:, i] if returns.ndim > 1 else returns
            volatility = float(np.std(position_returns) * np.sqrt(252))
            
            # Beta to portfolio
            portfolio_returns = returns @ weights
            if np.std(portfolio_returns) > 0:
                beta = np.cov(position_returns, portfolio_returns)[0, 1] / np.var(portfolio_returns)
                correlation = np.corrcoef(position_returns, portfolio_returns)[0, 1]
            else:
                beta = 1.0
                correlation = 0.0
            
            contributions.append(PositionRisk(
                symbol=pos.symbol,
                position_id=pos.id,
                var_contribution=Decimal(str(float(portfolio_value) * var_contribution)),
                var_contribution_pct=var_contribution * 100,
                cvar_contribution=Decimal(str(float(portfolio_value) * var_contribution * 1.25)),
                beta=float(beta),
                volatility_30d=volatility,
                correlation_to_portfolio=float(correlation),
                max_loss_1d=Decimal(str(float(pos.market_value) * volatility / np.sqrt(252) * 2.33)),
                liquidity_score=75.0,  # Placeholder
            ))
        
        return contributions
    
    def _align_returns(
        self,
        symbols: List[str],
        returns_data: Dict[str, np.ndarray],
    ) -> np.ndarray:
        """Align returns data for all symbols."""
        if not symbols or not returns_data:
            return np.array([])
        
        # Find minimum length
        min_length = min(
            len(returns_data.get(sym, [])) 
            for sym in symbols
        )
        
        if min_length == 0:
            # Generate synthetic returns if no data
            min_length = 252
            return np.random.normal(0.001, 0.02, (min_length, len(symbols)))
        
        # Stack returns
        returns_matrix = np.column_stack([
            returns_data.get(sym, np.zeros(min_length))[:min_length]
            for sym in symbols
        ])
        
        return returns_matrix
    
    def calculate_var_breakdown(
        self,
        var_result: VaRResult,
        positions: List[Position],
    ) -> VaRBreakdown:
        """Calculate detailed VaR breakdown by factor."""
        # Group by asset class
        asset_class_var = {}
        for contrib in var_result.position_contributions:
            pos = next((p for p in positions if p.id == contrib.position_id), None)
            if pos:
                asset_class = pos.asset_class
                if asset_class not in asset_class_var:
                    asset_class_var[asset_class] = Decimal("0")
                asset_class_var[asset_class] += contrib.var_contribution
        
        # Estimate systematic vs idiosyncratic
        total_var = var_result.var_amount
        systematic_ratio = 0.6  # Typical market risk proportion
        
        return VaRBreakdown(
            total_var=total_var,
            systematic_var=Decimal(str(float(total_var) * systematic_ratio)),
            idiosyncratic_var=Decimal(str(float(total_var) * (1 - systematic_ratio))),
            correlation_var=Decimal(str(float(total_var) * 0.15)),
            crypto_var=asset_class_var.get("crypto", Decimal("0")),
            equity_var=asset_class_var.get("equity", Decimal("0")),
            fixed_income_var=asset_class_var.get("fixed_income", Decimal("0")),
            commodity_var=asset_class_var.get("commodity", Decimal("0")),
            derivative_var=asset_class_var.get("derivative", Decimal("0")),
        )

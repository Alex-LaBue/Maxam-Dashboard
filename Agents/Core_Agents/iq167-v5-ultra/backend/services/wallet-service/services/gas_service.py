"""
IQ-167 V5.0 ULTRA - Gas Price Service
Multi-chain gas price tracking and fee estimation.
"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, Dict, Any, List
from uuid import uuid4

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
import httpx

from config import settings
from models import GasTracker, ChainType
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class GasPriceService:
    """Service for gas price tracking and fee estimation."""
    
    # Gas price API endpoints
    GAS_APIS = {
        "ethereum": "https://api.etherscan.io/api",
        "polygon": "https://api.polygonscan.com/api",
        "arbitrum": "https://api.arbiscan.io/api",
        "optimism": "https://api-optimistic.etherscan.io/api",
        "bnb": "https://api.bscscan.com/api",
    }
    
    # Default gas limits by operation type
    DEFAULT_GAS_LIMITS = {
        "transfer_native": 21000,
        "transfer_erc20": 65000,
        "swap": 200000,
        "approve": 50000,
        "stake": 150000,
        "unstake": 150000,
    }
    
    # Solana fee constants (lamports)
    SOLANA_BASE_FEE = 5000  # 0.000005 SOL
    SOLANA_PRIORITY_FEE_LEVELS = {
        "slow": 0,
        "standard": 10000,
        "fast": 50000,
        "instant": 100000,
    }
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.http_client = httpx.AsyncClient(timeout=10.0)
    
    # ============================================================
    # Gas Price Retrieval
    # ============================================================
    
    async def get_gas_prices(self, chain: ChainType) -> Dict[str, Any]:
        """Get current gas prices for a chain."""
        # Check cache first
        cached = await redis_manager.get_cached_gas_prices(chain.value)
        if cached:
            return cached
        
        # Fetch fresh prices
        if chain == ChainType.SOLANA:
            prices = await self._get_solana_fees()
        elif chain == ChainType.BITCOIN:
            prices = await self._get_bitcoin_fees()
        else:
            prices = await self._get_evm_gas_prices(chain)
        
        # Cache prices
        await redis_manager.cache_gas_prices(chain.value, prices)
        
        # Store in database for historical tracking
        await self._store_gas_prices(chain, prices)
        
        return prices
    
    async def _get_evm_gas_prices(self, chain: ChainType) -> Dict[str, Any]:
        """Get gas prices for EVM chains."""
        from utils import chain_client_factory
        
        try:
            client = chain_client_factory.get_client(chain.value)
            
            # Get current gas price from node
            gas_price_wei = await client._rpc_call("eth_gasPrice")
            gas_price = int(gas_price_wei, 16)
            
            # Try to get EIP-1559 data
            try:
                latest_block = await client._rpc_call("eth_getBlockByNumber", ["latest", False])
                base_fee = int(latest_block.get("baseFeePerGas", "0x0"), 16)
            except:
                base_fee = gas_price
            
            # Calculate fee levels
            gwei = 10**9
            return {
                "chain": chain.value,
                "unit": "gwei",
                "slow": round(gas_price * 0.8 / gwei, 2),
                "standard": round(gas_price / gwei, 2),
                "fast": round(gas_price * 1.2 / gwei, 2),
                "instant": round(gas_price * 1.5 / gwei, 2),
                "base_fee": round(base_fee / gwei, 2),
                "updated_at": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Failed to get gas prices for {chain.value}: {e}")
            # Return default values
            return self._get_default_evm_prices(chain)
    
    async def _get_solana_fees(self) -> Dict[str, Any]:
        """Get Solana transaction fees."""
        from utils import chain_client_factory
        
        try:
            client = chain_client_factory.get_client("solana")
            
            # Get recent prioritization fees
            # This would require the getFeeForMessage or getRecentPrioritizationFees RPC call
            
            return {
                "chain": "solana",
                "unit": "lamports",
                "slow": self.SOLANA_BASE_FEE + self.SOLANA_PRIORITY_FEE_LEVELS["slow"],
                "standard": self.SOLANA_BASE_FEE + self.SOLANA_PRIORITY_FEE_LEVELS["standard"],
                "fast": self.SOLANA_BASE_FEE + self.SOLANA_PRIORITY_FEE_LEVELS["fast"],
                "instant": self.SOLANA_BASE_FEE + self.SOLANA_PRIORITY_FEE_LEVELS["instant"],
                "base_fee": self.SOLANA_BASE_FEE,
                "sol_slow": self.SOLANA_BASE_FEE / 10**9,
                "sol_standard": (self.SOLANA_BASE_FEE + self.SOLANA_PRIORITY_FEE_LEVELS["standard"]) / 10**9,
                "sol_fast": (self.SOLANA_BASE_FEE + self.SOLANA_PRIORITY_FEE_LEVELS["fast"]) / 10**9,
                "sol_instant": (self.SOLANA_BASE_FEE + self.SOLANA_PRIORITY_FEE_LEVELS["instant"]) / 10**9,
                "updated_at": datetime.utcnow().isoformat()
            }
        except Exception as e:
            logger.error(f"Failed to get Solana fees: {e}")
            return {
                "chain": "solana",
                "unit": "lamports",
                "slow": 5000,
                "standard": 15000,
                "fast": 55000,
                "instant": 105000,
                "base_fee": 5000,
                "updated_at": datetime.utcnow().isoformat()
            }
    
    async def _get_bitcoin_fees(self) -> Dict[str, Any]:
        """Get Bitcoin transaction fees."""
        try:
            # Use mempool.space API for accurate fee estimates
            response = await self.http_client.get(
                "https://mempool.space/api/v1/fees/recommended"
            )
            response.raise_for_status()
            data = response.json()
            
            return {
                "chain": "bitcoin",
                "unit": "sat/vB",
                "slow": data.get("hourFee", 10),
                "standard": data.get("halfHourFee", 20),
                "fast": data.get("fastestFee", 50),
                "instant": data.get("fastestFee", 50) * 1.5,
                "minimum": data.get("minimumFee", 1),
                "updated_at": datetime.utcnow().isoformat()
            }
        except Exception as e:
            logger.error(f"Failed to get Bitcoin fees: {e}")
            return {
                "chain": "bitcoin",
                "unit": "sat/vB",
                "slow": 10,
                "standard": 25,
                "fast": 50,
                "instant": 100,
                "minimum": 1,
                "updated_at": datetime.utcnow().isoformat()
            }
    
    def _get_default_evm_prices(self, chain: ChainType) -> Dict[str, Any]:
        """Get default gas prices for EVM chains."""
        defaults = {
            ChainType.ETHEREUM: {"slow": 20, "standard": 30, "fast": 50, "instant": 80},
            ChainType.POLYGON: {"slow": 50, "standard": 80, "fast": 120, "instant": 200},
            ChainType.ARBITRUM: {"slow": 0.1, "standard": 0.2, "fast": 0.3, "instant": 0.5},
            ChainType.OPTIMISM: {"slow": 0.001, "standard": 0.002, "fast": 0.005, "instant": 0.01},
            ChainType.BNB: {"slow": 3, "standard": 5, "fast": 7, "instant": 10},
        }
        
        prices = defaults.get(chain, {"slow": 20, "standard": 30, "fast": 50, "instant": 80})
        return {
            "chain": chain.value,
            "unit": "gwei",
            **prices,
            "base_fee": prices["standard"],
            "updated_at": datetime.utcnow().isoformat()
        }
    
    # ============================================================
    # Fee Estimation
    # ============================================================
    
    async def estimate_transaction_fee(
        self,
        chain: ChainType,
        operation_type: str = "transfer_native",
        priority: str = "standard",
        gas_limit: int = None
    ) -> Dict[str, Any]:
        """Estimate fee for a transaction."""
        gas_prices = await self.get_gas_prices(chain)
        
        if chain == ChainType.SOLANA:
            return self._estimate_solana_fee(gas_prices, priority)
        elif chain == ChainType.BITCOIN:
            return self._estimate_bitcoin_fee(gas_prices, priority)
        else:
            return self._estimate_evm_fee(chain, gas_prices, operation_type, priority, gas_limit)
    
    def _estimate_evm_fee(
        self,
        chain: ChainType,
        gas_prices: Dict[str, Any],
        operation_type: str,
        priority: str,
        gas_limit: int = None
    ) -> Dict[str, Any]:
        """Estimate EVM transaction fee."""
        if not gas_limit:
            gas_limit = self.DEFAULT_GAS_LIMITS.get(operation_type, 21000)
        
        gas_price_gwei = gas_prices.get(priority, gas_prices.get("standard", 30))
        gas_price_wei = int(gas_price_gwei * 10**9)
        
        fee_wei = gas_limit * gas_price_wei
        fee_eth = fee_wei / 10**18
        
        # Get native asset symbol
        native_assets = {
            ChainType.ETHEREUM: "ETH",
            ChainType.POLYGON: "MATIC",
            ChainType.ARBITRUM: "ETH",
            ChainType.OPTIMISM: "ETH",
            ChainType.BNB: "BNB",
        }
        
        return {
            "chain": chain.value,
            "operation_type": operation_type,
            "priority": priority,
            "gas_limit": gas_limit,
            "gas_price_gwei": gas_price_gwei,
            "gas_price_wei": gas_price_wei,
            "fee_wei": fee_wei,
            "fee_native": fee_eth,
            "fee_asset": native_assets.get(chain, "ETH"),
            "estimated_at": datetime.utcnow().isoformat()
        }
    
    def _estimate_solana_fee(
        self,
        gas_prices: Dict[str, Any],
        priority: str
    ) -> Dict[str, Any]:
        """Estimate Solana transaction fee."""
        fee_lamports = gas_prices.get(priority, gas_prices.get("standard", 15000))
        fee_sol = fee_lamports / 10**9
        
        return {
            "chain": "solana",
            "priority": priority,
            "fee_lamports": fee_lamports,
            "fee_sol": fee_sol,
            "fee_asset": "SOL",
            "estimated_at": datetime.utcnow().isoformat()
        }
    
    def _estimate_bitcoin_fee(
        self,
        gas_prices: Dict[str, Any],
        priority: str,
        tx_size_vbytes: int = 250
    ) -> Dict[str, Any]:
        """Estimate Bitcoin transaction fee."""
        sat_per_vbyte = gas_prices.get(priority, gas_prices.get("standard", 25))
        fee_sats = int(tx_size_vbytes * sat_per_vbyte)
        fee_btc = fee_sats / 10**8
        
        return {
            "chain": "bitcoin",
            "priority": priority,
            "tx_size_vbytes": tx_size_vbytes,
            "sat_per_vbyte": sat_per_vbyte,
            "fee_sats": fee_sats,
            "fee_btc": fee_btc,
            "fee_asset": "BTC",
            "estimated_at": datetime.utcnow().isoformat()
        }
    
    # ============================================================
    # Gas Price Storage
    # ============================================================
    
    async def _store_gas_prices(
        self,
        chain: ChainType,
        prices: Dict[str, Any]
    ):
        """Store gas prices in database for historical tracking."""
        tracker = GasTracker(
            id=uuid4(),
            chain=chain,
            slow_price=Decimal(str(prices.get("slow", 0))),
            standard_price=Decimal(str(prices.get("standard", 0))),
            fast_price=Decimal(str(prices.get("fast", 0))),
            instant_price=Decimal(str(prices.get("instant", 0))),
            base_fee=Decimal(str(prices.get("base_fee", 0))) if prices.get("base_fee") else None,
            recorded_at=datetime.utcnow()
        )
        
        self.db.add(tracker)
        # Don't flush - let the caller handle commit
    
    async def get_gas_price_history(
        self,
        chain: ChainType,
        hours: int = 24
    ) -> List[Dict[str, Any]]:
        """Get historical gas prices."""
        since = datetime.utcnow() - timedelta(hours=hours)
        
        result = await self.db.execute(
            select(GasTracker)
            .where(and_(
                GasTracker.chain == chain,
                GasTracker.recorded_at >= since
            ))
            .order_by(GasTracker.recorded_at.desc())
        )
        trackers = result.scalars().all()
        
        return [
            {
                "chain": t.chain.value,
                "slow": float(t.slow_price),
                "standard": float(t.standard_price),
                "fast": float(t.fast_price),
                "instant": float(t.instant_price),
                "base_fee": float(t.base_fee) if t.base_fee else None,
                "recorded_at": t.recorded_at.isoformat()
            }
            for t in trackers
        ]
    
    async def get_average_gas_price(
        self,
        chain: ChainType,
        hours: int = 1,
        priority: str = "standard"
    ) -> float:
        """Get average gas price over a time period."""
        from sqlalchemy import func
        
        since = datetime.utcnow() - timedelta(hours=hours)
        
        column = {
            "slow": GasTracker.slow_price,
            "standard": GasTracker.standard_price,
            "fast": GasTracker.fast_price,
            "instant": GasTracker.instant_price,
        }.get(priority, GasTracker.standard_price)
        
        result = await self.db.execute(
            select(func.avg(column))
            .where(and_(
                GasTracker.chain == chain,
                GasTracker.recorded_at >= since
            ))
        )
        avg = result.scalar()
        
        return float(avg) if avg else 0.0
    
    # ============================================================
    # Gas Price Monitoring
    # ============================================================
    
    async def check_gas_price_alerts(
        self,
        chain: ChainType
    ) -> List[Dict[str, Any]]:
        """Check for gas price anomalies."""
        alerts = []
        
        current = await self.get_gas_prices(chain)
        current_standard = current.get("standard", 0)
        
        # Get 1-hour average
        avg_1h = await self.get_average_gas_price(chain, hours=1)
        
        # Check for spike (>50% above average)
        if avg_1h > 0 and current_standard > avg_1h * 1.5:
            alerts.append({
                "type": "gas_price_spike",
                "severity": "warning",
                "chain": chain.value,
                "current": current_standard,
                "average_1h": avg_1h,
                "increase_pct": ((current_standard - avg_1h) / avg_1h) * 100,
                "message": f"Gas price spike detected: {current_standard} gwei (avg: {avg_1h:.2f} gwei)"
            })
        
        # Check if above max configured
        if chain != ChainType.SOLANA and chain != ChainType.BITCOIN:
            if current_standard > settings.MAX_GAS_PRICE_GWEI:
                alerts.append({
                    "type": "gas_price_high",
                    "severity": "warning",
                    "chain": chain.value,
                    "current": current_standard,
                    "threshold": settings.MAX_GAS_PRICE_GWEI,
                    "message": f"Gas price {current_standard} gwei exceeds threshold {settings.MAX_GAS_PRICE_GWEI} gwei"
                })
        
        return alerts
    
    async def should_wait_for_lower_gas(
        self,
        chain: ChainType,
        priority: str = "standard"
    ) -> Tuple[bool, str]:
        """Determine if transaction should wait for lower gas."""
        if chain == ChainType.SOLANA or chain == ChainType.BITCOIN:
            return False, "Low fees"
        
        current = await self.get_gas_prices(chain)
        current_price = current.get(priority, 0)
        
        # Get 24-hour average
        avg_24h = await self.get_average_gas_price(chain, hours=24, priority=priority)
        
        if avg_24h > 0 and current_price > avg_24h * 1.3:
            return True, f"Current gas ({current_price:.1f} gwei) is 30%+ above 24h average ({avg_24h:.1f} gwei)"
        
        return False, "Gas price is reasonable"
    
    async def close(self):
        """Close HTTP client."""
        await self.http_client.aclose()


# Helper for tuple return type
from typing import Tuple

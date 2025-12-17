"""
IQ-167 V5.0 ULTRA - Balance Service
Real-time balance tracking, synchronization, and monitoring.
"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID

from sqlalchemy import select, update, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
import httpx

from config import settings
from models import (
    Wallet, WalletBalance, Address, ChainType, AddressStatus,
    Transaction, TransactionStatus, TransactionType
)
from redis_client import redis_manager
from utils import chain_client_factory

logger = logging.getLogger(__name__)


class BalanceService:
    """Service for balance management and synchronization."""
    
    # Price cache TTL in seconds
    PRICE_CACHE_TTL = 60
    
    # Price API endpoints
    PRICE_APIS = {
        "coingecko": "https://api.coingecko.com/api/v3/simple/price",
        "coinmarketcap": "https://pro-api.coinmarketcap.com/v1/cryptocurrency/quotes/latest",
    }
    
    # Asset to CoinGecko ID mapping
    COINGECKO_IDS = {
        "SOL": "solana",
        "BTC": "bitcoin",
        "ETH": "ethereum",
        "MATIC": "matic-network",
        "BNB": "binancecoin",
        "USDC": "usd-coin",
        "USDT": "tether",
        "XRP": "ripple",
        "ADA": "cardano",
    }
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.http_client = httpx.AsyncClient(timeout=30.0)
    
    # ============================================================
    # Balance Retrieval
    # ============================================================
    
    async def get_wallet_balances(
        self,
        wallet_id: UUID,
        include_prices: bool = True
    ) -> List[Dict[str, Any]]:
        """Get all balances for a wallet."""
        result = await self.db.execute(
            select(WalletBalance)
            .where(WalletBalance.wallet_id == wallet_id)
            .order_by(WalletBalance.balance_usd.desc())
        )
        balances = result.scalars().all()
        
        balance_list = []
        for balance in balances:
            balance_dict = {
                "chain": balance.chain.value,
                "asset_symbol": balance.asset_symbol,
                "asset_address": balance.asset_address,
                "total_balance": str(balance.total_balance),
                "available_balance": str(balance.available_balance),
                "locked_balance": str(balance.locked_balance),
                "pending_balance": str(balance.pending_balance),
                "balance_usd": balance.balance_usd,
                "last_price_usd": balance.last_price_usd,
                "updated_at": balance.updated_at.isoformat()
            }
            
            if include_prices and balance.last_price_usd:
                # Calculate percentage of total if we have price
                balance_dict["price_change_24h"] = await self._get_price_change_24h(
                    balance.asset_symbol
                )
            
            balance_list.append(balance_dict)
        
        return balance_list
    
    async def get_total_balance_usd(
        self,
        wallet_id: UUID = None,
        user_id: UUID = None
    ) -> float:
        """Get total balance in USD."""
        query = select(func.sum(WalletBalance.balance_usd))
        
        if wallet_id:
            query = query.where(WalletBalance.wallet_id == wallet_id)
        
        if user_id:
            # Get wallets owned by user and sum their balances
            wallet_ids = await self.db.execute(
                select(Wallet.id).where(Wallet.metadata["owner_id"].astext == str(user_id))
            )
            wallet_id_list = [row[0] for row in wallet_ids.fetchall()]
            if wallet_id_list:
                query = query.where(WalletBalance.wallet_id.in_(wallet_id_list))
            else:
                return 0.0
        
        result = await self.db.execute(query)
        total = result.scalar()
        return float(total) if total else 0.0
    
    async def get_balance_by_asset(
        self,
        asset_symbol: str,
        chain: ChainType = None
    ) -> Dict[str, Any]:
        """Get aggregate balance for an asset across all wallets."""
        query = select(
            func.sum(WalletBalance.total_balance).label("total"),
            func.sum(WalletBalance.available_balance).label("available"),
            func.sum(WalletBalance.balance_usd).label("usd_value"),
            func.count(WalletBalance.id).label("wallet_count")
        ).where(WalletBalance.asset_symbol == asset_symbol)
        
        if chain:
            query = query.where(WalletBalance.chain == chain)
        
        result = await self.db.execute(query)
        row = result.fetchone()
        
        return {
            "asset_symbol": asset_symbol,
            "chain": chain.value if chain else "all",
            "total_balance": str(row.total or 0),
            "available_balance": str(row.available or 0),
            "balance_usd": float(row.usd_value or 0),
            "wallet_count": row.wallet_count or 0
        }
    
    # ============================================================
    # Balance Synchronization
    # ============================================================
    
    async def sync_wallet_balances(
        self,
        wallet_id: UUID,
        chains: List[ChainType] = None
    ) -> Dict[str, Any]:
        """Synchronize wallet balances from blockchain."""
        wallet = await self.db.execute(
            select(Wallet).where(Wallet.id == wallet_id)
        )
        wallet = wallet.scalar_one_or_none()
        
        if not wallet:
            raise ValueError(f"Wallet {wallet_id} not found")
        
        chains_to_sync = chains or [ChainType(c) for c in wallet.supported_chains]
        synced_balances = []
        errors = []
        
        for chain in chains_to_sync:
            try:
                balance = await self._sync_chain_balance(wallet_id, chain)
                synced_balances.append(balance)
            except Exception as e:
                logger.error(f"Failed to sync {chain.value} balance: {e}")
                errors.append({"chain": chain.value, "error": str(e)})
        
        # Update prices
        await self._update_balance_prices(wallet_id)
        
        return {
            "wallet_id": str(wallet_id),
            "synced_chains": len(synced_balances),
            "balances": synced_balances,
            "errors": errors,
            "synced_at": datetime.utcnow().isoformat()
        }
    
    async def _sync_chain_balance(
        self,
        wallet_id: UUID,
        chain: ChainType
    ) -> Dict[str, Any]:
        """Sync balance for a specific chain."""
        # Get all active addresses for this wallet and chain
        result = await self.db.execute(
            select(Address).where(and_(
                Address.wallet_id == wallet_id,
                Address.chain == chain,
                Address.status == AddressStatus.ACTIVE
            ))
        )
        addresses = result.scalars().all()
        
        if not addresses:
            return {
                "chain": chain.value,
                "address_count": 0,
                "total_balance": "0"
            }
        
        # Get blockchain client
        client = chain_client_factory.get_client(chain.value)
        
        # Aggregate balance across all addresses
        total_balance = Decimal(0)
        native_asset = self._get_native_asset(chain)
        
        for addr in addresses:
            try:
                balance = await client.get_balance(addr.address)
                total_balance += balance
                
                # Update last used timestamp
                addr.last_used_at = datetime.utcnow()
            except Exception as e:
                logger.warning(f"Failed to get balance for {addr.address}: {e}")
        
        # Update or create balance record
        balance_record = await self._upsert_balance(
            wallet_id=wallet_id,
            chain=chain,
            asset_symbol=native_asset,
            total_balance=total_balance
        )
        
        # Cache in Redis
        await redis_manager.cache_balance(
            str(wallet_id),
            chain.value,
            native_asset,
            {
                "total": str(total_balance),
                "available": str(balance_record.available_balance),
                "updated_at": datetime.utcnow().isoformat()
            }
        )
        
        return {
            "chain": chain.value,
            "asset": native_asset,
            "address_count": len(addresses),
            "total_balance": str(total_balance)
        }
    
    async def _upsert_balance(
        self,
        wallet_id: UUID,
        chain: ChainType,
        asset_symbol: str,
        total_balance: Decimal,
        asset_address: str = None
    ) -> WalletBalance:
        """Update or insert balance record."""
        from uuid import uuid4
        
        result = await self.db.execute(
            select(WalletBalance).where(and_(
                WalletBalance.wallet_id == wallet_id,
                WalletBalance.chain == chain,
                WalletBalance.asset_symbol == asset_symbol
            ))
        )
        balance = result.scalar_one_or_none()
        
        if not balance:
            balance = WalletBalance(
                id=uuid4(),
                wallet_id=wallet_id,
                chain=chain,
                asset_symbol=asset_symbol,
                asset_address=asset_address
            )
            self.db.add(balance)
        
        # Calculate locked balance from pending transactions
        locked = await self._calculate_locked_balance(wallet_id, chain, asset_symbol)
        pending = await self._calculate_pending_balance(wallet_id, chain, asset_symbol)
        
        balance.total_balance = total_balance
        balance.locked_balance = locked
        balance.pending_balance = pending
        balance.available_balance = total_balance - locked - pending
        balance.updated_at = datetime.utcnow()
        
        await self.db.flush()
        return balance
    
    async def _calculate_locked_balance(
        self,
        wallet_id: UUID,
        chain: ChainType,
        asset_symbol: str
    ) -> Decimal:
        """Calculate balance locked in pending transactions."""
        result = await self.db.execute(
            select(func.sum(Transaction.amount))
            .where(and_(
                Transaction.wallet_id == wallet_id,
                Transaction.chain == chain,
                Transaction.asset_symbol == asset_symbol,
                Transaction.status.in_([
                    TransactionStatus.PENDING,
                    TransactionStatus.CONFIRMING
                ]),
                Transaction.transaction_type.in_([
                    TransactionType.WITHDRAWAL,
                    TransactionType.INTERNAL_TRANSFER
                ])
            ))
        )
        total = result.scalar()
        return Decimal(str(total)) if total else Decimal(0)
    
    async def _calculate_pending_balance(
        self,
        wallet_id: UUID,
        chain: ChainType,
        asset_symbol: str
    ) -> Decimal:
        """Calculate pending incoming balance."""
        result = await self.db.execute(
            select(func.sum(Transaction.amount))
            .where(and_(
                Transaction.wallet_id == wallet_id,
                Transaction.chain == chain,
                Transaction.asset_symbol == asset_symbol,
                Transaction.status == TransactionStatus.CONFIRMING,
                Transaction.transaction_type == TransactionType.DEPOSIT
            ))
        )
        total = result.scalar()
        return Decimal(str(total)) if total else Decimal(0)
    
    # ============================================================
    # Price Updates
    # ============================================================
    
    async def _update_balance_prices(self, wallet_id: UUID):
        """Update USD prices for all balances."""
        result = await self.db.execute(
            select(WalletBalance).where(WalletBalance.wallet_id == wallet_id)
        )
        balances = result.scalars().all()
        
        for balance in balances:
            price = await self.get_asset_price(balance.asset_symbol)
            if price:
                balance.last_price_usd = price
                balance.balance_usd = float(balance.total_balance) * price
                balance.updated_at = datetime.utcnow()
        
        await self.db.flush()
    
    async def get_asset_price(self, asset_symbol: str) -> Optional[float]:
        """Get current price for an asset in USD."""
        # Check cache first
        cache_key = f"price:{asset_symbol}"
        cached = await redis_manager.redis.get(cache_key) if redis_manager.redis else None
        
        if cached:
            return float(cached)
        
        # Fetch from price API
        price = await self._fetch_price_coingecko(asset_symbol)
        
        if price:
            # Cache the price
            if redis_manager.redis:
                await redis_manager.redis.setex(
                    cache_key,
                    self.PRICE_CACHE_TTL,
                    str(price)
                )
        
        return price
    
    async def _fetch_price_coingecko(self, asset_symbol: str) -> Optional[float]:
        """Fetch price from CoinGecko."""
        coin_id = self.COINGECKO_IDS.get(asset_symbol.upper())
        if not coin_id:
            # Stablecoins
            if asset_symbol.upper() in ["USDC", "USDT", "DAI", "BUSD"]:
                return 1.0
            return None
        
        try:
            response = await self.http_client.get(
                self.PRICE_APIS["coingecko"],
                params={
                    "ids": coin_id,
                    "vs_currencies": "usd",
                    "include_24hr_change": "true"
                }
            )
            response.raise_for_status()
            data = response.json()
            
            return data.get(coin_id, {}).get("usd")
        except Exception as e:
            logger.error(f"Failed to fetch price for {asset_symbol}: {e}")
            return None
    
    async def _get_price_change_24h(self, asset_symbol: str) -> Optional[float]:
        """Get 24h price change percentage."""
        coin_id = self.COINGECKO_IDS.get(asset_symbol.upper())
        if not coin_id:
            return None
        
        try:
            response = await self.http_client.get(
                self.PRICE_APIS["coingecko"],
                params={
                    "ids": coin_id,
                    "vs_currencies": "usd",
                    "include_24hr_change": "true"
                }
            )
            response.raise_for_status()
            data = response.json()
            
            return data.get(coin_id, {}).get("usd_24h_change")
        except:
            return None
    
    async def get_all_prices(
        self,
        assets: List[str] = None
    ) -> Dict[str, float]:
        """Get prices for multiple assets."""
        if not assets:
            assets = list(self.COINGECKO_IDS.keys())
        
        prices = {}
        for asset in assets:
            price = await self.get_asset_price(asset)
            if price:
                prices[asset] = price
        
        return prices
    
    # ============================================================
    # Balance Monitoring
    # ============================================================
    
    async def check_balance_thresholds(
        self,
        wallet_id: UUID
    ) -> List[Dict[str, Any]]:
        """Check if balances are within configured thresholds."""
        alerts = []
        
        result = await self.db.execute(
            select(Wallet, WalletBalance)
            .join(WalletBalance, Wallet.id == WalletBalance.wallet_id)
            .where(Wallet.id == wallet_id)
        )
        rows = result.fetchall()
        
        for wallet, balance in rows:
            # Check hot wallet threshold
            if wallet.wallet_type.value == "hot":
                if balance.balance_usd > settings.HOT_WALLET_THRESHOLD_USD:
                    alerts.append({
                        "type": "hot_wallet_threshold_exceeded",
                        "severity": "warning",
                        "wallet_id": str(wallet_id),
                        "chain": balance.chain.value,
                        "asset": balance.asset_symbol,
                        "current_balance_usd": balance.balance_usd,
                        "threshold_usd": settings.HOT_WALLET_THRESHOLD_USD,
                        "message": f"Hot wallet balance ${balance.balance_usd:.2f} exceeds threshold ${settings.HOT_WALLET_THRESHOLD_USD:.2f}"
                    })
            
            # Check for low balance
            if balance.balance_usd < 100 and balance.total_balance > 0:
                alerts.append({
                    "type": "low_balance",
                    "severity": "info",
                    "wallet_id": str(wallet_id),
                    "chain": balance.chain.value,
                    "asset": balance.asset_symbol,
                    "current_balance_usd": balance.balance_usd,
                    "message": f"Low balance: ${balance.balance_usd:.2f} in {balance.asset_symbol}"
                })
        
        return alerts
    
    async def get_balance_history(
        self,
        wallet_id: UUID,
        chain: ChainType = None,
        asset_symbol: str = None,
        days: int = 30
    ) -> List[Dict[str, Any]]:
        """Get balance history (requires historical tracking table)."""
        # This would query a balance_history table if implemented
        # For now, return current balance as single point
        balances = await self.get_wallet_balances(wallet_id)
        
        return [{
            "date": datetime.utcnow().isoformat(),
            "balances": balances
        }]
    
    # ============================================================
    # Helper Methods
    # ============================================================
    
    def _get_native_asset(self, chain: ChainType) -> str:
        """Get native asset symbol for chain."""
        native_assets = {
            ChainType.SOLANA: "SOL",
            ChainType.ETHEREUM: "ETH",
            ChainType.BITCOIN: "BTC",
            ChainType.POLYGON: "MATIC",
            ChainType.ARBITRUM: "ETH",
            ChainType.OPTIMISM: "ETH",
            ChainType.BNB: "BNB",
        }
        return native_assets.get(chain, "ETH")
    
    async def close(self):
        """Close HTTP client."""
        await self.http_client.aclose()

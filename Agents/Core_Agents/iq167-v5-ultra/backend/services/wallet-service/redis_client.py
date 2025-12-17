"""
IQ-167 V5.0 ULTRA - Wallet & Custody Service Redis Client
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID

import redis.asyncio as redis

from config import settings

logger = logging.getLogger(__name__)


class RedisManager:
    """Redis manager for wallet service operations."""
    
    # Key prefixes
    PREFIX_BALANCE = "wallet:balance"
    PREFIX_ADDRESS = "wallet:address"
    PREFIX_TRANSACTION = "wallet:tx"
    PREFIX_WITHDRAWAL = "wallet:withdrawal"
    PREFIX_RATE_LIMIT = "wallet:rate"
    PREFIX_LOCK = "wallet:lock"
    PREFIX_NONCE = "wallet:nonce"
    PREFIX_GAS = "wallet:gas"
    PREFIX_PENDING = "wallet:pending"
    PREFIX_WHITELIST = "wallet:whitelist"
    PREFIX_USER_LIMITS = "wallet:user_limits"
    PREFIX_DAILY_VOLUME = "wallet:daily_volume"
    
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
    
    async def initialize(self):
        """Initialize Redis connection."""
        self.redis = redis.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
            decode_responses=True
        )
        # Test connection
        await self.redis.ping()
        logger.info("Redis connection established")
    
    async def close(self):
        """Close Redis connection."""
        if self.redis:
            await self.redis.close()
            logger.info("Redis connection closed")
    
    # ============================================================
    # Balance Caching
    # ============================================================
    
    async def cache_balance(
        self,
        wallet_id: str,
        chain: str,
        asset: str,
        balance: Dict[str, Any],
        ttl: int = 60
    ):
        """Cache wallet balance."""
        key = f"{self.PREFIX_BALANCE}:{wallet_id}:{chain}:{asset}"
        await self.redis.setex(key, ttl, json.dumps(balance))
    
    async def get_cached_balance(
        self,
        wallet_id: str,
        chain: str,
        asset: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached wallet balance."""
        key = f"{self.PREFIX_BALANCE}:{wallet_id}:{chain}:{asset}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def invalidate_balance(self, wallet_id: str, chain: str = None, asset: str = None):
        """Invalidate cached balance."""
        if chain and asset:
            key = f"{self.PREFIX_BALANCE}:{wallet_id}:{chain}:{asset}"
            await self.redis.delete(key)
        else:
            pattern = f"{self.PREFIX_BALANCE}:{wallet_id}:*"
            keys = await self.redis.keys(pattern)
            if keys:
                await self.redis.delete(*keys)
    
    async def get_all_wallet_balances(self, wallet_id: str) -> Dict[str, Any]:
        """Get all cached balances for a wallet."""
        pattern = f"{self.PREFIX_BALANCE}:{wallet_id}:*"
        keys = await self.redis.keys(pattern)
        balances = {}
        for key in keys:
            data = await self.redis.get(key)
            if data:
                parts = key.split(":")
                chain, asset = parts[-2], parts[-1]
                balances[f"{chain}:{asset}"] = json.loads(data)
        return balances
    
    # ============================================================
    # Address Management
    # ============================================================
    
    async def cache_address_info(
        self,
        address: str,
        info: Dict[str, Any],
        ttl: int = 3600
    ):
        """Cache address information."""
        key = f"{self.PREFIX_ADDRESS}:{address}"
        await self.redis.setex(key, ttl, json.dumps(info))
    
    async def get_address_info(self, address: str) -> Optional[Dict[str, Any]]:
        """Get cached address information."""
        key = f"{self.PREFIX_ADDRESS}:{address}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def mark_address_used(self, address: str):
        """Mark an address as used."""
        key = f"{self.PREFIX_ADDRESS}:used:{address}"
        await self.redis.set(key, "1")
    
    async def is_address_used(self, address: str) -> bool:
        """Check if address has been used."""
        key = f"{self.PREFIX_ADDRESS}:used:{address}"
        return await self.redis.exists(key) > 0
    
    # ============================================================
    # Transaction Tracking
    # ============================================================
    
    async def track_pending_transaction(
        self,
        tx_id: str,
        tx_data: Dict[str, Any],
        ttl: int = 86400
    ):
        """Track a pending transaction."""
        key = f"{self.PREFIX_TRANSACTION}:pending:{tx_id}"
        await self.redis.setex(key, ttl, json.dumps(tx_data))
        
        # Add to pending set for the chain
        chain = tx_data.get("chain", "unknown")
        set_key = f"{self.PREFIX_PENDING}:{chain}"
        await self.redis.sadd(set_key, tx_id)
    
    async def get_pending_transaction(self, tx_id: str) -> Optional[Dict[str, Any]]:
        """Get pending transaction data."""
        key = f"{self.PREFIX_TRANSACTION}:pending:{tx_id}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def remove_pending_transaction(self, tx_id: str, chain: str):
        """Remove transaction from pending tracking."""
        key = f"{self.PREFIX_TRANSACTION}:pending:{tx_id}"
        await self.redis.delete(key)
        
        set_key = f"{self.PREFIX_PENDING}:{chain}"
        await self.redis.srem(set_key, tx_id)
    
    async def get_all_pending_transactions(self, chain: str) -> List[str]:
        """Get all pending transaction IDs for a chain."""
        set_key = f"{self.PREFIX_PENDING}:{chain}"
        return list(await self.redis.smembers(set_key))
    
    async def cache_tx_hash(self, internal_id: str, tx_hash: str, ttl: int = 86400):
        """Cache transaction hash mapping."""
        key = f"{self.PREFIX_TRANSACTION}:hash:{internal_id}"
        await self.redis.setex(key, ttl, tx_hash)
        
        # Reverse mapping
        reverse_key = f"{self.PREFIX_TRANSACTION}:id:{tx_hash}"
        await self.redis.setex(reverse_key, ttl, internal_id)
    
    async def get_tx_hash(self, internal_id: str) -> Optional[str]:
        """Get transaction hash by internal ID."""
        key = f"{self.PREFIX_TRANSACTION}:hash:{internal_id}"
        return await self.redis.get(key)
    
    async def get_internal_id_by_hash(self, tx_hash: str) -> Optional[str]:
        """Get internal ID by transaction hash."""
        key = f"{self.PREFIX_TRANSACTION}:id:{tx_hash}"
        return await self.redis.get(key)
    
    # ============================================================
    # Withdrawal Management
    # ============================================================
    
    async def track_withdrawal(
        self,
        withdrawal_id: str,
        data: Dict[str, Any],
        ttl: int = 86400
    ):
        """Track withdrawal request."""
        key = f"{self.PREFIX_WITHDRAWAL}:{withdrawal_id}"
        await self.redis.setex(key, ttl, json.dumps(data))
    
    async def get_withdrawal_status(self, withdrawal_id: str) -> Optional[Dict[str, Any]]:
        """Get withdrawal status."""
        key = f"{self.PREFIX_WITHDRAWAL}:{withdrawal_id}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def update_withdrawal_status(self, withdrawal_id: str, status: str):
        """Update withdrawal status."""
        key = f"{self.PREFIX_WITHDRAWAL}:{withdrawal_id}"
        data = await self.redis.get(key)
        if data:
            withdrawal = json.loads(data)
            withdrawal["status"] = status
            withdrawal["updated_at"] = datetime.utcnow().isoformat()
            await self.redis.set(key, json.dumps(withdrawal))
    
    # ============================================================
    # Rate Limiting
    # ============================================================
    
    async def check_rate_limit(
        self,
        key_suffix: str,
        limit: int,
        window: int
    ) -> Tuple[bool, int]:
        """Check rate limit using sliding window."""
        key = f"{self.PREFIX_RATE_LIMIT}:{key_suffix}"
        now = datetime.utcnow().timestamp()
        window_start = now - window
        
        pipe = self.redis.pipeline()
        pipe.zremrangebyscore(key, "-inf", window_start)
        pipe.zadd(key, {str(now): now})
        pipe.zcard(key)
        pipe.expire(key, window)
        results = await pipe.execute()
        
        count = results[2]
        allowed = count <= limit
        remaining = max(0, limit - count)
        
        return allowed, remaining
    
    async def get_rate_limit_remaining(self, key_suffix: str, limit: int, window: int) -> int:
        """Get remaining rate limit."""
        key = f"{self.PREFIX_RATE_LIMIT}:{key_suffix}"
        now = datetime.utcnow().timestamp()
        window_start = now - window
        
        await self.redis.zremrangebyscore(key, "-inf", window_start)
        count = await self.redis.zcard(key)
        return max(0, limit - count)
    
    # ============================================================
    # User Daily Volume Tracking
    # ============================================================
    
    async def track_user_volume(
        self,
        user_id: str,
        amount_usd: float,
        transaction_type: str = "withdrawal"
    ):
        """Track user's daily volume."""
        today = datetime.utcnow().strftime("%Y-%m-%d")
        key = f"{self.PREFIX_DAILY_VOLUME}:{user_id}:{transaction_type}:{today}"
        
        await self.redis.incrbyfloat(key, amount_usd)
        # Expire at end of day + buffer
        await self.redis.expire(key, 90000)  # 25 hours
    
    async def get_user_daily_volume(
        self,
        user_id: str,
        transaction_type: str = "withdrawal"
    ) -> float:
        """Get user's daily volume."""
        today = datetime.utcnow().strftime("%Y-%m-%d")
        key = f"{self.PREFIX_DAILY_VOLUME}:{user_id}:{transaction_type}:{today}"
        
        value = await self.redis.get(key)
        return float(value) if value else 0.0
    
    # ============================================================
    # Nonce Management
    # ============================================================
    
    async def get_and_increment_nonce(self, chain: str, address: str) -> int:
        """Get and increment nonce for an address atomically."""
        key = f"{self.PREFIX_NONCE}:{chain}:{address}"
        nonce = await self.redis.incr(key)
        return nonce - 1  # Return current nonce, not next
    
    async def set_nonce(self, chain: str, address: str, nonce: int):
        """Set nonce for an address."""
        key = f"{self.PREFIX_NONCE}:{chain}:{address}"
        await self.redis.set(key, nonce)
    
    async def get_nonce(self, chain: str, address: str) -> Optional[int]:
        """Get current nonce for an address."""
        key = f"{self.PREFIX_NONCE}:{chain}:{address}"
        value = await self.redis.get(key)
        return int(value) if value else None
    
    # ============================================================
    # Gas Price Caching
    # ============================================================
    
    async def cache_gas_prices(
        self,
        chain: str,
        prices: Dict[str, float],
        ttl: int = 30
    ):
        """Cache gas prices for a chain."""
        key = f"{self.PREFIX_GAS}:{chain}"
        await self.redis.setex(key, ttl, json.dumps(prices))
    
    async def get_cached_gas_prices(self, chain: str) -> Optional[Dict[str, float]]:
        """Get cached gas prices for a chain."""
        key = f"{self.PREFIX_GAS}:{chain}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    # ============================================================
    # Whitelist Caching
    # ============================================================
    
    async def cache_whitelist(
        self,
        user_id: str,
        chain: str,
        addresses: List[str],
        ttl: int = 300
    ):
        """Cache whitelisted addresses for a user."""
        key = f"{self.PREFIX_WHITELIST}:{user_id}:{chain}"
        if addresses:
            await self.redis.setex(key, ttl, json.dumps(addresses))
        else:
            await self.redis.delete(key)
    
    async def get_cached_whitelist(self, user_id: str, chain: str) -> Optional[List[str]]:
        """Get cached whitelist."""
        key = f"{self.PREFIX_WHITELIST}:{user_id}:{chain}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None
    
    async def is_address_whitelisted(
        self,
        user_id: str,
        chain: str,
        address: str
    ) -> Optional[bool]:
        """Check if address is in cached whitelist."""
        whitelist = await self.get_cached_whitelist(user_id, chain)
        if whitelist is None:
            return None  # Cache miss
        return address in whitelist
    
    async def invalidate_whitelist(self, user_id: str, chain: str = None):
        """Invalidate whitelist cache."""
        if chain:
            key = f"{self.PREFIX_WHITELIST}:{user_id}:{chain}"
            await self.redis.delete(key)
        else:
            pattern = f"{self.PREFIX_WHITELIST}:{user_id}:*"
            keys = await self.redis.keys(pattern)
            if keys:
                await self.redis.delete(*keys)
    
    # ============================================================
    # Distributed Locks
    # ============================================================
    
    async def acquire_lock(
        self,
        resource: str,
        timeout: int = 30,
        blocking: bool = True,
        blocking_timeout: int = 10
    ) -> Optional[str]:
        """Acquire a distributed lock."""
        import uuid
        lock_id = str(uuid.uuid4())
        key = f"{self.PREFIX_LOCK}:{resource}"
        
        if blocking:
            start_time = datetime.utcnow()
            while (datetime.utcnow() - start_time).total_seconds() < blocking_timeout:
                acquired = await self.redis.set(key, lock_id, nx=True, ex=timeout)
                if acquired:
                    return lock_id
                await asyncio.sleep(0.1)
            return None
        else:
            acquired = await self.redis.set(key, lock_id, nx=True, ex=timeout)
            return lock_id if acquired else None
    
    async def release_lock(self, resource: str, lock_id: str) -> bool:
        """Release a distributed lock."""
        key = f"{self.PREFIX_LOCK}:{resource}"
        
        # Lua script for atomic check-and-delete
        script = """
        if redis.call("get", KEYS[1]) == ARGV[1] then
            return redis.call("del", KEYS[1])
        else
            return 0
        end
        """
        
        result = await self.redis.eval(script, 1, key, lock_id)
        return result == 1
    
    async def extend_lock(self, resource: str, lock_id: str, timeout: int = 30) -> bool:
        """Extend lock timeout."""
        key = f"{self.PREFIX_LOCK}:{resource}"
        
        script = """
        if redis.call("get", KEYS[1]) == ARGV[1] then
            return redis.call("expire", KEYS[1], ARGV[2])
        else
            return 0
        end
        """
        
        result = await self.redis.eval(script, 1, key, lock_id, timeout)
        return result == 1
    
    # ============================================================
    # Pub/Sub for Real-time Updates
    # ============================================================
    
    async def publish_event(self, channel: str, event: Dict[str, Any]):
        """Publish event to a channel."""
        await self.redis.publish(channel, json.dumps(event))
    
    async def subscribe(self, *channels):
        """Subscribe to channels."""
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(*channels)
        return pubsub


# Import asyncio for lock
import asyncio

# Global instance
redis_manager = RedisManager()

"""
IQ-167 V5.0 ULTRA - Policy Service
Wallet and withdrawal policy management.
"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, update, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models import (
    Policy, PolicyType, PolicyStatus,
    WhitelistedAddress, ChainType,
    Wallet, WalletAuditLog, AuditAction
)
from redis_client import redis_manager

logger = logging.getLogger(__name__)


class PolicyService:
    """Policy management service."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Policy Management
    # ============================================================
    
    async def create_policy(
        self,
        name: str,
        policy_type: PolicyType,
        rules: Dict[str, Any],
        wallet_id: UUID = None,
        user_id: UUID = None,
        chain: ChainType = None,
        priority: int = 0,
        description: str = None,
        created_by: UUID = None
    ) -> Policy:
        """Create a new policy."""
        policy = Policy(
            id=uuid4(),
            name=name,
            description=description,
            policy_type=policy_type,
            status=PolicyStatus.ACTIVE,
            wallet_id=wallet_id,
            user_id=user_id,
            chain=chain,
            rules=rules,
            priority=priority,
            created_by=created_by
        )
        
        self.db.add(policy)
        await self.db.flush()
        
        # Audit log
        await self._create_audit_log(
            AuditAction.POLICY_CREATED,
            wallet_id=wallet_id,
            user_id=created_by,
            new_value={
                "policy_id": str(policy.id),
                "name": name,
                "type": policy_type.value,
                "rules": rules
            }
        )
        
        logger.info(f"Created policy {name} ({policy_type.value})")
        return policy
    
    async def get_policy(self, policy_id: UUID) -> Optional[Policy]:
        """Get policy by ID."""
        result = await self.db.execute(
            select(Policy).where(Policy.id == policy_id)
        )
        return result.scalar_one_or_none()
    
    async def list_policies(
        self,
        policy_type: PolicyType = None,
        status: PolicyStatus = None,
        wallet_id: UUID = None,
        user_id: UUID = None,
        chain: ChainType = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[Policy], int]:
        """List policies with filters."""
        query = select(Policy)
        
        conditions = []
        if policy_type:
            conditions.append(Policy.policy_type == policy_type)
        if status:
            conditions.append(Policy.status == status)
        if wallet_id:
            conditions.append(or_(Policy.wallet_id == wallet_id, Policy.wallet_id.is_(None)))
        if user_id:
            conditions.append(or_(Policy.user_id == user_id, Policy.user_id.is_(None)))
        if chain:
            conditions.append(or_(Policy.chain == chain, Policy.chain.is_(None)))
        
        if conditions:
            query = query.where(and_(*conditions))
        
        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()
        
        # Results
        query = query.order_by(Policy.priority.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        policies = result.scalars().all()
        
        return list(policies), total
    
    async def update_policy(
        self,
        policy_id: UUID,
        updates: Dict[str, Any],
        updated_by: UUID = None
    ) -> Optional[Policy]:
        """Update policy."""
        policy = await self.get_policy(policy_id)
        if not policy:
            return None
        
        old_values = {}
        for key, value in updates.items():
            if hasattr(policy, key):
                old_values[key] = getattr(policy, key)
                setattr(policy, key, value)
        
        policy.updated_at = datetime.utcnow()
        await self.db.flush()
        
        # Audit log
        await self._create_audit_log(
            AuditAction.POLICY_UPDATED,
            wallet_id=policy.wallet_id,
            user_id=updated_by,
            old_value=old_values,
            new_value=updates
        )
        
        return policy
    
    async def deactivate_policy(self, policy_id: UUID, deactivated_by: UUID = None) -> bool:
        """Deactivate a policy."""
        policy = await self.get_policy(policy_id)
        if not policy:
            return False
        
        policy.status = PolicyStatus.INACTIVE
        policy.updated_at = datetime.utcnow()
        await self.db.flush()
        
        logger.info(f"Deactivated policy {policy.name}")
        return True
    
    # ============================================================
    # Policy Evaluation
    # ============================================================
    
    async def evaluate_withdrawal_policies(
        self,
        user_id: UUID,
        wallet_id: UUID,
        amount: Decimal,
        chain: ChainType,
        to_address: str
    ) -> Tuple[bool, List[str]]:
        """Evaluate all applicable withdrawal policies."""
        violations = []
        
        # Get applicable policies
        policies, _ = await self.list_policies(
            status=PolicyStatus.ACTIVE,
            wallet_id=wallet_id,
            user_id=user_id,
            chain=chain
        )
        
        for policy in policies:
            passed, reason = await self._evaluate_policy(
                policy, user_id, wallet_id, amount, chain, to_address
            )
            if not passed:
                violations.append(f"{policy.name}: {reason}")
        
        return len(violations) == 0, violations
    
    async def _evaluate_policy(
        self,
        policy: Policy,
        user_id: UUID,
        wallet_id: UUID,
        amount: Decimal,
        chain: ChainType,
        to_address: str
    ) -> Tuple[bool, str]:
        """Evaluate a single policy."""
        rules = policy.rules
        
        if policy.policy_type == PolicyType.WITHDRAWAL_LIMIT:
            return await self._evaluate_withdrawal_limit(rules, user_id, amount)
        
        elif policy.policy_type == PolicyType.WHITELIST:
            return await self._evaluate_whitelist(rules, user_id, chain, to_address)
        
        elif policy.policy_type == PolicyType.TIME_LOCK:
            return await self._evaluate_time_lock(rules)
        
        elif policy.policy_type == PolicyType.VELOCITY:
            return await self._evaluate_velocity(rules, user_id)
        
        elif policy.policy_type == PolicyType.GAS_LIMIT:
            return await self._evaluate_gas_limit(rules, chain)
        
        return True, ""
    
    async def _evaluate_withdrawal_limit(
        self,
        rules: Dict,
        user_id: UUID,
        amount: Decimal
    ) -> Tuple[bool, str]:
        """Evaluate withdrawal limit policy."""
        amount_usd = float(amount) * 1.0  # Should get actual price
        
        # Single transaction limit
        single_limit = rules.get("single_limit_usd")
        if single_limit and amount_usd > single_limit:
            return False, f"Exceeds single transaction limit of ${single_limit}"
        
        # Daily limit
        daily_limit = rules.get("daily_limit_usd")
        if daily_limit:
            daily_volume = await redis_manager.get_user_daily_volume(str(user_id), "withdrawal")
            if daily_volume + amount_usd > daily_limit:
                return False, f"Exceeds daily limit of ${daily_limit}"
        
        return True, ""
    
    async def _evaluate_whitelist(
        self,
        rules: Dict,
        user_id: UUID,
        chain: ChainType,
        to_address: str
    ) -> Tuple[bool, str]:
        """Evaluate whitelist policy."""
        require_whitelist = rules.get("require_whitelist", False)
        
        if require_whitelist:
            is_whitelisted = await self._is_address_whitelisted(user_id, chain, to_address)
            if not is_whitelisted:
                return False, "Address not whitelisted"
        
        return True, ""
    
    async def _evaluate_time_lock(self, rules: Dict) -> Tuple[bool, str]:
        """Evaluate time lock policy."""
        allowed_hours = rules.get("allowed_hours", [])
        allowed_days = rules.get("allowed_days", [])
        
        now = datetime.utcnow()
        
        if allowed_hours:
            if now.hour not in allowed_hours:
                return False, f"Withdrawals not allowed at this hour"
        
        if allowed_days:
            if now.weekday() not in allowed_days:
                return False, f"Withdrawals not allowed on this day"
        
        return True, ""
    
    async def _evaluate_velocity(self, rules: Dict, user_id: UUID) -> Tuple[bool, str]:
        """Evaluate velocity policy."""
        max_transactions = rules.get("max_transactions", 100)
        time_window_hours = rules.get("time_window_hours", 24)
        
        allowed, remaining = await redis_manager.check_rate_limit(
            f"velocity:{user_id}",
            max_transactions,
            time_window_hours * 3600
        )
        
        if not allowed:
            return False, f"Maximum {max_transactions} transactions in {time_window_hours} hours exceeded"
        
        return True, ""
    
    async def _evaluate_gas_limit(self, rules: Dict, chain: ChainType) -> Tuple[bool, str]:
        """Evaluate gas limit policy."""
        max_gas_price = rules.get("max_gas_price_gwei")
        
        if max_gas_price:
            # Get current gas price
            gas_prices = await redis_manager.get_cached_gas_prices(chain.value)
            if gas_prices:
                current_price = gas_prices.get("standard", 0)
                if current_price > max_gas_price:
                    return False, f"Current gas price ({current_price} gwei) exceeds limit ({max_gas_price} gwei)"
        
        return True, ""
    
    async def _is_address_whitelisted(
        self,
        user_id: UUID,
        chain: ChainType,
        address: str
    ) -> bool:
        """Check if address is whitelisted."""
        result = await self.db.execute(
            select(WhitelistedAddress).where(and_(
                WhitelistedAddress.address == address,
                WhitelistedAddress.chain == chain,
                or_(
                    WhitelistedAddress.user_id == user_id,
                    WhitelistedAddress.user_id.is_(None)
                ),
                WhitelistedAddress.is_active == True
            ))
        )
        return result.scalar_one_or_none() is not None
    
    # ============================================================
    # Whitelist Management
    # ============================================================
    
    async def add_to_whitelist(
        self,
        address: str,
        chain: ChainType,
        label: str,
        user_id: UUID = None,
        wallet_id: UUID = None,
        description: str = None,
        created_by: UUID = None,
        skip_cooling_period: bool = False
    ) -> WhitelistedAddress:
        """Add address to whitelist."""
        # Check if already exists
        result = await self.db.execute(
            select(WhitelistedAddress).where(and_(
                WhitelistedAddress.address == address,
                WhitelistedAddress.chain == chain,
                WhitelistedAddress.user_id == user_id
            ))
        )
        existing = result.scalar_one_or_none()
        
        if existing:
            if existing.is_active:
                raise ValueError("Address already whitelisted")
            # Reactivate
            existing.is_active = True
            existing.label = label
            existing.description = description
            if not skip_cooling_period:
                existing.cooling_period_end = datetime.utcnow() + timedelta(
                    hours=settings.NEW_ADDRESS_COOLING_PERIOD_HOURS
                )
            await self.db.flush()
            return existing
        
        whitelisted = WhitelistedAddress(
            id=uuid4(),
            address=address,
            chain=chain,
            user_id=user_id,
            wallet_id=wallet_id,
            label=label,
            description=description,
            is_active=True,
            is_verified=skip_cooling_period,
            cooling_period_end=None if skip_cooling_period else (
                datetime.utcnow() + timedelta(hours=settings.NEW_ADDRESS_COOLING_PERIOD_HOURS)
            ),
            created_by=created_by
        )
        
        self.db.add(whitelisted)
        await self.db.flush()
        
        # Invalidate cache
        if user_id:
            await redis_manager.invalidate_whitelist(str(user_id), chain.value)
        
        # Audit log
        await self._create_audit_log(
            AuditAction.WHITELIST_UPDATED,
            wallet_id=wallet_id,
            user_id=created_by,
            new_value={
                "address": address,
                "chain": chain.value,
                "label": label,
                "action": "added"
            }
        )
        
        logger.info(f"Added {address} to whitelist for user {user_id}")
        return whitelisted
    
    async def remove_from_whitelist(
        self,
        address: str,
        chain: ChainType,
        user_id: UUID = None,
        removed_by: UUID = None
    ) -> bool:
        """Remove address from whitelist."""
        result = await self.db.execute(
            select(WhitelistedAddress).where(and_(
                WhitelistedAddress.address == address,
                WhitelistedAddress.chain == chain,
                WhitelistedAddress.user_id == user_id
            ))
        )
        whitelisted = result.scalar_one_or_none()
        
        if not whitelisted:
            return False
        
        whitelisted.is_active = False
        await self.db.flush()
        
        # Invalidate cache
        if user_id:
            await redis_manager.invalidate_whitelist(str(user_id), chain.value)
        
        # Audit log
        await self._create_audit_log(
            AuditAction.WHITELIST_UPDATED,
            user_id=removed_by,
            new_value={
                "address": address,
                "chain": chain.value,
                "action": "removed"
            }
        )
        
        logger.info(f"Removed {address} from whitelist for user {user_id}")
        return True
    
    async def list_whitelisted_addresses(
        self,
        user_id: UUID = None,
        wallet_id: UUID = None,
        chain: ChainType = None,
        is_active: bool = True,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[WhitelistedAddress], int]:
        """List whitelisted addresses."""
        query = select(WhitelistedAddress)
        
        conditions = []
        if user_id:
            conditions.append(or_(
                WhitelistedAddress.user_id == user_id,
                WhitelistedAddress.user_id.is_(None)
            ))
        if wallet_id:
            conditions.append(WhitelistedAddress.wallet_id == wallet_id)
        if chain:
            conditions.append(WhitelistedAddress.chain == chain)
        if is_active is not None:
            conditions.append(WhitelistedAddress.is_active == is_active)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()
        
        # Results
        query = query.order_by(WhitelistedAddress.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        addresses = result.scalars().all()
        
        return list(addresses), total
    
    async def _create_audit_log(
        self,
        action: AuditAction,
        wallet_id: UUID = None,
        user_id: UUID = None,
        old_value: Dict = None,
        new_value: Dict = None
    ):
        """Create audit log entry."""
        log = WalletAuditLog(
            id=uuid4(),
            action=action,
            wallet_id=wallet_id,
            user_id=user_id,
            old_value=old_value,
            new_value=new_value,
            metadata={}
        )
        self.db.add(log)

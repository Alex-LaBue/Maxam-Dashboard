"""
IQ-167 V5.0 ULTRA - Withdrawal Service
Withdrawal requests, approvals, and processing.
"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, update, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import settings
from models import (
    Withdrawal, WithdrawalStatus, WithdrawalApproval,
    Transaction, TransactionType, TransactionStatus, ChainType,
    Wallet, WalletBalance, WhitelistedAddress,
    Policy, PolicyType, PolicyStatus,
    WalletAuditLog, AuditAction
)
from redis_client import redis_manager
from utils import key_generator

logger = logging.getLogger(__name__)


class WithdrawalService:
    """Withdrawal management service."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Withdrawal Requests
    # ============================================================
    
    async def create_withdrawal(
        self,
        user_id: UUID,
        wallet_id: UUID,
        chain: ChainType,
        to_address: str,
        asset_symbol: str,
        amount: Decimal,
        asset_address: str = None,
        memo: str = None,
        priority: str = "normal",
        ip_address: str = None,
        user_agent: str = None,
        two_factor_verified: bool = False
    ) -> Withdrawal:
        """Create a withdrawal request."""
        # Generate request ID
        request_id = f"WD-{key_generator.generate_hex_key(8).upper()}"
        
        # Validate withdrawal
        await self._validate_withdrawal(
            user_id=user_id,
            wallet_id=wallet_id,
            chain=chain,
            to_address=to_address,
            asset_symbol=asset_symbol,
            amount=amount
        )
        
        # Check if address is whitelisted
        is_whitelisted = await self._is_address_whitelisted(user_id, chain, to_address)
        
        # Determine required approvals
        required_approvals = await self._get_required_approvals(
            user_id=user_id,
            wallet_id=wallet_id,
            amount=amount,
            is_whitelisted=is_whitelisted
        )
        
        # Calculate risk score
        risk_score, risk_flags = await self._assess_risk(
            user_id=user_id,
            to_address=to_address,
            amount=amount,
            chain=chain
        )
        
        # Estimate fee
        from services.transaction_service import TransactionService
        tx_service = TransactionService(self.db)
        fee_estimate = await tx_service.estimate_transaction_fee(
            chain=chain,
            from_address="",  # Will be determined later
            to_address=to_address,
            amount=amount,
            asset_address=asset_address
        )
        
        withdrawal = Withdrawal(
            id=uuid4(),
            request_id=request_id,
            user_id=user_id,
            wallet_id=wallet_id,
            status=WithdrawalStatus.PENDING_APPROVAL,
            chain=chain,
            to_address=to_address,
            asset_symbol=asset_symbol,
            asset_address=asset_address,
            amount=amount,
            estimated_fee=Decimal(str(fee_estimate.get("estimated_cost_eth", 0))) if "estimated_cost_eth" in fee_estimate else None,
            priority=priority,
            required_approvals=required_approvals,
            current_approvals=0,
            risk_score=risk_score,
            risk_flags=risk_flags,
            memo=memo,
            ip_address=ip_address,
            user_agent=user_agent,
            two_factor_verified=two_factor_verified,
            metadata={}
        )
        
        # Auto-approve if no approvals needed and low risk
        if required_approvals == 0 and risk_score < 30:
            withdrawal.status = WithdrawalStatus.APPROVED
            withdrawal.approved_at = datetime.utcnow()
        
        self.db.add(withdrawal)
        await self.db.flush()
        
        # Track in Redis
        await redis_manager.track_withdrawal(
            str(withdrawal.id),
            {
                "request_id": request_id,
                "user_id": str(user_id),
                "status": withdrawal.status.value,
                "amount": str(amount),
                "chain": chain.value,
                "to_address": to_address,
                "created_at": datetime.utcnow().isoformat()
            }
        )
        
        # Track daily volume
        amount_usd = float(amount) * 1.0  # Should get actual price
        await redis_manager.track_user_volume(str(user_id), amount_usd, "withdrawal")
        
        # Create audit log
        await self._create_audit_log(
            AuditAction.WITHDRAWAL_REQUESTED,
            withdrawal_id=withdrawal.id,
            wallet_id=wallet_id,
            user_id=user_id,
            ip_address=ip_address,
            new_value={
                "request_id": request_id,
                "amount": str(amount),
                "to_address": to_address,
                "chain": chain.value
            }
        )
        
        logger.info(f"Created withdrawal request {request_id} for {amount} {asset_symbol}")
        return withdrawal
    
    async def get_withdrawal(self, withdrawal_id: UUID) -> Optional[Withdrawal]:
        """Get withdrawal by ID."""
        result = await self.db.execute(
            select(Withdrawal)
            .options(selectinload(Withdrawal.approvals))
            .where(Withdrawal.id == withdrawal_id)
        )
        return result.scalar_one_or_none()
    
    async def get_withdrawal_by_request_id(self, request_id: str) -> Optional[Withdrawal]:
        """Get withdrawal by request ID."""
        result = await self.db.execute(
            select(Withdrawal)
            .options(selectinload(Withdrawal.approvals))
            .where(Withdrawal.request_id == request_id)
        )
        return result.scalar_one_or_none()
    
    async def list_withdrawals(
        self,
        user_id: UUID = None,
        wallet_id: UUID = None,
        status: WithdrawalStatus = None,
        chain: ChainType = None,
        from_date: datetime = None,
        to_date: datetime = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[Withdrawal], int]:
        """List withdrawals with filters."""
        query = select(Withdrawal).options(selectinload(Withdrawal.approvals))
        
        conditions = []
        if user_id:
            conditions.append(Withdrawal.user_id == user_id)
        if wallet_id:
            conditions.append(Withdrawal.wallet_id == wallet_id)
        if status:
            conditions.append(Withdrawal.status == status)
        if chain:
            conditions.append(Withdrawal.chain == chain)
        if from_date:
            conditions.append(Withdrawal.created_at >= from_date)
        if to_date:
            conditions.append(Withdrawal.created_at <= to_date)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()
        
        # Results
        query = query.order_by(Withdrawal.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        withdrawals = result.scalars().all()
        
        return list(withdrawals), total
    
    # ============================================================
    # Approval Management
    # ============================================================
    
    async def approve_withdrawal(
        self,
        withdrawal_id: UUID,
        approver_id: UUID,
        approver_email: str = None,
        comment: str = None
    ) -> Withdrawal:
        """Approve a withdrawal request."""
        withdrawal = await self.get_withdrawal(withdrawal_id)
        if not withdrawal:
            raise ValueError(f"Withdrawal {withdrawal_id} not found")
        
        if withdrawal.status != WithdrawalStatus.PENDING_APPROVAL:
            raise ValueError(f"Withdrawal is not pending approval")
        
        # Check if already approved by this user
        existing_approval = next(
            (a for a in withdrawal.approvals if a.approver_id == approver_id),
            None
        )
        if existing_approval:
            raise ValueError("Already approved by this user")
        
        # Add approval
        approval = WithdrawalApproval(
            id=uuid4(),
            withdrawal_id=withdrawal_id,
            approver_id=approver_id,
            approver_email=approver_email,
            approved=True,
            comment=comment
        )
        self.db.add(approval)
        
        withdrawal.current_approvals += 1
        
        # Check if fully approved
        if withdrawal.current_approvals >= withdrawal.required_approvals:
            withdrawal.status = WithdrawalStatus.APPROVED
            withdrawal.approved_at = datetime.utcnow()
        
        withdrawal.updated_at = datetime.utcnow()
        await self.db.flush()
        
        # Update Redis
        await redis_manager.update_withdrawal_status(
            str(withdrawal_id),
            withdrawal.status.value
        )
        
        # Audit log
        await self._create_audit_log(
            AuditAction.WITHDRAWAL_APPROVED,
            withdrawal_id=withdrawal_id,
            user_id=approver_id,
            new_value={
                "approver": str(approver_id),
                "current_approvals": withdrawal.current_approvals,
                "required_approvals": withdrawal.required_approvals
            }
        )
        
        logger.info(
            f"Withdrawal {withdrawal.request_id} approved by {approver_id} "
            f"({withdrawal.current_approvals}/{withdrawal.required_approvals})"
        )
        return withdrawal
    
    async def reject_withdrawal(
        self,
        withdrawal_id: UUID,
        rejector_id: UUID,
        reason: str
    ) -> Withdrawal:
        """Reject a withdrawal request."""
        withdrawal = await self.get_withdrawal(withdrawal_id)
        if not withdrawal:
            raise ValueError(f"Withdrawal {withdrawal_id} not found")
        
        if withdrawal.status not in [WithdrawalStatus.PENDING_APPROVAL, WithdrawalStatus.APPROVED]:
            raise ValueError(f"Withdrawal cannot be rejected")
        
        withdrawal.status = WithdrawalStatus.REJECTED
        withdrawal.rejection_reason = reason
        withdrawal.updated_at = datetime.utcnow()
        
        # Add rejection as an approval record
        approval = WithdrawalApproval(
            id=uuid4(),
            withdrawal_id=withdrawal_id,
            approver_id=rejector_id,
            approved=False,
            comment=reason
        )
        self.db.add(approval)
        
        await self.db.flush()
        
        # Update Redis
        await redis_manager.update_withdrawal_status(
            str(withdrawal_id),
            WithdrawalStatus.REJECTED.value
        )
        
        # Audit log
        await self._create_audit_log(
            AuditAction.WITHDRAWAL_REJECTED,
            withdrawal_id=withdrawal_id,
            user_id=rejector_id,
            new_value={"reason": reason}
        )
        
        logger.info(f"Withdrawal {withdrawal.request_id} rejected: {reason}")
        return withdrawal
    
    async def cancel_withdrawal(
        self,
        withdrawal_id: UUID,
        user_id: UUID,
        reason: str = None
    ) -> Withdrawal:
        """Cancel a withdrawal request."""
        withdrawal = await self.get_withdrawal(withdrawal_id)
        if not withdrawal:
            raise ValueError(f"Withdrawal {withdrawal_id} not found")
        
        # Only requester can cancel, and only if not yet processing
        if withdrawal.user_id != user_id:
            raise ValueError("Only requester can cancel withdrawal")
        
        if withdrawal.status not in [
            WithdrawalStatus.PENDING_APPROVAL,
            WithdrawalStatus.APPROVED
        ]:
            raise ValueError("Withdrawal cannot be cancelled")
        
        withdrawal.status = WithdrawalStatus.CANCELLED
        withdrawal.rejection_reason = reason or "Cancelled by user"
        withdrawal.updated_at = datetime.utcnow()
        
        await self.db.flush()
        
        logger.info(f"Withdrawal {withdrawal.request_id} cancelled by user")
        return withdrawal
    
    # ============================================================
    # Withdrawal Processing
    # ============================================================
    
    async def process_approved_withdrawals(self) -> int:
        """Process all approved withdrawals."""
        result = await self.db.execute(
            select(Withdrawal)
            .where(Withdrawal.status == WithdrawalStatus.APPROVED)
            .order_by(Withdrawal.approved_at)
            .limit(100)
        )
        withdrawals = result.scalars().all()
        
        processed = 0
        for withdrawal in withdrawals:
            try:
                await self._process_withdrawal(withdrawal)
                processed += 1
            except Exception as e:
                logger.error(f"Failed to process withdrawal {withdrawal.request_id}: {e}")
                withdrawal.status = WithdrawalStatus.FAILED
                withdrawal.rejection_reason = str(e)
                await self.db.flush()
        
        return processed
    
    async def _process_withdrawal(self, withdrawal: Withdrawal):
        """Process a single withdrawal."""
        from services.transaction_service import TransactionService
        from services.wallet_service import WalletService
        
        # Update status
        withdrawal.status = WithdrawalStatus.PROCESSING
        await self.db.flush()
        
        # Get source address
        wallet_service = WalletService(self.db)
        wallet = await wallet_service.get_wallet(withdrawal.wallet_id)
        
        if not wallet:
            raise ValueError("Wallet not found")
        
        # Get available address with sufficient balance
        # For now, use the first active address
        addresses = await wallet_service.list_addresses(
            wallet_id=withdrawal.wallet_id,
            chain=withdrawal.chain
        )
        
        if not addresses[0]:
            raise ValueError("No addresses available")
        
        from_address = addresses[0][0].address
        withdrawal.from_address = from_address
        
        # Create transaction
        tx_service = TransactionService(self.db)
        transaction = await tx_service.create_transaction(
            wallet_id=withdrawal.wallet_id,
            transaction_type=TransactionType.WITHDRAWAL,
            chain=withdrawal.chain,
            to_address=withdrawal.to_address,
            asset_symbol=withdrawal.asset_symbol,
            amount=withdrawal.amount,
            from_address=from_address,
            asset_address=withdrawal.asset_address,
            memo=withdrawal.memo,
            withdrawal_id=withdrawal.id
        )
        
        withdrawal.transaction_id = transaction.id
        withdrawal.status = WithdrawalStatus.SUBMITTED
        withdrawal.submitted_at = datetime.utcnow()
        
        await self.db.flush()
        
        logger.info(f"Withdrawal {withdrawal.request_id} submitted as transaction {transaction.internal_id}")
    
    # ============================================================
    # Validation & Risk
    # ============================================================
    
    async def _validate_withdrawal(
        self,
        user_id: UUID,
        wallet_id: UUID,
        chain: ChainType,
        to_address: str,
        asset_symbol: str,
        amount: Decimal
    ):
        """Validate withdrawal request."""
        # Check amount limits
        amount_usd = float(amount) * 1.0  # Should get actual price
        
        if amount_usd > settings.WITHDRAWAL_SINGLE_LIMIT_USD:
            raise ValueError(
                f"Amount exceeds single withdrawal limit of ${settings.WITHDRAWAL_SINGLE_LIMIT_USD}"
            )
        
        # Check daily limit
        daily_volume = await redis_manager.get_user_daily_volume(str(user_id), "withdrawal")
        if daily_volume + amount_usd > settings.WITHDRAWAL_DAILY_LIMIT_USD:
            raise ValueError(
                f"Amount would exceed daily withdrawal limit of ${settings.WITHDRAWAL_DAILY_LIMIT_USD}"
            )
        
        # Check cooldown
        allowed, _ = await redis_manager.check_rate_limit(
            f"withdrawal:{user_id}",
            settings.RATE_LIMIT_WITHDRAWALS,
            settings.RATE_LIMIT_WITHDRAWAL_WINDOW
        )
        if not allowed:
            raise ValueError("Withdrawal rate limit exceeded")
        
        # Validate address format
        if not self._validate_address_format(chain, to_address):
            raise ValueError(f"Invalid {chain.value} address format")
        
        # Check wallet balance
        result = await self.db.execute(
            select(WalletBalance).where(and_(
                WalletBalance.wallet_id == wallet_id,
                WalletBalance.chain == chain,
                WalletBalance.asset_symbol == asset_symbol
            ))
        )
        balance = result.scalar_one_or_none()
        
        if not balance or balance.available_balance < amount:
            raise ValueError("Insufficient balance")
    
    async def _is_address_whitelisted(
        self,
        user_id: UUID,
        chain: ChainType,
        address: str
    ) -> bool:
        """Check if address is whitelisted."""
        # Check cache first
        cached = await redis_manager.is_address_whitelisted(str(user_id), chain.value, address)
        if cached is not None:
            return cached
        
        # Check database
        result = await self.db.execute(
            select(WhitelistedAddress).where(and_(
                WhitelistedAddress.address == address,
                WhitelistedAddress.chain == chain,
                or_(
                    WhitelistedAddress.user_id == user_id,
                    WhitelistedAddress.user_id.is_(None)  # Global whitelist
                ),
                WhitelistedAddress.is_active == True,
                WhitelistedAddress.is_verified == True,
                or_(
                    WhitelistedAddress.cooling_period_end.is_(None),
                    WhitelistedAddress.cooling_period_end <= datetime.utcnow()
                )
            ))
        )
        whitelisted = result.scalar_one_or_none()
        
        return whitelisted is not None
    
    async def _get_required_approvals(
        self,
        user_id: UUID,
        wallet_id: UUID,
        amount: Decimal,
        is_whitelisted: bool
    ) -> int:
        """Determine required approvals for withdrawal."""
        if not settings.WITHDRAWAL_APPROVAL_REQUIRED:
            return 0
        
        amount_usd = float(amount) * 1.0  # Should get actual price
        
        # Large withdrawals need more approvals
        if amount_usd >= settings.LARGE_WITHDRAWAL_THRESHOLD_USD:
            return settings.LARGE_WITHDRAWAL_APPROVALS
        
        # Check policy
        result = await self.db.execute(
            select(Policy).where(and_(
                Policy.policy_type == PolicyType.APPROVAL_THRESHOLD,
                Policy.status == PolicyStatus.ACTIVE,
                or_(
                    Policy.wallet_id == wallet_id,
                    Policy.wallet_id.is_(None)
                )
            )).order_by(Policy.priority.desc())
        )
        policy = result.scalar_one_or_none()
        
        if policy:
            rules = policy.rules
            threshold = rules.get("approval_threshold_usd", 0)
            if amount_usd >= threshold:
                return rules.get("required_approvals", 1)
        
        # Whitelisted addresses may need fewer approvals
        if is_whitelisted:
            return 0
        
        return 1
    
    async def _assess_risk(
        self,
        user_id: UUID,
        to_address: str,
        amount: Decimal,
        chain: ChainType
    ) -> Tuple[float, List[str]]:
        """Assess withdrawal risk."""
        risk_score = 0.0
        risk_flags = []
        
        amount_usd = float(amount) * 1.0
        
        # Large amount risk
        if amount_usd > settings.LARGE_WITHDRAWAL_THRESHOLD_USD:
            risk_score += 20
            risk_flags.append("large_amount")
        
        # New address risk
        is_whitelisted = await self._is_address_whitelisted(user_id, chain, to_address)
        if not is_whitelisted:
            risk_score += 30
            risk_flags.append("new_address")
        
        # High daily volume
        daily_volume = await redis_manager.get_user_daily_volume(str(user_id), "withdrawal")
        if daily_volume > settings.WITHDRAWAL_DAILY_LIMIT_USD * 0.5:
            risk_score += 15
            risk_flags.append("high_daily_volume")
        
        # Check for suspicious patterns (simplified)
        allowed, remaining = await redis_manager.check_rate_limit(
            f"withdrawal_pattern:{user_id}",
            5,  # Max 5 withdrawals in 1 hour
            3600
        )
        if remaining < 2:
            risk_score += 25
            risk_flags.append("rapid_withdrawals")
        
        return min(risk_score, 100), risk_flags
    
    def _validate_address_format(self, chain: ChainType, address: str) -> bool:
        """Validate address format for chain."""
        from utils import address_utils
        
        if chain == ChainType.ETHEREUM:
            return address_utils.is_valid_ethereum_address(address)
        elif chain == ChainType.BITCOIN:
            return address_utils.is_valid_bitcoin_address(address)
        elif chain == ChainType.SOLANA:
            return address_utils.is_valid_solana_address(address)
        elif chain in [ChainType.POLYGON, ChainType.ARBITRUM, ChainType.OPTIMISM, ChainType.BNB]:
            return address_utils.is_valid_ethereum_address(address)
        
        return True  # Default to valid for unsupported chains
    
    async def _create_audit_log(
        self,
        action: AuditAction,
        withdrawal_id: UUID = None,
        wallet_id: UUID = None,
        user_id: UUID = None,
        ip_address: str = None,
        old_value: Dict = None,
        new_value: Dict = None
    ):
        """Create audit log entry."""
        log = WalletAuditLog(
            id=uuid4(),
            action=action,
            withdrawal_id=withdrawal_id,
            wallet_id=wallet_id,
            user_id=user_id,
            ip_address=ip_address,
            old_value=old_value,
            new_value=new_value,
            metadata={}
        )
        self.db.add(log)

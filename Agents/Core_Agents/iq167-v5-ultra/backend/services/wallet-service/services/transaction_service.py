"""
IQ-167 V5.0 ULTRA - Transaction Service
Transaction creation, monitoring, and management.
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
    Transaction, TransactionType, TransactionStatus, ChainType,
    Wallet, Address, WalletBalance,
    WalletAuditLog, AuditAction
)
from redis_client import redis_manager
from utils import key_generator, chain_client_factory

logger = logging.getLogger(__name__)


class TransactionService:
    """Transaction management service."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Transaction Creation
    # ============================================================
    
    async def create_transaction(
        self,
        wallet_id: UUID,
        transaction_type: TransactionType,
        chain: ChainType,
        to_address: str,
        asset_symbol: str,
        amount: Decimal,
        from_address: str = None,
        asset_address: str = None,
        memo: str = None,
        metadata: Dict[str, Any] = None,
        withdrawal_id: UUID = None
    ) -> Transaction:
        """Create a new transaction."""
        # Generate internal ID
        internal_id = key_generator.generate_internal_id()
        
        # Get gas/fee estimate
        client = chain_client_factory.get_client(chain.value)
        fee_estimate = await client.estimate_fee({
            "from": from_address,
            "to": to_address,
            "value": str(amount)
        })
        
        transaction = Transaction(
            id=uuid4(),
            internal_id=internal_id,
            wallet_id=wallet_id,
            withdrawal_id=withdrawal_id,
            transaction_type=transaction_type,
            status=TransactionStatus.PENDING,
            chain=chain,
            from_address=from_address,
            to_address=to_address,
            asset_symbol=asset_symbol,
            asset_address=asset_address,
            amount=amount,
            fee_amount=Decimal(str(fee_estimate.get("estimated_cost_eth", 0))) if "estimated_cost_eth" in fee_estimate else None,
            fee_asset=self._get_native_asset(chain),
            gas_limit=fee_estimate.get("gas_limit"),
            gas_price=Decimal(str(fee_estimate.get("gas_price_wei", 0))) if "gas_price_wei" in fee_estimate else None,
            required_confirmations=settings.CONFIRMATION_REQUIREMENTS.get(chain.value, 12),
            memo=memo,
            metadata=metadata or {}
        )
        
        self.db.add(transaction)
        await self.db.flush()
        
        # Track in Redis
        await redis_manager.track_pending_transaction(
            str(transaction.id),
            {
                "internal_id": internal_id,
                "chain": chain.value,
                "type": transaction_type.value,
                "status": TransactionStatus.PENDING.value,
                "amount": str(amount),
                "to_address": to_address,
                "created_at": datetime.utcnow().isoformat()
            }
        )
        
        logger.info(f"Created transaction {internal_id} ({transaction_type.value})")
        return transaction
    
    async def get_transaction(self, transaction_id: UUID) -> Optional[Transaction]:
        """Get transaction by ID."""
        result = await self.db.execute(
            select(Transaction).where(Transaction.id == transaction_id)
        )
        return result.scalar_one_or_none()
    
    async def get_transaction_by_internal_id(self, internal_id: str) -> Optional[Transaction]:
        """Get transaction by internal ID."""
        result = await self.db.execute(
            select(Transaction).where(Transaction.internal_id == internal_id)
        )
        return result.scalar_one_or_none()
    
    async def get_transaction_by_hash(self, tx_hash: str) -> Optional[Transaction]:
        """Get transaction by blockchain hash."""
        result = await self.db.execute(
            select(Transaction).where(Transaction.tx_hash == tx_hash)
        )
        return result.scalar_one_or_none()
    
    async def list_transactions(
        self,
        wallet_id: UUID = None,
        chain: ChainType = None,
        transaction_type: TransactionType = None,
        status: TransactionStatus = None,
        from_date: datetime = None,
        to_date: datetime = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[Transaction], int]:
        """List transactions with filters."""
        query = select(Transaction)
        
        conditions = []
        if wallet_id:
            conditions.append(Transaction.wallet_id == wallet_id)
        if chain:
            conditions.append(Transaction.chain == chain)
        if transaction_type:
            conditions.append(Transaction.transaction_type == transaction_type)
        if status:
            conditions.append(Transaction.status == status)
        if from_date:
            conditions.append(Transaction.created_at >= from_date)
        if to_date:
            conditions.append(Transaction.created_at <= to_date)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()
        
        # Results
        query = query.order_by(Transaction.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        transactions = result.scalars().all()
        
        return list(transactions), total
    
    # ============================================================
    # Transaction Submission
    # ============================================================
    
    async def submit_transaction(
        self,
        transaction_id: UUID,
        signed_transaction: str
    ) -> Transaction:
        """Submit signed transaction to blockchain."""
        transaction = await self.get_transaction(transaction_id)
        if not transaction:
            raise ValueError(f"Transaction {transaction_id} not found")
        
        if transaction.status != TransactionStatus.PENDING:
            raise ValueError(f"Transaction {transaction_id} is not pending")
        
        # Broadcast to blockchain
        client = chain_client_factory.get_client(transaction.chain.value)
        
        try:
            tx_hash = await client.broadcast_transaction(signed_transaction)
            
            transaction.tx_hash = tx_hash
            transaction.signed_transaction = signed_transaction
            transaction.status = TransactionStatus.CONFIRMING
            transaction.submitted_at = datetime.utcnow()
            
            await self.db.flush()
            
            # Update cache
            await redis_manager.cache_tx_hash(transaction.internal_id, tx_hash)
            await redis_manager.update_withdrawal_status(
                str(transaction.id),
                TransactionStatus.CONFIRMING.value
            )
            
            logger.info(f"Submitted transaction {transaction.internal_id} with hash {tx_hash}")
            
        except Exception as e:
            transaction.status = TransactionStatus.FAILED
            transaction.error_message = str(e)
            await self.db.flush()
            
            logger.error(f"Failed to submit transaction {transaction.internal_id}: {e}")
            raise
        
        return transaction
    
    # ============================================================
    # Transaction Monitoring
    # ============================================================
    
    async def update_transaction_status(
        self,
        transaction_id: UUID
    ) -> Transaction:
        """Update transaction status from blockchain."""
        transaction = await self.get_transaction(transaction_id)
        if not transaction or not transaction.tx_hash:
            return transaction
        
        client = chain_client_factory.get_client(transaction.chain.value)
        
        try:
            status, confirmations = await client.get_transaction_status(transaction.tx_hash)
            
            old_status = transaction.status
            transaction.confirmations = confirmations
            
            if status == "confirmed":
                transaction.status = TransactionStatus.CONFIRMED
                transaction.confirmed_at = datetime.utcnow()
                
                # Remove from pending tracking
                await redis_manager.remove_pending_transaction(
                    str(transaction.id),
                    transaction.chain.value
                )
                
            elif status == "failed":
                transaction.status = TransactionStatus.FAILED
                
                # Get error details if available
                tx_details = await client.get_transaction(transaction.tx_hash)
                if tx_details and tx_details.get("receipt"):
                    transaction.error_message = "Transaction reverted"
                
            elif status == "confirming":
                transaction.status = TransactionStatus.CONFIRMING
            
            transaction.updated_at = datetime.utcnow()
            await self.db.flush()
            
            if old_status != transaction.status:
                logger.info(
                    f"Transaction {transaction.internal_id} status: "
                    f"{old_status.value} -> {transaction.status.value} "
                    f"({confirmations} confirmations)"
                )
            
        except Exception as e:
            logger.error(f"Failed to update transaction status: {e}")
        
        return transaction
    
    async def monitor_pending_transactions(self, chain: ChainType = None) -> int:
        """Monitor all pending transactions."""
        # Get pending transactions from Redis
        chains_to_check = [chain.value] if chain else settings.SUPPORTED_CHAINS
        updated_count = 0
        
        for chain_name in chains_to_check:
            try:
                chain_enum = ChainType(chain_name)
                pending_ids = await redis_manager.get_all_pending_transactions(chain_name)
                
                for tx_id in pending_ids:
                    try:
                        tx = await self.get_transaction(UUID(tx_id))
                        if tx:
                            await self.update_transaction_status(tx.id)
                            updated_count += 1
                    except Exception as e:
                        logger.error(f"Error updating transaction {tx_id}: {e}")
                        
            except Exception as e:
                logger.error(f"Error monitoring {chain_name} transactions: {e}")
        
        return updated_count
    
    # ============================================================
    # Transaction Fees
    # ============================================================
    
    async def estimate_transaction_fee(
        self,
        chain: ChainType,
        from_address: str,
        to_address: str,
        amount: Decimal,
        asset_address: str = None
    ) -> Dict[str, Any]:
        """Estimate transaction fee."""
        client = chain_client_factory.get_client(chain.value)
        
        tx_params = {
            "from": from_address,
            "to": to_address,
            "value": str(amount)
        }
        
        if asset_address:
            # Token transfer
            tx_params["data"] = "0x"  # Placeholder for transfer data
            tx_params["to"] = asset_address
        
        fee_estimate = await client.estimate_fee(tx_params)
        
        return {
            "chain": chain.value,
            "fee_asset": self._get_native_asset(chain),
            **fee_estimate
        }
    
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

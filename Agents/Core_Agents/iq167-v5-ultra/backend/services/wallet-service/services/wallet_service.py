"""
IQ-167 V5.0 ULTRA - Wallet Service
Core wallet management logic.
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
    Wallet, WalletType, WalletStatus, WalletSigner,
    Address, AddressType, AddressStatus, ChainType,
    WalletBalance, Transaction, TransactionType, TransactionStatus,
    Withdrawal, WithdrawalStatus, WithdrawalApproval,
    WhitelistedAddress, Policy, PolicyType, PolicyStatus,
    WalletAuditLog, AuditAction, CustodyAccount, CustodyProvider as CustodyProviderEnum
)
from redis_client import redis_manager
from utils import encryption_manager, key_generator, address_utils, chain_client_factory
from providers import custody_provider_factory

logger = logging.getLogger(__name__)


class WalletService:
    """Core wallet management service."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Wallet Management
    # ============================================================
    
    async def create_wallet(
        self,
        name: str,
        wallet_type: WalletType = WalletType.HOT,
        custody_provider: CustodyProviderEnum = CustodyProviderEnum.INTERNAL,
        supported_chains: List[str] = None,
        is_multisig: bool = False,
        required_signatures: int = 1,
        total_signers: int = 1,
        metadata: Dict[str, Any] = None,
        created_by: UUID = None
    ) -> Wallet:
        """Create a new wallet."""
        # Create in custody provider if external
        custody_vault_id = None
        custody_account_id = None
        
        if custody_provider != CustodyProviderEnum.INTERNAL:
            provider = custody_provider_factory.get_provider(custody_provider.value)
            result = await provider.create_vault(name)
            custody_vault_id = result.get("vault_id")
            custody_account_id = result.get("account_id")
        
        wallet = Wallet(
            id=uuid4(),
            name=name,
            wallet_type=wallet_type,
            status=WalletStatus.ACTIVE,
            custody_provider=custody_provider,
            custody_vault_id=custody_vault_id,
            custody_account_id=custody_account_id,
            is_multisig=is_multisig,
            required_signatures=required_signatures,
            total_signers=total_signers,
            supported_chains=supported_chains or settings.SUPPORTED_CHAINS,
            metadata=metadata or {}
        )
        
        self.db.add(wallet)
        await self.db.flush()
        
        # Create audit log
        await self._create_audit_log(
            AuditAction.WALLET_CREATED,
            wallet_id=wallet.id,
            user_id=created_by,
            new_value={
                "name": name,
                "type": wallet_type.value,
                "custody_provider": custody_provider.value
            }
        )
        
        logger.info(f"Created wallet {wallet.id} ({name})")
        return wallet
    
    async def get_wallet(self, wallet_id: UUID) -> Optional[Wallet]:
        """Get wallet by ID."""
        result = await self.db.execute(
            select(Wallet)
            .options(selectinload(Wallet.balances))
            .options(selectinload(Wallet.signers))
            .where(Wallet.id == wallet_id)
        )
        return result.scalar_one_or_none()
    
    async def list_wallets(
        self,
        wallet_type: WalletType = None,
        status: WalletStatus = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[Wallet], int]:
        """List wallets with filters."""
        query = select(Wallet).options(selectinload(Wallet.balances))
        
        if wallet_type:
            query = query.where(Wallet.wallet_type == wallet_type)
        if status:
            query = query.where(Wallet.status == status)
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()
        
        # Get paginated results
        query = query.order_by(Wallet.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        wallets = result.scalars().all()
        
        return list(wallets), total
    
    async def update_wallet(
        self,
        wallet_id: UUID,
        updates: Dict[str, Any],
        updated_by: UUID = None
    ) -> Optional[Wallet]:
        """Update wallet details."""
        wallet = await self.get_wallet(wallet_id)
        if not wallet:
            return None
        
        old_values = {}
        for key, value in updates.items():
            if hasattr(wallet, key):
                old_values[key] = getattr(wallet, key)
                setattr(wallet, key, value)
        
        wallet.updated_at = datetime.utcnow()
        await self.db.flush()
        
        # Audit log
        await self._create_audit_log(
            AuditAction.WALLET_UPDATED,
            wallet_id=wallet_id,
            user_id=updated_by,
            old_value=old_values,
            new_value=updates
        )
        
        return wallet
    
    # ============================================================
    # Address Management
    # ============================================================
    
    async def generate_address(
        self,
        wallet_id: UUID,
        chain: ChainType,
        address_type: AddressType = AddressType.DEPOSIT,
        user_id: UUID = None,
        label: str = None,
        created_by: UUID = None
    ) -> Address:
        """Generate a new blockchain address."""
        wallet = await self.get_wallet(wallet_id)
        if not wallet:
            raise ValueError(f"Wallet {wallet_id} not found")
        
        if chain.value not in wallet.supported_chains:
            raise ValueError(f"Chain {chain.value} not supported by wallet")
        
        # Generate address based on custody provider
        address_str = None
        derivation_path = None
        derivation_index = None
        
        if wallet.custody_provider != CustodyProviderEnum.INTERNAL:
            # Use external custody provider
            provider = custody_provider_factory.get_provider(wallet.custody_provider.value)
            result = await provider.create_address(
                wallet.custody_vault_id,
                self._chain_to_asset_id(chain)
            )
            address_str = result.get("address")
        else:
            # Internal address generation
            # Get next derivation index
            max_index = await self.db.execute(
                select(func.max(Address.derivation_index))
                .where(and_(
                    Address.wallet_id == wallet_id,
                    Address.chain == chain
                ))
            )
            current_max = max_index.scalar() or -1
            derivation_index = current_max + 1
            
            # Standard BIP-44 paths
            coin_type = self._get_coin_type(chain)
            derivation_path = f"m/44'/{coin_type}'/0'/0/{derivation_index}"
            
            # Generate address (simplified - production would use proper key derivation)
            address_str = f"{chain.value}_{wallet_id}_{derivation_index}"  # Placeholder
        
        # Create address record
        address = Address(
            id=uuid4(),
            wallet_id=wallet_id,
            address=address_str,
            chain=chain,
            address_type=address_type,
            status=AddressStatus.ACTIVE,
            derivation_path=derivation_path,
            derivation_index=derivation_index,
            user_id=user_id,
            label=label,
            metadata={}
        )
        
        self.db.add(address)
        await self.db.flush()
        
        # Cache address
        await redis_manager.cache_address_info(
            address_str,
            {
                "wallet_id": str(wallet_id),
                "chain": chain.value,
                "type": address_type.value,
                "user_id": str(user_id) if user_id else None
            }
        )
        
        # Audit log
        await self._create_audit_log(
            AuditAction.ADDRESS_GENERATED,
            wallet_id=wallet_id,
            address_id=address.id,
            user_id=created_by,
            new_value={
                "address": address_str,
                "chain": chain.value,
                "type": address_type.value
            }
        )
        
        logger.info(f"Generated address {address_str} for wallet {wallet_id}")
        return address
    
    async def get_address(self, address_str: str) -> Optional[Address]:
        """Get address by address string."""
        result = await self.db.execute(
            select(Address)
            .options(selectinload(Address.wallet))
            .where(Address.address == address_str)
        )
        return result.scalar_one_or_none()
    
    async def list_addresses(
        self,
        wallet_id: UUID = None,
        chain: ChainType = None,
        user_id: UUID = None,
        status: AddressStatus = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[Address], int]:
        """List addresses with filters."""
        query = select(Address)
        
        conditions = []
        if wallet_id:
            conditions.append(Address.wallet_id == wallet_id)
        if chain:
            conditions.append(Address.chain == chain)
        if user_id:
            conditions.append(Address.user_id == user_id)
        if status:
            conditions.append(Address.status == status)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()
        
        # Results
        query = query.order_by(Address.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        addresses = result.scalars().all()
        
        return list(addresses), total
    
    # ============================================================
    # Balance Management
    # ============================================================
    
    async def get_balance(
        self,
        wallet_id: UUID,
        chain: ChainType,
        asset_symbol: str
    ) -> Optional[WalletBalance]:
        """Get wallet balance for specific asset."""
        result = await self.db.execute(
            select(WalletBalance).where(and_(
                WalletBalance.wallet_id == wallet_id,
                WalletBalance.chain == chain,
                WalletBalance.asset_symbol == asset_symbol
            ))
        )
        return result.scalar_one_or_none()
    
    async def update_balance(
        self,
        wallet_id: UUID,
        chain: ChainType,
        asset_symbol: str,
        total: Decimal,
        available: Decimal = None,
        locked: Decimal = None,
        pending: Decimal = None,
        price_usd: float = None
    ) -> WalletBalance:
        """Update or create wallet balance."""
        balance = await self.get_balance(wallet_id, chain, asset_symbol)
        
        if not balance:
            balance = WalletBalance(
                id=uuid4(),
                wallet_id=wallet_id,
                chain=chain,
                asset_symbol=asset_symbol
            )
            self.db.add(balance)
        
        balance.total_balance = total
        if available is not None:
            balance.available_balance = available
        else:
            balance.available_balance = total - (locked or Decimal(0)) - (pending or Decimal(0))
        if locked is not None:
            balance.locked_balance = locked
        if pending is not None:
            balance.pending_balance = pending
        if price_usd is not None:
            balance.last_price_usd = price_usd
            balance.balance_usd = float(total) * price_usd
        
        balance.updated_at = datetime.utcnow()
        await self.db.flush()
        
        # Update cache
        await redis_manager.cache_balance(
            str(wallet_id),
            chain.value,
            asset_symbol,
            {
                "total": str(total),
                "available": str(balance.available_balance),
                "locked": str(balance.locked_balance),
                "pending": str(balance.pending_balance),
                "usd": balance.balance_usd
            }
        )
        
        return balance
    
    async def sync_balance_from_chain(
        self,
        wallet_id: UUID,
        chain: ChainType,
        asset_symbol: str,
        asset_address: str = None
    ) -> WalletBalance:
        """Sync balance from blockchain."""
        wallet = await self.get_wallet(wallet_id)
        if not wallet:
            raise ValueError(f"Wallet {wallet_id} not found")
        
        # Get addresses for this wallet and chain
        result = await self.db.execute(
            select(Address).where(and_(
                Address.wallet_id == wallet_id,
                Address.chain == chain,
                Address.status == AddressStatus.ACTIVE
            ))
        )
        addresses = result.scalars().all()
        
        if not addresses:
            return await self.update_balance(wallet_id, chain, asset_symbol, Decimal(0))
        
        # Get balance from blockchain
        client = chain_client_factory.get_client(chain.value)
        total_balance = Decimal(0)
        
        for addr in addresses:
            try:
                balance = await client.get_balance(addr.address, asset_address)
                total_balance += balance
            except Exception as e:
                logger.error(f"Failed to get balance for {addr.address}: {e}")
        
        return await self.update_balance(wallet_id, chain, asset_symbol, total_balance)
    
    async def get_total_balance_usd(self, wallet_id: UUID = None) -> float:
        """Get total balance in USD across all wallets or specific wallet."""
        query = select(func.sum(WalletBalance.balance_usd))
        if wallet_id:
            query = query.where(WalletBalance.wallet_id == wallet_id)
        
        result = await self.db.execute(query)
        total = result.scalar() or 0
        return float(total)
    
    # ============================================================
    # Signer Management
    # ============================================================
    
    async def add_signer(
        self,
        wallet_id: UUID,
        name: str,
        public_key: str,
        key_type: str = "ed25519",
        user_id: UUID = None,
        email: str = None,
        weight: int = 1
    ) -> WalletSigner:
        """Add signer to multi-sig wallet."""
        wallet = await self.get_wallet(wallet_id)
        if not wallet:
            raise ValueError(f"Wallet {wallet_id} not found")
        
        if not wallet.is_multisig:
            raise ValueError("Cannot add signers to non-multisig wallet")
        
        # Check if signer limit reached
        current_signers = len(wallet.signers)
        if current_signers >= wallet.total_signers:
            raise ValueError(f"Maximum signers ({wallet.total_signers}) reached")
        
        signer = WalletSigner(
            id=uuid4(),
            wallet_id=wallet_id,
            user_id=user_id,
            name=name,
            email=email,
            public_key=public_key,
            key_type=key_type,
            weight=weight,
            is_active=True
        )
        
        self.db.add(signer)
        await self.db.flush()
        
        logger.info(f"Added signer {name} to wallet {wallet_id}")
        return signer
    
    async def remove_signer(self, wallet_id: UUID, signer_id: UUID) -> bool:
        """Remove signer from wallet."""
        result = await self.db.execute(
            select(WalletSigner).where(and_(
                WalletSigner.wallet_id == wallet_id,
                WalletSigner.id == signer_id
            ))
        )
        signer = result.scalar_one_or_none()
        
        if not signer:
            return False
        
        signer.is_active = False
        await self.db.flush()
        return True
    
    # ============================================================
    # Helper Methods
    # ============================================================
    
    def _chain_to_asset_id(self, chain: ChainType) -> str:
        """Convert chain type to custody provider asset ID."""
        mapping = {
            ChainType.SOLANA: "SOL",
            ChainType.ETHEREUM: "ETH",
            ChainType.BITCOIN: "BTC",
            ChainType.POLYGON: "MATIC",
            ChainType.ARBITRUM: "ETH-ARBITRUM",
            ChainType.OPTIMISM: "ETH-OPTIMISM",
            ChainType.BNB: "BNB",
        }
        return mapping.get(chain, chain.value.upper())
    
    def _get_coin_type(self, chain: ChainType) -> int:
        """Get BIP-44 coin type for chain."""
        coin_types = {
            ChainType.BITCOIN: 0,
            ChainType.ETHEREUM: 60,
            ChainType.SOLANA: 501,
            ChainType.POLYGON: 60,
            ChainType.ARBITRUM: 60,
            ChainType.OPTIMISM: 60,
            ChainType.BNB: 714,
        }
        return coin_types.get(chain, 60)
    
    async def _create_audit_log(
        self,
        action: AuditAction,
        wallet_id: UUID = None,
        transaction_id: UUID = None,
        withdrawal_id: UUID = None,
        address_id: UUID = None,
        user_id: UUID = None,
        user_email: str = None,
        ip_address: str = None,
        user_agent: str = None,
        old_value: Dict = None,
        new_value: Dict = None,
        metadata: Dict = None
    ):
        """Create audit log entry."""
        log = WalletAuditLog(
            id=uuid4(),
            action=action,
            wallet_id=wallet_id,
            transaction_id=transaction_id,
            withdrawal_id=withdrawal_id,
            address_id=address_id,
            user_id=user_id,
            user_email=user_email,
            ip_address=ip_address,
            user_agent=user_agent,
            old_value=old_value,
            new_value=new_value,
            metadata=metadata or {}
        )
        self.db.add(log)

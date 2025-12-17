"""
IQ-167 V5.0 ULTRA - Wallet & Custody Service Database Models
"""

import enum
from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import uuid4

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, ForeignKey,
    Text, Enum, Index, UniqueConstraint, CheckConstraint, Numeric,
    JSON, LargeBinary
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship

from database import Base


# ============================================================
# Enums
# ============================================================

class WalletType(str, enum.Enum):
    """Wallet type enumeration."""
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    CUSTODY = "custody"
    TRADING = "trading"
    RESERVE = "reserve"


class WalletStatus(str, enum.Enum):
    """Wallet status enumeration."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    LOCKED = "locked"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class ChainType(str, enum.Enum):
    """Blockchain type enumeration."""
    SOLANA = "solana"
    ETHEREUM = "ethereum"
    BITCOIN = "bitcoin"
    POLYGON = "polygon"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    BNB = "bnb"


class AddressType(str, enum.Enum):
    """Address type enumeration."""
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    INTERNAL = "internal"
    EXTERNAL = "external"
    CHANGE = "change"


class AddressStatus(str, enum.Enum):
    """Address status enumeration."""
    ACTIVE = "active"
    USED = "used"
    EXPIRED = "expired"
    BLACKLISTED = "blacklisted"


class TransactionType(str, enum.Enum):
    """Transaction type enumeration."""
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    INTERNAL_TRANSFER = "internal_transfer"
    SWEEP = "sweep"
    FEE = "fee"
    STAKING = "staking"
    UNSTAKING = "unstaking"
    SWAP = "swap"


class TransactionStatus(str, enum.Enum):
    """Transaction status enumeration."""
    PENDING = "pending"
    CONFIRMING = "confirming"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REPLACED = "replaced"


class WithdrawalStatus(str, enum.Enum):
    """Withdrawal status enumeration."""
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROCESSING = "processing"
    SUBMITTED = "submitted"
    CONFIRMING = "confirming"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SigningStatus(str, enum.Enum):
    """Signing request status enumeration."""
    PENDING = "pending"
    PARTIALLY_SIGNED = "partially_signed"
    FULLY_SIGNED = "fully_signed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class CustodyProvider(str, enum.Enum):
    """Custody provider enumeration."""
    INTERNAL = "internal"
    FIREBLOCKS = "fireblocks"
    LEDGER_VAULT = "ledger_vault"
    BITGO = "bitgo"
    ANCHORAGE = "anchorage"


class PolicyType(str, enum.Enum):
    """Policy type enumeration."""
    WITHDRAWAL_LIMIT = "withdrawal_limit"
    APPROVAL_THRESHOLD = "approval_threshold"
    WHITELIST = "whitelist"
    TIME_LOCK = "time_lock"
    VELOCITY = "velocity"
    GAS_LIMIT = "gas_limit"


class PolicyStatus(str, enum.Enum):
    """Policy status enumeration."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    PENDING = "pending"


class AuditAction(str, enum.Enum):
    """Audit action enumeration."""
    WALLET_CREATED = "wallet_created"
    WALLET_UPDATED = "wallet_updated"
    ADDRESS_GENERATED = "address_generated"
    TRANSACTION_INITIATED = "transaction_initiated"
    TRANSACTION_SIGNED = "transaction_signed"
    TRANSACTION_BROADCAST = "transaction_broadcast"
    WITHDRAWAL_REQUESTED = "withdrawal_requested"
    WITHDRAWAL_APPROVED = "withdrawal_approved"
    WITHDRAWAL_REJECTED = "withdrawal_rejected"
    POLICY_CREATED = "policy_created"
    POLICY_UPDATED = "policy_updated"
    WHITELIST_UPDATED = "whitelist_updated"
    SECURITY_EVENT = "security_event"


# ============================================================
# Models
# ============================================================

class Wallet(Base):
    """Wallet model for managing crypto wallets."""
    __tablename__ = "wallets"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    
    # Wallet type and status
    wallet_type = Column(Enum(WalletType), nullable=False, default=WalletType.HOT)
    status = Column(Enum(WalletStatus), nullable=False, default=WalletStatus.ACTIVE)
    
    # Custody configuration
    custody_provider = Column(Enum(CustodyProvider), nullable=False, default=CustodyProvider.INTERNAL)
    custody_vault_id = Column(String(100), nullable=True)  # External custody vault ID
    custody_account_id = Column(String(100), nullable=True)
    
    # Multi-signature configuration
    is_multisig = Column(Boolean, default=False)
    required_signatures = Column(Integer, default=1)
    total_signers = Column(Integer, default=1)
    
    # Chain support
    supported_chains = Column(ARRAY(String), default=[])
    
    # Metadata
    metadata = Column(JSONB, default={})
    tags = Column(ARRAY(String), default=[])
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    addresses = relationship("Address", back_populates="wallet", cascade="all, delete-orphan")
    balances = relationship("WalletBalance", back_populates="wallet", cascade="all, delete-orphan")
    signers = relationship("WalletSigner", back_populates="wallet", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_wallets_type", "wallet_type"),
        Index("idx_wallets_status", "status"),
        Index("idx_wallets_custody_provider", "custody_provider"),
    )


class WalletSigner(Base):
    """Wallet signer for multi-signature wallets."""
    __tablename__ = "wallet_signers"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False)
    
    # Signer info
    user_id = Column(UUID(as_uuid=True), nullable=True)  # Internal user
    name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=True)
    
    # Key info (encrypted)
    public_key = Column(Text, nullable=False)
    key_type = Column(String(50), nullable=False)  # ed25519, secp256k1, etc.
    
    # Status
    is_active = Column(Boolean, default=True)
    weight = Column(Integer, default=1)  # For weighted multi-sig
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    last_signed_at = Column(DateTime, nullable=True)
    
    # Relationship
    wallet = relationship("Wallet", back_populates="signers")
    
    __table_args__ = (
        UniqueConstraint("wallet_id", "public_key", name="uq_wallet_signer_pubkey"),
    )


class Address(Base):
    """Blockchain address model."""
    __tablename__ = "addresses"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False)
    
    # Address info
    address = Column(String(200), nullable=False, unique=True)
    chain = Column(Enum(ChainType), nullable=False)
    address_type = Column(Enum(AddressType), nullable=False, default=AddressType.DEPOSIT)
    status = Column(Enum(AddressStatus), nullable=False, default=AddressStatus.ACTIVE)
    
    # Derivation info
    derivation_path = Column(String(100), nullable=True)
    derivation_index = Column(Integer, nullable=True)
    
    # Associated user (for deposit addresses)
    user_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Labels and metadata
    label = Column(String(100), nullable=True)
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Relationship
    wallet = relationship("Wallet", back_populates="addresses")
    transactions = relationship("Transaction", back_populates="address")
    
    __table_args__ = (
        Index("idx_addresses_chain", "chain"),
        Index("idx_addresses_status", "status"),
        Index("idx_addresses_user", "user_id"),
        Index("idx_addresses_wallet_chain", "wallet_id", "chain"),
    )


class WalletBalance(Base):
    """Wallet balance model for tracking balances per chain/asset."""
    __tablename__ = "wallet_balances"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False)
    
    # Asset info
    chain = Column(Enum(ChainType), nullable=False)
    asset_symbol = Column(String(20), nullable=False)
    asset_address = Column(String(200), nullable=True)  # Token contract address
    
    # Balances
    total_balance = Column(Numeric(36, 18), default=0)
    available_balance = Column(Numeric(36, 18), default=0)
    locked_balance = Column(Numeric(36, 18), default=0)
    pending_balance = Column(Numeric(36, 18), default=0)
    
    # USD values
    balance_usd = Column(Float, default=0)
    last_price_usd = Column(Float, nullable=True)
    
    # Timestamps
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship
    wallet = relationship("Wallet", back_populates="balances")
    
    __table_args__ = (
        UniqueConstraint("wallet_id", "chain", "asset_symbol", name="uq_wallet_chain_asset"),
        Index("idx_balances_chain_asset", "chain", "asset_symbol"),
    )


class Transaction(Base):
    """Blockchain transaction model."""
    __tablename__ = "transactions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Transaction identification
    tx_hash = Column(String(200), nullable=True, unique=True)
    internal_id = Column(String(100), nullable=False, unique=True)
    
    # Related entities
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id"), nullable=False)
    address_id = Column(UUID(as_uuid=True), ForeignKey("addresses.id"), nullable=True)
    withdrawal_id = Column(UUID(as_uuid=True), ForeignKey("withdrawals.id"), nullable=True)
    
    # Transaction details
    transaction_type = Column(Enum(TransactionType), nullable=False)
    status = Column(Enum(TransactionStatus), nullable=False, default=TransactionStatus.PENDING)
    chain = Column(Enum(ChainType), nullable=False)
    
    # Addresses
    from_address = Column(String(200), nullable=True)
    to_address = Column(String(200), nullable=False)
    
    # Amount
    asset_symbol = Column(String(20), nullable=False)
    asset_address = Column(String(200), nullable=True)
    amount = Column(Numeric(36, 18), nullable=False)
    amount_usd = Column(Float, nullable=True)
    
    # Fees
    fee_amount = Column(Numeric(36, 18), nullable=True)
    fee_asset = Column(String(20), nullable=True)
    fee_usd = Column(Float, nullable=True)
    gas_price = Column(Numeric(36, 18), nullable=True)
    gas_used = Column(Integer, nullable=True)
    gas_limit = Column(Integer, nullable=True)
    
    # Confirmation
    confirmations = Column(Integer, default=0)
    required_confirmations = Column(Integer, default=1)
    block_number = Column(Integer, nullable=True)
    block_hash = Column(String(200), nullable=True)
    
    # Raw transaction data
    raw_transaction = Column(Text, nullable=True)
    signed_transaction = Column(Text, nullable=True)
    
    # Metadata
    memo = Column(String(500), nullable=True)
    metadata = Column(JSONB, default={})
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    submitted_at = Column(DateTime, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    address = relationship("Address", back_populates="transactions")
    signing_requests = relationship("SigningRequest", back_populates="transaction")
    
    __table_args__ = (
        Index("idx_transactions_status", "status"),
        Index("idx_transactions_chain", "chain"),
        Index("idx_transactions_type", "transaction_type"),
        Index("idx_transactions_wallet", "wallet_id"),
        Index("idx_transactions_created", "created_at"),
    )


class Withdrawal(Base):
    """Withdrawal request model."""
    __tablename__ = "withdrawals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Request identification
    request_id = Column(String(100), nullable=False, unique=True)
    
    # Requester
    user_id = Column(UUID(as_uuid=True), nullable=False)
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id"), nullable=False)
    
    # Withdrawal details
    status = Column(Enum(WithdrawalStatus), nullable=False, default=WithdrawalStatus.PENDING_APPROVAL)
    chain = Column(Enum(ChainType), nullable=False)
    
    # Addresses
    from_address = Column(String(200), nullable=True)
    to_address = Column(String(200), nullable=False)
    
    # Amount
    asset_symbol = Column(String(20), nullable=False)
    asset_address = Column(String(200), nullable=True)
    amount = Column(Numeric(36, 18), nullable=False)
    amount_usd = Column(Float, nullable=True)
    
    # Fees
    estimated_fee = Column(Numeric(36, 18), nullable=True)
    actual_fee = Column(Numeric(36, 18), nullable=True)
    fee_usd = Column(Float, nullable=True)
    
    # Priority
    priority = Column(String(20), default="normal")  # low, normal, high, urgent
    
    # Approval tracking
    required_approvals = Column(Integer, default=1)
    current_approvals = Column(Integer, default=0)
    
    # Transaction reference
    transaction_id = Column(UUID(as_uuid=True), nullable=True)
    tx_hash = Column(String(200), nullable=True)
    
    # Risk assessment
    risk_score = Column(Float, nullable=True)
    risk_flags = Column(ARRAY(String), default=[])
    
    # Metadata
    memo = Column(String(500), nullable=True)
    metadata = Column(JSONB, default={})
    rejection_reason = Column(Text, nullable=True)
    
    # Security
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    two_factor_verified = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    approved_at = Column(DateTime, nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    approvals = relationship("WithdrawalApproval", back_populates="withdrawal", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_withdrawals_status", "status"),
        Index("idx_withdrawals_user", "user_id"),
        Index("idx_withdrawals_created", "created_at"),
    )


class WithdrawalApproval(Base):
    """Withdrawal approval tracking."""
    __tablename__ = "withdrawal_approvals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    withdrawal_id = Column(UUID(as_uuid=True), ForeignKey("withdrawals.id", ondelete="CASCADE"), nullable=False)
    
    # Approver
    approver_id = Column(UUID(as_uuid=True), nullable=False)
    approver_email = Column(String(255), nullable=True)
    
    # Decision
    approved = Column(Boolean, nullable=False)
    comment = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationship
    withdrawal = relationship("Withdrawal", back_populates="approvals")


class SigningRequest(Base):
    """Transaction signing request for multi-sig."""
    __tablename__ = "signing_requests"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.id"), nullable=False)
    
    # Request details
    status = Column(Enum(SigningStatus), nullable=False, default=SigningStatus.PENDING)
    required_signatures = Column(Integer, nullable=False)
    current_signatures = Column(Integer, default=0)
    
    # Raw data to sign
    signing_payload = Column(Text, nullable=False)
    signing_hash = Column(String(200), nullable=False)
    
    # Expiration
    expires_at = Column(DateTime, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    
    # Relationships
    transaction = relationship("Transaction", back_populates="signing_requests")
    signatures = relationship("Signature", back_populates="signing_request", cascade="all, delete-orphan")


class Signature(Base):
    """Individual signature for signing requests."""
    __tablename__ = "signatures"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    signing_request_id = Column(UUID(as_uuid=True), ForeignKey("signing_requests.id", ondelete="CASCADE"), nullable=False)
    signer_id = Column(UUID(as_uuid=True), ForeignKey("wallet_signers.id"), nullable=False)
    
    # Signature data
    signature = Column(Text, nullable=False)
    public_key = Column(Text, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationship
    signing_request = relationship("SigningRequest", back_populates="signatures")


class WhitelistedAddress(Base):
    """Whitelisted withdrawal addresses."""
    __tablename__ = "whitelisted_addresses"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Address info
    address = Column(String(200), nullable=False)
    chain = Column(Enum(ChainType), nullable=False)
    
    # Owner
    user_id = Column(UUID(as_uuid=True), nullable=True)  # Null for global whitelist
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id"), nullable=True)
    
    # Labels
    label = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    
    # Status
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    
    # Cooling period
    cooling_period_end = Column(DateTime, nullable=True)
    
    # Metadata
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    verified_at = Column(DateTime, nullable=True)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    __table_args__ = (
        UniqueConstraint("address", "chain", "user_id", name="uq_whitelist_address_chain_user"),
        Index("idx_whitelist_address", "address"),
        Index("idx_whitelist_chain", "chain"),
        Index("idx_whitelist_user", "user_id"),
    )


class Policy(Base):
    """Wallet/withdrawal policy configuration."""
    __tablename__ = "policies"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Policy identification
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    policy_type = Column(Enum(PolicyType), nullable=False)
    status = Column(Enum(PolicyStatus), nullable=False, default=PolicyStatus.ACTIVE)
    
    # Scope
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id"), nullable=True)  # Null for global
    user_id = Column(UUID(as_uuid=True), nullable=True)  # Null for all users
    chain = Column(Enum(ChainType), nullable=True)  # Null for all chains
    
    # Policy rules (JSONB for flexibility)
    rules = Column(JSONB, nullable=False)
    # Example rules:
    # {
    #   "daily_limit_usd": 50000,
    #   "single_limit_usd": 10000,
    #   "required_approvals": 2,
    #   "time_window_hours": 24,
    #   "max_transactions": 100
    # }
    
    # Priority (higher = checked first)
    priority = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    __table_args__ = (
        Index("idx_policies_type", "policy_type"),
        Index("idx_policies_status", "status"),
        Index("idx_policies_wallet", "wallet_id"),
    )


class CustodyAccount(Base):
    """External custody provider account mapping."""
    __tablename__ = "custody_accounts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id"), nullable=False)
    
    # Custody provider
    provider = Column(Enum(CustodyProvider), nullable=False)
    
    # External IDs
    external_vault_id = Column(String(100), nullable=False)
    external_account_id = Column(String(100), nullable=True)
    external_wallet_id = Column(String(100), nullable=True)
    
    # Configuration
    config = Column(JSONB, default={})
    
    # Status
    is_active = Column(Boolean, default=True)
    last_synced_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        UniqueConstraint("provider", "external_vault_id", name="uq_custody_provider_vault"),
    )


class WalletAuditLog(Base):
    """Audit log for wallet operations."""
    __tablename__ = "wallet_audit_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Action info
    action = Column(Enum(AuditAction), nullable=False)
    description = Column(Text, nullable=True)
    
    # Related entities
    wallet_id = Column(UUID(as_uuid=True), nullable=True)
    transaction_id = Column(UUID(as_uuid=True), nullable=True)
    withdrawal_id = Column(UUID(as_uuid=True), nullable=True)
    address_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Actor
    user_id = Column(UUID(as_uuid=True), nullable=True)
    user_email = Column(String(255), nullable=True)
    
    # Request context
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    
    # Data
    old_value = Column(JSONB, nullable=True)
    new_value = Column(JSONB, nullable=True)
    metadata = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_audit_action", "action"),
        Index("idx_audit_wallet", "wallet_id"),
        Index("idx_audit_user", "user_id"),
        Index("idx_audit_created", "created_at"),
    )


class GasTracker(Base):
    """Gas price tracking for different chains."""
    __tablename__ = "gas_tracker"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    chain = Column(Enum(ChainType), nullable=False)
    
    # Gas prices (in native units like gwei)
    slow_price = Column(Numeric(36, 18), nullable=False)
    standard_price = Column(Numeric(36, 18), nullable=False)
    fast_price = Column(Numeric(36, 18), nullable=False)
    instant_price = Column(Numeric(36, 18), nullable=False)
    
    # Base fee (for EIP-1559 chains)
    base_fee = Column(Numeric(36, 18), nullable=True)
    
    # Timestamps
    recorded_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_gas_chain_time", "chain", "recorded_at"),
    )

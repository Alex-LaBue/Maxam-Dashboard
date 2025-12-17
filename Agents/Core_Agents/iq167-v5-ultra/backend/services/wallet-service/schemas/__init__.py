"""
IQ-167 V5.0 ULTRA - Wallet & Custody Service Schemas
Pydantic models for API request/response validation.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import UUID
from enum import Enum

from pydantic import BaseModel, Field, validator, EmailStr


# ============================================================
# Enums (mirrors database enums for API)
# ============================================================

class WalletTypeEnum(str, Enum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    CUSTODY = "custody"
    TRADING = "trading"
    RESERVE = "reserve"


class WalletStatusEnum(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    LOCKED = "locked"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class ChainTypeEnum(str, Enum):
    SOLANA = "solana"
    ETHEREUM = "ethereum"
    BITCOIN = "bitcoin"
    POLYGON = "polygon"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    BNB = "bnb"


class AddressTypeEnum(str, Enum):
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    INTERNAL = "internal"
    EXTERNAL = "external"
    CHANGE = "change"


class TransactionTypeEnum(str, Enum):
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    INTERNAL_TRANSFER = "internal_transfer"
    SWEEP = "sweep"
    FEE = "fee"
    STAKING = "staking"
    UNSTAKING = "unstaking"
    SWAP = "swap"


class TransactionStatusEnum(str, Enum):
    PENDING = "pending"
    CONFIRMING = "confirming"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REPLACED = "replaced"


class WithdrawalStatusEnum(str, Enum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROCESSING = "processing"
    SUBMITTED = "submitted"
    CONFIRMING = "confirming"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CustodyProviderEnum(str, Enum):
    INTERNAL = "internal"
    FIREBLOCKS = "fireblocks"
    LEDGER_VAULT = "ledger_vault"
    BITGO = "bitgo"
    ANCHORAGE = "anchorage"


class PolicyTypeEnum(str, Enum):
    WITHDRAWAL_LIMIT = "withdrawal_limit"
    APPROVAL_THRESHOLD = "approval_threshold"
    WHITELIST = "whitelist"
    TIME_LOCK = "time_lock"
    VELOCITY = "velocity"
    GAS_LIMIT = "gas_limit"


class PriorityEnum(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


# ============================================================
# Base Schemas
# ============================================================

class BaseSchema(BaseModel):
    """Base schema with common configuration."""
    
    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            Decimal: lambda v: str(v),
            UUID: lambda v: str(v)
        }


class PaginatedResponse(BaseModel):
    """Paginated response wrapper."""
    items: List[Any]
    total: int
    limit: int
    offset: int
    has_more: bool


# ============================================================
# Wallet Schemas
# ============================================================

class WalletCreate(BaseModel):
    """Request schema for creating a wallet."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    wallet_type: WalletTypeEnum = WalletTypeEnum.HOT
    custody_provider: CustodyProviderEnum = CustodyProviderEnum.INTERNAL
    supported_chains: Optional[List[ChainTypeEnum]] = None
    is_multisig: bool = False
    required_signatures: int = Field(1, ge=1, le=10)
    total_signers: int = Field(1, ge=1, le=10)
    metadata: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    
    @validator('total_signers')
    def validate_signers(cls, v, values):
        if 'required_signatures' in values and v < values['required_signatures']:
            raise ValueError('total_signers must be >= required_signatures')
        return v


class WalletUpdate(BaseModel):
    """Request schema for updating a wallet."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    status: Optional[WalletStatusEnum] = None
    metadata: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None


class WalletSignerCreate(BaseModel):
    """Request schema for adding a wallet signer."""
    name: str = Field(..., min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    public_key: str = Field(..., min_length=32)
    key_type: str = Field("ed25519", pattern="^(ed25519|secp256k1|rsa)$")
    user_id: Optional[UUID] = None
    weight: int = Field(1, ge=1, le=100)


class WalletSignerResponse(BaseSchema):
    """Response schema for wallet signer."""
    id: UUID
    wallet_id: UUID
    name: str
    email: Optional[str]
    public_key: str
    key_type: str
    is_active: bool
    weight: int
    created_at: datetime
    last_signed_at: Optional[datetime]


class WalletBalanceResponse(BaseSchema):
    """Response schema for wallet balance."""
    chain: ChainTypeEnum
    asset_symbol: str
    asset_address: Optional[str]
    total_balance: str
    available_balance: str
    locked_balance: str
    pending_balance: str
    balance_usd: float
    last_price_usd: Optional[float]
    updated_at: datetime


class WalletResponse(BaseSchema):
    """Response schema for wallet."""
    id: UUID
    name: str
    description: Optional[str]
    wallet_type: WalletTypeEnum
    status: WalletStatusEnum
    custody_provider: CustodyProviderEnum
    custody_vault_id: Optional[str]
    is_multisig: bool
    required_signatures: int
    total_signers: int
    supported_chains: List[str]
    metadata: Dict[str, Any]
    tags: List[str]
    created_at: datetime
    updated_at: datetime
    balances: Optional[List[WalletBalanceResponse]] = None
    signers: Optional[List[WalletSignerResponse]] = None
    total_balance_usd: Optional[float] = None


class WalletListResponse(PaginatedResponse):
    """Paginated wallet list response."""
    items: List[WalletResponse]


# ============================================================
# Address Schemas
# ============================================================

class AddressCreate(BaseModel):
    """Request schema for generating an address."""
    wallet_id: UUID
    chain: ChainTypeEnum
    address_type: AddressTypeEnum = AddressTypeEnum.DEPOSIT
    user_id: Optional[UUID] = None
    label: Optional[str] = Field(None, max_length=100)


class AddressResponse(BaseSchema):
    """Response schema for address."""
    id: UUID
    wallet_id: UUID
    address: str
    chain: ChainTypeEnum
    address_type: AddressTypeEnum
    status: str
    derivation_path: Optional[str]
    user_id: Optional[UUID]
    label: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime
    last_used_at: Optional[datetime]


class AddressListResponse(PaginatedResponse):
    """Paginated address list response."""
    items: List[AddressResponse]


# ============================================================
# Transaction Schemas
# ============================================================

class TransactionCreate(BaseModel):
    """Request schema for creating a transaction."""
    wallet_id: UUID
    transaction_type: TransactionTypeEnum
    chain: ChainTypeEnum
    to_address: str = Field(..., min_length=10)
    asset_symbol: str = Field(..., min_length=1, max_length=20)
    amount: str = Field(..., pattern=r"^\d+\.?\d*$")
    from_address: Optional[str] = None
    asset_address: Optional[str] = None
    memo: Optional[str] = Field(None, max_length=500)
    metadata: Optional[Dict[str, Any]] = None
    priority: PriorityEnum = PriorityEnum.NORMAL
    
    @validator('amount')
    def validate_amount(cls, v):
        amount = Decimal(v)
        if amount <= 0:
            raise ValueError('amount must be positive')
        return v


class TransactionSubmit(BaseModel):
    """Request schema for submitting a signed transaction."""
    signed_transaction: str = Field(..., min_length=1)


class TransactionResponse(BaseSchema):
    """Response schema for transaction."""
    id: UUID
    internal_id: str
    tx_hash: Optional[str]
    wallet_id: UUID
    transaction_type: TransactionTypeEnum
    status: TransactionStatusEnum
    chain: ChainTypeEnum
    from_address: Optional[str]
    to_address: str
    asset_symbol: str
    asset_address: Optional[str]
    amount: str
    amount_usd: Optional[float]
    fee_amount: Optional[str]
    fee_asset: Optional[str]
    fee_usd: Optional[float]
    gas_price: Optional[str]
    gas_used: Optional[int]
    gas_limit: Optional[int]
    confirmations: int
    required_confirmations: int
    block_number: Optional[int]
    memo: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    submitted_at: Optional[datetime]
    confirmed_at: Optional[datetime]


class TransactionListResponse(PaginatedResponse):
    """Paginated transaction list response."""
    items: List[TransactionResponse]


class FeeEstimateResponse(BaseModel):
    """Response schema for fee estimation."""
    chain: ChainTypeEnum
    fee_asset: str
    gas_limit: Optional[int]
    gas_price_wei: Optional[int]
    gas_price_gwei: Optional[float]
    base_fee_wei: Optional[int]
    priority_fee_wei: Optional[int]
    max_fee_wei: Optional[int]
    estimated_cost_wei: Optional[int]
    estimated_cost_eth: Optional[float]
    fee_rate_fast: Optional[float]
    fee_rate_medium: Optional[float]
    fee_rate_slow: Optional[float]


# ============================================================
# Withdrawal Schemas
# ============================================================

class WithdrawalCreate(BaseModel):
    """Request schema for creating a withdrawal."""
    wallet_id: UUID
    chain: ChainTypeEnum
    to_address: str = Field(..., min_length=10)
    asset_symbol: str = Field(..., min_length=1, max_length=20)
    amount: str = Field(..., pattern=r"^\d+\.?\d*$")
    asset_address: Optional[str] = None
    memo: Optional[str] = Field(None, max_length=500)
    priority: PriorityEnum = PriorityEnum.NORMAL
    two_factor_code: Optional[str] = Field(None, pattern=r"^\d{6}$")
    
    @validator('amount')
    def validate_amount(cls, v):
        amount = Decimal(v)
        if amount <= 0:
            raise ValueError('amount must be positive')
        return v


class WithdrawalApprovalRequest(BaseModel):
    """Request schema for approving/rejecting a withdrawal."""
    approved: bool
    comment: Optional[str] = Field(None, max_length=500)


class WithdrawalApprovalResponse(BaseSchema):
    """Response schema for withdrawal approval."""
    id: UUID
    withdrawal_id: UUID
    approver_id: UUID
    approver_email: Optional[str]
    approved: bool
    comment: Optional[str]
    created_at: datetime


class WithdrawalResponse(BaseSchema):
    """Response schema for withdrawal."""
    id: UUID
    request_id: str
    user_id: UUID
    wallet_id: UUID
    status: WithdrawalStatusEnum
    chain: ChainTypeEnum
    from_address: Optional[str]
    to_address: str
    asset_symbol: str
    asset_address: Optional[str]
    amount: str
    amount_usd: Optional[float]
    estimated_fee: Optional[str]
    actual_fee: Optional[str]
    fee_usd: Optional[float]
    priority: str
    required_approvals: int
    current_approvals: int
    tx_hash: Optional[str]
    risk_score: Optional[float]
    risk_flags: List[str]
    memo: Optional[str]
    rejection_reason: Optional[str]
    created_at: datetime
    approved_at: Optional[datetime]
    completed_at: Optional[datetime]
    approvals: Optional[List[WithdrawalApprovalResponse]] = None


class WithdrawalListResponse(PaginatedResponse):
    """Paginated withdrawal list response."""
    items: List[WithdrawalResponse]


# ============================================================
# Signing Schemas
# ============================================================

class SigningRequestCreate(BaseModel):
    """Request schema for creating a signing request."""
    transaction_id: UUID
    expires_in_seconds: int = Field(300, ge=60, le=3600)


class SignatureSubmit(BaseModel):
    """Request schema for submitting a signature."""
    signer_id: UUID
    signature: str = Field(..., min_length=64)
    public_key: str = Field(..., min_length=32)


class SigningRequestResponse(BaseSchema):
    """Response schema for signing request."""
    id: UUID
    transaction_id: UUID
    status: str
    required_signatures: int
    current_signatures: int
    signing_payload: str
    signing_hash: str
    expires_at: datetime
    created_at: datetime
    completed_at: Optional[datetime]
    signatures: Optional[List[Dict[str, Any]]] = None


# ============================================================
# Policy Schemas
# ============================================================

class PolicyCreate(BaseModel):
    """Request schema for creating a policy."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    policy_type: PolicyTypeEnum
    wallet_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    chain: Optional[ChainTypeEnum] = None
    rules: Dict[str, Any]
    priority: int = Field(0, ge=0, le=1000)


class PolicyUpdate(BaseModel):
    """Request schema for updating a policy."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    status: Optional[str] = None
    rules: Optional[Dict[str, Any]] = None
    priority: Optional[int] = Field(None, ge=0, le=1000)


class PolicyResponse(BaseSchema):
    """Response schema for policy."""
    id: UUID
    name: str
    description: Optional[str]
    policy_type: PolicyTypeEnum
    status: str
    wallet_id: Optional[UUID]
    user_id: Optional[UUID]
    chain: Optional[ChainTypeEnum]
    rules: Dict[str, Any]
    priority: int
    created_at: datetime
    updated_at: datetime


class PolicyListResponse(PaginatedResponse):
    """Paginated policy list response."""
    items: List[PolicyResponse]


class PolicyEvaluationRequest(BaseModel):
    """Request schema for evaluating policies."""
    user_id: UUID
    wallet_id: UUID
    chain: ChainTypeEnum
    transaction_type: TransactionTypeEnum
    amount: str
    to_address: str


class PolicyEvaluationResult(BaseModel):
    """Response schema for policy evaluation."""
    allowed: bool
    required_approvals: int
    evaluated_policies: List[Dict[str, Any]]
    violations: List[str]
    warnings: List[str]


# ============================================================
# Whitelist Schemas
# ============================================================

class WhitelistAddressCreate(BaseModel):
    """Request schema for adding a whitelisted address."""
    address: str = Field(..., min_length=10)
    chain: ChainTypeEnum
    label: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    wallet_id: Optional[UUID] = None


class WhitelistAddressResponse(BaseSchema):
    """Response schema for whitelisted address."""
    id: UUID
    address: str
    chain: ChainTypeEnum
    user_id: Optional[UUID]
    wallet_id: Optional[UUID]
    label: str
    description: Optional[str]
    is_active: bool
    is_verified: bool
    cooling_period_end: Optional[datetime]
    created_at: datetime
    verified_at: Optional[datetime]


class WhitelistAddressListResponse(PaginatedResponse):
    """Paginated whitelist list response."""
    items: List[WhitelistAddressResponse]


# ============================================================
# Custody Schemas
# ============================================================

class CustodyVaultResponse(BaseModel):
    """Response schema for custody vault."""
    vault_id: str
    name: str
    provider: CustodyProviderEnum
    assets: Optional[List[Dict[str, Any]]] = None
    is_active: bool
    last_synced_at: Optional[datetime]


class CustodySyncRequest(BaseModel):
    """Request schema for syncing custody."""
    provider: CustodyProviderEnum
    vault_id: Optional[str] = None


class CustodySyncResponse(BaseModel):
    """Response schema for custody sync."""
    provider: CustodyProviderEnum
    synced_vaults: int
    synced_balances: int
    synced_at: datetime


# ============================================================
# Gas Price Schemas
# ============================================================

class GasPriceResponse(BaseModel):
    """Response schema for gas prices."""
    chain: ChainTypeEnum
    slow: float
    standard: float
    fast: float
    instant: float
    base_fee: Optional[float]
    unit: str  # gwei, lamports, sat/vbyte
    updated_at: datetime


# ============================================================
# Audit Schemas
# ============================================================

class AuditLogResponse(BaseSchema):
    """Response schema for audit log entry."""
    id: UUID
    action: str
    description: Optional[str]
    wallet_id: Optional[UUID]
    transaction_id: Optional[UUID]
    withdrawal_id: Optional[UUID]
    user_id: Optional[UUID]
    user_email: Optional[str]
    ip_address: Optional[str]
    old_value: Optional[Dict[str, Any]]
    new_value: Optional[Dict[str, Any]]
    created_at: datetime


class AuditLogListResponse(PaginatedResponse):
    """Paginated audit log list response."""
    items: List[AuditLogResponse]


# ============================================================
# Health & Status Schemas
# ============================================================

class HealthResponse(BaseModel):
    """Response schema for health check."""
    status: str
    version: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Response schema for readiness check."""
    ready: bool
    database: bool
    redis: bool
    custody_providers: Dict[str, bool]
    timestamp: datetime


class ServiceStatusResponse(BaseModel):
    """Response schema for service status."""
    status: str
    uptime_seconds: float
    version: str
    environment: str
    wallets_count: int
    pending_transactions: int
    pending_withdrawals: int
    total_balance_usd: float
    timestamp: datetime

"""
IQ-167 V5.0 ULTRA - Wallet & Custody Service Configuration
"""

from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Service configuration settings."""
    
    # Service Configuration
    SERVICE_NAME: str = "wallet-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8013
    METRICS_PORT: int = 9113
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    WORKERS: int = 4
    
    # Database Configuration
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_wallet"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    
    # Redis Configuration
    REDIS_URL: str = "redis://localhost:6379/8"
    REDIS_MAX_CONNECTIONS: int = 20
    REDIS_SOCKET_TIMEOUT: int = 5
    
    # Encryption Configuration
    ENCRYPTION_KEY: str = Field(default="your-32-byte-encryption-key-here!", min_length=32)
    KEY_DERIVATION_SALT: str = Field(default="wallet-key-salt-12345678", min_length=16)
    
    # HSM Configuration
    HSM_ENABLED: bool = False
    HSM_PROVIDER: str = "aws_cloudhsm"  # aws_cloudhsm, azure_hsm, hashicorp_vault
    HSM_CLUSTER_ID: Optional[str] = None
    HSM_USER: Optional[str] = None
    HSM_PASSWORD: Optional[str] = None
    HSM_PARTITION: Optional[str] = None
    
    # Wallet Configuration
    HOT_WALLET_THRESHOLD_USD: float = 100000.0  # Max value in hot wallet
    COLD_WALLET_THRESHOLD_USD: float = 1000000.0  # Threshold for cold storage
    AUTO_SWEEP_ENABLED: bool = True
    AUTO_SWEEP_THRESHOLD_PCT: float = 0.8  # Sweep when hot wallet at 80%
    BALANCE_CHECK_INTERVAL: int = 60  # seconds
    
    # Multi-Signature Configuration
    MULTISIG_ENABLED: bool = True
    DEFAULT_REQUIRED_SIGNATURES: int = 2
    DEFAULT_TOTAL_SIGNERS: int = 3
    WITHDRAWAL_APPROVAL_REQUIRED: bool = True
    
    # Withdrawal Limits
    WITHDRAWAL_DAILY_LIMIT_USD: float = 50000.0
    WITHDRAWAL_SINGLE_LIMIT_USD: float = 10000.0
    WITHDRAWAL_COOLDOWN_MINUTES: int = 15
    WITHDRAWAL_PROCESS_INTERVAL: int = 30  # seconds
    LARGE_WITHDRAWAL_THRESHOLD_USD: float = 25000.0
    LARGE_WITHDRAWAL_APPROVALS: int = 2
    
    # Transaction Configuration
    TRANSACTION_MONITOR_INTERVAL: int = 15  # seconds
    CONFIRMATION_REQUIREMENTS: dict = Field(default_factory=lambda: {
        "solana": 32,
        "ethereum": 12,
        "bitcoin": 6,
        "polygon": 128,
        "arbitrum": 64,
        "optimism": 64,
    })
    MAX_GAS_PRICE_GWEI: int = 500
    GAS_PRICE_BUFFER_PCT: float = 1.2  # 20% buffer
    
    # Custody Provider Configuration
    CUSTODY_PROVIDER: str = "internal"  # internal, fireblocks, ledger, bitgo
    
    # Fireblocks Configuration
    FIREBLOCKS_API_KEY: Optional[str] = None
    FIREBLOCKS_API_SECRET_PATH: Optional[str] = None
    FIREBLOCKS_VAULT_ACCOUNT_ID: Optional[str] = None
    FIREBLOCKS_BASE_URL: str = "https://api.fireblocks.io"
    
    # Ledger Vault Configuration
    LEDGER_VAULT_API_KEY: Optional[str] = None
    LEDGER_VAULT_SHARED_SECRET: Optional[str] = None
    LEDGER_VAULT_WORKSPACE_ID: Optional[str] = None
    LEDGER_VAULT_BASE_URL: str = "https://vault.ledger.com/api"
    
    # BitGo Configuration
    BITGO_ACCESS_TOKEN: Optional[str] = None
    BITGO_ENTERPRISE_ID: Optional[str] = None
    BITGO_BASE_URL: str = "https://app.bitgo.com"
    
    # Supported Chains
    SUPPORTED_CHAINS: List[str] = Field(default_factory=lambda: [
        "solana", "ethereum", "bitcoin", "polygon", "arbitrum", "optimism", "bnb"
    ])
    
    # Chain RPC Endpoints
    SOLANA_RPC_URL: str = "https://api.mainnet-beta.solana.com"
    ETHEREUM_RPC_URL: str = "https://mainnet.infura.io/v3/YOUR_KEY"
    BITCOIN_RPC_URL: str = "https://btc.getblock.io/mainnet/"
    POLYGON_RPC_URL: str = "https://polygon-rpc.com"
    ARBITRUM_RPC_URL: str = "https://arb1.arbitrum.io/rpc"
    OPTIMISM_RPC_URL: str = "https://mainnet.optimism.io"
    BNB_RPC_URL: str = "https://bsc-dataseed.binance.org"
    
    # Security Configuration
    ADDRESS_WHITELIST_ENABLED: bool = True
    NEW_ADDRESS_COOLING_PERIOD_HOURS: int = 24
    SUSPICIOUS_ACTIVITY_THRESHOLD: int = 10  # transactions per minute
    IP_WHITELIST_FOR_WITHDRAWALS: bool = True
    REQUIRE_2FA_FOR_WITHDRAWALS: bool = True
    
    # Rate Limiting
    RATE_LIMIT_TRANSACTIONS: int = 100
    RATE_LIMIT_WINDOW: int = 60  # seconds
    RATE_LIMIT_WITHDRAWALS: int = 10
    RATE_LIMIT_WITHDRAWAL_WINDOW: int = 3600  # 1 hour
    
    # Audit Configuration
    AUDIT_ENABLED: bool = True
    AUDIT_RETENTION_DAYS: int = 2555  # 7 years
    
    # Kafka Configuration
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_WALLET_EVENTS_TOPIC: str = "wallet-events"
    KAFKA_TRANSACTION_EVENTS_TOPIC: str = "transaction-events"
    KAFKA_SECURITY_EVENTS_TOPIC: str = "security-events"
    
    # External Services
    AUTH_SERVICE_URL: str = "http://auth-service:8012"
    ADMIN_SERVICE_URL: str = "http://admin-service:8011"
    NOTIFICATION_SERVICE_URL: str = "http://notification-service:8006"
    
    # CORS Configuration
    CORS_ORIGINS: List[str] = Field(default_factory=lambda: [
        "http://localhost:3000",
        "http://localhost:8080",
        "https://app.maxam.capital"
    ])
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()

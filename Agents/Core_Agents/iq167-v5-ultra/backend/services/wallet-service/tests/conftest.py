"""
IQ-167 V5.0 ULTRA - Wallet Service Test Configuration
"""

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from main import app
from database import Base, get_db_session
from config import settings
from models import (
    Wallet, WalletType, WalletStatus, WalletBalance,
    Address, AddressType, AddressStatus, ChainType,
    Transaction, TransactionType, TransactionStatus,
    CustodyProvider
)


# Test database URL
TEST_DATABASE_URL = "sqlite+aiosqlite:///./test_wallet.db"

# Create test engine
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False,
)

# Create test session factory
TestSessionLocal = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create database session for tests."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test client."""
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db_session] = override_get_db
    
    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client
    
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def sample_wallet(db_session: AsyncSession) -> Wallet:
    """Create sample wallet for tests."""
    wallet = Wallet(
        id=uuid4(),
        name="Test Wallet",
        description="Test wallet for unit tests",
        wallet_type=WalletType.HOT,
        status=WalletStatus.ACTIVE,
        custody_provider=CustodyProvider.INTERNAL,
        is_multisig=False,
        required_signatures=1,
        total_signers=1,
        supported_chains=["solana", "ethereum", "bitcoin"],
        metadata={}
    )
    db_session.add(wallet)
    await db_session.flush()
    return wallet


@pytest_asyncio.fixture
async def sample_address(db_session: AsyncSession, sample_wallet: Wallet) -> Address:
    """Create sample address for tests."""
    address = Address(
        id=uuid4(),
        wallet_id=sample_wallet.id,
        address="test_address_12345",
        chain=ChainType.SOLANA,
        address_type=AddressType.DEPOSIT,
        status=AddressStatus.ACTIVE,
        derivation_path="m/44'/501'/0'/0/0",
        derivation_index=0,
        metadata={}
    )
    db_session.add(address)
    await db_session.flush()
    return address


@pytest_asyncio.fixture
async def sample_balance(db_session: AsyncSession, sample_wallet: Wallet) -> WalletBalance:
    """Create sample balance for tests."""
    balance = WalletBalance(
        id=uuid4(),
        wallet_id=sample_wallet.id,
        chain=ChainType.SOLANA,
        asset_symbol="SOL",
        total_balance=Decimal("100.0"),
        available_balance=Decimal("90.0"),
        locked_balance=Decimal("10.0"),
        pending_balance=Decimal("0.0"),
        balance_usd=1000.0
    )
    db_session.add(balance)
    await db_session.flush()
    return balance


@pytest_asyncio.fixture
async def sample_transaction(db_session: AsyncSession, sample_wallet: Wallet) -> Transaction:
    """Create sample transaction for tests."""
    transaction = Transaction(
        id=uuid4(),
        internal_id="int_test123456_abcd",
        wallet_id=sample_wallet.id,
        transaction_type=TransactionType.DEPOSIT,
        status=TransactionStatus.CONFIRMED,
        chain=ChainType.SOLANA,
        to_address="destination_address_12345",
        asset_symbol="SOL",
        amount=Decimal("10.0"),
        confirmations=32,
        required_confirmations=32,
        metadata={}
    )
    db_session.add(transaction)
    await db_session.flush()
    return transaction

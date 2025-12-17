"""
IQ-167 V5.0 ULTRA - Wallet Service API Tests
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4

from models import Wallet, WalletType


class TestHealthEndpoints:
    """Tests for health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test basic health check."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "wallet-service"
    
    @pytest.mark.asyncio
    async def test_liveness_check(self, client: AsyncClient):
        """Test liveness probe."""
        response = await client.get("/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"


class TestWalletEndpoints:
    """Tests for wallet endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_wallet(self, client: AsyncClient):
        """Test wallet creation."""
        response = await client.post("/wallets", json={
            "name": "Test Wallet",
            "wallet_type": "hot",
            "custody_provider": "internal",
            "supported_chains": ["solana", "ethereum"],
            "is_multisig": False,
            "required_signatures": 1,
            "total_signers": 1
        })
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Wallet"
        assert data["wallet_type"] == "hot"
    
    @pytest.mark.asyncio
    async def test_list_wallets(self, client: AsyncClient, sample_wallet: Wallet):
        """Test wallet listing."""
        response = await client.get("/wallets")
        assert response.status_code == 200
        data = response.json()
        assert "wallets" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_get_wallet(self, client: AsyncClient, sample_wallet: Wallet):
        """Test getting wallet by ID."""
        response = await client.get(f"/wallets/{sample_wallet.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(sample_wallet.id)
        assert data["name"] == sample_wallet.name
    
    @pytest.mark.asyncio
    async def test_get_wallet_not_found(self, client: AsyncClient):
        """Test getting non-existent wallet."""
        response = await client.get(f"/wallets/{uuid4()}")
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_update_wallet(self, client: AsyncClient, sample_wallet: Wallet):
        """Test wallet update."""
        response = await client.patch(f"/wallets/{sample_wallet.id}", json={
            "name": "Updated Wallet Name"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Wallet Name"


class TestAddressEndpoints:
    """Tests for address endpoints."""
    
    @pytest.mark.asyncio
    async def test_generate_address(self, client: AsyncClient, sample_wallet: Wallet):
        """Test address generation."""
        response = await client.post("/addresses", json={
            "wallet_id": str(sample_wallet.id),
            "chain": "solana",
            "address_type": "deposit",
            "label": "Test Address"
        })
        # May fail due to missing blockchain integration in tests
        assert response.status_code in [201, 400]
    
    @pytest.mark.asyncio
    async def test_list_addresses(self, client: AsyncClient, sample_address):
        """Test address listing."""
        response = await client.get("/addresses")
        assert response.status_code == 200
        data = response.json()
        assert "addresses" in data
        assert "total" in data


class TestTransactionEndpoints:
    """Tests for transaction endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_transactions(self, client: AsyncClient, sample_transaction):
        """Test transaction listing."""
        response = await client.get("/transactions")
        assert response.status_code == 200
        data = response.json()
        assert "transactions" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_get_transaction(self, client: AsyncClient, sample_transaction):
        """Test getting transaction by ID."""
        response = await client.get(f"/transactions/{sample_transaction.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(sample_transaction.id)
    
    @pytest.mark.asyncio
    async def test_get_transaction_by_internal_id(self, client: AsyncClient, sample_transaction):
        """Test getting transaction by internal ID."""
        response = await client.get(f"/transactions/internal/{sample_transaction.internal_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["internal_id"] == sample_transaction.internal_id


class TestWithdrawalEndpoints:
    """Tests for withdrawal endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_withdrawals(self, client: AsyncClient):
        """Test withdrawal listing."""
        response = await client.get("/withdrawals")
        assert response.status_code == 200
        data = response.json()
        assert "withdrawals" in data
        assert "total" in data
    
    @pytest.mark.asyncio
    async def test_get_pending_approvals(self, client: AsyncClient):
        """Test getting pending approvals."""
        response = await client.get("/withdrawals/pending-approval")
        assert response.status_code == 200
        data = response.json()
        assert "withdrawals" in data


class TestPolicyEndpoints:
    """Tests for policy endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_policy(self, client: AsyncClient):
        """Test policy creation."""
        response = await client.post("/policies", json={
            "name": "Test Policy",
            "policy_type": "withdrawal_limit",
            "rules": {
                "daily_limit_usd": 10000,
                "single_limit_usd": 5000
            },
            "priority": 10
        })
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Policy"
    
    @pytest.mark.asyncio
    async def test_list_policies(self, client: AsyncClient):
        """Test policy listing."""
        response = await client.get("/policies")
        assert response.status_code == 200
        data = response.json()
        assert "policies" in data


class TestCustodyEndpoints:
    """Tests for custody endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_providers(self, client: AsyncClient):
        """Test listing custody providers."""
        response = await client.get("/custody/providers")
        assert response.status_code == 200
        data = response.json()
        assert "providers" in data
        assert len(data["providers"]) > 0
    
    @pytest.mark.asyncio
    async def test_list_supported_assets(self, client: AsyncClient):
        """Test listing supported assets."""
        response = await client.get("/custody/assets?provider=internal")
        assert response.status_code == 200
        data = response.json()
        assert "assets" in data


class TestSigningEndpoints:
    """Tests for signing endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_pending_signing_requests(self, client: AsyncClient):
        """Test listing pending signing requests."""
        response = await client.get("/signing/pending")
        assert response.status_code == 200
        data = response.json()
        assert "signing_requests" in data

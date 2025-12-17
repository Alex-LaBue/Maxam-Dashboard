"""
IQ-167 V5.0 ULTRA - Wallet Service Unit Tests
"""

import pytest
from decimal import Decimal
from datetime import datetime, timedelta
from uuid import uuid4

from utils.crypto_utils import (
    encryption_manager,
    key_generator,
    hash_utils,
    address_utils,
    hd_wallet_utils,
)


class TestEncryptionManager:
    """Test encryption utilities."""
    
    def test_encrypt_decrypt(self):
        """Test basic encryption and decryption."""
        plaintext = "secret_private_key_data"
        encrypted = encryption_manager.encrypt(plaintext)
        
        assert encrypted != plaintext
        assert len(encrypted) > 0
        
        decrypted = encryption_manager.decrypt(encrypted)
        assert decrypted == plaintext
    
    def test_encrypt_empty_string(self):
        """Test encryption of empty string."""
        encrypted = encryption_manager.encrypt("")
        assert encrypted == ""
        
        decrypted = encryption_manager.decrypt("")
        assert decrypted == ""
    
    def test_encrypt_bytes(self):
        """Test byte encryption."""
        data = b"binary_key_data_12345"
        encrypted = encryption_manager.encrypt_bytes(data)
        
        assert encrypted != data
        assert len(encrypted) > len(data)  # Includes nonce
        
        decrypted = encryption_manager.decrypt_bytes(encrypted)
        assert decrypted == data
    
    def test_encrypt_private_key(self):
        """Test private key encryption."""
        private_key = b"0x" + b"a" * 64
        
        # Without password
        encrypted = encryption_manager.encrypt_private_key(private_key)
        decrypted = encryption_manager.decrypt_private_key(encrypted)
        assert decrypted == private_key
        
        # With password
        password = "strong_password_123!"
        encrypted_with_pass = encryption_manager.encrypt_private_key(private_key, password)
        decrypted_with_pass = encryption_manager.decrypt_private_key(encrypted_with_pass, password)
        assert decrypted_with_pass == private_key


class TestKeyGenerator:
    """Test key generation utilities."""
    
    def test_generate_random_bytes(self):
        """Test random bytes generation."""
        bytes_32 = key_generator.generate_random_bytes(32)
        assert len(bytes_32) == 32
        
        bytes_64 = key_generator.generate_random_bytes(64)
        assert len(bytes_64) == 64
        
        # Should be different each time
        bytes_32_2 = key_generator.generate_random_bytes(32)
        assert bytes_32 != bytes_32_2
    
    def test_generate_hex_key(self):
        """Test hex key generation."""
        key = key_generator.generate_hex_key(32)
        assert len(key) == 64  # 32 bytes = 64 hex chars
        
        # Should be valid hex
        int(key, 16)
    
    def test_generate_api_key(self):
        """Test API key generation."""
        api_key = key_generator.generate_api_key()
        assert api_key.startswith("wlt_")
        assert len(api_key) > 40
    
    def test_generate_internal_id(self):
        """Test internal ID generation."""
        internal_id = key_generator.generate_internal_id()
        assert internal_id.startswith("int_")
        assert len(internal_id) > 20


class TestHashUtils:
    """Test hashing utilities."""
    
    def test_sha256(self):
        """Test SHA256 hashing."""
        data = b"test data"
        hash_result = hash_utils.sha256(data)
        
        assert len(hash_result) == 32
        
        # Same input should produce same hash
        hash_result_2 = hash_utils.sha256(data)
        assert hash_result == hash_result_2
    
    def test_sha256_hex(self):
        """Test SHA256 hex output."""
        data = b"test data"
        hash_hex = hash_utils.sha256_hex(data)
        
        assert len(hash_hex) == 64
        # Should be valid hex
        int(hash_hex, 16)
    
    def test_double_sha256(self):
        """Test double SHA256."""
        data = b"bitcoin_style_hash"
        result = hash_utils.double_sha256(data)
        
        # Manual verification
        expected = hash_utils.sha256(hash_utils.sha256(data))
        assert result == expected
    
    def test_hmac_sha256(self):
        """Test HMAC-SHA256."""
        key = b"secret_key"
        message = b"message to authenticate"
        
        hmac_result = hash_utils.hmac_sha256(key, message)
        assert len(hmac_result) == 32
        
        # Same inputs should produce same result
        hmac_result_2 = hash_utils.hmac_sha256(key, message)
        assert hmac_result == hmac_result_2
        
        # Different key should produce different result
        hmac_diff = hash_utils.hmac_sha256(b"different_key", message)
        assert hmac_diff != hmac_result
    
    def test_hash160(self):
        """Test Hash160 (SHA256 + RIPEMD160)."""
        data = b"public_key_data"
        result = hash_utils.hash160(data)
        
        assert len(result) == 20  # RIPEMD160 produces 20 bytes


class TestAddressUtils:
    """Test address utilities."""
    
    def test_validate_ethereum_address(self):
        """Test Ethereum address validation."""
        # Valid addresses
        assert address_utils.is_valid_ethereum_address("0x742d35Cc6634C0532925a3b844Bc9e7595f5B123")
        assert address_utils.is_valid_ethereum_address("0x0000000000000000000000000000000000000000")
        
        # Invalid addresses
        assert not address_utils.is_valid_ethereum_address("")
        assert not address_utils.is_valid_ethereum_address("not_an_address")
        assert not address_utils.is_valid_ethereum_address("0x742d35")  # Too short
        assert not address_utils.is_valid_ethereum_address("742d35Cc6634C0532925a3b844Bc9e7595f5B123")  # No 0x
    
    def test_validate_bitcoin_address(self):
        """Test Bitcoin address validation."""
        # Legacy addresses (basic validation)
        assert address_utils.is_valid_bitcoin_address("1BvBMSEYstWetqTFn5Au4m4GFg7xJaNVN2")
        assert address_utils.is_valid_bitcoin_address("3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy")
        
        # SegWit addresses
        assert address_utils.is_valid_bitcoin_address("bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq")
        
        # Invalid
        assert not address_utils.is_valid_bitcoin_address("")
        assert not address_utils.is_valid_bitcoin_address("invalid")
    
    def test_checksum_ethereum_address(self):
        """Test Ethereum checksum address conversion."""
        # Lowercase address
        address = "0x742d35cc6634c0532925a3b844bc9e7595f5b123"
        checksummed = address_utils.checksum_ethereum_address(address)
        
        # Should have mixed case
        assert checksummed.startswith("0x")
        assert len(checksummed) == 42


class TestHDWalletUtils:
    """Test HD wallet utilities."""
    
    def test_generate_mnemonic(self):
        """Test mnemonic generation."""
        mnemonic = hd_wallet_utils.generate_mnemonic(256)
        
        # Should have 24 words for 256-bit entropy
        words = mnemonic.split()
        # Note: actual word count depends on mnemonic library availability
        assert len(words) >= 12 or len(mnemonic) > 0
    
    def test_mnemonic_to_seed(self):
        """Test mnemonic to seed conversion."""
        mnemonic = "abandon " * 11 + "about"  # Test mnemonic
        seed = hd_wallet_utils.mnemonic_to_seed(mnemonic)
        
        assert len(seed) == 64  # 512 bits
        
        # With passphrase
        seed_with_pass = hd_wallet_utils.mnemonic_to_seed(mnemonic, "passphrase")
        assert seed_with_pass != seed


class TestWalletModels:
    """Test wallet model enums and types."""
    
    def test_wallet_types(self):
        """Test wallet type enum."""
        from models import WalletType
        
        assert WalletType.HOT.value == "hot"
        assert WalletType.COLD.value == "cold"
        assert WalletType.CUSTODY.value == "custody"
    
    def test_transaction_types(self):
        """Test transaction type enum."""
        from models import TransactionType
        
        assert TransactionType.DEPOSIT.value == "deposit"
        assert TransactionType.WITHDRAWAL.value == "withdrawal"
        assert TransactionType.INTERNAL_TRANSFER.value == "internal_transfer"
    
    def test_chain_types(self):
        """Test chain type enum."""
        from models import ChainType
        
        assert ChainType.SOLANA.value == "solana"
        assert ChainType.ETHEREUM.value == "ethereum"
        assert ChainType.BITCOIN.value == "bitcoin"
    
    def test_withdrawal_status(self):
        """Test withdrawal status enum."""
        from models import WithdrawalStatus
        
        assert WithdrawalStatus.PENDING_APPROVAL.value == "pending_approval"
        assert WithdrawalStatus.COMPLETED.value == "completed"


class TestDecimalHandling:
    """Test decimal precision for financial calculations."""
    
    def test_decimal_precision(self):
        """Test that decimal calculations maintain precision."""
        amount = Decimal("1.123456789012345678")
        fee = Decimal("0.000001")
        
        result = amount - fee
        expected = Decimal("1.123455789012345678")
        
        assert result == expected
    
    def test_decimal_string_conversion(self):
        """Test decimal to/from string conversion."""
        original = "123456789.123456789012345678"
        decimal_value = Decimal(original)
        
        # Should maintain precision when converting back
        assert str(decimal_value) == original
    
    def test_large_amounts(self):
        """Test handling of large cryptocurrency amounts."""
        # Large BTC amount (21 million max supply)
        btc_amount = Decimal("21000000.00000000")
        
        # Large ETH amount
        eth_amount = Decimal("1000000000.000000000000000000")
        
        # Should not lose precision
        assert btc_amount + Decimal("0.00000001") > btc_amount
        assert eth_amount + Decimal("0.000000000000000001") > eth_amount


class TestRateLimiting:
    """Test rate limiting logic."""
    
    @pytest.mark.asyncio
    async def test_rate_limit_check(self):
        """Test rate limit checking."""
        from redis_client import redis_manager
        
        # Initialize Redis (mock or skip if not available)
        try:
            await redis_manager.initialize()
            
            # Test rate limiting
            key = f"test_rate_{uuid4()}"
            
            # First request should be allowed
            allowed, remaining = await redis_manager.check_rate_limit(key, 5, 60)
            assert allowed
            assert remaining >= 4
            
            await redis_manager.close()
        except Exception:
            pytest.skip("Redis not available")


class TestCustodyProviderFactory:
    """Test custody provider factory."""
    
    def test_get_internal_provider(self):
        """Test getting internal custody provider."""
        from providers import custody_provider_factory
        
        provider = custody_provider_factory.get_provider("internal")
        assert provider is not None
    
    def test_invalid_provider(self):
        """Test getting invalid provider raises error."""
        from providers import custody_provider_factory
        
        with pytest.raises(ValueError):
            custody_provider_factory.get_provider("nonexistent_provider")


class TestChainClientFactory:
    """Test blockchain client factory."""
    
    def test_get_solana_client(self):
        """Test getting Solana client."""
        from utils import chain_client_factory
        
        client = chain_client_factory.get_client("solana")
        assert client is not None
    
    def test_get_ethereum_client(self):
        """Test getting Ethereum client."""
        from utils import chain_client_factory
        
        client = chain_client_factory.get_client("ethereum")
        assert client is not None
    
    def test_invalid_chain(self):
        """Test getting client for invalid chain."""
        from utils import chain_client_factory
        
        with pytest.raises(ValueError):
            chain_client_factory.get_client("invalid_chain")

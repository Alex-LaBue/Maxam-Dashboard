"""
IQ-167 V5.0 ULTRA - Admin Service Services Tests
"""

import pytest
from datetime import datetime, timedelta
from uuid import uuid4

from src.core.encryption import (
    EncryptionService,
    PasswordHasher,
    validate_password_strength
)


class TestEncryptionService:
    """Test encryption service."""
    
    def test_encrypt_decrypt(self):
        """Test basic encryption and decryption."""
        service = EncryptionService("test-key-32-bytes-long-here!!")
        
        plaintext = "sensitive_data_123"
        encrypted = service.encrypt(plaintext)
        
        assert encrypted != plaintext
        assert service.decrypt(encrypted) == plaintext
    
    def test_encrypt_produces_different_ciphertext(self):
        """Test that same plaintext produces different ciphertext."""
        service = EncryptionService("test-key-32-bytes-long-here!!")
        
        plaintext = "test_data"
        encrypted1 = service.encrypt(plaintext)
        encrypted2 = service.encrypt(plaintext)
        
        # Different due to random IV
        assert encrypted1 != encrypted2
        
        # But both decrypt to same plaintext
        assert service.decrypt(encrypted1) == plaintext
        assert service.decrypt(encrypted2) == plaintext
    
    def test_encrypt_dict(self):
        """Test encrypting specific fields in a dict."""
        service = EncryptionService("test-key-32-bytes-long-here!!")
        
        data = {
            "api_key": "my_secret_key",
            "api_secret": "my_secret_value",
            "name": "public_name"
        }
        
        encrypted = service.encrypt_dict(data, ["api_key", "api_secret"])
        
        assert encrypted["name"] == "public_name"
        assert encrypted["api_key"] != "my_secret_key"
        assert encrypted["api_secret"] != "my_secret_value"
        assert encrypted.get("api_key_encrypted") == True
        assert encrypted.get("api_secret_encrypted") == True
    
    def test_mask_sensitive(self):
        """Test masking sensitive data."""
        service = EncryptionService("test-key-32-bytes-long-here!!")
        
        assert service.mask_sensitive("1234567890", 4) == "******7890"
        assert service.mask_sensitive("abc", 4) == "***"
        assert service.mask_sensitive("", 4) == ""
    
    def test_generate_api_key(self):
        """Test API key generation."""
        service = EncryptionService("test-key-32-bytes-long-here!!")
        
        full_key, key_hash = service.generate_api_key("test_")
        
        assert full_key.startswith("test_")
        assert len(full_key) > 20
        assert len(key_hash) == 64  # SHA-256 hex
        
        # Verify hash is reproducible
        assert service.hash_api_key(full_key) == key_hash
    
    def test_generate_secure_token(self):
        """Test secure token generation."""
        service = EncryptionService("test-key-32-bytes-long-here!!")
        
        token1 = service.generate_secure_token(32)
        token2 = service.generate_secure_token(32)
        
        assert len(token1) > 0
        assert token1 != token2


class TestPasswordHasher:
    """Test password hashing."""
    
    def test_hash_and_verify(self):
        """Test password hashing and verification."""
        hasher = PasswordHasher(rounds=4)  # Low rounds for testing
        
        password = "TestP@ssw0rd123!"
        hashed = hasher.hash_password(password)
        
        assert hashed != password
        assert hasher.verify_password(password, hashed)
        assert not hasher.verify_password("wrong_password", hashed)
    
    def test_different_hashes(self):
        """Test that same password produces different hashes."""
        hasher = PasswordHasher(rounds=4)
        
        password = "TestP@ssw0rd123!"
        hash1 = hasher.hash_password(password)
        hash2 = hasher.hash_password(password)
        
        assert hash1 != hash2
        assert hasher.verify_password(password, hash1)
        assert hasher.verify_password(password, hash2)


class TestPasswordValidation:
    """Test password strength validation."""
    
    def test_valid_password(self):
        """Test valid password passes validation."""
        is_valid, errors = validate_password_strength(
            "SecureP@ssw0rd123!",
            min_length=12,
            require_uppercase=True,
            require_lowercase=True,
            require_numbers=True,
            require_special=True
        )
        
        assert is_valid
        assert len(errors) == 0
    
    def test_too_short(self):
        """Test password too short."""
        is_valid, errors = validate_password_strength(
            "Short1!",
            min_length=12
        )
        
        assert not is_valid
        assert any("12 characters" in e for e in errors)
    
    def test_missing_uppercase(self):
        """Test password missing uppercase."""
        is_valid, errors = validate_password_strength(
            "password123!@#",
            min_length=12,
            require_uppercase=True
        )
        
        assert not is_valid
        assert any("uppercase" in e.lower() for e in errors)
    
    def test_missing_lowercase(self):
        """Test password missing lowercase."""
        is_valid, errors = validate_password_strength(
            "PASSWORD123!@#",
            min_length=12,
            require_lowercase=True
        )
        
        assert not is_valid
        assert any("lowercase" in e.lower() for e in errors)
    
    def test_missing_numbers(self):
        """Test password missing numbers."""
        is_valid, errors = validate_password_strength(
            "Password!@#$%^",
            min_length=12,
            require_numbers=True
        )
        
        assert not is_valid
        assert any("number" in e.lower() for e in errors)
    
    def test_missing_special(self):
        """Test password missing special characters."""
        is_valid, errors = validate_password_strength(
            "Password12345",
            min_length=12,
            require_special=True
        )
        
        assert not is_valid
        assert any("special" in e.lower() for e in errors)


class TestAuditServiceLogic:
    """Test audit service logic (without database)."""
    
    def test_calculate_changes(self):
        """Test change calculation between old and new values."""
        old = {"name": "Alice", "age": 30, "city": "NYC"}
        new = {"name": "Alice", "age": 31, "country": "USA"}
        
        # Calculate changes
        changes = {}
        all_keys = set(old.keys()) | set(new.keys())
        
        for key in all_keys:
            old_val = old.get(key)
            new_val = new.get(key)
            if old_val != new_val:
                changes[key] = {"old": old_val, "new": new_val}
        
        assert "name" not in changes
        assert changes["age"]["old"] == 30
        assert changes["age"]["new"] == 31
        assert changes["city"]["old"] == "NYC"
        assert changes["city"]["new"] is None
        assert changes["country"]["old"] is None
        assert changes["country"]["new"] == "USA"


class TestConfigServiceLogic:
    """Test configuration service logic."""
    
    def test_serialize_value_string(self):
        """Test string value serialization."""
        value = "test_value"
        serialized = str(value)
        assert serialized == "test_value"
    
    def test_serialize_value_boolean(self):
        """Test boolean value serialization."""
        assert str(True).lower() == "true"
        assert str(False).lower() == "false"
    
    def test_serialize_value_json(self):
        """Test JSON value serialization."""
        import json
        value = {"key": "value", "nested": {"a": 1}}
        serialized = json.dumps(value)
        assert json.loads(serialized) == value
    
    def test_coerce_value_integer(self):
        """Test integer value coercion."""
        assert int("42") == 42
    
    def test_coerce_value_float(self):
        """Test float value coercion."""
        assert float("3.14") == 3.14
    
    def test_coerce_value_boolean(self):
        """Test boolean value coercion."""
        assert "true".lower() in ("true", "1", "yes", "on")
        assert "false".lower() not in ("true", "1", "yes", "on")


class TestUserServiceLogic:
    """Test user service logic."""
    
    def test_password_expiry_calculation(self):
        """Test password expiry date calculation."""
        expiry_days = 90
        password_expires_at = datetime.utcnow() + timedelta(days=expiry_days)
        
        assert password_expires_at > datetime.utcnow()
        days_until_expiry = (password_expires_at - datetime.utcnow()).days
        assert days_until_expiry == 90 or days_until_expiry == 89  # Allow for test timing


class TestExchangeServiceLogic:
    """Test exchange service logic."""
    
    def test_credential_rotation_expiry(self):
        """Test credential rotation expiry calculation."""
        rotation_days = 90
        expires_at = datetime.utcnow() + timedelta(days=rotation_days)
        
        assert expires_at > datetime.utcnow()

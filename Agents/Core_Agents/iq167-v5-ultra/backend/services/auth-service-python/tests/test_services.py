"""
IQ-167 V5.0 ULTRA - Authentication Service Unit Tests
"""

import pytest
from datetime import datetime, timedelta
from uuid import uuid4

from utils import password_manager, jwt_manager, totp_manager
from utils.password_utils import hash_token, constant_time_compare


class TestPasswordManager:
    """Test password management utilities."""
    
    def test_hash_password(self):
        """Test password hashing."""
        password = "TestPassword123!"
        hashed = password_manager.hash_password(password)
        
        assert hashed is not None
        assert hashed != password
        assert hashed.startswith("$2b$")
    
    def test_verify_password(self):
        """Test password verification."""
        password = "TestPassword123!"
        hashed = password_manager.hash_password(password)
        
        assert password_manager.verify_password(password, hashed) is True
        assert password_manager.verify_password("wrong", hashed) is False
    
    def test_different_hashes_same_password(self):
        """Test that same password produces different hashes."""
        password = "TestPassword123!"
        hash1 = password_manager.hash_password(password)
        hash2 = password_manager.hash_password(password)
        
        assert hash1 != hash2
        assert password_manager.verify_password(password, hash1) is True
        assert password_manager.verify_password(password, hash2) is True
    
    def test_validate_password_strong(self):
        """Test strong password validation."""
        password = "StrongP@ssw0rd123!"
        is_valid, errors = password_manager.validate_password(password)
        
        assert is_valid is True
        assert len(errors) == 0
    
    def test_validate_password_too_short(self):
        """Test password too short."""
        password = "Short1!"
        is_valid, errors = password_manager.validate_password(password)
        
        assert is_valid is False
        assert any("at least" in e for e in errors)
    
    def test_validate_password_missing_uppercase(self):
        """Test password missing uppercase."""
        password = "lowercase123!"
        is_valid, errors = password_manager.validate_password(password)
        
        assert is_valid is False
        assert any("uppercase" in e for e in errors)
    
    def test_validate_password_missing_lowercase(self):
        """Test password missing lowercase."""
        password = "UPPERCASE123!"
        is_valid, errors = password_manager.validate_password(password)
        
        assert is_valid is False
        assert any("lowercase" in e for e in errors)
    
    def test_validate_password_missing_number(self):
        """Test password missing number."""
        password = "NoNumbersHere!"
        is_valid, errors = password_manager.validate_password(password)
        
        assert is_valid is False
        assert any("number" in e for e in errors)
    
    def test_validate_password_missing_special(self):
        """Test password missing special character."""
        password = "NoSpecial123"
        is_valid, errors = password_manager.validate_password(password)
        
        assert is_valid is False
        assert any("special" in e for e in errors)
    
    def test_calculate_password_strength(self):
        """Test password strength calculation."""
        weak = "weak"
        strong = "VeryStr0ng!P@ssw0rd#2024"
        
        weak_score, weak_rating = password_manager.calculate_password_strength(weak)
        strong_score, strong_rating = password_manager.calculate_password_strength(strong)
        
        assert weak_score < strong_score
        assert weak_rating in ["very_weak", "weak"]
        assert strong_rating in ["good", "strong"]
    
    def test_generate_temporary_password(self):
        """Test temporary password generation."""
        temp_password = password_manager.generate_temporary_password()
        
        assert len(temp_password) == 16
        is_valid, _ = password_manager.validate_password(temp_password)
        assert is_valid is True


class TestJWTManager:
    """Test JWT token utilities."""
    
    def test_create_access_token(self):
        """Test access token creation."""
        user_id = str(uuid4())
        email = "test@example.com"
        
        token, jti, expires_at = jwt_manager.create_access_token(
            user_id, email, roles=["user"], permissions=["test:read"]
        )
        
        assert token is not None
        assert jti is not None
        assert expires_at > datetime.utcnow()
    
    def test_verify_access_token(self):
        """Test access token verification."""
        user_id = str(uuid4())
        email = "test@example.com"
        
        token, _, _ = jwt_manager.create_access_token(user_id, email)
        payload = jwt_manager.verify_access_token(token)
        
        assert payload is not None
        assert payload["sub"] == user_id
        assert payload["email"] == email
        assert payload["type"] == "access"
    
    def test_create_refresh_token(self):
        """Test refresh token creation."""
        user_id = str(uuid4())
        
        token, jti, family, expires_at = jwt_manager.create_refresh_token(user_id)
        
        assert token is not None
        assert jti is not None
        assert family is not None
        assert expires_at > datetime.utcnow()
    
    def test_verify_refresh_token(self):
        """Test refresh token verification."""
        user_id = str(uuid4())
        
        token, _, _, _ = jwt_manager.create_refresh_token(user_id)
        payload = jwt_manager.verify_refresh_token(token)
        
        assert payload is not None
        assert payload["sub"] == user_id
        assert payload["type"] == "refresh"
    
    def test_create_mfa_temp_token(self):
        """Test MFA temporary token creation."""
        user_id = str(uuid4())
        email = "test@example.com"
        
        token, jti, expires_at = jwt_manager.create_mfa_temp_token(
            user_id, email, "totp"
        )
        
        assert token is not None
        assert jti is not None
        assert expires_at > datetime.utcnow()
    
    def test_verify_invalid_token(self):
        """Test invalid token verification."""
        payload = jwt_manager.verify_access_token("invalid_token")
        assert payload is None
    
    def test_verify_wrong_token_type(self):
        """Test verifying token with wrong type."""
        user_id = str(uuid4())
        
        refresh_token, _, _, _ = jwt_manager.create_refresh_token(user_id)
        payload = jwt_manager.verify_access_token(refresh_token)
        
        assert payload is None  # Should reject refresh token
    
    def test_get_token_jti(self):
        """Test extracting JTI from token."""
        user_id = str(uuid4())
        token, expected_jti, _ = jwt_manager.create_access_token(user_id, "test@example.com")
        
        jti = jwt_manager.get_token_jti(token)
        assert jti == expected_jti
    
    def test_get_token_expiry(self):
        """Test extracting expiry from token."""
        user_id = str(uuid4())
        token, _, expected_expiry = jwt_manager.create_access_token(user_id, "test@example.com")
        
        expiry = jwt_manager.get_token_expiry(token)
        assert expiry is not None
        # Allow 1 second tolerance
        assert abs((expiry - expected_expiry).total_seconds()) < 1


class TestTOTPManager:
    """Test TOTP utilities."""
    
    def test_generate_secret(self):
        """Test secret generation."""
        secret = totp_manager.generate_secret()
        
        assert secret is not None
        assert len(secret) == 32  # Base32 encoded 20 bytes
    
    def test_generate_totp(self):
        """Test TOTP code generation."""
        secret = totp_manager.generate_secret()
        code = totp_manager.generate_totp(secret)
        
        assert code is not None
        assert len(code) == 6
        assert code.isdigit()
    
    def test_verify_totp(self):
        """Test TOTP verification."""
        secret = totp_manager.generate_secret()
        code = totp_manager.generate_totp(secret)
        
        is_valid, drift = totp_manager.verify_totp(secret, code)
        
        assert is_valid is True
        assert drift == 0
    
    def test_verify_totp_invalid(self):
        """Test invalid TOTP verification."""
        secret = totp_manager.generate_secret()
        
        is_valid, _ = totp_manager.verify_totp(secret, "000000")
        
        assert is_valid is False
    
    def test_get_provisioning_uri(self):
        """Test provisioning URI generation."""
        secret = totp_manager.generate_secret()
        uri = totp_manager.get_provisioning_uri(secret, "test@example.com")
        
        assert uri.startswith("otpauth://totp/")
        assert secret in uri
        assert "test%40example.com" in uri
    
    def test_generate_backup_codes(self):
        """Test backup code generation."""
        codes = totp_manager.generate_backup_codes()
        
        assert len(codes) == 10  # Default count
        for code in codes:
            assert "-" in code  # Format: XXXX-XXXX-XXXX
    
    def test_verify_backup_code(self):
        """Test backup code verification."""
        codes = totp_manager.generate_backup_codes()
        hashed_codes = [totp_manager.hash_backup_code(c) for c in codes]
        
        is_valid, index = totp_manager.verify_backup_code(codes[0], hashed_codes)
        
        assert is_valid is True
        assert index == 0
    
    def test_get_remaining_time(self):
        """Test remaining time calculation."""
        remaining = totp_manager.get_remaining_time()
        
        assert 0 <= remaining <= 30  # TOTP interval


class TestHashUtilities:
    """Test hashing utilities."""
    
    def test_hash_token(self):
        """Test token hashing."""
        token = "test_token_12345"
        hashed = hash_token(token)
        
        assert hashed is not None
        assert hashed != token
        assert len(hashed) == 64  # SHA-256 hex
    
    def test_hash_token_deterministic(self):
        """Test that hash is deterministic."""
        token = "test_token"
        hash1 = hash_token(token)
        hash2 = hash_token(token)
        
        assert hash1 == hash2
    
    def test_constant_time_compare_equal(self):
        """Test constant-time comparison with equal strings."""
        a = "test_string_123"
        b = "test_string_123"
        
        assert constant_time_compare(a, b) is True
    
    def test_constant_time_compare_different(self):
        """Test constant-time comparison with different strings."""
        a = "string_a"
        b = "string_b"
        
        assert constant_time_compare(a, b) is False
    
    def test_constant_time_compare_different_length(self):
        """Test constant-time comparison with different lengths."""
        a = "short"
        b = "longer_string"
        
        assert constant_time_compare(a, b) is False

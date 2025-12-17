"""
IQ-167 V5.0 ULTRA - Encryption Service
AES-256-GCM encryption for sensitive data like exchange credentials.
"""

import base64
import hashlib
import hmac
import logging
import os
import secrets
from typing import Optional, Tuple

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import hashes, padding
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

logger = logging.getLogger(__name__)


class EncryptionService:
    """
    AES-256-GCM encryption service for sensitive data.
    
    Features:
    - AES-256-GCM authenticated encryption
    - Random IV per encryption
    - HMAC integrity verification
    - Key derivation from master key
    """
    
    def __init__(self, master_key: str):
        """
        Initialize encryption service.
        
        Args:
            master_key: Master encryption key (will be derived to 32 bytes)
        """
        # Derive a proper 32-byte key from the master key
        self._key = self._derive_key(master_key.encode())
        logger.info("Encryption service initialized")
    
    def _derive_key(self, master_key: bytes, salt: bytes = None) -> bytes:
        """Derive a 32-byte encryption key using PBKDF2."""
        if salt is None:
            salt = b"iq167_admin_salt_v5"  # Static salt for key derivation
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )
        return kdf.derive(master_key)
    
    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt plaintext using AES-256-GCM.
        
        Args:
            plaintext: String to encrypt
            
        Returns:
            Base64-encoded ciphertext with IV and auth tag
        """
        try:
            # Generate random IV (96 bits / 12 bytes for GCM)
            iv = os.urandom(12)
            
            # Create cipher
            cipher = Cipher(
                algorithms.AES(self._key),
                modes.GCM(iv),
                backend=default_backend()
            )
            encryptor = cipher.encryptor()
            
            # Encrypt
            ciphertext = encryptor.update(plaintext.encode()) + encryptor.finalize()
            
            # Combine IV + auth tag + ciphertext
            combined = iv + encryptor.tag + ciphertext
            
            # Base64 encode for storage
            return base64.b64encode(combined).decode()
            
        except Exception as e:
            logger.error(f"Encryption failed: {e}")
            raise ValueError("Encryption failed")
    
    def decrypt(self, encrypted_data: str) -> str:
        """
        Decrypt ciphertext using AES-256-GCM.
        
        Args:
            encrypted_data: Base64-encoded encrypted data
            
        Returns:
            Decrypted plaintext string
        """
        try:
            # Decode from base64
            combined = base64.b64decode(encrypted_data.encode())
            
            # Extract components
            iv = combined[:12]
            tag = combined[12:28]
            ciphertext = combined[28:]
            
            # Create cipher
            cipher = Cipher(
                algorithms.AES(self._key),
                modes.GCM(iv, tag),
                backend=default_backend()
            )
            decryptor = cipher.decryptor()
            
            # Decrypt
            plaintext = decryptor.update(ciphertext) + decryptor.finalize()
            
            return plaintext.decode()
            
        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            raise ValueError("Decryption failed - data may be corrupted or tampered")
    
    def encrypt_dict(self, data: dict, fields_to_encrypt: list) -> dict:
        """
        Encrypt specific fields in a dictionary.
        
        Args:
            data: Dictionary with data
            fields_to_encrypt: List of field names to encrypt
            
        Returns:
            Dictionary with specified fields encrypted
        """
        result = data.copy()
        for field in fields_to_encrypt:
            if field in result and result[field]:
                result[field] = self.encrypt(str(result[field]))
                result[f"{field}_encrypted"] = True
        return result
    
    def decrypt_dict(self, data: dict, fields_to_decrypt: list) -> dict:
        """
        Decrypt specific fields in a dictionary.
        
        Args:
            data: Dictionary with encrypted data
            fields_to_decrypt: List of field names to decrypt
            
        Returns:
            Dictionary with specified fields decrypted
        """
        result = data.copy()
        for field in fields_to_decrypt:
            if field in result and result.get(f"{field}_encrypted"):
                result[field] = self.decrypt(result[field])
                del result[f"{field}_encrypted"]
        return result
    
    def hash_api_key(self, api_key: str) -> str:
        """
        Create a secure hash of an API key for storage.
        Uses SHA-256 with a salt.
        
        Args:
            api_key: The API key to hash
            
        Returns:
            Hex-encoded hash
        """
        salt = b"iq167_apikey_salt_v5"
        return hashlib.pbkdf2_hmac(
            'sha256',
            api_key.encode(),
            salt,
            100000
        ).hex()
    
    def generate_api_key(self, prefix: str = "iq167_") -> Tuple[str, str]:
        """
        Generate a new API key.
        
        Args:
            prefix: Prefix for the API key
            
        Returns:
            Tuple of (full_key, key_hash)
        """
        # Generate random bytes
        random_bytes = secrets.token_bytes(32)
        
        # Create key with prefix
        key_body = base64.urlsafe_b64encode(random_bytes).decode().rstrip('=')
        full_key = f"{prefix}{key_body}"
        
        # Hash for storage
        key_hash = self.hash_api_key(full_key)
        
        return full_key, key_hash
    
    def generate_secure_token(self, length: int = 32) -> str:
        """Generate a cryptographically secure random token."""
        return secrets.token_urlsafe(length)
    
    def constant_time_compare(self, a: str, b: str) -> bool:
        """Constant-time string comparison to prevent timing attacks."""
        return hmac.compare_digest(a.encode(), b.encode())
    
    def mask_sensitive(self, value: str, show_chars: int = 4) -> str:
        """
        Mask sensitive data for display.
        
        Args:
            value: The sensitive value
            show_chars: Number of characters to show at end
            
        Returns:
            Masked string like "****abcd"
        """
        if not value or len(value) <= show_chars:
            return "*" * len(value) if value else ""
        
        return "*" * (len(value) - show_chars) + value[-show_chars:]


class PasswordHasher:
    """
    Secure password hashing using bcrypt.
    """
    
    def __init__(self, rounds: int = 12):
        """
        Initialize password hasher.
        
        Args:
            rounds: bcrypt work factor (default 12)
        """
        import bcrypt
        self._rounds = rounds
        self._bcrypt = bcrypt
    
    def hash_password(self, password: str) -> str:
        """
        Hash a password using bcrypt.
        
        Args:
            password: Plain text password
            
        Returns:
            Hashed password string
        """
        salt = self._bcrypt.gensalt(rounds=self._rounds)
        hashed = self._bcrypt.hashpw(password.encode(), salt)
        return hashed.decode()
    
    def verify_password(self, password: str, hashed: str) -> bool:
        """
        Verify a password against its hash.
        
        Args:
            password: Plain text password to verify
            hashed: Stored password hash
            
        Returns:
            True if password matches, False otherwise
        """
        try:
            return self._bcrypt.checkpw(password.encode(), hashed.encode())
        except Exception:
            return False
    
    def needs_rehash(self, hashed: str) -> bool:
        """Check if password hash needs to be updated (work factor changed)."""
        try:
            # Extract rounds from hash
            parts = hashed.split('$')
            if len(parts) >= 3:
                current_rounds = int(parts[2])
                return current_rounds != self._rounds
            return True
        except Exception:
            return True


def validate_password_strength(
    password: str,
    min_length: int = 12,
    require_uppercase: bool = True,
    require_lowercase: bool = True,
    require_numbers: bool = True,
    require_special: bool = True
) -> Tuple[bool, list]:
    """
    Validate password strength against requirements.
    
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    if len(password) < min_length:
        errors.append(f"Password must be at least {min_length} characters")
    
    if require_uppercase and not any(c.isupper() for c in password):
        errors.append("Password must contain at least one uppercase letter")
    
    if require_lowercase and not any(c.islower() for c in password):
        errors.append("Password must contain at least one lowercase letter")
    
    if require_numbers and not any(c.isdigit() for c in password):
        errors.append("Password must contain at least one number")
    
    if require_special:
        special_chars = set("!@#$%^&*()_+-=[]{}|;':\",./<>?`~")
        if not any(c in special_chars for c in password):
            errors.append("Password must contain at least one special character")
    
    return len(errors) == 0, errors

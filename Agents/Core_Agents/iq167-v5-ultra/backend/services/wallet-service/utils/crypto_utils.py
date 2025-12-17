"""
IQ-167 V5.0 ULTRA - Wallet Cryptography Utilities
Secure key generation, encryption, and signing operations.
"""

import base64
import hashlib
import hmac
import logging
import os
import secrets
from typing import Optional, Tuple, Dict, Any, List
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.backends import default_backend

from config import settings

logger = logging.getLogger(__name__)


class EncryptionManager:
    """Manager for encryption operations."""
    
    def __init__(self):
        self._key = self._derive_key(
            settings.ENCRYPTION_KEY.encode(),
            settings.KEY_DERIVATION_SALT.encode()
        )
        self._fernet = Fernet(base64.urlsafe_b64encode(self._key[:32]))
        self._aesgcm = AESGCM(self._key[:32])
    
    def _derive_key(self, password: bytes, salt: bytes) -> bytes:
        """Derive encryption key from password using PBKDF2."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )
        return kdf.derive(password)
    
    def encrypt(self, plaintext: str) -> str:
        """Encrypt plaintext using Fernet (symmetric encryption)."""
        if not plaintext:
            return ""
        encrypted = self._fernet.encrypt(plaintext.encode())
        return base64.urlsafe_b64encode(encrypted).decode()
    
    def decrypt(self, ciphertext: str) -> str:
        """Decrypt ciphertext using Fernet."""
        if not ciphertext:
            return ""
        try:
            decoded = base64.urlsafe_b64decode(ciphertext.encode())
            decrypted = self._fernet.decrypt(decoded)
            return decrypted.decode()
        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            raise ValueError("Decryption failed")
    
    def encrypt_bytes(self, data: bytes) -> bytes:
        """Encrypt bytes using AES-GCM."""
        nonce = os.urandom(12)
        ciphertext = self._aesgcm.encrypt(nonce, data, None)
        return nonce + ciphertext
    
    def decrypt_bytes(self, data: bytes) -> bytes:
        """Decrypt bytes using AES-GCM."""
        if len(data) < 12:
            raise ValueError("Invalid encrypted data")
        nonce = data[:12]
        ciphertext = data[12:]
        return self._aesgcm.decrypt(nonce, ciphertext, None)
    
    def encrypt_private_key(self, private_key: bytes, key_password: Optional[str] = None) -> str:
        """Encrypt a private key for secure storage."""
        if key_password:
            # Additional encryption layer with user password
            salt = os.urandom(16)
            derived_key = self._derive_key(key_password.encode(), salt)
            aesgcm = AESGCM(derived_key)
            nonce = os.urandom(12)
            encrypted = aesgcm.encrypt(nonce, private_key, None)
            # Format: salt + nonce + encrypted
            combined = salt + nonce + encrypted
            # Then encrypt again with master key
            final = self.encrypt_bytes(combined)
        else:
            final = self.encrypt_bytes(private_key)
        
        return base64.urlsafe_b64encode(final).decode()
    
    def decrypt_private_key(self, encrypted_key: str, key_password: Optional[str] = None) -> bytes:
        """Decrypt a private key."""
        data = base64.urlsafe_b64decode(encrypted_key.encode())
        decrypted = self.decrypt_bytes(data)
        
        if key_password:
            # Extract salt, nonce, and ciphertext
            salt = decrypted[:16]
            nonce = decrypted[16:28]
            ciphertext = decrypted[28:]
            
            # Derive key from password
            derived_key = self._derive_key(key_password.encode(), salt)
            aesgcm = AESGCM(derived_key)
            return aesgcm.decrypt(nonce, ciphertext, None)
        
        return decrypted


class KeyGenerator:
    """Generator for cryptographic keys."""
    
    @staticmethod
    def generate_random_bytes(length: int = 32) -> bytes:
        """Generate cryptographically secure random bytes."""
        return secrets.token_bytes(length)
    
    @staticmethod
    def generate_hex_key(length: int = 32) -> str:
        """Generate a random hex key."""
        return secrets.token_hex(length)
    
    @staticmethod
    def generate_api_key() -> str:
        """Generate a secure API key."""
        return f"wlt_{secrets.token_urlsafe(32)}"
    
    @staticmethod
    def generate_internal_id() -> str:
        """Generate internal transaction/request ID."""
        import uuid
        return f"int_{uuid.uuid4().hex[:16]}_{secrets.token_hex(4)}"


class HashUtils:
    """Hashing utilities."""
    
    @staticmethod
    def sha256(data: bytes) -> bytes:
        """Calculate SHA256 hash."""
        return hashlib.sha256(data).digest()
    
    @staticmethod
    def sha256_hex(data: bytes) -> str:
        """Calculate SHA256 hash as hex string."""
        return hashlib.sha256(data).hexdigest()
    
    @staticmethod
    def double_sha256(data: bytes) -> bytes:
        """Calculate double SHA256 (Bitcoin-style)."""
        return hashlib.sha256(hashlib.sha256(data).digest()).digest()
    
    @staticmethod
    def keccak256(data: bytes) -> bytes:
        """Calculate Keccak-256 hash (Ethereum-style)."""
        from Crypto.Hash import keccak
        k = keccak.new(digest_bits=256)
        k.update(data)
        return k.digest()
    
    @staticmethod
    def ripemd160(data: bytes) -> bytes:
        """Calculate RIPEMD-160 hash."""
        h = hashlib.new('ripemd160')
        h.update(data)
        return h.digest()
    
    @staticmethod
    def hash160(data: bytes) -> bytes:
        """Calculate Hash160 (SHA256 + RIPEMD160)."""
        return HashUtils.ripemd160(HashUtils.sha256(data))
    
    @staticmethod
    def hmac_sha256(key: bytes, message: bytes) -> bytes:
        """Calculate HMAC-SHA256."""
        return hmac.new(key, message, hashlib.sha256).digest()
    
    @staticmethod
    def hmac_sha512(key: bytes, message: bytes) -> bytes:
        """Calculate HMAC-SHA512."""
        return hmac.new(key, message, hashlib.sha512).digest()


class AddressUtils:
    """Address derivation and validation utilities."""
    
    @staticmethod
    def is_valid_ethereum_address(address: str) -> bool:
        """Validate Ethereum address format."""
        if not address or not address.startswith("0x"):
            return False
        if len(address) != 42:
            return False
        try:
            int(address, 16)
            return True
        except ValueError:
            return False
    
    @staticmethod
    def is_valid_bitcoin_address(address: str) -> bool:
        """Validate Bitcoin address format (basic check)."""
        if not address:
            return False
        # Legacy addresses start with 1 or 3
        # SegWit addresses start with bc1
        if address.startswith("1") or address.startswith("3"):
            return 25 <= len(address) <= 34
        if address.startswith("bc1"):
            return 42 <= len(address) <= 62
        return False
    
    @staticmethod
    def is_valid_solana_address(address: str) -> bool:
        """Validate Solana address format."""
        if not address:
            return False
        # Solana addresses are base58 encoded, 32-44 characters
        try:
            import base58
            decoded = base58.b58decode(address)
            return len(decoded) == 32
        except:
            return False
    
    @staticmethod
    def checksum_ethereum_address(address: str) -> str:
        """Convert Ethereum address to checksum format."""
        if not address.startswith("0x"):
            address = "0x" + address
        address = address.lower()[2:]
        
        # Calculate checksum
        hash_bytes = HashUtils.keccak256(address.encode()).hex()
        
        checksummed = "0x"
        for i, char in enumerate(address):
            if char in "0123456789":
                checksummed += char
            elif int(hash_bytes[i], 16) >= 8:
                checksummed += char.upper()
            else:
                checksummed += char.lower()
        
        return checksummed
    
    @staticmethod
    def derive_ethereum_address(public_key: bytes) -> str:
        """Derive Ethereum address from public key."""
        # Remove prefix if present (0x04 for uncompressed)
        if len(public_key) == 65 and public_key[0] == 4:
            public_key = public_key[1:]
        
        # Keccak-256 hash of public key
        address_bytes = HashUtils.keccak256(public_key)[-20:]
        address = "0x" + address_bytes.hex()
        
        return AddressUtils.checksum_ethereum_address(address)


class SignatureUtils:
    """Signature verification utilities."""
    
    @staticmethod
    def verify_message_signature_ethereum(
        message: str,
        signature: str,
        expected_address: str
    ) -> bool:
        """Verify an Ethereum signed message."""
        try:
            from eth_account.messages import encode_defunct
            from eth_account import Account
            
            message_hash = encode_defunct(text=message)
            recovered_address = Account.recover_message(message_hash, signature=signature)
            
            return recovered_address.lower() == expected_address.lower()
        except Exception as e:
            logger.error(f"Signature verification failed: {e}")
            return False
    
    @staticmethod
    def verify_ed25519_signature(
        message: bytes,
        signature: bytes,
        public_key: bytes
    ) -> bool:
        """Verify an Ed25519 signature (Solana-style)."""
        try:
            from nacl.signing import VerifyKey
            from nacl.exceptions import BadSignature
            
            verify_key = VerifyKey(public_key)
            verify_key.verify(message, signature)
            return True
        except BadSignature:
            return False
        except Exception as e:
            logger.error(f"Ed25519 verification failed: {e}")
            return False


class HDWalletUtils:
    """Hierarchical Deterministic wallet utilities."""
    
    @staticmethod
    def generate_mnemonic(strength: int = 256) -> str:
        """Generate BIP-39 mnemonic phrase."""
        try:
            from mnemonic import Mnemonic
            mnemo = Mnemonic("english")
            return mnemo.generate(strength=strength)
        except ImportError:
            logger.warning("mnemonic library not installed")
            # Fallback to raw entropy
            entropy = secrets.token_bytes(strength // 8)
            return base64.b64encode(entropy).decode()
    
    @staticmethod
    def mnemonic_to_seed(mnemonic: str, passphrase: str = "") -> bytes:
        """Convert mnemonic to seed."""
        try:
            from mnemonic import Mnemonic
            mnemo = Mnemonic("english")
            return mnemo.to_seed(mnemonic, passphrase)
        except ImportError:
            logger.warning("mnemonic library not installed")
            return HashUtils.hmac_sha512(
                passphrase.encode() or b"mnemonic",
                mnemonic.encode()
            )
    
    @staticmethod
    def derive_path(seed: bytes, path: str) -> Tuple[bytes, bytes]:
        """Derive key pair from seed and BIP-32/44 path."""
        # This is a simplified implementation
        # Production should use proper BIP-32 derivation
        try:
            from bip32 import BIP32
            bip32 = BIP32.from_seed(seed)
            
            # Parse path like m/44'/60'/0'/0/0
            private_key = bip32.get_privkey_from_path(path)
            public_key = bip32.get_pubkey_from_path(path)
            
            return private_key, public_key
        except ImportError:
            logger.warning("bip32 library not installed")
            # Simplified derivation for fallback
            path_hash = HashUtils.hmac_sha512(seed, path.encode())
            return path_hash[:32], path_hash[32:]


# Global instances
encryption_manager = EncryptionManager()
key_generator = KeyGenerator()
hash_utils = HashUtils()
address_utils = AddressUtils()
signature_utils = SignatureUtils()
hd_wallet_utils = HDWalletUtils()

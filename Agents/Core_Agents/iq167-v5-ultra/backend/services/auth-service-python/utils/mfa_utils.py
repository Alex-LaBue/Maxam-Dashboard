"""
IQ-167 V5.0 ULTRA - Multi-Factor Authentication Utilities
"""

import base64
import hashlib
import hmac
import logging
import secrets
import struct
import time
from typing import Tuple, List, Optional
from urllib.parse import quote

from config import settings

logger = logging.getLogger(__name__)


class TOTPManager:
    """Time-based One-Time Password (TOTP) management."""
    
    def __init__(self):
        self.issuer = settings.MFA_ISSUER_NAME
        self.digits = settings.MFA_TOTP_DIGITS
        self.interval = settings.MFA_TOTP_INTERVAL
        self.backup_codes_count = settings.MFA_BACKUP_CODES_COUNT
        self.recovery_code_length = settings.MFA_RECOVERY_CODE_LENGTH
    
    def generate_secret(self) -> str:
        """
        Generate a new TOTP secret.
        Returns base32-encoded secret.
        """
        # Generate 20 bytes (160 bits) of random data
        secret_bytes = secrets.token_bytes(20)
        # Encode as base32
        secret = base64.b32encode(secret_bytes).decode('utf-8')
        return secret
    
    def generate_totp(self, secret: str, timestamp: int = None) -> str:
        """
        Generate TOTP code for given secret and timestamp.
        """
        if timestamp is None:
            timestamp = int(time.time())
        
        # Decode base32 secret
        try:
            key = base64.b32decode(secret.upper())
        except Exception as e:
            logger.error(f"Invalid secret format: {e}")
            return ""
        
        # Calculate time step
        time_step = timestamp // self.interval
        
        # Generate HMAC-SHA1
        time_bytes = struct.pack('>Q', time_step)
        hmac_hash = hmac.new(key, time_bytes, hashlib.sha1).digest()
        
        # Dynamic truncation
        offset = hmac_hash[-1] & 0x0F
        code_bytes = hmac_hash[offset:offset + 4]
        code_int = struct.unpack('>I', code_bytes)[0] & 0x7FFFFFFF
        
        # Get desired number of digits
        code = str(code_int % (10 ** self.digits)).zfill(self.digits)
        
        return code
    
    def verify_totp(
        self,
        secret: str,
        code: str,
        window: int = 1
    ) -> Tuple[bool, int]:
        """
        Verify TOTP code.
        Returns (is_valid, time_drift).
        
        Window parameter allows for clock drift (default ±1 interval).
        """
        current_time = int(time.time())
        
        # Check current and adjacent time windows
        for drift in range(-window, window + 1):
            check_time = current_time + (drift * self.interval)
            expected_code = self.generate_totp(secret, check_time)
            
            if hmac.compare_digest(code, expected_code):
                return True, drift
        
        return False, 0
    
    def get_provisioning_uri(
        self,
        secret: str,
        account_name: str,
        issuer: str = None
    ) -> str:
        """
        Generate otpauth:// URI for QR code scanning.
        """
        issuer = issuer or self.issuer
        
        # URL encode parameters
        account = quote(account_name, safe='')
        issuer_encoded = quote(issuer, safe='')
        
        uri = (
            f"otpauth://totp/{issuer_encoded}:{account}"
            f"?secret={secret}"
            f"&issuer={issuer_encoded}"
            f"&digits={self.digits}"
            f"&period={self.interval}"
            f"&algorithm=SHA1"
        )
        
        return uri
    
    def generate_backup_codes(self) -> List[str]:
        """
        Generate backup/recovery codes.
        Returns list of codes.
        """
        codes = []
        for _ in range(self.backup_codes_count):
            # Generate code in format: XXXX-XXXX-XXXX
            code_parts = []
            for _ in range(3):
                part = secrets.token_hex(2).upper()
                code_parts.append(part)
            code = '-'.join(code_parts)
            codes.append(code)
        
        return codes
    
    def hash_backup_code(self, code: str) -> str:
        """Hash a backup code for storage."""
        # Normalize code (remove dashes, uppercase)
        normalized = code.replace('-', '').upper()
        return hashlib.sha256(normalized.encode()).hexdigest()
    
    def verify_backup_code(self, code: str, hashed_codes: List[str]) -> Tuple[bool, int]:
        """
        Verify a backup code.
        Returns (is_valid, index_of_used_code).
        """
        hashed = self.hash_backup_code(code)
        
        for i, stored_hash in enumerate(hashed_codes):
            if hmac.compare_digest(hashed, stored_hash):
                return True, i
        
        return False, -1
    
    def generate_recovery_code(self) -> str:
        """Generate a single recovery code."""
        return secrets.token_urlsafe(self.recovery_code_length)
    
    def get_remaining_time(self) -> int:
        """Get seconds remaining until current TOTP expires."""
        current_time = int(time.time())
        return self.interval - (current_time % self.interval)


class SMSVerification:
    """SMS-based verification (placeholder for external service integration)."""
    
    def __init__(self):
        self.code_length = 6
        self.code_expiry = 300  # 5 minutes
    
    def generate_code(self) -> str:
        """Generate a numeric verification code."""
        return ''.join(secrets.choice('0123456789') for _ in range(self.code_length))
    
    async def send_code(self, phone_number: str, code: str) -> bool:
        """
        Send verification code via SMS.
        This is a placeholder - integrate with actual SMS provider.
        """
        # TODO: Integrate with Twilio, AWS SNS, or other SMS provider
        logger.info(f"SMS code would be sent to {phone_number}: {code}")
        return True


class EmailVerification:
    """Email-based verification (placeholder for external service integration)."""
    
    def __init__(self):
        self.code_length = 6
        self.code_expiry = 600  # 10 minutes
    
    def generate_code(self) -> str:
        """Generate a numeric verification code."""
        return ''.join(secrets.choice('0123456789') for _ in range(self.code_length))
    
    async def send_code(self, email: str, code: str) -> bool:
        """
        Send verification code via email.
        This is a placeholder - integrate with notification service.
        """
        # TODO: Send via notification service
        logger.info(f"Email code would be sent to {email}: {code}")
        return True


class HardwareKeyVerification:
    """Hardware key (WebAuthn/FIDO2) verification placeholder."""
    
    def __init__(self):
        self.rp_id = "iq167.com"  # Relying party ID
        self.rp_name = "IQ-167 Trading Platform"
    
    def generate_challenge(self) -> str:
        """Generate a challenge for hardware key verification."""
        return secrets.token_urlsafe(32)
    
    async def verify_attestation(
        self,
        challenge: str,
        attestation: dict
    ) -> Tuple[bool, Optional[str]]:
        """
        Verify hardware key attestation (registration).
        Returns (is_valid, credential_id).
        
        This is a placeholder - implement WebAuthn verification.
        """
        # TODO: Implement WebAuthn attestation verification
        logger.info("Hardware key attestation verification not implemented")
        return False, None
    
    async def verify_assertion(
        self,
        challenge: str,
        credential_id: str,
        assertion: dict
    ) -> bool:
        """
        Verify hardware key assertion (authentication).
        
        This is a placeholder - implement WebAuthn verification.
        """
        # TODO: Implement WebAuthn assertion verification
        logger.info("Hardware key assertion verification not implemented")
        return False


# Global instances
totp_manager = TOTPManager()
sms_verification = SMSVerification()
email_verification = EmailVerification()
hardware_key_verification = HardwareKeyVerification()


def generate_qr_code_data(uri: str) -> str:
    """
    Generate QR code data URL for TOTP provisioning.
    Returns base64-encoded PNG image data URL.
    
    Note: Requires 'qrcode' and 'Pillow' packages.
    """
    try:
        import qrcode
        import io
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(uri)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        
        img_data = base64.b64encode(buffer.read()).decode('utf-8')
        return f"data:image/png;base64,{img_data}"
        
    except ImportError:
        logger.warning("qrcode/Pillow not installed - QR code generation unavailable")
        return ""
    except Exception as e:
        logger.error(f"QR code generation error: {e}")
        return ""

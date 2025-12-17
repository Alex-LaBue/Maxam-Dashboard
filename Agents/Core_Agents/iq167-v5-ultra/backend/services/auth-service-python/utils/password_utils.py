"""
IQ-167 V5.0 ULTRA - Password Management Utilities
"""

import logging
import re
import hashlib
import secrets
from typing import Tuple, List, Optional

import bcrypt

from config import settings

logger = logging.getLogger(__name__)


class PasswordManager:
    """Password hashing and validation utilities."""
    
    def __init__(self):
        self.min_length = settings.PASSWORD_MIN_LENGTH
        self.require_uppercase = settings.PASSWORD_REQUIRE_UPPERCASE
        self.require_lowercase = settings.PASSWORD_REQUIRE_LOWERCASE
        self.require_numbers = settings.PASSWORD_REQUIRE_NUMBERS
        self.require_special = settings.PASSWORD_REQUIRE_SPECIAL
        self.bcrypt_rounds = settings.PASSWORD_BCRYPT_ROUNDS
        self.history_count = settings.PASSWORD_HISTORY_COUNT
    
    def hash_password(self, password: str) -> str:
        """
        Hash a password using bcrypt.
        Returns the hashed password.
        """
        password_bytes = password.encode('utf-8')
        salt = bcrypt.gensalt(rounds=self.bcrypt_rounds)
        hashed = bcrypt.hashpw(password_bytes, salt)
        return hashed.decode('utf-8')
    
    def verify_password(self, password: str, password_hash: str) -> bool:
        """
        Verify a password against its hash.
        Returns True if password matches.
        """
        try:
            password_bytes = password.encode('utf-8')
            hash_bytes = password_hash.encode('utf-8')
            return bcrypt.checkpw(password_bytes, hash_bytes)
        except Exception as e:
            logger.error(f"Password verification error: {e}")
            return False
    
    def needs_rehash(self, password_hash: str) -> bool:
        """Check if password hash needs to be updated (e.g., rounds changed)."""
        try:
            hash_bytes = password_hash.encode('utf-8')
            # Extract rounds from hash
            # bcrypt hash format: $2b$rounds$salt+hash
            parts = password_hash.split('$')
            if len(parts) >= 3:
                current_rounds = int(parts[2])
                return current_rounds < self.bcrypt_rounds
            return False
        except Exception:
            return False
    
    def validate_password(self, password: str) -> Tuple[bool, List[str]]:
        """
        Validate password against policy requirements.
        Returns (is_valid, list_of_errors).
        """
        errors = []
        
        if len(password) < self.min_length:
            errors.append(f"Password must be at least {self.min_length} characters long")
        
        if self.require_uppercase and not re.search(r'[A-Z]', password):
            errors.append("Password must contain at least one uppercase letter")
        
        if self.require_lowercase and not re.search(r'[a-z]', password):
            errors.append("Password must contain at least one lowercase letter")
        
        if self.require_numbers and not re.search(r'\d', password):
            errors.append("Password must contain at least one number")
        
        if self.require_special and not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            errors.append("Password must contain at least one special character")
        
        # Check for common patterns
        if self._is_common_password(password):
            errors.append("Password is too common or easily guessable")
        
        # Check for sequential characters
        if self._has_sequential_chars(password):
            errors.append("Password contains sequential characters")
        
        # Check for repeated characters
        if self._has_repeated_chars(password):
            errors.append("Password contains too many repeated characters")
        
        return len(errors) == 0, errors
    
    def _is_common_password(self, password: str) -> bool:
        """Check if password is in common passwords list."""
        common_passwords = {
            "password", "123456", "12345678", "qwerty", "abc123",
            "monkey", "1234567", "letmein", "trustno1", "dragon",
            "baseball", "iloveyou", "master", "sunshine", "ashley",
            "foobar", "passw0rd", "shadow", "123123", "654321",
            "superman", "qazwsx", "michael", "football", "password1",
            "password123", "welcome", "welcome1", "admin", "login",
        }
        return password.lower() in common_passwords
    
    def _has_sequential_chars(self, password: str, min_seq: int = 4) -> bool:
        """Check for sequential characters (abc, 123, etc.)."""
        sequences = [
            'abcdefghijklmnopqrstuvwxyz',
            'ABCDEFGHIJKLMNOPQRSTUVWXYZ',
            '0123456789',
            'qwertyuiop',
            'asdfghjkl',
            'zxcvbnm',
        ]
        
        lower_password = password.lower()
        for seq in sequences:
            for i in range(len(seq) - min_seq + 1):
                if seq[i:i + min_seq] in lower_password:
                    return True
                # Check reverse
                if seq[i:i + min_seq][::-1] in lower_password:
                    return True
        
        return False
    
    def _has_repeated_chars(self, password: str, max_repeat: int = 3) -> bool:
        """Check for repeated characters."""
        for i in range(len(password) - max_repeat + 1):
            if len(set(password[i:i + max_repeat])) == 1:
                return True
        return False
    
    def check_password_history(
        self,
        password: str,
        password_hashes: List[str]
    ) -> bool:
        """
        Check if password was used recently.
        Returns True if password is NOT in history (i.e., can be used).
        """
        for old_hash in password_hashes[-self.history_count:]:
            if self.verify_password(password, old_hash):
                return False
        return True
    
    def generate_temporary_password(self, length: int = 16) -> str:
        """Generate a random temporary password that meets requirements."""
        # Character sets
        uppercase = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        lowercase = 'abcdefghijklmnopqrstuvwxyz'
        digits = '0123456789'
        special = '!@#$%^&*'
        
        # Ensure at least one of each required type
        password_chars = []
        
        if self.require_uppercase:
            password_chars.append(secrets.choice(uppercase))
        if self.require_lowercase:
            password_chars.append(secrets.choice(lowercase))
        if self.require_numbers:
            password_chars.append(secrets.choice(digits))
        if self.require_special:
            password_chars.append(secrets.choice(special))
        
        # Fill remaining length
        all_chars = uppercase + lowercase + digits + special
        remaining_length = length - len(password_chars)
        password_chars.extend(secrets.choice(all_chars) for _ in range(remaining_length))
        
        # Shuffle
        secrets.SystemRandom().shuffle(password_chars)
        
        return ''.join(password_chars)
    
    def calculate_password_strength(self, password: str) -> Tuple[int, str]:
        """
        Calculate password strength score (0-100) and rating.
        Returns (score, rating).
        """
        score = 0
        
        # Length scoring
        if len(password) >= 8:
            score += 10
        if len(password) >= 12:
            score += 10
        if len(password) >= 16:
            score += 10
        if len(password) >= 20:
            score += 10
        
        # Character variety
        if re.search(r'[a-z]', password):
            score += 10
        if re.search(r'[A-Z]', password):
            score += 10
        if re.search(r'\d', password):
            score += 10
        if re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            score += 15
        
        # Penalty for patterns
        if self._is_common_password(password):
            score -= 30
        if self._has_sequential_chars(password):
            score -= 10
        if self._has_repeated_chars(password):
            score -= 10
        
        # Bonus for mixing character types well
        char_types = sum([
            bool(re.search(r'[a-z]', password)),
            bool(re.search(r'[A-Z]', password)),
            bool(re.search(r'\d', password)),
            bool(re.search(r'[!@#$%^&*(),.?":{}|<>]', password)),
        ])
        if char_types >= 3:
            score += 5
        if char_types == 4:
            score += 10
        
        # Clamp score
        score = max(0, min(100, score))
        
        # Rating
        if score >= 80:
            rating = "strong"
        elif score >= 60:
            rating = "good"
        elif score >= 40:
            rating = "fair"
        elif score >= 20:
            rating = "weak"
        else:
            rating = "very_weak"
        
        return score, rating


# Global password manager instance
password_manager = PasswordManager()


def hash_token(token: str) -> str:
    """Hash a token using SHA-256 for storage."""
    return hashlib.sha256(token.encode()).hexdigest()


def constant_time_compare(a: str, b: str) -> bool:
    """Constant-time string comparison to prevent timing attacks."""
    if len(a) != len(b):
        return False
    
    result = 0
    for x, y in zip(a.encode(), b.encode()):
        result |= x ^ y
    
    return result == 0

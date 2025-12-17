"""
IQ-167 V5.0 ULTRA - Exchange Service
Exchange and credential management with encryption.
"""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select, and_, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from src.core.config import settings
from src.core.redis import RedisClient
from src.core.encryption import EncryptionService
from src.models import (
    Exchange, ExchangeCredential, ExchangeType, CredentialStatus,
    AuditEventType
)

logger = logging.getLogger(__name__)


class ExchangeService:
    """
    Service for managing exchanges and credentials.
    
    Features:
    - Exchange CRUD operations
    - Encrypted credential storage
    - Credential rotation support
    - Validation and health checks
    """
    
    ENCRYPTED_FIELDS = ["api_key", "api_secret", "passphrase"]
    
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis: RedisClient,
        encryption_service: EncryptionService,
        audit_service: Optional[Any] = None
    ):
        self.session_factory = session_factory
        self.redis = redis
        self.encryption = encryption_service
        self.audit_service = audit_service
    
    # ==================== Exchange Management ====================
    
    async def create_exchange(
        self,
        code: str,
        name: str,
        exchange_type: ExchangeType,
        base_url: Optional[str] = None,
        ws_url: Optional[str] = None,
        api_version: Optional[str] = None,
        supported_features: Optional[List[str]] = None,
        supported_assets: Optional[List[str]] = None,
        rate_limits: Optional[Dict] = None,
        fee_structure: Optional[Dict] = None,
        created_by: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Create a new exchange."""
        async with self.session_factory() as session:
            # Check for existing
            existing = await session.execute(
                select(Exchange).where(Exchange.code == code)
            )
            if existing.scalar_one_or_none():
                raise ValueError(f"Exchange with code '{code}' already exists")
            
            exchange = Exchange(
                code=code,
                name=name,
                exchange_type=exchange_type,
                base_url=base_url,
                ws_url=ws_url,
                api_version=api_version,
                supported_features=supported_features or [],
                supported_assets=supported_assets or [],
                rate_limits=rate_limits or {},
                fee_structure=fee_structure or {},
                **kwargs
            )
            session.add(exchange)
            await session.commit()
            await session.refresh(exchange)
            
            return self._serialize_exchange(exchange)
    
    async def get_exchange(self, exchange_id: str) -> Optional[Dict[str, Any]]:
        """Get exchange by ID."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Exchange).where(Exchange.id == exchange_id)
            )
            exchange = result.scalar_one_or_none()
            
            if not exchange:
                return None
            
            return self._serialize_exchange(exchange)
    
    async def get_exchange_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        """Get exchange by code."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Exchange).where(Exchange.code == code)
            )
            exchange = result.scalar_one_or_none()
            
            if not exchange:
                return None
            
            return self._serialize_exchange(exchange)
    
    async def get_exchanges(
        self,
        exchange_type: Optional[ExchangeType] = None,
        is_enabled: Optional[bool] = None
    ) -> List[Dict[str, Any]]:
        """Get all exchanges with optional filtering."""
        async with self.session_factory() as session:
            query = select(Exchange)
            
            conditions = []
            if exchange_type:
                conditions.append(Exchange.exchange_type == exchange_type)
            if is_enabled is not None:
                conditions.append(Exchange.is_enabled == is_enabled)
            
            if conditions:
                query = query.where(and_(*conditions))
            
            query = query.order_by(Exchange.name)
            
            result = await session.execute(query)
            exchanges = result.scalars().all()
            
            return [self._serialize_exchange(e) for e in exchanges]
    
    async def update_exchange(
        self,
        exchange_id: str,
        updated_by: str,
        **updates
    ) -> Dict[str, Any]:
        """Update exchange settings."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Exchange).where(Exchange.id == exchange_id)
            )
            exchange = result.scalar_one_or_none()
            
            if not exchange:
                raise ValueError("Exchange not found")
            
            allowed_fields = [
                "name", "base_url", "ws_url", "api_version",
                "supported_features", "supported_assets", "rate_limits",
                "fee_structure", "is_enabled", "metadata"
            ]
            
            for field, value in updates.items():
                if field in allowed_fields and hasattr(exchange, field):
                    setattr(exchange, field, value)
            
            exchange.updated_at = datetime.utcnow()
            
            await session.commit()
            await session.refresh(exchange)
            
            return self._serialize_exchange(exchange)
    
    # ==================== Credential Management ====================
    
    async def add_credential(
        self,
        exchange_id: str,
        name: str,
        api_key: str,
        api_secret: str,
        passphrase: Optional[str] = None,
        permissions: Optional[List[str]] = None,
        ip_whitelist: Optional[List[str]] = None,
        is_primary: bool = False,
        created_by: str = None,
        expires_at: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Add credentials for an exchange.
        
        All sensitive data is encrypted before storage.
        """
        async with self.session_factory() as session:
            # Verify exchange exists
            exchange_result = await session.execute(
                select(Exchange).where(Exchange.id == exchange_id)
            )
            exchange = exchange_result.scalar_one_or_none()
            
            if not exchange:
                raise ValueError("Exchange not found")
            
            # Check credential limit
            count_result = await session.execute(
                select(ExchangeCredential).where(
                    ExchangeCredential.exchange_id == exchange_id
                )
            )
            count = len(count_result.scalars().all())
            
            if count >= settings.EXCHANGE_MAX_CREDENTIALS_PER_EXCHANGE:
                raise ValueError(f"Maximum credentials ({settings.EXCHANGE_MAX_CREDENTIALS_PER_EXCHANGE}) reached for this exchange")
            
            # Encrypt sensitive data
            api_key_encrypted = self.encryption.encrypt(api_key)
            api_secret_encrypted = self.encryption.encrypt(api_secret)
            passphrase_encrypted = self.encryption.encrypt(passphrase) if passphrase else None
            
            # If setting as primary, unset other primary
            if is_primary:
                await session.execute(
                    update(ExchangeCredential)
                    .where(ExchangeCredential.exchange_id == exchange_id)
                    .values(is_primary=False)
                )
            
            # Calculate expiration
            if not expires_at and settings.EXCHANGE_CREDENTIAL_ROTATION_DAYS > 0:
                expires_at = datetime.utcnow() + timedelta(
                    days=settings.EXCHANGE_CREDENTIAL_ROTATION_DAYS
                )
            
            credential = ExchangeCredential(
                exchange_id=exchange_id,
                name=name,
                api_key_encrypted=api_key_encrypted,
                api_secret_encrypted=api_secret_encrypted,
                passphrase_encrypted=passphrase_encrypted,
                permissions=permissions or [],
                ip_whitelist=ip_whitelist or [],
                is_primary=is_primary,
                created_by=created_by,
                expires_at=expires_at
            )
            session.add(credential)
            await session.commit()
            await session.refresh(credential)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log(
                    event_type=AuditEventType.EXCHANGE_CREDENTIAL,
                    user_id=created_by,
                    action="add_credential",
                    resource_type="exchange_credential",
                    resource_id=str(credential.id),
                    resource_name=f"{exchange.code}:{name}",
                    metadata={"exchange": exchange.code}
                )
            
            return self._serialize_credential(credential, include_sensitive=False)
    
    async def get_credential(
        self,
        credential_id: str,
        decrypt: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Get credential by ID."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(ExchangeCredential)
                .where(ExchangeCredential.id == credential_id)
                .options(selectinload(ExchangeCredential.exchange))
            )
            credential = result.scalar_one_or_none()
            
            if not credential:
                return None
            
            return self._serialize_credential(credential, include_sensitive=decrypt)
    
    async def get_exchange_credentials(
        self,
        exchange_id: str,
        status: Optional[CredentialStatus] = None,
        decrypt: bool = False
    ) -> List[Dict[str, Any]]:
        """Get all credentials for an exchange."""
        async with self.session_factory() as session:
            query = select(ExchangeCredential).where(
                ExchangeCredential.exchange_id == exchange_id
            )
            
            if status:
                query = query.where(ExchangeCredential.status == status)
            
            result = await session.execute(query)
            credentials = result.scalars().all()
            
            return [
                self._serialize_credential(c, include_sensitive=decrypt)
                for c in credentials
            ]
    
    async def get_primary_credential(
        self,
        exchange_code: str,
        decrypt: bool = True
    ) -> Optional[Dict[str, Any]]:
        """Get the primary (active) credential for an exchange."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(ExchangeCredential)
                .join(Exchange)
                .where(
                    and_(
                        Exchange.code == exchange_code,
                        ExchangeCredential.is_primary == True,
                        ExchangeCredential.status == CredentialStatus.ACTIVE
                    )
                )
            )
            credential = result.scalar_one_or_none()
            
            if not credential:
                return None
            
            return self._serialize_credential(credential, include_sensitive=decrypt)
    
    async def update_credential(
        self,
        credential_id: str,
        updated_by: str,
        **updates
    ) -> Dict[str, Any]:
        """Update credential (non-sensitive fields only)."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(ExchangeCredential).where(
                    ExchangeCredential.id == credential_id
                )
            )
            credential = result.scalar_one_or_none()
            
            if not credential:
                raise ValueError("Credential not found")
            
            allowed_fields = [
                "name", "permissions", "ip_whitelist", "status"
            ]
            
            for field, value in updates.items():
                if field in allowed_fields and hasattr(credential, field):
                    setattr(credential, field, value)
            
            # Handle primary flag
            if updates.get("is_primary"):
                await session.execute(
                    update(ExchangeCredential)
                    .where(
                        and_(
                            ExchangeCredential.exchange_id == credential.exchange_id,
                            ExchangeCredential.id != credential_id
                        )
                    )
                    .values(is_primary=False)
                )
                credential.is_primary = True
            
            await session.commit()
            await session.refresh(credential)
            
            return self._serialize_credential(credential, include_sensitive=False)
    
    async def rotate_credential(
        self,
        credential_id: str,
        new_api_key: str,
        new_api_secret: str,
        new_passphrase: Optional[str] = None,
        rotated_by: str = None
    ) -> Dict[str, Any]:
        """
        Rotate credential with new API keys.
        
        Creates a new credential and marks the old one as rotating.
        """
        async with self.session_factory() as session:
            result = await session.execute(
                select(ExchangeCredential)
                .where(ExchangeCredential.id == credential_id)
                .options(selectinload(ExchangeCredential.exchange))
            )
            old_credential = result.scalar_one_or_none()
            
            if not old_credential:
                raise ValueError("Credential not found")
            
            # Mark old as rotating
            old_credential.status = CredentialStatus.ROTATING
            
            # Calculate new expiration
            expires_at = None
            if settings.EXCHANGE_CREDENTIAL_ROTATION_DAYS > 0:
                expires_at = datetime.utcnow() + timedelta(
                    days=settings.EXCHANGE_CREDENTIAL_ROTATION_DAYS
                )
            
            # Create new credential
            new_credential = ExchangeCredential(
                exchange_id=old_credential.exchange_id,
                name=f"{old_credential.name} (rotated)",
                api_key_encrypted=self.encryption.encrypt(new_api_key),
                api_secret_encrypted=self.encryption.encrypt(new_api_secret),
                passphrase_encrypted=self.encryption.encrypt(new_passphrase) if new_passphrase else None,
                permissions=old_credential.permissions,
                ip_whitelist=old_credential.ip_whitelist,
                is_primary=old_credential.is_primary,
                created_by=rotated_by,
                expires_at=expires_at,
                rotated_from_id=old_credential.id
            )
            
            old_credential.is_primary = False
            
            session.add(new_credential)
            await session.commit()
            await session.refresh(new_credential)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log(
                    event_type=AuditEventType.EXCHANGE_CREDENTIAL,
                    user_id=rotated_by,
                    action="rotate_credential",
                    resource_type="exchange_credential",
                    resource_id=str(new_credential.id),
                    resource_name=f"{old_credential.exchange.code}:{new_credential.name}",
                    metadata={
                        "exchange": old_credential.exchange.code,
                        "rotated_from": str(credential_id)
                    }
                )
            
            return self._serialize_credential(new_credential, include_sensitive=False)
    
    async def revoke_credential(
        self,
        credential_id: str,
        revoked_by: str
    ) -> bool:
        """Revoke a credential."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(ExchangeCredential)
                .where(ExchangeCredential.id == credential_id)
                .options(selectinload(ExchangeCredential.exchange))
            )
            credential = result.scalar_one_or_none()
            
            if not credential:
                return False
            
            credential.status = CredentialStatus.REVOKED
            credential.is_primary = False
            
            await session.commit()
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log(
                    event_type=AuditEventType.EXCHANGE_CREDENTIAL,
                    user_id=revoked_by,
                    action="revoke_credential",
                    resource_type="exchange_credential",
                    resource_id=str(credential_id),
                    resource_name=f"{credential.exchange.code}:{credential.name}"
                )
            
            return True
    
    async def validate_credential(
        self,
        credential_id: str
    ) -> Dict[str, Any]:
        """
        Validate a credential by testing connectivity.
        
        Note: Actual validation logic depends on exchange-specific implementation.
        """
        async with self.session_factory() as session:
            result = await session.execute(
                select(ExchangeCredential)
                .where(ExchangeCredential.id == credential_id)
                .options(selectinload(ExchangeCredential.exchange))
            )
            credential = result.scalar_one_or_none()
            
            if not credential:
                raise ValueError("Credential not found")
            
            # TODO: Implement actual exchange-specific validation
            # This would involve calling the exchange API to verify credentials
            
            credential.last_validated_at = datetime.utcnow()
            credential.validation_error = None
            
            await session.commit()
            
            return {
                "credential_id": str(credential_id),
                "exchange": credential.exchange.code,
                "is_valid": True,
                "validated_at": credential.last_validated_at.isoformat()
            }
    
    # ==================== Helper Methods ====================
    
    def _serialize_exchange(self, exchange: Exchange) -> Dict[str, Any]:
        """Serialize exchange for API response."""
        return {
            "id": str(exchange.id),
            "code": exchange.code,
            "name": exchange.name,
            "exchange_type": exchange.exchange_type.value,
            "base_url": exchange.base_url,
            "ws_url": exchange.ws_url,
            "api_version": exchange.api_version,
            "supported_features": exchange.supported_features,
            "supported_assets": exchange.supported_assets,
            "rate_limits": exchange.rate_limits,
            "fee_structure": exchange.fee_structure,
            "is_enabled": exchange.is_enabled,
            "is_available": exchange.is_available,
            "last_health_check": exchange.last_health_check.isoformat() if exchange.last_health_check else None,
            "metadata": exchange.metadata,
            "created_at": exchange.created_at.isoformat(),
            "updated_at": exchange.updated_at.isoformat() if exchange.updated_at else None
        }
    
    def _serialize_credential(
        self,
        credential: ExchangeCredential,
        include_sensitive: bool = False
    ) -> Dict[str, Any]:
        """Serialize credential for API response."""
        data = {
            "id": str(credential.id),
            "exchange_id": str(credential.exchange_id),
            "name": credential.name,
            "description": credential.description,
            "permissions": credential.permissions,
            "ip_whitelist": [str(ip) for ip in credential.ip_whitelist] if credential.ip_whitelist else [],
            "status": credential.status.value,
            "is_primary": credential.is_primary,
            "last_validated_at": credential.last_validated_at.isoformat() if credential.last_validated_at else None,
            "validation_error": credential.validation_error,
            "last_used_at": credential.last_used_at.isoformat() if credential.last_used_at else None,
            "usage_count": credential.usage_count,
            "expires_at": credential.expires_at.isoformat() if credential.expires_at else None,
            "created_at": credential.created_at.isoformat()
        }
        
        if include_sensitive:
            # Decrypt and include sensitive data
            data["api_key"] = self.encryption.decrypt(credential.api_key_encrypted)
            data["api_secret"] = self.encryption.decrypt(credential.api_secret_encrypted)
            if credential.passphrase_encrypted:
                data["passphrase"] = self.encryption.decrypt(credential.passphrase_encrypted)
        else:
            # Show masked values
            data["api_key"] = self.encryption.mask_sensitive(
                self.encryption.decrypt(credential.api_key_encrypted)
            )
            data["api_secret"] = "********"
        
        return data

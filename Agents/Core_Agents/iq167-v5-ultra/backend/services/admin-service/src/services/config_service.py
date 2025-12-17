"""
IQ-167 V5.0 ULTRA - Configuration Service
System configuration management with versioning and caching.
"""

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from uuid import UUID

from sqlalchemy import select, and_, update, delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.config import settings
from src.core.redis import RedisClient
from src.core.encryption import EncryptionService
from src.models import (
    SystemConfig, ConfigVersion, ConfigCategory, ConfigValueType,
    AuditEventType
)

logger = logging.getLogger(__name__)


class ConfigService:
    """
    Service for managing system configuration.
    
    Features:
    - CRUD operations for configurations
    - Version history tracking
    - Redis caching with invalidation
    - Type coercion and validation
    - Encrypted value support
    - Bulk operations
    """
    
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis: RedisClient,
        audit_service: Optional[Any] = None,
        encryption_service: Optional[EncryptionService] = None
    ):
        self.session_factory = session_factory
        self.redis = redis
        self.audit_service = audit_service
        self.encryption_service = encryption_service
    
    async def load_all_configs_to_cache(self) -> int:
        """Load all configurations into Redis cache."""
        async with self.session_factory() as session:
            result = await session.execute(select(SystemConfig))
            configs = result.scalars().all()
            
            count = 0
            for config in configs:
                await self.redis.cache_config(
                    config.key,
                    self._serialize_config(config),
                    ttl=settings.CONFIG_CACHE_TTL
                )
                count += 1
            
            logger.info(f"Loaded {count} configurations into cache")
            return count
    
    async def get(
        self,
        key: str,
        use_cache: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Get a configuration by key.
        
        Args:
            key: Configuration key
            use_cache: Whether to use Redis cache
            
        Returns:
            Configuration data or None if not found
        """
        # Try cache first
        if use_cache:
            cached = await self.redis.get_cached_config(key)
            if cached:
                return cached
        
        # Fetch from database
        async with self.session_factory() as session:
            result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == key)
            )
            config = result.scalar_one_or_none()
            
            if not config:
                return None
            
            serialized = self._serialize_config(config)
            
            # Update cache
            if use_cache:
                await self.redis.cache_config(key, serialized)
            
            return serialized
    
    async def get_value(
        self,
        key: str,
        default: Any = None,
        use_cache: bool = True
    ) -> Any:
        """
        Get the value of a configuration.
        
        Args:
            key: Configuration key
            default: Default value if not found
            use_cache: Whether to use cache
            
        Returns:
            Configuration value or default
        """
        config = await self.get(key, use_cache)
        if config is None:
            return default
        
        return self._coerce_value(config["value"], config["value_type"])
    
    async def get_by_category(
        self,
        category: ConfigCategory,
        use_cache: bool = True
    ) -> List[Dict[str, Any]]:
        """Get all configurations in a category."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(SystemConfig)
                .where(SystemConfig.category == category)
                .order_by(SystemConfig.key)
            )
            configs = result.scalars().all()
            
            return [self._serialize_config(c) for c in configs]
    
    async def get_all(self) -> List[Dict[str, Any]]:
        """Get all configurations."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(SystemConfig).order_by(SystemConfig.category, SystemConfig.key)
            )
            configs = result.scalars().all()
            
            return [self._serialize_config(c) for c in configs]
    
    async def set(
        self,
        key: str,
        value: Any,
        category: ConfigCategory = ConfigCategory.SYSTEM,
        value_type: ConfigValueType = ConfigValueType.STRING,
        user_id: Optional[str] = None,
        reason: Optional[str] = None,
        display_name: Optional[str] = None,
        description: Optional[str] = None,
        is_sensitive: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Set a configuration value.
        
        Creates new configuration or updates existing one.
        Maintains version history.
        """
        # Serialize value based on type
        serialized_value = self._serialize_value(value, value_type)
        
        # Encrypt if sensitive
        if is_sensitive and self.encryption_service:
            serialized_value = self.encryption_service.encrypt(serialized_value)
            value_type = ConfigValueType.ENCRYPTED
        
        async with self.session_factory() as session:
            # Check if exists
            result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == key)
            )
            existing = result.scalar_one_or_none()
            
            if existing:
                # Check if read-only
                if existing.is_read_only:
                    raise ValueError(f"Configuration '{key}' is read-only")
                
                # Store old value for audit
                old_value = existing.value
                old_version = existing.version
                
                # Update existing
                existing.value = serialized_value
                existing.value_type = value_type
                existing.version += 1
                existing.updated_at = datetime.utcnow()
                existing.updated_by = user_id
                
                if display_name:
                    existing.display_name = display_name
                if description:
                    existing.description = description
                
                # Update additional fields
                for field, val in kwargs.items():
                    if hasattr(existing, field):
                        setattr(existing, field, val)
                
                # Create version history entry
                version_entry = ConfigVersion(
                    config_id=existing.id,
                    version=old_version,
                    value=old_value,
                    changed_by=user_id,
                    change_reason=reason,
                    previous_value=old_value
                )
                session.add(version_entry)
                
                await session.commit()
                await session.refresh(existing)
                
                config = existing
                
                # Log audit event
                if self.audit_service:
                    await self.audit_service.log_config_change(
                        user_id=user_id,
                        config_key=key,
                        old_value=old_value,
                        new_value=serialized_value,
                        reason=reason
                    )
                
            else:
                # Create new
                config = SystemConfig(
                    key=key,
                    value=serialized_value,
                    value_type=value_type,
                    category=category,
                    display_name=display_name or key,
                    description=description,
                    is_sensitive=is_sensitive,
                    updated_by=user_id,
                    **kwargs
                )
                session.add(config)
                await session.commit()
                await session.refresh(config)
                
                # Log audit event
                if self.audit_service:
                    await self.audit_service.log_config_change(
                        user_id=user_id,
                        config_key=key,
                        old_value=None,
                        new_value=serialized_value,
                        reason=reason or "Initial creation"
                    )
            
            # Invalidate and update cache
            await self.redis.invalidate_config(key)
            serialized = self._serialize_config(config)
            await self.redis.cache_config(key, serialized)
            
            # Publish change notification
            await self.redis.publish_config_change(
                config_type=category.value,
                config_key=key,
                action="update" if existing else "create",
                changed_by=user_id or "system"
            )
            
            return serialized
    
    async def delete(
        self,
        key: str,
        user_id: Optional[str] = None,
        reason: Optional[str] = None
    ) -> bool:
        """Delete a configuration."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == key)
            )
            config = result.scalar_one_or_none()
            
            if not config:
                return False
            
            if config.is_read_only:
                raise ValueError(f"Configuration '{key}' is read-only")
            
            old_value = config.value
            category = config.category
            
            # Delete version history
            await session.execute(
                delete(ConfigVersion).where(ConfigVersion.config_id == config.id)
            )
            
            # Delete config
            await session.delete(config)
            await session.commit()
            
            # Invalidate cache
            await self.redis.invalidate_config(key)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log_config_change(
                    user_id=user_id,
                    config_key=key,
                    old_value=old_value,
                    new_value=None,
                    reason=reason or "Deleted"
                )
            
            # Publish change notification
            await self.redis.publish_config_change(
                config_type=category.value,
                config_key=key,
                action="delete",
                changed_by=user_id or "system"
            )
            
            return True
    
    async def get_version_history(
        self,
        key: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get version history for a configuration."""
        async with self.session_factory() as session:
            # Get config ID
            config_result = await session.execute(
                select(SystemConfig.id).where(SystemConfig.key == key)
            )
            config_id = config_result.scalar_one_or_none()
            
            if not config_id:
                return []
            
            # Get versions
            result = await session.execute(
                select(ConfigVersion)
                .where(ConfigVersion.config_id == config_id)
                .order_by(ConfigVersion.version.desc())
                .limit(limit)
            )
            versions = result.scalars().all()
            
            return [
                {
                    "version": v.version,
                    "value": v.value,
                    "changed_by": str(v.changed_by) if v.changed_by else None,
                    "change_reason": v.change_reason,
                    "created_at": v.created_at.isoformat()
                }
                for v in versions
            ]
    
    async def rollback(
        self,
        key: str,
        version: int,
        user_id: Optional[str] = None,
        reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """Rollback a configuration to a previous version."""
        async with self.session_factory() as session:
            # Get current config
            config_result = await session.execute(
                select(SystemConfig).where(SystemConfig.key == key)
            )
            config = config_result.scalar_one_or_none()
            
            if not config:
                raise ValueError(f"Configuration '{key}' not found")
            
            # Get target version
            version_result = await session.execute(
                select(ConfigVersion).where(
                    and_(
                        ConfigVersion.config_id == config.id,
                        ConfigVersion.version == version
                    )
                )
            )
            target_version = version_result.scalar_one_or_none()
            
            if not target_version:
                raise ValueError(f"Version {version} not found for '{key}'")
            
            # Perform rollback
            return await self.set(
                key=key,
                value=target_version.value,
                user_id=user_id,
                reason=reason or f"Rollback to version {version}"
            )
    
    async def bulk_set(
        self,
        configs: List[Dict[str, Any]],
        user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Set multiple configurations at once."""
        results = []
        for config in configs:
            result = await self.set(
                key=config["key"],
                value=config["value"],
                category=config.get("category", ConfigCategory.SYSTEM),
                value_type=config.get("value_type", ConfigValueType.STRING),
                user_id=user_id,
                **{k: v for k, v in config.items() if k not in ["key", "value", "category", "value_type"]}
            )
            results.append(result)
        
        return results
    
    async def export_configs(
        self,
        category: Optional[ConfigCategory] = None,
        include_sensitive: bool = False
    ) -> Dict[str, Any]:
        """Export configurations for backup or migration."""
        async with self.session_factory() as session:
            query = select(SystemConfig)
            
            if category:
                query = query.where(SystemConfig.category == category)
            
            if not include_sensitive:
                query = query.where(SystemConfig.is_sensitive == False)
            
            result = await session.execute(query)
            configs = result.scalars().all()
            
            export_data = {
                "exported_at": datetime.utcnow().isoformat(),
                "version": "1.0",
                "configs": [
                    {
                        "key": c.key,
                        "value": c.value,
                        "value_type": c.value_type.value,
                        "category": c.category.value,
                        "display_name": c.display_name,
                        "description": c.description,
                        "is_sensitive": c.is_sensitive,
                        "is_read_only": c.is_read_only,
                        "default_value": c.default_value,
                        "validation_schema": c.validation_schema
                    }
                    for c in configs
                ]
            }
            
            return export_data
    
    async def import_configs(
        self,
        export_data: Dict[str, Any],
        user_id: Optional[str] = None,
        overwrite: bool = False
    ) -> Dict[str, Any]:
        """Import configurations from export."""
        imported = 0
        skipped = 0
        errors = []
        
        for config in export_data.get("configs", []):
            try:
                existing = await self.get(config["key"], use_cache=False)
                
                if existing and not overwrite:
                    skipped += 1
                    continue
                
                await self.set(
                    key=config["key"],
                    value=config["value"],
                    category=ConfigCategory(config["category"]),
                    value_type=ConfigValueType(config["value_type"]),
                    user_id=user_id,
                    display_name=config.get("display_name"),
                    description=config.get("description"),
                    is_sensitive=config.get("is_sensitive", False),
                    default_value=config.get("default_value"),
                    validation_schema=config.get("validation_schema")
                )
                imported += 1
                
            except Exception as e:
                errors.append({
                    "key": config["key"],
                    "error": str(e)
                })
        
        return {
            "imported": imported,
            "skipped": skipped,
            "errors": errors
        }
    
    def _serialize_config(self, config: SystemConfig) -> Dict[str, Any]:
        """Serialize configuration for API response."""
        value = config.value
        
        # Mask sensitive values
        if config.is_sensitive:
            value = "********"
        
        return {
            "id": str(config.id),
            "key": config.key,
            "value": value,
            "value_type": config.value_type.value,
            "category": config.category.value,
            "display_name": config.display_name,
            "description": config.description,
            "default_value": config.default_value,
            "is_sensitive": config.is_sensitive,
            "is_read_only": config.is_read_only,
            "requires_restart": config.requires_restart,
            "version": config.version,
            "environment": config.environment,
            "created_at": config.created_at.isoformat(),
            "updated_at": config.updated_at.isoformat() if config.updated_at else None
        }
    
    def _serialize_value(self, value: Any, value_type: ConfigValueType) -> str:
        """Serialize value to string for storage."""
        if value_type == ConfigValueType.JSON:
            return json.dumps(value)
        elif value_type == ConfigValueType.BOOLEAN:
            return str(value).lower()
        else:
            return str(value)
    
    def _coerce_value(self, value: str, value_type: str) -> Any:
        """Coerce string value to appropriate type."""
        if value_type == ConfigValueType.INTEGER.value:
            return int(value)
        elif value_type == ConfigValueType.FLOAT.value:
            return float(value)
        elif value_type == ConfigValueType.BOOLEAN.value:
            return value.lower() in ("true", "1", "yes", "on")
        elif value_type == ConfigValueType.JSON.value:
            return json.loads(value)
        else:
            return value

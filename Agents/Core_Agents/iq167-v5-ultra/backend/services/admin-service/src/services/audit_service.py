"""
IQ-167 V5.0 ULTRA - Audit Service
Comprehensive audit logging for compliance and security tracking.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select, and_, or_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.config import settings
from src.core.redis import RedisClient
from src.models import (
    AuditLog, AuditEventType, AuditSeverity
)

logger = logging.getLogger(__name__)


class AuditService:
    """
    Service for audit logging and compliance tracking.
    
    Features:
    - Async audit event logging
    - Buffered batch writes for performance
    - Query and filtering capabilities
    - Retention management
    - Export for compliance
    """
    
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis: RedisClient
    ):
        self.session_factory = session_factory
        self.redis = redis
        self._flush_task: Optional[asyncio.Task] = None
        self._running = False
    
    async def start(self) -> None:
        """Start the audit service background tasks."""
        self._running = True
        self._flush_task = asyncio.create_task(self._flush_loop())
        logger.info("Audit service started")
    
    async def stop(self) -> None:
        """Stop the audit service and flush remaining events."""
        self._running = False
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        
        # Final flush
        await self._flush_buffer()
        logger.info("Audit service stopped")
    
    async def _flush_loop(self) -> None:
        """Background loop to flush buffered audit events."""
        while self._running:
            try:
                await asyncio.sleep(settings.AUDIT_LOG_FLUSH_INTERVAL)
                await self._flush_buffer()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in audit flush loop: {e}")
    
    async def _flush_buffer(self) -> None:
        """Flush buffered audit events to database."""
        try:
            events = await self.redis.get_buffered_audit_events(
                settings.AUDIT_LOG_BATCH_SIZE
            )
            
            if not events:
                return
            
            async with self.session_factory() as session:
                for event_data in events:
                    audit_log = AuditLog(**event_data)
                    session.add(audit_log)
                
                await session.commit()
                logger.debug(f"Flushed {len(events)} audit events")
                
        except Exception as e:
            logger.error(f"Failed to flush audit buffer: {e}")
    
    async def log(
        self,
        event_type: AuditEventType,
        user_id: Optional[str] = None,
        action: str = "",
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        resource_name: Optional[str] = None,
        old_value: Optional[Dict] = None,
        new_value: Optional[Dict] = None,
        description: Optional[str] = None,
        severity: AuditSeverity = AuditSeverity.INFO,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        session_id: Optional[str] = None,
        metadata: Optional[Dict] = None,
        tags: Optional[List[str]] = None,
        **kwargs
    ) -> None:
        """
        Log an audit event.
        
        Events are buffered in Redis and flushed to the database
        periodically for performance.
        """
        if not settings.AUDIT_LOG_ENABLED:
            return
        
        # Calculate changes if old and new values provided
        changes = None
        if old_value and new_value:
            changes = self._calculate_changes(old_value, new_value)
        
        event_data = {
            "event_type": event_type.value,
            "severity": severity.value,
            "user_id": user_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": str(resource_id) if resource_id else None,
            "resource_name": resource_name,
            "old_value": old_value,
            "new_value": new_value,
            "changes": changes,
            "description": description,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "session_id": session_id,
            "metadata": metadata or {},
            "tags": tags or [],
            "created_at": datetime.utcnow().isoformat(),
            **kwargs
        }
        
        # Buffer the event
        await self.redis.buffer_audit_event(event_data)
        
        # For critical events, flush immediately
        if severity == AuditSeverity.CRITICAL:
            await self._flush_buffer()
    
    async def log_api_request(
        self,
        user_id: str,
        method: str,
        endpoint: str,
        status_code: int,
        client_ip: str,
        user_agent: str,
        request_params: Optional[Dict] = None
    ) -> None:
        """Log an API request for audit trail."""
        await self.log(
            event_type=AuditEventType.API_REQUEST,
            user_id=user_id,
            action=f"{method} {endpoint}",
            description=f"API request: {method} {endpoint}",
            ip_address=client_ip,
            user_agent=user_agent,
            request_method=method,
            request_path=endpoint,
            request_params=request_params,
            response_status=status_code,
            severity=AuditSeverity.INFO if status_code < 400 else AuditSeverity.WARNING
        )
    
    async def log_login(
        self,
        user_id: str,
        user_email: str,
        success: bool,
        ip_address: str,
        user_agent: str,
        failure_reason: Optional[str] = None
    ) -> None:
        """Log a login attempt."""
        await self.log(
            event_type=AuditEventType.LOGIN if success else AuditEventType.LOGIN_FAILED,
            user_id=user_id,
            user_email=user_email,
            action="login" if success else "login_failed",
            description=f"Login {'successful' if success else 'failed'}" + 
                       (f": {failure_reason}" if failure_reason else ""),
            ip_address=ip_address,
            user_agent=user_agent,
            severity=AuditSeverity.INFO if success else AuditSeverity.WARNING,
            metadata={"failure_reason": failure_reason} if failure_reason else {}
        )
    
    async def log_config_change(
        self,
        user_id: str,
        config_key: str,
        old_value: Any,
        new_value: Any,
        reason: Optional[str] = None,
        ip_address: Optional[str] = None
    ) -> None:
        """Log a configuration change."""
        await self.log(
            event_type=AuditEventType.CONFIG_CHANGE,
            user_id=user_id,
            action="config_update",
            resource_type="config",
            resource_id=config_key,
            resource_name=config_key,
            old_value={"value": old_value} if not isinstance(old_value, dict) else old_value,
            new_value={"value": new_value} if not isinstance(new_value, dict) else new_value,
            description=f"Configuration '{config_key}' updated" + (f": {reason}" if reason else ""),
            ip_address=ip_address,
            severity=AuditSeverity.WARNING
        )
    
    async def log_user_action(
        self,
        event_type: AuditEventType,
        actor_id: str,
        target_user_id: str,
        target_email: str,
        action: str,
        old_data: Optional[Dict] = None,
        new_data: Optional[Dict] = None,
        ip_address: Optional[str] = None
    ) -> None:
        """Log a user management action."""
        await self.log(
            event_type=event_type,
            user_id=actor_id,
            action=action,
            resource_type="user",
            resource_id=target_user_id,
            resource_name=target_email,
            old_value=old_data,
            new_value=new_data,
            description=f"User action: {action} on {target_email}",
            ip_address=ip_address,
            severity=AuditSeverity.WARNING
        )
    
    async def log_security_event(
        self,
        user_id: Optional[str],
        event_description: str,
        severity: AuditSeverity = AuditSeverity.WARNING,
        ip_address: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> None:
        """Log a security-related event."""
        await self.log(
            event_type=AuditEventType.SECURITY_ALERT,
            user_id=user_id,
            action="security_alert",
            description=event_description,
            ip_address=ip_address,
            metadata=metadata,
            severity=severity,
            tags=["security"]
        )
    
    async def log_error(
        self,
        user_id: Optional[str],
        error_type: str,
        error_message: str,
        endpoint: Optional[str] = None,
        stack_trace: Optional[str] = None
    ) -> None:
        """Log an error event."""
        await self.log(
            event_type=AuditEventType.ERROR,
            user_id=user_id,
            action="error",
            description=f"{error_type}: {error_message}",
            error_message=error_message,
            error_stack=stack_trace,
            request_path=endpoint,
            severity=AuditSeverity.ERROR,
            tags=["error", error_type]
        )
    
    def _calculate_changes(
        self,
        old_value: Dict,
        new_value: Dict
    ) -> Dict[str, Dict]:
        """Calculate the differences between old and new values."""
        changes = {}
        
        all_keys = set(old_value.keys()) | set(new_value.keys())
        
        for key in all_keys:
            old = old_value.get(key)
            new = new_value.get(key)
            
            if old != new:
                changes[key] = {
                    "old": old,
                    "new": new
                }
        
        return changes
    
    # ==================== Query Methods ====================
    
    async def get_logs(
        self,
        event_types: Optional[List[AuditEventType]] = None,
        user_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        severity: Optional[AuditSeverity] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        search_query: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> Dict[str, Any]:
        """
        Query audit logs with filtering and pagination.
        """
        async with self.session_factory() as session:
            query = select(AuditLog)
            
            # Apply filters
            conditions = []
            
            if event_types:
                conditions.append(AuditLog.event_type.in_(event_types))
            
            if user_id:
                conditions.append(AuditLog.user_id == user_id)
            
            if resource_type:
                conditions.append(AuditLog.resource_type == resource_type)
            
            if resource_id:
                conditions.append(AuditLog.resource_id == resource_id)
            
            if severity:
                conditions.append(AuditLog.severity == severity)
            
            if start_time:
                conditions.append(AuditLog.created_at >= start_time)
            
            if end_time:
                conditions.append(AuditLog.created_at <= end_time)
            
            if search_query:
                search_pattern = f"%{search_query}%"
                conditions.append(
                    or_(
                        AuditLog.description.ilike(search_pattern),
                        AuditLog.action.ilike(search_pattern),
                        AuditLog.resource_name.ilike(search_pattern)
                    )
                )
            
            if conditions:
                query = query.where(and_(*conditions))
            
            # Get total count
            count_query = select(func.count(AuditLog.id)).where(and_(*conditions)) if conditions else select(func.count(AuditLog.id))
            total_result = await session.execute(count_query)
            total = total_result.scalar()
            
            # Apply pagination and ordering
            query = query.order_by(desc(AuditLog.created_at))
            query = query.offset((page - 1) * page_size).limit(page_size)
            
            result = await session.execute(query)
            logs = result.scalars().all()
            
            return {
                "items": [self._serialize_log(log) for log in logs],
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size
            }
    
    async def get_user_activity(
        self,
        user_id: str,
        days: int = 30
    ) -> List[Dict]:
        """Get recent activity for a specific user."""
        start_time = datetime.utcnow() - timedelta(days=days)
        
        result = await self.get_logs(
            user_id=user_id,
            start_time=start_time,
            page_size=100
        )
        
        return result["items"]
    
    async def get_security_events(
        self,
        hours: int = 24
    ) -> List[Dict]:
        """Get recent security events."""
        start_time = datetime.utcnow() - timedelta(hours=hours)
        
        result = await self.get_logs(
            event_types=[
                AuditEventType.LOGIN_FAILED,
                AuditEventType.SECURITY_ALERT
            ],
            start_time=start_time,
            page_size=100
        )
        
        return result["items"]
    
    async def get_config_changes(
        self,
        config_key: Optional[str] = None,
        days: int = 30
    ) -> List[Dict]:
        """Get configuration change history."""
        start_time = datetime.utcnow() - timedelta(days=days)
        
        result = await self.get_logs(
            event_types=[AuditEventType.CONFIG_CHANGE],
            resource_id=config_key,
            start_time=start_time,
            page_size=100
        )
        
        return result["items"]
    
    async def get_statistics(
        self,
        days: int = 7
    ) -> Dict[str, Any]:
        """Get audit log statistics."""
        start_time = datetime.utcnow() - timedelta(days=days)
        
        async with self.session_factory() as session:
            # Count by event type
            type_query = select(
                AuditLog.event_type,
                func.count(AuditLog.id)
            ).where(
                AuditLog.created_at >= start_time
            ).group_by(AuditLog.event_type)
            
            type_result = await session.execute(type_query)
            by_type = {str(row[0].value): row[1] for row in type_result.all()}
            
            # Count by severity
            severity_query = select(
                AuditLog.severity,
                func.count(AuditLog.id)
            ).where(
                AuditLog.created_at >= start_time
            ).group_by(AuditLog.severity)
            
            severity_result = await session.execute(severity_query)
            by_severity = {str(row[0].value): row[1] for row in severity_result.all()}
            
            # Total count
            total_query = select(func.count(AuditLog.id)).where(
                AuditLog.created_at >= start_time
            )
            total_result = await session.execute(total_query)
            total = total_result.scalar()
            
            return {
                "period_days": days,
                "total_events": total,
                "by_type": by_type,
                "by_severity": by_severity,
                "start_time": start_time.isoformat(),
                "end_time": datetime.utcnow().isoformat()
            }
    
    def _serialize_log(self, log: AuditLog) -> Dict[str, Any]:
        """Serialize audit log for API response."""
        return {
            "id": str(log.id),
            "event_type": log.event_type.value,
            "severity": log.severity.value,
            "user_id": str(log.user_id) if log.user_id else None,
            "user_email": log.user_email,
            "action": log.action,
            "description": log.description,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "resource_name": log.resource_name,
            "old_value": log.old_value,
            "new_value": log.new_value,
            "changes": log.changes,
            "ip_address": str(log.ip_address) if log.ip_address else None,
            "request_method": log.request_method,
            "request_path": log.request_path,
            "response_status": log.response_status,
            "error_message": log.error_message,
            "metadata": log.metadata,
            "tags": log.tags,
            "created_at": log.created_at.isoformat()
        }
    
    # ==================== Retention Management ====================
    
    async def cleanup_old_logs(self) -> int:
        """Remove audit logs older than retention period."""
        cutoff = datetime.utcnow() - timedelta(days=settings.AUDIT_LOG_RETENTION_DAYS)
        
        async with self.session_factory() as session:
            # Delete old logs
            from sqlalchemy import delete
            
            stmt = delete(AuditLog).where(AuditLog.created_at < cutoff)
            result = await session.execute(stmt)
            await session.commit()
            
            deleted_count = result.rowcount
            logger.info(f"Cleaned up {deleted_count} old audit logs")
            
            return deleted_count

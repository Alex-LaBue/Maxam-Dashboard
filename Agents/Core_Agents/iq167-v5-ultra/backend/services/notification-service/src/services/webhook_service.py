"""
Webhook notification service.
Delivers notifications to user-configured HTTP endpoints.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

import aiohttp
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_db_session
from src.models import WebhookEndpoint, NotificationStatus

logger = logging.getLogger(__name__)


class WebhookService:
    """Webhook delivery service."""
    
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._retry_queue: asyncio.Queue = asyncio.Queue()
        self._running = False
    
    async def start(self) -> None:
        """Initialize webhook service."""
        timeout = aiohttp.ClientTimeout(total=settings.webhook_timeout)
        self._session = aiohttp.ClientSession(timeout=timeout)
        self._running = True
        
        # Start retry worker
        asyncio.create_task(self._retry_worker())
        
        logger.info("Webhook service started")
    
    async def stop(self) -> None:
        """Cleanup webhook service."""
        self._running = False
        if self._session:
            await self._session.close()
        logger.info("Webhook service stopped")
    
    async def send(
        self,
        user_id: str,
        event_type: str,
        payload: Dict[str, Any],
        webhook_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send webhook notification.
        
        Args:
            user_id: User ID
            event_type: Event type (e.g., "order.filled", "alert.triggered")
            payload: Event payload
            webhook_id: Specific webhook ID (optional, sends to all if not specified)
        
        Returns:
            Dict with delivery results
        """
        async with get_db_session() as session:
            # Get user's webhook endpoints
            query = select(WebhookEndpoint).where(
                WebhookEndpoint.user_id == UUID(user_id),
                WebhookEndpoint.enabled == True,
            )
            
            if webhook_id:
                query = query.where(WebhookEndpoint.id == UUID(webhook_id))
            
            result = await session.execute(query)
            endpoints = result.scalars().all()
            
            if not endpoints:
                return {"success": False, "error": "No webhook endpoints configured"}
            
            results = {
                "success": True,
                "sent": 0,
                "failed": 0,
                "endpoints": [],
            }
            
            for endpoint in endpoints:
                # Check category filter
                if endpoint.categories:
                    event_category = event_type.split(".")[0]
                    if event_category not in endpoint.categories:
                        continue
                
                delivery_result = await self._deliver(
                    endpoint=endpoint,
                    event_type=event_type,
                    payload=payload,
                )
                
                results["endpoints"].append({
                    "id": str(endpoint.id),
                    "name": endpoint.name,
                    "result": delivery_result,
                })
                
                if delivery_result.get("success"):
                    results["sent"] += 1
                    await self._update_endpoint_success(session, endpoint)
                else:
                    results["failed"] += 1
                    await self._update_endpoint_failure(session, endpoint)
                    
                    # Queue for retry if not exceeded max retries
                    if endpoint.failure_count < settings.webhook_max_retries:
                        await self._queue_retry(
                            endpoint_id=str(endpoint.id),
                            event_type=event_type,
                            payload=payload,
                            attempt=endpoint.failure_count + 1,
                        )
            
            await session.commit()
            results["success"] = results["sent"] > 0
            return results
    
    async def _deliver(
        self,
        endpoint: WebhookEndpoint,
        event_type: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Deliver webhook to endpoint."""
        if not self._session:
            return {"success": False, "error": "Session not initialized"}
        
        try:
            # Build webhook payload
            webhook_payload = {
                "event": event_type,
                "timestamp": datetime.utcnow().isoformat(),
                "data": payload,
            }
            
            # Prepare headers
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "IQ167-Webhook/1.0",
                "X-Webhook-Event": event_type,
                "X-Webhook-Timestamp": str(int(time.time())),
            }
            
            # Add custom headers
            if endpoint.headers:
                headers.update(endpoint.headers)
            
            # Add signature if secret is configured
            if endpoint.secret:
                signature = self._sign_payload(
                    json.dumps(webhook_payload),
                    endpoint.secret,
                    headers["X-Webhook-Timestamp"],
                )
                headers["X-Webhook-Signature"] = signature
            
            # Add authentication
            if endpoint.auth_type == "bearer" and endpoint.auth_value:
                headers["Authorization"] = f"Bearer {endpoint.auth_value}"
            elif endpoint.auth_type == "basic" and endpoint.auth_value:
                headers["Authorization"] = f"Basic {endpoint.auth_value}"
            
            # Send request
            async with self._session.post(
                endpoint.url,
                json=webhook_payload,
                headers=headers,
            ) as response:
                response_text = await response.text()
                
                if response.status in (200, 201, 202, 204):
                    logger.info(
                        f"Webhook delivered to {endpoint.name}: {response.status}"
                    )
                    return {
                        "success": True,
                        "status_code": response.status,
                        "response": response_text[:500],  # Truncate
                    }
                else:
                    logger.warning(
                        f"Webhook failed for {endpoint.name}: {response.status}"
                    )
                    return {
                        "success": False,
                        "status_code": response.status,
                        "error": response_text[:500],
                    }
                    
        except asyncio.TimeoutError:
            logger.warning(f"Webhook timeout for {endpoint.name}")
            return {"success": False, "error": "Request timeout"}
        except Exception as e:
            logger.error(f"Webhook error for {endpoint.name}: {e}")
            return {"success": False, "error": str(e)}
    
    def _sign_payload(
        self,
        payload: str,
        secret: str,
        timestamp: str,
    ) -> str:
        """Generate HMAC signature for webhook payload."""
        message = f"{timestamp}.{payload}"
        signature = hmac.new(
            secret.encode(),
            message.encode(),
            hashlib.sha256,
        ).hexdigest()
        return f"sha256={signature}"
    
    async def _update_endpoint_success(
        self,
        session: AsyncSession,
        endpoint: WebhookEndpoint,
    ) -> None:
        """Update endpoint after successful delivery."""
        await session.execute(
            update(WebhookEndpoint)
            .where(WebhookEndpoint.id == endpoint.id)
            .values(
                last_triggered_at=datetime.utcnow(),
                last_success_at=datetime.utcnow(),
                failure_count=0,
            )
        )
    
    async def _update_endpoint_failure(
        self,
        session: AsyncSession,
        endpoint: WebhookEndpoint,
    ) -> None:
        """Update endpoint after failed delivery."""
        await session.execute(
            update(WebhookEndpoint)
            .where(WebhookEndpoint.id == endpoint.id)
            .values(
                last_triggered_at=datetime.utcnow(),
                last_failure_at=datetime.utcnow(),
                failure_count=endpoint.failure_count + 1,
            )
        )
    
    async def _queue_retry(
        self,
        endpoint_id: str,
        event_type: str,
        payload: Dict[str, Any],
        attempt: int,
    ) -> None:
        """Queue webhook for retry."""
        retry_at = time.time() + (settings.webhook_retry_delay * attempt)
        await self._retry_queue.put({
            "endpoint_id": endpoint_id,
            "event_type": event_type,
            "payload": payload,
            "attempt": attempt,
            "retry_at": retry_at,
        })
    
    async def _retry_worker(self) -> None:
        """Background worker for retrying failed webhooks."""
        while self._running:
            try:
                # Get next retry item
                item = await asyncio.wait_for(
                    self._retry_queue.get(),
                    timeout=5.0,
                )
                
                # Wait until retry time
                delay = item["retry_at"] - time.time()
                if delay > 0:
                    await asyncio.sleep(delay)
                
                # Retry delivery
                async with get_db_session() as session:
                    result = await session.execute(
                        select(WebhookEndpoint).where(
                            WebhookEndpoint.id == UUID(item["endpoint_id"])
                        )
                    )
                    endpoint = result.scalar_one_or_none()
                    
                    if endpoint and endpoint.enabled:
                        delivery_result = await self._deliver(
                            endpoint=endpoint,
                            event_type=item["event_type"],
                            payload=item["payload"],
                        )
                        
                        if delivery_result.get("success"):
                            await self._update_endpoint_success(session, endpoint)
                        else:
                            await self._update_endpoint_failure(session, endpoint)
                            
                            # Re-queue if under max retries
                            if item["attempt"] < settings.webhook_max_retries:
                                await self._queue_retry(
                                    endpoint_id=item["endpoint_id"],
                                    event_type=item["event_type"],
                                    payload=item["payload"],
                                    attempt=item["attempt"] + 1,
                                )
                        
                        await session.commit()
                        
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Webhook retry worker error: {e}")
                await asyncio.sleep(1)
    
    async def test_endpoint(
        self,
        endpoint_id: str,
        user_id: str,
    ) -> Dict[str, Any]:
        """Test a webhook endpoint with a test payload."""
        async with get_db_session() as session:
            result = await session.execute(
                select(WebhookEndpoint).where(
                    WebhookEndpoint.id == UUID(endpoint_id),
                    WebhookEndpoint.user_id == UUID(user_id),
                )
            )
            endpoint = result.scalar_one_or_none()
            
            if not endpoint:
                return {"success": False, "error": "Endpoint not found"}
            
            test_payload = {
                "test": True,
                "message": "This is a test notification from IQ167",
                "timestamp": datetime.utcnow().isoformat(),
            }
            
            return await self._deliver(
                endpoint=endpoint,
                event_type="webhook.test",
                payload=test_payload,
            )


# Global webhook service instance
webhook_service = WebhookService()

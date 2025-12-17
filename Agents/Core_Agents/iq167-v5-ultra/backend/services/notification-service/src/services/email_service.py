"""
Email notification service.
Supports SMTP and SendGrid providers.
"""
import asyncio
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional

import aiohttp

from src.core.config import settings

logger = logging.getLogger(__name__)


class EmailService:
    """Email notification service with multiple provider support."""
    
    def __init__(self):
        self.provider = "sendgrid" if settings.sendgrid_enabled else "smtp"
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def start(self) -> None:
        """Initialize email service."""
        if settings.sendgrid_enabled:
            self._session = aiohttp.ClientSession()
        logger.info(f"Email service started with provider: {self.provider}")
    
    async def stop(self) -> None:
        """Cleanup email service."""
        if self._session:
            await self._session.close()
        logger.info("Email service stopped")
    
    async def send(
        self,
        to: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Send an email.
        
        Args:
            to: Recipient email address
            subject: Email subject
            body: Plain text body
            html_body: HTML body (optional)
            from_email: Sender email (uses default if not provided)
            from_name: Sender name (uses default if not provided)
            reply_to: Reply-to address
            attachments: List of attachments [{filename, content, content_type}]
            headers: Additional email headers
        
        Returns:
            Dict with status and message_id
        """
        if settings.sendgrid_enabled:
            return await self._send_sendgrid(
                to, subject, body, html_body, from_email, from_name,
                reply_to, attachments, headers
            )
        else:
            return await self._send_smtp(
                to, subject, body, html_body, from_email, from_name,
                reply_to, attachments, headers
            )
    
    async def send_bulk(
        self,
        recipients: List[Dict[str, Any]],
        subject: str,
        body: str,
        html_body: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send bulk emails.
        
        Args:
            recipients: List of {email, name, variables}
            subject: Email subject (can include {{variable}})
            body: Plain text body
            html_body: HTML body
        
        Returns:
            Dict with counts of sent/failed
        """
        results = {"sent": 0, "failed": 0, "errors": []}
        
        for recipient in recipients:
            try:
                # Personalize content
                personalized_subject = subject
                personalized_body = body
                personalized_html = html_body
                
                variables = recipient.get("variables", {})
                for key, value in variables.items():
                    placeholder = f"{{{{{key}}}}}"
                    personalized_subject = personalized_subject.replace(placeholder, str(value))
                    personalized_body = personalized_body.replace(placeholder, str(value))
                    if personalized_html:
                        personalized_html = personalized_html.replace(placeholder, str(value))
                
                result = await self.send(
                    to=recipient["email"],
                    subject=personalized_subject,
                    body=personalized_body,
                    html_body=personalized_html,
                )
                
                if result.get("success"):
                    results["sent"] += 1
                else:
                    results["failed"] += 1
                    results["errors"].append({
                        "email": recipient["email"],
                        "error": result.get("error"),
                    })
                
                # Rate limiting
                await asyncio.sleep(0.1)
                
            except Exception as e:
                results["failed"] += 1
                results["errors"].append({
                    "email": recipient["email"],
                    "error": str(e),
                })
        
        return results
    
    async def _send_smtp(
        self,
        to: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Send email via SMTP."""
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{from_name or settings.smtp_from_name} <{from_email or settings.smtp_from_email}>"
            msg["To"] = to
            
            if reply_to:
                msg["Reply-To"] = reply_to
            
            if headers:
                for key, value in headers.items():
                    msg[key] = value
            
            # Add plain text part
            msg.attach(MIMEText(body, "plain", "utf-8"))
            
            # Add HTML part if provided
            if html_body:
                msg.attach(MIMEText(html_body, "html", "utf-8"))
            
            # Send in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            message_id = await loop.run_in_executor(
                None,
                self._smtp_send_sync,
                msg,
                to,
            )
            
            logger.info(f"Email sent via SMTP to {to}")
            return {
                "success": True,
                "message_id": message_id,
                "provider": "smtp",
            }
            
        except Exception as e:
            logger.error(f"SMTP send error to {to}: {e}")
            return {
                "success": False,
                "error": str(e),
                "provider": "smtp",
            }
    
    def _smtp_send_sync(self, msg: MIMEMultipart, to: str) -> str:
        """Synchronous SMTP send."""
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            server.sendmail(msg["From"], [to], msg.as_string())
        return msg["Message-ID"] or f"smtp-{hash(to)}"
    
    async def _send_sendgrid(
        self,
        to: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Send email via SendGrid API."""
        if not self._session:
            return {"success": False, "error": "Session not initialized"}
        
        try:
            payload = {
                "personalizations": [{"to": [{"email": to}]}],
                "from": {
                    "email": from_email or settings.smtp_from_email,
                    "name": from_name or settings.smtp_from_name,
                },
                "subject": subject,
                "content": [
                    {"type": "text/plain", "value": body},
                ],
            }
            
            if html_body:
                payload["content"].append({"type": "text/html", "value": html_body})
            
            if reply_to:
                payload["reply_to"] = {"email": reply_to}
            
            if headers:
                payload["headers"] = headers
            
            if attachments:
                payload["attachments"] = [
                    {
                        "filename": att["filename"],
                        "content": att["content"],  # Base64 encoded
                        "type": att.get("content_type", "application/octet-stream"),
                    }
                    for att in attachments
                ]
            
            async with self._session.post(
                "https://api.sendgrid.com/v3/mail/send",
                json=payload,
                headers={
                    "Authorization": f"Bearer {settings.sendgrid_api_key}",
                    "Content-Type": "application/json",
                },
            ) as response:
                if response.status in (200, 202):
                    message_id = response.headers.get("X-Message-Id", "")
                    logger.info(f"Email sent via SendGrid to {to}")
                    return {
                        "success": True,
                        "message_id": message_id,
                        "provider": "sendgrid",
                    }
                else:
                    error_text = await response.text()
                    logger.error(f"SendGrid error: {response.status} - {error_text}")
                    return {
                        "success": False,
                        "error": error_text,
                        "provider": "sendgrid",
                    }
                    
        except Exception as e:
            logger.error(f"SendGrid send error to {to}: {e}")
            return {
                "success": False,
                "error": str(e),
                "provider": "sendgrid",
            }
    
    async def verify_email(self, email: str) -> bool:
        """Basic email verification."""
        import re
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(pattern, email))


# Global email service instance
email_service = EmailService()

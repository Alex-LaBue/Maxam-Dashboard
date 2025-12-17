"""
IQ-167 V5.0 ULTRA - Session Management Router
Handles user session listing, management, and termination.
"""

import logging
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import UserSession, SecurityEvent, SecurityEventType
from redis_client import redis_manager
from utils import jwt_manager

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer()


# ============================================================
# Response Models
# ============================================================

class SessionInfo(BaseModel):
    """Session information."""
    session_id: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    device_info: dict = {}
    location: dict = {}
    created_at: str
    last_activity: str
    expires_at: str
    is_current: bool = False


class SessionListResponse(BaseModel):
    """Session list response."""
    sessions: List[SessionInfo]
    total: int


class MessageResponse(BaseModel):
    """Simple message response."""
    message: str
    success: bool = True


# ============================================================
# Helper Functions
# ============================================================

def get_client_info(request: Request) -> tuple:
    """Extract client IP and user agent from request."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else "unknown"
    
    user_agent = request.headers.get("User-Agent", "unknown")
    
    return ip, user_agent


async def verify_token(credentials: HTTPAuthorizationCredentials) -> dict:
    """Verify access token and return payload."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    payload = jwt_manager.verify_access_token(credentials.credentials)
    
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    
    return payload


# ============================================================
# Endpoints
# ============================================================

@router.get("/", response_model=SessionListResponse)
async def list_sessions(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    List all active sessions for the authenticated user.
    """
    payload = await verify_token(credentials)
    user_id = payload.get("sub")
    
    # Get current session ID from header
    current_session = request.headers.get("X-Session-ID")
    
    # Get sessions from Redis
    sessions = await redis_manager.get_user_sessions(user_id)
    
    session_list = []
    for session in sessions:
        session_info = SessionInfo(
            session_id=session.get("session_id", ""),
            ip_address=session.get("ip_address"),
            user_agent=session.get("user_agent"),
            device_info=session.get("device_info", {}),
            location=session.get("location", {}),
            created_at=session.get("created_at", ""),
            last_activity=session.get("last_activity", ""),
            expires_at=session.get("expires_at", ""),
            is_current=session.get("session_id") == current_session
        )
        session_list.append(session_info)
    
    # Sort by last activity (most recent first)
    session_list.sort(key=lambda x: x.last_activity, reverse=True)
    
    return SessionListResponse(
        sessions=session_list,
        total=len(session_list)
    )


@router.get("/current")
async def get_current_session(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Get information about the current session.
    """
    payload = await verify_token(credentials)
    
    session_id = request.headers.get("X-Session-ID")
    
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session ID not provided"
        )
    
    session = await redis_manager.get_session(session_id)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    
    # Verify session belongs to user
    if session.get("user_id") != payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Session does not belong to user"
        )
    
    return {
        "session_id": session.get("session_id"),
        "ip_address": session.get("ip_address"),
        "user_agent": session.get("user_agent"),
        "device_info": session.get("device_info", {}),
        "created_at": session.get("created_at"),
        "last_activity": session.get("last_activity"),
        "expires_at": session.get("expires_at"),
        "is_current": True
    }


@router.delete("/{session_id}", response_model=MessageResponse)
async def terminate_session(
    session_id: str,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Terminate a specific session.
    """
    payload = await verify_token(credentials)
    user_id = payload.get("sub")
    ip_address, user_agent = get_client_info(request)
    
    # Get session to verify ownership
    session = await redis_manager.get_session(session_id)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    
    # Verify session belongs to user
    if session.get("user_id") != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot terminate sessions belonging to other users"
        )
    
    # Terminate session
    await redis_manager.invalidate_session(session_id)
    
    # Update database
    await db.execute(
        update(UserSession)
        .where(UserSession.session_token_hash == session_id)
        .values(is_active=False, terminated_at=datetime.utcnow())
    )
    
    # Log security event
    event = SecurityEvent(
        user_id=UUID(user_id),
        event_type=SecurityEventType.SESSION_TERMINATED,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"terminated_session": session_id}
    )
    db.add(event)
    
    await db.commit()
    
    return MessageResponse(message="Session terminated")


@router.delete("/", response_model=MessageResponse)
async def terminate_all_sessions(
    request: Request,
    except_current: bool = True,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Terminate all sessions for the user.
    
    By default, keeps the current session active.
    """
    payload = await verify_token(credentials)
    user_id = payload.get("sub")
    ip_address, user_agent = get_client_info(request)
    
    current_session = request.headers.get("X-Session-ID") if except_current else None
    
    # Invalidate all sessions
    count = await redis_manager.invalidate_user_sessions(user_id, current_session)
    
    # Update database
    await db.execute(
        update(UserSession)
        .where(UserSession.user_id == UUID(user_id))
        .where(UserSession.is_active == True)
        .values(is_active=False, terminated_at=datetime.utcnow())
    )
    
    # Log security event
    event = SecurityEvent(
        user_id=UUID(user_id),
        event_type=SecurityEventType.SESSION_TERMINATED,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"action": "terminate_all", "count": count}
    )
    db.add(event)
    
    await db.commit()
    
    return MessageResponse(message=f"Terminated {count} sessions")


@router.post("/{session_id}/refresh", response_model=MessageResponse)
async def refresh_session(
    session_id: str,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Refresh/extend a session's expiration.
    """
    payload = await verify_token(credentials)
    user_id = payload.get("sub")
    
    # Get session
    session = await redis_manager.get_session(session_id)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    
    # Verify ownership
    if session.get("user_id") != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot refresh sessions belonging to other users"
        )
    
    # Update activity
    await redis_manager.update_session_activity(session_id)
    
    return MessageResponse(message="Session refreshed")


@router.get("/count")
async def get_session_count(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Get the number of active sessions for the user.
    """
    payload = await verify_token(credentials)
    user_id = payload.get("sub")
    
    count = await redis_manager.get_user_session_count(user_id)
    
    return {
        "active_sessions": count,
        "max_sessions": settings.SESSION_MAX_CONCURRENT
    }


from config import settings

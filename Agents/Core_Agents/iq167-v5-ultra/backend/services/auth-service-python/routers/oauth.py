"""
IQ-167 V5.0 ULTRA - OAuth2/OpenID Connect Router
Handles OAuth2 authorization flows and OIDC endpoints.
"""

import logging
import hashlib
import base64
import secrets
from datetime import datetime, timedelta
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request, Form, Query
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db_session
from models import User, OAuthClient, OAuthConsent, OAuthAuthorizationCode
from redis_client import redis_manager
from utils import jwt_manager, hash_token, generate_secure_token

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer(auto_error=False)


# ============================================================
# Request/Response Models
# ============================================================

class AuthorizeRequest(BaseModel):
    """OAuth2 authorization request."""
    response_type: str
    client_id: str
    redirect_uri: str
    scope: Optional[str] = "openid"
    state: Optional[str] = None
    nonce: Optional[str] = None
    code_challenge: Optional[str] = None
    code_challenge_method: Optional[str] = None


class TokenRequest(BaseModel):
    """OAuth2 token request."""
    grant_type: str
    code: Optional[str] = None
    redirect_uri: Optional[str] = None
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    code_verifier: Optional[str] = None
    refresh_token: Optional[str] = None
    scope: Optional[str] = None


class TokenResponse(BaseModel):
    """OAuth2 token response."""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    refresh_token: Optional[str] = None
    scope: Optional[str] = None
    id_token: Optional[str] = None


class ClientRegistrationRequest(BaseModel):
    """OAuth2 client registration."""
    name: str
    redirect_uris: List[str]
    description: Optional[str] = None
    website_url: Optional[str] = None
    logo_url: Optional[str] = None
    grant_types: Optional[List[str]] = ["authorization_code", "refresh_token"]
    response_types: Optional[List[str]] = ["code"]
    scopes: Optional[List[str]] = ["openid", "profile", "email"]


class ClientResponse(BaseModel):
    """OAuth2 client response."""
    client_id: str
    client_secret: Optional[str] = None
    name: str
    redirect_uris: List[str]
    grant_types: List[str]
    response_types: List[str]
    scopes: List[str]


# ============================================================
# Helper Functions
# ============================================================

def verify_pkce(code_verifier: str, code_challenge: str, method: str) -> bool:
    """Verify PKCE code verifier against challenge."""
    if method == "plain":
        return code_verifier == code_challenge
    elif method == "S256":
        # SHA256 hash and base64url encode
        digest = hashlib.sha256(code_verifier.encode()).digest()
        computed = base64.urlsafe_b64encode(digest).rstrip(b'=').decode()
        return computed == code_challenge
    return False


async def get_oauth_client(
    client_id: str,
    db: AsyncSession
) -> Optional[OAuthClient]:
    """Get OAuth client by client_id."""
    result = await db.execute(
        select(OAuthClient)
        .where(OAuthClient.client_id == client_id)
        .where(OAuthClient.is_active == True)
    )
    return result.scalar_one_or_none()


async def verify_client_credentials(
    client: OAuthClient,
    client_secret: Optional[str]
) -> bool:
    """Verify client credentials."""
    if not client.is_confidential:
        return True  # Public client
    
    if not client_secret or not client.client_secret_hash:
        return False
    
    # Compare hashed secrets
    provided_hash = hash_token(client_secret)
    return provided_hash == client.client_secret_hash


# ============================================================
# OAuth2 Endpoints
# ============================================================

@router.get("/authorize")
async def authorize(
    request: Request,
    response_type: str = Query(...),
    client_id: str = Query(...),
    redirect_uri: str = Query(...),
    scope: str = Query("openid"),
    state: Optional[str] = Query(None),
    nonce: Optional[str] = Query(None),
    code_challenge: Optional[str] = Query(None),
    code_challenge_method: Optional[str] = Query(None),
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    OAuth2 authorization endpoint.
    
    Supports authorization code flow with optional PKCE.
    """
    # Validate client
    client = await get_oauth_client(client_id, db)
    
    if not client:
        return JSONResponse(
            status_code=400,
            content={"error": "invalid_client", "error_description": "Client not found"}
        )
    
    # Validate redirect URI
    if redirect_uri not in client.redirect_uris:
        return JSONResponse(
            status_code=400,
            content={"error": "invalid_request", "error_description": "Invalid redirect_uri"}
        )
    
    # Validate response type
    if response_type not in client.allowed_response_types:
        return RedirectResponse(
            url=f"{redirect_uri}?error=unsupported_response_type&state={state or ''}"
        )
    
    # Validate PKCE if required
    if client.require_pkce and not code_challenge:
        return RedirectResponse(
            url=f"{redirect_uri}?error=invalid_request&error_description=PKCE+required&state={state or ''}"
        )
    
    # Check if user is authenticated
    if not credentials:
        # Store OAuth state and redirect to login
        oauth_state = generate_secure_token()
        await redis_manager.store_oauth_state(oauth_state, {
            "response_type": response_type,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": scope,
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": code_challenge_method
        })
        
        # In a real implementation, redirect to login page
        return JSONResponse(
            status_code=401,
            content={
                "error": "login_required",
                "login_url": f"/auth/login?oauth_state={oauth_state}"
            }
        )
    
    # Verify token
    payload = jwt_manager.verify_access_token(credentials.credentials)
    if not payload:
        return JSONResponse(
            status_code=401,
            content={"error": "invalid_token"}
        )
    
    user_id = payload.get("sub")
    
    # Parse and validate scopes
    requested_scopes = scope.split()
    allowed_scopes = set(client.allowed_scopes)
    valid_scopes = [s for s in requested_scopes if s in allowed_scopes]
    
    if not valid_scopes:
        return RedirectResponse(
            url=f"{redirect_uri}?error=invalid_scope&state={state or ''}"
        )
    
    # Check for existing consent (skip for trusted clients)
    if not client.is_trusted:
        result = await db.execute(
            select(OAuthConsent)
            .where(OAuthConsent.user_id == UUID(user_id))
            .where(OAuthConsent.client_id == client.id)
            .where(OAuthConsent.revoked_at.is_(None))
        )
        consent = result.scalar_one_or_none()
        
        if not consent:
            # Need user consent - in real implementation, show consent screen
            return JSONResponse(
                status_code=200,
                content={
                    "consent_required": True,
                    "client_name": client.name,
                    "scopes": valid_scopes
                }
            )
    
    # Generate authorization code
    code = generate_secure_token(32)
    code_hash = hash_token(code)
    
    # Store authorization code
    auth_code = OAuthAuthorizationCode(
        code_hash=code_hash,
        client_id=client.id,
        user_id=UUID(user_id),
        redirect_uri=redirect_uri,
        scopes=valid_scopes,
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method or "S256",
        state=state,
        nonce=nonce,
        expires_at=datetime.utcnow() + timedelta(seconds=settings.OAUTH_AUTHORIZATION_CODE_EXPIRY)
    )
    db.add(auth_code)
    await db.commit()
    
    # Also store in Redis for quick lookup
    await redis_manager.store_oauth_code(code, {
        "code_hash": code_hash,
        "client_id": client_id,
        "user_id": user_id,
        "redirect_uri": redirect_uri,
        "scopes": valid_scopes,
        "code_challenge": code_challenge,
        "code_challenge_method": code_challenge_method,
        "nonce": nonce
    })
    
    # Redirect with code
    redirect_params = f"code={code}"
    if state:
        redirect_params += f"&state={state}"
    
    return RedirectResponse(url=f"{redirect_uri}?{redirect_params}")


@router.post("/token", response_model=TokenResponse)
async def token(
    request: Request,
    grant_type: str = Form(...),
    code: Optional[str] = Form(None),
    redirect_uri: Optional[str] = Form(None),
    client_id: Optional[str] = Form(None),
    client_secret: Optional[str] = Form(None),
    code_verifier: Optional[str] = Form(None),
    refresh_token: Optional[str] = Form(None),
    scope: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db_session)
):
    """
    OAuth2 token endpoint.
    
    Supports authorization_code, refresh_token, and client_credentials grants.
    """
    # Get client (from form or basic auth)
    if not client_id:
        # Try basic auth
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Basic "):
            import base64
            decoded = base64.b64decode(auth_header[6:]).decode()
            client_id, client_secret = decoded.split(":", 1)
    
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Client authentication required"
        )
    
    client = await get_oauth_client(client_id, db)
    
    if not client:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid client"
        )
    
    # Verify client credentials
    if not await verify_client_credentials(client, client_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid client credentials"
        )
    
    # Validate grant type
    if grant_type not in client.allowed_grant_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported grant type"
        )
    
    # Handle authorization code grant
    if grant_type == "authorization_code":
        if not code or not redirect_uri:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing code or redirect_uri"
            )
        
        # Get code from Redis
        code_data = await redis_manager.get_oauth_code(code)
        
        if not code_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired authorization code"
            )
        
        # Validate redirect URI
        if code_data["redirect_uri"] != redirect_uri:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Redirect URI mismatch"
            )
        
        # Validate PKCE if present
        if code_data.get("code_challenge"):
            if not code_verifier:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Code verifier required"
                )
            
            if not verify_pkce(
                code_verifier,
                code_data["code_challenge"],
                code_data.get("code_challenge_method", "S256")
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid code verifier"
                )
        
        user_id = code_data["user_id"]
        scopes = code_data["scopes"]
        nonce = code_data.get("nonce")
        
        # Get user
        result = await db.execute(
            select(User).where(User.id == UUID(user_id))
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User not found"
            )
        
        # Generate tokens
        access_token, _, access_expires = jwt_manager.create_access_token(
            user_id,
            user.email,
            scopes=scopes
        )
        
        refresh_token_str = None
        if "refresh_token" in client.allowed_grant_types:
            refresh_token_str, refresh_jti, _, refresh_expires = jwt_manager.create_refresh_token(
                user_id
            )
            
            await redis_manager.store_refresh_token(
                refresh_jti,
                user_id,
                {"client_id": client_id},
                refresh_expires
            )
        
        # Generate ID token if openid scope
        id_token = None
        if "openid" in scopes:
            id_token, _ = jwt_manager.create_oauth_id_token(
                user_id,
                user.email,
                client_id,
                nonce=nonce
            )
        
        return TokenResponse(
            access_token=access_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            refresh_token=refresh_token_str,
            scope=" ".join(scopes),
            id_token=id_token
        )
    
    # Handle refresh token grant
    elif grant_type == "refresh_token":
        if not refresh_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing refresh_token"
            )
        
        payload = jwt_manager.verify_refresh_token(refresh_token)
        
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token"
            )
        
        user_id = payload.get("sub")
        
        # Get user
        result = await db.execute(
            select(User).where(User.id == UUID(user_id))
        )
        user = result.scalar_one_or_none()
        
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive"
            )
        
        # Generate new access token
        access_token, _, _ = jwt_manager.create_access_token(
            user_id,
            user.email
        )
        
        return TokenResponse(
            access_token=access_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )
    
    # Handle client credentials grant
    elif grant_type == "client_credentials":
        # Generate access token for the client
        access_token, _, _ = jwt_manager.create_access_token(
            str(client.id),
            client.client_id,
            scopes=scope.split() if scope else client.default_scopes
        )
        
        return TokenResponse(
            access_token=access_token,
            expires_in=client.access_token_lifetime,
            scope=scope or " ".join(client.default_scopes)
        )
    
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported grant type"
    )


@router.post("/revoke")
async def revoke_token(
    token: str = Form(...),
    token_type_hint: Optional[str] = Form(None),
    client_id: Optional[str] = Form(None),
    client_secret: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db_session)
):
    """
    OAuth2 token revocation endpoint (RFC 7009).
    """
    # Verify client if provided
    if client_id:
        client = await get_oauth_client(client_id, db)
        if client and not await verify_client_credentials(client, client_secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid client credentials"
            )
    
    # Decode token
    payload = jwt_manager.decode_token(token, verify_exp=False)
    
    if payload:
        jti = payload.get("jti")
        exp = payload.get("exp")
        user_id = payload.get("sub")
        token_type = payload.get("type", token_type_hint or "unknown")
        
        if jti and exp:
            expires_at = datetime.utcfromtimestamp(exp)
            await redis_manager.blacklist_token(
                jti, user_id, token_type, expires_at, "oauth_revoke"
            )
    
    return {"status": "ok"}


@router.get("/userinfo")
async def userinfo(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    OpenID Connect UserInfo endpoint.
    """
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
    
    user_id = payload.get("sub")
    scopes = payload.get("scopes", [])
    
    # Get user
    result = await db.execute(
        select(User).where(User.id == UUID(user_id))
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    userinfo = {"sub": user_id}
    
    if "profile" in scopes:
        userinfo.update({
            "name": user.full_name,
            "given_name": user.first_name,
            "family_name": user.last_name,
            "preferred_username": user.username,
            "locale": user.locale,
            "zoneinfo": user.timezone
        })
    
    if "email" in scopes:
        userinfo.update({
            "email": user.email,
            "email_verified": user.email_verified
        })
    
    return userinfo


@router.get("/.well-known/openid-configuration")
async def openid_configuration(request: Request):
    """
    OpenID Connect Discovery endpoint.
    """
    base_url = str(request.base_url).rstrip("/")
    
    return {
        "issuer": settings.JWT_ISSUER,
        "authorization_endpoint": f"{base_url}/oauth/authorize",
        "token_endpoint": f"{base_url}/oauth/token",
        "userinfo_endpoint": f"{base_url}/oauth/userinfo",
        "revocation_endpoint": f"{base_url}/oauth/revoke",
        "jwks_uri": f"{base_url}/tokens/jwks",
        "response_types_supported": settings.OAUTH_SUPPORTED_RESPONSE_TYPES,
        "grant_types_supported": settings.OAUTH_SUPPORTED_GRANT_TYPES,
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": [settings.JWT_ALGORITHM],
        "scopes_supported": settings.OAUTH_SUPPORTED_SCOPES,
        "token_endpoint_auth_methods_supported": [
            "client_secret_basic",
            "client_secret_post"
        ],
        "claims_supported": [
            "sub", "iss", "aud", "exp", "iat", "name",
            "given_name", "family_name", "email", "email_verified"
        ],
        "code_challenge_methods_supported": ["plain", "S256"]
    }

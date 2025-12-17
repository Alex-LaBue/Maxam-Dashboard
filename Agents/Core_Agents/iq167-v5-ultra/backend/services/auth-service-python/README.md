# IQ-167 V5.0 ULTRA - Authentication & Authorization Service

## Overview

The Authentication & Authorization Service provides comprehensive security for the IQ-167 trading platform, handling user authentication, token management, multi-factor authentication (MFA), session management, OAuth2/OpenID Connect, API key management, and role-based access control (RBAC).

## Features

### Authentication
- Email/password authentication with bcrypt hashing (12 rounds)
- JWT access tokens (30-minute expiry) and refresh tokens (7-day expiry)
- Refresh token rotation with reuse detection
- Account lockout after failed attempts (5 attempts = 15 minute lockout)
- Password expiry and history tracking (last 5 passwords)

### Multi-Factor Authentication (MFA)
- TOTP-based authentication (6 digits, 30-second interval)
- Backup codes (10 codes per user)
- Trusted device management (30-day expiry)
- QR code generation for authenticator apps
- Support for SMS and email verification (placeholders)
- Hardware key support (WebAuthn placeholder)

### Session Management
- Maximum 5 concurrent sessions per user
- Session timeout (1 hour) and absolute timeout (24 hours)
- Session listing and termination
- Activity tracking and auto-extension

### OAuth2/OpenID Connect
- Authorization code flow with PKCE support
- Client credentials grant
- Refresh token grant
- OpenID Connect discovery endpoint
- UserInfo endpoint
- Token introspection and revocation (RFC 7009, 7662)

### API Key Management
- Secure API key generation with prefix (iq167_)
- Per-key rate limiting and IP whitelisting
- Scope and permission-based access control
- Key rotation and revocation
- Usage tracking

### Role-Based Access Control (RBAC)
- Hierarchical roles with permission inheritance
- Resource-action based permissions
- Wildcard permission support
- Permission caching in Redis

### Security Features
- Rate limiting on all sensitive endpoints
- Token blacklisting with TTL
- Security event logging
- Distributed locks for concurrent operations
- Constant-time comparisons to prevent timing attacks
- CORS support with configurable origins
- Security headers (HSTS, X-Frame-Options, etc.)

## Architecture

```
auth-service/
├── main.py                 # FastAPI application
├── config.py               # Configuration settings
├── database.py             # Database connection
├── redis_client.py         # Redis operations
├── models/
│   └── __init__.py         # SQLAlchemy models
├── routers/
│   ├── health.py           # Health check endpoints
│   ├── auth.py             # Login/logout/password
│   ├── tokens.py           # Token management
│   ├── mfa.py              # MFA management
│   ├── sessions.py         # Session management
│   ├── oauth.py            # OAuth2/OIDC
│   ├── api_keys.py         # API key management
│   └── permissions.py      # Permission checking
├── services/
│   └── auth_service.py     # Core authentication logic
├── utils/
│   ├── jwt_utils.py        # JWT token utilities
│   ├── password_utils.py   # Password hashing/validation
│   └── mfa_utils.py        # TOTP and MFA utilities
├── middleware/
│   └── __init__.py         # Auth and rate limit middleware
└── tests/
    ├── conftest.py         # Test configuration
    ├── test_api.py         # API tests
    └── test_services.py    # Unit tests
```

## API Endpoints

### Health
- `GET /health` - Basic health check
- `GET /ready` - Readiness check with dependencies
- `GET /live` - Liveness probe

### Authentication
- `POST /auth/login` - User login
- `POST /auth/mfa/verify` - Verify MFA code
- `POST /auth/logout` - Logout current session
- `POST /auth/logout/all` - Logout all sessions
- `POST /auth/password/change` - Change password
- `POST /auth/password/reset/request` - Request password reset
- `POST /auth/password/reset/confirm` - Confirm password reset
- `POST /auth/password/validate` - Validate password strength
- `GET /auth/me` - Get current user info

### Tokens
- `POST /tokens/refresh` - Refresh access token
- `POST /tokens/introspect` - Token introspection
- `POST /tokens/revoke` - Revoke a token
- `GET /tokens/verify` - Verify current token
- `GET /tokens/jwks` - JSON Web Key Set

### MFA
- `GET /mfa/status` - Get MFA status
- `POST /mfa/setup` - Initialize MFA setup
- `POST /mfa/enable` - Enable MFA with code
- `POST /mfa/disable` - Disable MFA
- `POST /mfa/verify` - Verify MFA code
- `POST /mfa/backup-codes/regenerate` - Regenerate backup codes
- `GET /mfa/backup-codes/remaining` - Get remaining backup codes
- `GET /mfa/totp/remaining-time` - Get TOTP remaining time

### Sessions
- `GET /sessions/` - List all sessions
- `GET /sessions/current` - Get current session
- `GET /sessions/count` - Get session count
- `DELETE /sessions/{id}` - Terminate session
- `DELETE /sessions/` - Terminate all sessions
- `POST /sessions/{id}/refresh` - Refresh session

### OAuth2/OIDC
- `GET /oauth/authorize` - Authorization endpoint
- `POST /oauth/token` - Token endpoint
- `POST /oauth/revoke` - Token revocation
- `GET /oauth/userinfo` - UserInfo endpoint
- `GET /oauth/.well-known/openid-configuration` - Discovery

### API Keys
- `GET /api-keys/` - List API keys
- `POST /api-keys/` - Create API key
- `GET /api-keys/{id}` - Get API key details
- `DELETE /api-keys/{id}` - Revoke API key
- `POST /api-keys/{id}/regenerate` - Regenerate API key
- `POST /api-keys/validate` - Validate API key

### Permissions
- `GET /permissions/me` - Get user permissions
- `POST /permissions/check` - Check specific permission
- `GET /permissions/roles` - List all roles
- `GET /permissions/roles/{name}` - Get role details
- `GET /permissions/all` - List all permissions
- `GET /permissions/categories` - List permission categories
- `GET /permissions/actions` - List permission actions

## Database Models

- **User** - User accounts with authentication info
- **Role** - Role definitions with hierarchy
- **Permission** - Resource-action permissions
- **ApiKey** - API key records
- **RefreshToken** - Refresh token tracking
- **UserSession** - Session records
- **SecurityEvent** - Security audit log
- **OAuthClient** - OAuth2 client applications
- **OAuthConsent** - User consent records
- **OAuthAuthorizationCode** - Auth code storage
- **PasswordHistory** - Password history for reuse prevention
- **TrustedDevice** - Trusted device records for MFA bypass

## Configuration

Copy `.env.example` to `.env` and configure:

```bash
# Database
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/iq167_auth

# Redis
REDIS_URL=redis://localhost:6379/7

# JWT (CHANGE IN PRODUCTION!)
JWT_SECRET_KEY=your_secure_secret_key_at_least_32_bytes

# OAuth2
OAUTH_ENABLED=true
OAUTH_PKCE_REQUIRED=true
```

## Running the Service

### Development
```bash
# Install dependencies
pip install -r requirements.txt

# Run with uvicorn
uvicorn main:app --host 0.0.0.0 --port 8012 --reload
```

### Docker
```bash
# Build
docker build -t iq167-auth-service .

# Run
docker run -p 8012:8012 -p 9112:9112 \
  --env-file .env \
  iq167-auth-service
```

### Docker Compose
```yaml
auth-service:
  build: ./auth-service
  ports:
    - "8012:8012"
    - "9112:9112"
  environment:
    - DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/iq167_auth
    - REDIS_URL=redis://redis:6379/7
  depends_on:
    - db
    - redis
```

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test file
pytest tests/test_api.py -v

# Run specific test
pytest tests/test_services.py::TestPasswordManager -v
```

## Metrics

Prometheus metrics available at `/metrics` (port 9112):

- `auth_requests_total` - Total API requests
- `auth_request_latency_seconds` - Request latency histogram
- `auth_active_sessions` - Current active sessions
- `auth_login_attempts_total` - Login attempts by status
- `auth_token_operations_total` - Token operations by type
- `auth_mfa_operations_total` - MFA operations by type
- `auth_security_events_total` - Security events by type

## Security Considerations

1. **JWT Secret**: Use a strong, unique secret key (32+ bytes)
2. **HTTPS**: Always use HTTPS in production
3. **Rate Limiting**: Adjust rate limits based on your needs
4. **Password Policy**: Enforce strong passwords
5. **MFA**: Encourage/require MFA for sensitive accounts
6. **Audit Logging**: Monitor security events
7. **Token Rotation**: Enable refresh token rotation
8. **IP Whitelisting**: Use for API keys when possible

## Port Assignments

- **8012** - API server
- **9112** - Prometheus metrics

## Dependencies

- FastAPI 0.109.0
- SQLAlchemy 2.0.25 (async)
- Redis 5.0.1
- PyJWT 2.8.0
- bcrypt 4.1.2
- cryptography 41.0.7

## License

Proprietary - Maxam Capital Management LLC

---

**Version**: 5.0.0  
**Last Updated**: November 2024  
**Total Lines**: ~8,500+ lines of code

# IQ-167 V5.0 ULTRA - Admin & Configuration Service

Centralized administration and configuration management for the IQ-167 multi-asset algorithmic trading platform.

## Overview

The Admin & Configuration Service provides comprehensive administrative capabilities including:

- **System Configuration Management** - Centralized configuration with versioning and caching
- **User & Role Management** - RBAC with permissions, API keys, and session management
- **Agent Configuration** - AI agent parameter management
- **Exchange Credentials** - Secure encrypted credential storage
- **Audit Logging** - Comprehensive compliance-ready audit trail
- **Feature Flags** - Gradual rollout and A/B testing support
- **Maintenance Mode** - Scheduled and emergency maintenance windows
- **Secrets Management** - Encrypted secret storage

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Admin & Configuration Service                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │   Config    │  │    User     │  │        Agent            │ │
│  │  Management │  │ Management  │  │    Configuration        │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
│                                                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │  Exchange   │  │   Audit     │  │       Feature           │ │
│  │ Credentials │  │   Logging   │  │        Flags            │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
│                                                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │ Maintenance │  │   Secrets   │  │        Roles            │ │
│  │    Mode     │  │ Management  │  │    & Permissions        │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
│                                                                  │
├─────────────────────────────────────────────────────────────────┤
│  PostgreSQL  │  Redis Cache  │  Kafka Events  │  Encryption    │
└─────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Health & Status
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Basic health check |
| GET | `/ready` | Readiness with dependency checks |
| GET | `/live` | Liveness probe |
| GET | `/metrics` | Prometheus metrics |

### Configuration (`/api/v1/config`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List all configurations |
| POST | `/` | Create configuration |
| GET | `/{key}` | Get configuration by key |
| PUT | `/{key}` | Update configuration |
| DELETE | `/{key}` | Delete configuration |
| GET | `/{key}/history` | Get version history |
| POST | `/{key}/rollback` | Rollback to previous version |
| POST | `/bulk` | Bulk set configurations |
| GET | `/export/all` | Export configurations |
| POST | `/import` | Import configurations |

### Users (`/api/v1/users`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List users |
| POST | `/` | Create user |
| GET | `/{id}` | Get user |
| PUT | `/{id}` | Update user |
| DELETE | `/{id}` | Delete user |
| POST | `/{id}/password/change` | Change password |
| POST | `/{id}/password/reset` | Admin reset password |
| POST | `/{id}/roles` | Assign role |
| DELETE | `/{id}/roles/{role}` | Remove role |
| GET | `/{id}/api-keys` | List API keys |
| POST | `/{id}/api-keys` | Create API key |

### Roles (`/api/v1/roles`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List roles |
| POST | `/` | Create role |
| GET | `/{id}` | Get role |
| PUT | `/{id}` | Update role |
| DELETE | `/{id}` | Delete role |
| GET | `/permissions/all` | List all permissions |

### Agents (`/api/v1/agents`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List agent configurations |
| POST | `/` | Create agent config |
| GET | `/{id}` | Get agent config |
| PUT | `/{id}` | Update agent config |
| DELETE | `/{id}` | Delete agent config |
| POST | `/{id}/enable` | Enable agent |
| POST | `/{id}/disable` | Disable agent |
| POST | `/{id}/clone` | Clone agent config |

### Exchanges (`/api/v1/exchanges`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List exchanges |
| POST | `/` | Create exchange |
| GET | `/{id}` | Get exchange |
| PUT | `/{id}` | Update exchange |
| GET | `/{id}/credentials` | List credentials |
| POST | `/{id}/credentials` | Add credential |
| POST | `/{id}/credentials/{cid}/rotate` | Rotate credential |
| DELETE | `/{id}/credentials/{cid}` | Revoke credential |

### Audit (`/api/v1/audit`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Query audit logs |
| GET | `/user/{id}` | Get user activity |
| GET | `/security` | Get security events |
| GET | `/config-changes` | Get config changes |
| GET | `/statistics` | Get audit statistics |

### Feature Flags (`/api/v1/features`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List feature flags |
| POST | `/` | Create feature flag |
| GET | `/{id}` | Get feature flag |
| PUT | `/{id}` | Update feature flag |
| POST | `/{id}/enable` | Enable flag |
| POST | `/{id}/disable` | Disable flag |
| GET | `/check/{name}` | Check if enabled |

### Maintenance (`/api/v1/maintenance`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/windows` | List maintenance windows |
| POST | `/windows` | Schedule maintenance |
| POST | `/windows/{id}/start` | Start maintenance |
| POST | `/windows/{id}/complete` | Complete maintenance |
| GET | `/mode` | Get maintenance mode |
| POST | `/mode` | Set maintenance mode |
| GET | `/health` | Service health status |

### Secrets (`/api/v1/secrets`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List secrets (metadata) |
| POST | `/` | Create secret |
| GET | `/{name}` | Get secret |
| PUT | `/{name}` | Update secret |
| DELETE | `/{name}` | Delete secret |
| POST | `/{name}/rotate` | Rotate secret |

## Security Features

### Encryption
- AES-256-GCM encryption for sensitive data
- Secure key derivation using PBKDF2
- Per-field encryption for credentials

### Password Security
- bcrypt hashing with configurable rounds
- Password strength validation
- Password expiry enforcement
- Account lockout after failed attempts

### API Key Management
- Secure token generation
- Hash-based storage (key never stored)
- Rate limiting per key
- IP whitelist support

### Audit Logging
- All administrative actions logged
- 7-year retention for compliance
- Searchable and exportable

## Configuration

Key environment variables:

```bash
# Service
SERVICE_PORT=8011
ENVIRONMENT=production

# Database
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db

# Redis
REDIS_URL=redis://localhost:6379/6

# Security (CHANGE IN PRODUCTION!)
ENCRYPTION_KEY=your-32-byte-encryption-key
JWT_SECRET_KEY=your-jwt-secret-key

# Audit
AUDIT_LOG_RETENTION_DAYS=2555  # 7 years
```

## Quick Start

### Local Development

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env

# Run service
python -m uvicorn main:app --reload --port 8011
```

### Docker

```bash
# Build image
docker build -t iq167-admin-service:latest .

# Run container
docker run -d \
  --name admin-service \
  -p 8011:8011 \
  -e DATABASE_URL=postgresql+asyncpg://... \
  -e REDIS_URL=redis://... \
  iq167-admin-service:latest
```

## Database Models

- **User** - User accounts with authentication
- **Role** - Role definitions with permissions
- **UserRoleAssignment** - User-role mappings
- **Permission** - Permission definitions
- **ApiKey** - API keys for programmatic access
- **UserSession** - Active user sessions
- **SystemConfig** - Configuration key-values
- **ConfigVersion** - Configuration version history
- **FeatureFlag** - Feature flag settings
- **AgentConfig** - AI agent configurations
- **Exchange** - Exchange definitions
- **ExchangeCredential** - Encrypted credentials
- **AuditLog** - Audit trail entries
- **MaintenanceWindow** - Scheduled maintenance
- **ServiceHealth** - Service health status

## Integration

### Kafka Topics
- `config-changes` - Configuration change events
- `audit-events` - Audit log events
- `user-events` - User management events

### External Services
- Notification Service - Alerts and notifications
- Auth Service - Authentication delegation

## Monitoring

- Prometheus metrics at `/metrics`
- Health endpoints for Kubernetes
- Audit statistics dashboard

## Performance

- Redis caching with configurable TTL
- Buffered audit log writes
- Connection pooling for database
- Rate limiting for API protection

## License

Proprietary - Maxam Capital Management LLC

---

**Port:** 8011 (API), 9111 (Metrics)

**Version:** 5.0.0

**Service:** admin-service

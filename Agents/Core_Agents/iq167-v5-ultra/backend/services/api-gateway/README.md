# IQ-167 V5.0 ULTRA API Gateway

High-performance API Gateway for routing, authentication, rate limiting, and request proxying to backend services.

## Features

- **Request Routing**: Smart routing to 7 backend microservices
- **Authentication**: JWT and API key authentication
- **Rate Limiting**: Multiple strategies (in-memory, Redis, sliding window, token bucket)
- **Circuit Breaker**: Automatic failure detection and recovery
- **Health Checks**: Continuous monitoring of backend services
- **Metrics**: Prometheus metrics for observability
- **CORS**: Configurable cross-origin resource sharing
- **Request Logging**: Structured logging with zerolog

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        API GATEWAY                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │   Router    │  │  Middleware │  │   Proxy     │              │
│  │             │  │             │  │             │              │
│  │ • Routes    │  │ • Auth      │  │ • Forward   │              │
│  │ • Groups    │  │ • RateLimit │  │ • Retry     │              │
│  │ • Params    │  │ • Logging   │  │ • Circuit   │              │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘              │
│         │                │                │                      │
│         └────────────────┼────────────────┘                      │
│                          │                                       │
│                          ▼                                       │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                   Backend Services                          ││
│  │  ┌─────┐ ┌─────┐ ┌───────┐ ┌──────┐ ┌─────┐ ┌────┐ ┌─────┐ ││
│  │  │Auth │ │User │ │Trading│ │Market│ │Agent│ │Risk│ │Port │ ││
│  │  │:8001│ │:8002│ │ :8003 │ │:8004 │ │:8005│ │:8006│ │:8007│ ││
│  │  └─────┘ └─────┘ └───────┘ └──────┘ └─────┘ └────┘ └─────┘ ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Health

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Basic health check |
| GET | `/ready` | Readiness probe |
| GET | `/live` | Liveness probe |
| GET | `/services/health` | All services health |

### Public Routes (No Auth)

| Method | Endpoint | Service | Description |
|--------|----------|---------|-------------|
| POST | `/api/v1/auth/login` | auth | User login |
| POST | `/api/v1/auth/register` | auth | User registration |
| POST | `/api/v1/auth/refresh` | auth | Refresh token |
| GET | `/api/v1/market/prices` | market | Get all prices |
| GET | `/api/v1/market/prices/:symbol` | market | Get price by symbol |

### Protected Routes (Auth Required)

| Method | Endpoint | Service | Description |
|--------|----------|---------|-------------|
| GET | `/api/v1/users/me` | user | Get current user |
| PATCH | `/api/v1/users/me` | user | Update current user |
| POST | `/api/v1/portfolios` | portfolio | Create portfolio |
| GET | `/api/v1/portfolios` | portfolio | List portfolios |
| GET | `/api/v1/portfolios/:id` | portfolio | Get portfolio |
| POST | `/api/v1/portfolios/:id/trade` | portfolio | Execute trade |
| POST | `/api/v1/orders` | trading | Submit order |
| GET | `/api/v1/orders` | trading | List orders |
| GET | `/api/v1/risk/portfolio/:id` | risk | Get portfolio risk |
| GET | `/api/v1/agents/signals` | agent | Get trading signals |

### Admin Routes (Admin Role Required)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/admin/users` | List all users |
| GET | `/api/v1/admin/system/stats` | System statistics |
| POST | `/api/v1/admin/system/cache/clear` | Clear cache |

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `GATEWAY_HOST` | Server host | `0.0.0.0` |
| `GATEWAY_PORT` | Server port | `8080` |
| `GATEWAY_JWT_SECRET` | JWT signing secret | - |
| `GATEWAY_RATE_LIMIT_RPS` | Requests per second | `100` |
| `GATEWAY_RATE_LIMIT_BURST` | Burst size | `200` |
| `AUTH_SERVICE_URL` | Auth service URL | `http://localhost:8001` |

### Rate Limiting

The gateway supports multiple rate limiting strategies:

- **In-Memory**: Fast, suitable for single instance
- **Redis**: Distributed, suitable for multi-instance
- **Sliding Window**: Smooth rate limiting
- **Token Bucket**: Burst-friendly rate limiting

### Circuit Breaker

Circuit breaker pattern protects against cascading failures:

- **Closed**: Normal operation, requests pass through
- **Open**: Service unhealthy, requests fail fast
- **Half-Open**: Testing if service recovered

## Installation

### Using Go

```bash
# Download dependencies
go mod download

# Build
go build -o api-gateway ./cmd/server

# Run
./api-gateway
```

### Using Docker

```bash
# Build image
docker build -t iq167-api-gateway .

# Run container
docker run -p 8080:8080 --env-file .env iq167-api-gateway
```

## Development

### Project Structure

```
api-gateway/
├── cmd/
│   └── server/
│       └── main.go          # Entry point
├── internal/
│   ├── auth/
│   │   └── jwt.go           # JWT & API key auth
│   ├── config/
│   │   └── config.go        # Configuration
│   ├── handlers/
│   │   └── handlers.go      # HTTP handlers
│   ├── health/
│   │   └── health.go        # Health checking
│   ├── middleware/
│   │   └── middleware.go    # HTTP middleware
│   ├── proxy/
│   │   └── proxy.go         # Service proxy
│   ├── ratelimit/
│   │   └── limiter.go       # Rate limiting
│   └── router/
│       └── router.go        # Route definitions
├── Dockerfile
├── go.mod
├── go.sum
└── README.md
```

### Running Tests

```bash
go test ./... -v -cover
```

### Code Quality

```bash
# Format code
go fmt ./...

# Lint code
golangci-lint run

# Vet code
go vet ./...
```

## Metrics

Prometheus metrics available at `:9100/metrics`:

| Metric | Type | Description |
|--------|------|-------------|
| `gateway_http_requests_total` | Counter | Total HTTP requests |
| `gateway_http_request_duration_seconds` | Histogram | Request duration |
| `gateway_http_requests_in_flight` | Gauge | Current requests |
| `gateway_rate_limit_hits_total` | Counter | Rate limit hits |

## Security

- JWT authentication with configurable expiration
- API key authentication for programmatic access
- Rate limiting to prevent abuse
- CORS configuration for browser security
- Security headers (XSS, CSRF, etc.)
- Request size limiting
- IP whitelisting (optional)

## Dependencies

- Go 1.22+
- Gin Web Framework
- golang-jwt/jwt
- Prometheus client
- Redis (optional, for distributed rate limiting)
- zerolog for structured logging

## License

Proprietary - Maxam Capital Management LLC

## Version

5.0.0

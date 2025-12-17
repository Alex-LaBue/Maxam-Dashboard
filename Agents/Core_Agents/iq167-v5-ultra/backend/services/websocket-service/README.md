# IQ-167 WebSocket Service

Real-time WebSocket service for the IQ-167 V5.0 ULTRA multi-asset trading platform. Provides bidirectional communication for market data streams, order updates, agent signals, and notifications.

## Features

- **Real-Time Data Streaming**: Market tickers, trades, orderbook, candles
- **Order & Position Updates**: Real-time order status, position changes, portfolio updates
- **AI Agent Signals**: Live trading signals from sentiment, technical, and fundamental agents
- **Notifications**: Alerts, warnings, and system notifications
- **JWT & API Key Auth**: Secure authentication with role-based access
- **Connection Management**: Client tracking, subscription limits, heartbeat monitoring
- **High Performance**: 10,000+ concurrent connections, message batching
- **Prometheus Metrics**: Connection, message, and latency metrics

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    WebSocket Service                         │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐       │
│  │   Handlers   │  │     Hub      │  │    Auth      │       │
│  │  • Upgrade   │  │  • Clients   │  │  • JWT       │       │
│  │  • Health    │  │  • Subs      │  │  • API Key   │       │
│  │  • Admin     │  │  • Broadcast │  │              │       │
│  └──────────────┘  └──────────────┘  └──────────────┘       │
│                           │                                  │
│                    ┌──────┴──────┐                          │
│                    │   Clients   │                          │
│                    │  • ReadPump │                          │
│                    │  • WritePump│                          │
│                    └─────────────┘                          │
├─────────────────────────────────────────────────────────────┤
│  Data Sources: Kafka, Redis Pub/Sub, Backend Services       │
└─────────────────────────────────────────────────────────────┘
```

## WebSocket Protocol

### Connection

```
ws://localhost:8090/ws
ws://localhost:8090/ws?token=<jwt_token>
ws://localhost:8090/ws?api_key=<api_key>
```

### Message Format

All messages are JSON with the following structure:

```json
{
  "type": "subscribe",
  "id": "optional-request-id",
  "channel": "ticker",
  "symbol": "SOL",
  "data": {},
  "timestamp": 1699500000000
}
```

### Message Types

| Type | Direction | Description |
|------|-----------|-------------|
| `subscribe` | Client → Server | Subscribe to channel |
| `unsubscribe` | Client → Server | Unsubscribe from channel |
| `ping` | Client → Server | Heartbeat ping |
| `authenticate` | Client → Server | Authenticate connection |
| `subscribed` | Server → Client | Subscription confirmation |
| `unsubscribed` | Server → Client | Unsubscription confirmation |
| `pong` | Server → Client | Heartbeat response |
| `authenticated` | Server → Client | Authentication success |
| `data` | Server → Client | Data message |
| `error` | Server → Client | Error message |

### Channels

| Channel | Auth Required | Description |
|---------|---------------|-------------|
| `ticker` | No | Real-time price tickers |
| `trades` | No | Live trades |
| `orderbook` | No | Orderbook updates |
| `candles` | No | OHLCV candles |
| `orders` | Yes | Order status updates |
| `positions` | Yes | Position changes |
| `portfolio` | Yes | Portfolio updates |
| `agent_signals` | No | AI agent trading signals |
| `sentiment` | No | Market sentiment data |
| `notifications` | Yes | User notifications |

### Example Messages

**Subscribe to Ticker**
```json
{
  "type": "subscribe",
  "id": "sub-1",
  "data": {
    "channel": "ticker",
    "symbols": ["SOL", "BTC", "ETH"]
  }
}
```

**Ticker Data**
```json
{
  "type": "market.ticker",
  "channel": "ticker",
  "symbol": "SOL",
  "data": {
    "symbol": "SOL",
    "price": 150.50,
    "open_24h": 145.00,
    "high_24h": 155.00,
    "low_24h": 143.00,
    "volume_24h": 1000000.0,
    "change_24h": 5.50,
    "change_pct_24h": 3.79,
    "bid": 150.40,
    "ask": 150.60,
    "timestamp": 1699500000000
  },
  "timestamp": 1699500000000
}
```

**Agent Signal**
```json
{
  "type": "agent.signal",
  "channel": "agent_signals",
  "symbol": "SOL",
  "data": {
    "signal_id": "sig-12345",
    "agent_type": "technical",
    "symbol": "SOL",
    "action": "buy",
    "confidence": 85.5,
    "score": 72.0,
    "target_price": 160.00,
    "stop_loss": 140.00,
    "reasoning": "RSI oversold, MACD bullish crossover",
    "indicators": ["RSI", "MACD", "Volume"],
    "timestamp": 1699500000000
  },
  "timestamp": 1699500000000
}
```

**Order Update**
```json
{
  "type": "order.update",
  "channel": "orders",
  "data": {
    "order_id": "ord-12345",
    "symbol": "SOL",
    "side": "buy",
    "type": "limit",
    "status": "filled",
    "price": 150.00,
    "quantity": 10.0,
    "filled_qty": 10.0,
    "avg_price": 149.95,
    "timestamp": 1699500000000
  },
  "timestamp": 1699500000000
}
```

## API Endpoints

### Health & Status
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/ready` | GET | Readiness probe |
| `/live` | GET | Liveness probe |

### WebSocket
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/ws` | GET | WebSocket upgrade endpoint |

### Statistics
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/stats` | GET | Service statistics |
| `/api/v1/subscriptions` | GET | Subscription counts |

### Admin
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/admin/clients` | GET | Connected clients |
| `/api/v1/admin/broadcast` | POST | Broadcast message |
| `/api/v1/admin/clients/:id` | DELETE | Disconnect client |

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `WS_HOST` | `0.0.0.0` | Server host |
| `WS_PORT` | `8090` | Server port |
| `WS_MAX_CONNECTIONS` | `10000` | Max concurrent connections |
| `WS_MAX_SUBS_PER_CONN` | `100` | Max subscriptions per connection |
| `WS_PING_INTERVAL` | `30s` | Heartbeat ping interval |
| `WS_PONG_TIMEOUT` | `60s` | Pong timeout |
| `WS_JWT_SECRET` | - | JWT signing secret |
| `WS_ENABLE_AUTH` | `true` | Enable authentication |
| `WS_ALLOW_ANONYMOUS` | `false` | Allow anonymous connections |
| `WS_METRICS_ENABLED` | `true` | Enable Prometheus metrics |
| `WS_METRICS_PORT` | `9101` | Metrics port |

## Installation

### Local Development

```bash
# Clone repository
cd backend/services/websocket-service

# Install dependencies
go mod download

# Run service
go run ./cmd/server

# Run tests
go test ./... -v -cover
```

### Docker

```bash
# Build image
docker build -t iq167-websocket:latest .

# Run container
docker run -p 8090:8090 -p 9101:9101 \
  -e WS_JWT_SECRET=your-secret-key \
  iq167-websocket:latest
```

## Metrics

Prometheus metrics available at `:9101/metrics`:

| Metric | Type | Description |
|--------|------|-------------|
| `websocket_connections_total` | Counter | Total connections |
| `websocket_connections_active` | Gauge | Active connections |
| `websocket_connection_duration_seconds` | Histogram | Connection duration |
| `websocket_messages_received_total` | Counter | Messages received |
| `websocket_messages_sent_total` | Counter | Messages sent |
| `websocket_bytes_received_total` | Counter | Bytes received |
| `websocket_bytes_sent_total` | Counter | Bytes sent |
| `websocket_subscriptions` | Gauge | Active subscriptions |
| `websocket_errors_total` | Counter | Total errors |

## Error Codes

| Code | Description |
|------|-------------|
| 4000 | Bad request |
| 4001 | Unauthorized |
| 4003 | Forbidden |
| 4029 | Too many requests |
| 4100 | Invalid message format |
| 4101 | Invalid channel |
| 4102 | Invalid symbol |
| 4103 | Subscription limit reached |
| 4104 | Authentication required |
| 4105 | Token expired |
| 5000 | Internal server error |
| 5003 | Service unavailable |

## Project Structure

```
websocket-service/
├── cmd/
│   └── server/
│       └── main.go           # Entry point
├── internal/
│   ├── auth/
│   │   ├── auth.go           # JWT & API key auth
│   │   └── auth_test.go
│   ├── config/
│   │   └── config.go         # Configuration
│   ├── handlers/
│   │   └── handlers.go       # HTTP handlers
│   ├── hub/
│   │   ├── hub.go            # Connection hub
│   │   ├── client.go         # Client management
│   │   └── hub_test.go
│   ├── metrics/
│   │   └── metrics.go        # Prometheus metrics
│   └── middleware/
│       └── middleware.go     # HTTP middleware
├── pkg/
│   └── protocol/
│       ├── protocol.go       # Message definitions
│       └── protocol_test.go
├── Dockerfile
├── go.mod
├── go.sum
├── .env.example
└── README.md
```

## Dependencies

- Go 1.22+
- Gin Web Framework
- Gorilla WebSocket
- golang-jwt/jwt
- Prometheus client
- zerolog

## License

© 2024 Maxam Capital Management LLC. All Rights Reserved. Proprietary and Confidential.

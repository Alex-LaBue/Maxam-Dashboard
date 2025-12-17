# IQ-167 Notification Service

Multi-channel notification delivery system for the IQ-167 trading platform. Supports email, push notifications, SMS, webhooks, and messaging platform integrations.

## Features

- **Multi-Channel Delivery**: Email (SMTP/SendGrid), Push (FCM/APNs), SMS (Twilio), Webhooks, Slack, Telegram, Discord
- **User Preferences**: Per-user channel preferences, quiet hours, digest options
- **Price Alerts**: Configurable price alerts with multiple conditions
- **Templates**: Reusable notification templates with Jinja2 rendering
- **Rate Limiting**: Per-channel rate limiting to prevent abuse
- **Retry Logic**: Automatic retry for failed deliveries
- **Kafka Integration**: Event-driven notification processing
- **Metrics**: Prometheus metrics for monitoring

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    NOTIFICATION SERVICE                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐        │
│  │  Kafka   │  │   API    │  │  Redis   │  │PostgreSQL│        │
│  │ Consumer │  │ Gateway  │  │  Cache   │  │    DB    │        │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘        │
│       │             │             │             │               │
│       └─────────────┼─────────────┼─────────────┘               │
│                     │             │                              │
│                     ▼             ▼                              │
│           ┌─────────────────────────────────┐                   │
│           │    NOTIFICATION MANAGER         │                   │
│           │  - User Preferences             │                   │
│           │  - Channel Selection            │                   │
│           │  - Template Rendering           │                   │
│           │  - Rate Limiting                │                   │
│           └─────────────┬───────────────────┘                   │
│                         │                                        │
│       ┌────────┬────────┼────────┬────────┬────────┐            │
│       ▼        ▼        ▼        ▼        ▼        ▼            │
│  ┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐  │
│  │ Email  ││  Push  ││  SMS   ││Webhook ││ Slack  ││Telegram│  │
│  │Service ││Service ││Service ││Service ││Service ││Service │  │
│  └────────┘└────────┘└────────┘└────────┘└────────┘└────────┘  │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Health
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/ready` | Readiness check |
| GET | `/live` | Liveness check |
| GET | `/metrics` | Prometheus metrics |

### Notifications
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/notifications/send` | Send notification |
| POST | `/api/v1/notifications/alert` | Send alert |
| POST | `/api/v1/notifications/batch` | Batch send |
| GET | `/api/v1/notifications/user/{user_id}` | List user notifications |
| GET | `/api/v1/notifications/{id}` | Get notification |
| POST | `/api/v1/notifications/{id}/read` | Mark as read |
| DELETE | `/api/v1/notifications/{id}` | Delete notification |

### Preferences
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/preferences/{user_id}` | Get preferences |
| PUT | `/api/v1/preferences/{user_id}` | Update preferences |
| DELETE | `/api/v1/preferences/{user_id}` | Reset preferences |

### Price Alerts
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/alerts` | Create alert |
| GET | `/api/v1/alerts` | List alerts |
| GET | `/api/v1/alerts/{id}` | Get alert |
| PUT | `/api/v1/alerts/{id}` | Update alert |
| DELETE | `/api/v1/alerts/{id}` | Delete alert |

### Webhooks
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/webhooks` | Create webhook |
| GET | `/api/v1/webhooks` | List webhooks |
| PUT | `/api/v1/webhooks/{id}` | Update webhook |
| DELETE | `/api/v1/webhooks/{id}` | Delete webhook |
| POST | `/api/v1/webhooks/{id}/test` | Test webhook |

### Templates
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/templates` | Create template |
| GET | `/api/v1/templates` | List templates |
| PUT | `/api/v1/templates/{id}` | Update template |
| DELETE | `/api/v1/templates/{id}` | Delete template |
| POST | `/api/v1/templates/{id}/render` | Render template |

### Devices
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/devices/register` | Register device |
| DELETE | `/api/v1/devices/{token}` | Unregister device |
| GET | `/api/v1/devices/user/{user_id}` | List devices |

## Notification Channels

### Email
- **SMTP**: Standard SMTP with TLS support
- **SendGrid**: API-based delivery with tracking

### Push Notifications
- **Firebase Cloud Messaging (FCM)**: Android and web
- **Apple Push Notification service (APNs)**: iOS

### SMS
- **Twilio**: SMS delivery with delivery status tracking

### Webhooks
- HMAC signature verification
- Configurable retry logic
- Category/alert type filtering

### Messaging Platforms
- **Slack**: Webhook and Bot API support
- **Telegram**: Bot API
- **Discord**: Webhook support

## Alert Types

| Alert Type | Priority | Description |
|------------|----------|-------------|
| `liquidation_warning` | CRITICAL | Position near liquidation |
| `margin_call` | CRITICAL | Margin requirements not met |
| `security_alert` | CRITICAL | Security-related events |
| `risk_limit_breach` | HIGH | Risk limits exceeded |
| `stop_loss_triggered` | HIGH | Stop loss order executed |
| `order_rejected` | HIGH | Order rejected by exchange |
| `order_filled` | NORMAL | Order filled |
| `order_cancelled` | NORMAL | Order cancelled |
| `price_alert` | NORMAL | Price target reached |
| `agent_signal` | NORMAL | AI agent signal |

## Configuration

See `.env.example` for all configuration options.

### Required Environment Variables

```bash
# Database
DATABASE_URL=postgresql://user:pass@host:5432/notifications

# Redis
REDIS_URL=redis://localhost:6379/3

# At least one email provider
SMTP_HOST=smtp.gmail.com
SMTP_USERNAME=your-email
SMTP_PASSWORD=your-password
```

## Development

### Prerequisites
- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- Kafka (optional)

### Setup

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file
cp .env.example .env

# Run database migrations
alembic upgrade head

# Start service
python main.py
```

### Docker

```bash
# Build image
docker build -t iq167-notification-service .

# Run container
docker run -p 8008:8008 -p 9108:9108 \
  --env-file .env \
  iq167-notification-service
```

## Testing

```bash
# Run tests
pytest tests/ -v

# With coverage
pytest tests/ --cov=src --cov-report=html
```

## Metrics

Prometheus metrics available at `/metrics`:

| Metric | Type | Description |
|--------|------|-------------|
| `notification_http_requests_total` | Counter | Total HTTP requests |
| `notification_http_request_duration_seconds` | Histogram | Request latency |
| `notification_sent_total` | Counter | Notifications sent by channel |
| `notification_active_connections` | Gauge | Active DB connections |

## Project Structure

```
notification-service/
├── main.py                 # Application entry point
├── requirements.txt        # Python dependencies
├── Dockerfile             # Container configuration
├── .env.example           # Environment template
├── src/
│   ├── api/               # API endpoints
│   │   ├── health.py      # Health checks
│   │   ├── notifications.py
│   │   ├── preferences.py
│   │   ├── alerts.py
│   │   ├── webhooks.py
│   │   ├── templates.py
│   │   └── devices.py
│   ├── core/              # Core infrastructure
│   │   ├── config.py      # Configuration
│   │   ├── database.py    # Database setup
│   │   ├── redis.py       # Redis client
│   │   └── kafka.py       # Kafka consumer
│   ├── models/            # Database models
│   │   └── __init__.py    # All models
│   └── services/          # Business logic
│       ├── email_service.py
│       ├── push_service.py
│       ├── sms_service.py
│       ├── webhook_service.py
│       ├── messaging_service.py
│       └── notification_manager.py
└── tests/                 # Test suite
```

## License

Proprietary - Maxam Capital Management LLC

# IQ-167 Analytics & Reporting Service

**Version:** 5.0.0  
**Port:** 8010  
**Metrics Port:** 9110

## Overview

The Analytics & Reporting Service provides comprehensive analytics, performance metrics calculation, report generation, and data export capabilities for the IQ-167 trading platform. It aggregates data from multiple services to deliver real-time and historical performance insights.

## Features

- **Performance Analytics**: 40+ performance metrics including Sharpe ratio, Sortino ratio, max drawdown, VaR
- **Real-time Dashboards**: Live performance dashboards with customizable views
- **Report Generation**: PDF, Excel, CSV, and JSON reports for performance, risk, tax, and regulatory purposes
- **Data Export**: Bulk export of historical data in multiple formats
- **Alerting System**: Configurable alerts based on performance metrics
- **Agent Performance Tracking**: Track AI agent signal accuracy and contribution
- **Time Series Storage**: High-frequency equity and trade time series
- **Data Aggregation**: Automatic daily/monthly/yearly aggregation

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                     ANALYTICS & REPORTING SERVICE                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │                         API LAYER                                │   │
│   │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐ │   │
│   │  │ Health   │ │Dashboard │ │Performance│ │ Reports  │ │Exports │ │   │
│   │  │ API      │ │ API      │ │ API       │ │ API      │ │ API    │ │   │
│   │  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └────────┘ │   │
│   │  ┌──────────┐                                                    │   │
│   │  │ Alerts   │                                                    │   │
│   │  │ API      │                                                    │   │
│   │  └──────────┘                                                    │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                    │                                     │
│                                    ▼                                     │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │                      SERVICE LAYER                               │   │
│   │  ┌────────────────┐ ┌────────────────┐ ┌────────────────┐       │   │
│   │  │  Performance   │ │     Data       │ │    Report      │       │   │
│   │  │  Calculator    │ │  Aggregator    │ │   Generator    │       │   │
│   │  │  (40+ metrics) │ │ (Daily/Monthly)│ │ (PDF/XLS/CSV)  │       │   │
│   │  └────────────────┘ └────────────────┘ └────────────────┘       │   │
│   │  ┌────────────────┐                                              │   │
│   │  │   Dashboard    │                                              │   │
│   │  │   Service      │                                              │   │
│   │  └────────────────┘                                              │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                    │                                     │
│                                    ▼                                     │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │                      DATA LAYER                                  │   │
│   │  ┌────────────┐  ┌────────────┐  ┌────────────┐                 │   │
│   │  │ PostgreSQL │  │ TimescaleDB│  │   Redis    │                 │   │
│   │  │  (Primary) │  │(Time Series)│  │  (Cache)  │                 │   │
│   │  └────────────┘  └────────────┘  └────────────┘                 │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Health

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Basic health check |
| GET | `/ready` | Readiness with dependencies |
| GET | `/live` | Liveness with uptime |
| GET | `/metrics` | Prometheus metrics |

### Performance (45+ endpoints)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/performance/overview` | Performance overview |
| GET | `/api/v1/performance/daily` | Daily return history |
| GET | `/api/v1/performance/monthly` | Monthly return history |
| GET | `/api/v1/performance/drawdown` | Drawdown analysis |
| GET | `/api/v1/performance/trades` | Trade statistics |
| GET | `/api/v1/performance/risk` | Risk metrics |
| GET | `/api/v1/performance/agents` | AI agent performance |
| GET | `/api/v1/performance/metrics` | Detailed metrics |
| GET | `/api/v1/performance/comparison` | Period comparison |

### Dashboards

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/dashboards/summary` | Dashboard summary |
| GET | `/api/v1/dashboards/portfolio` | Portfolio dashboard |
| GET | `/api/v1/dashboards/trading` | Trading dashboard |
| GET | `/api/v1/dashboards/risk` | Risk dashboard |

### Reports

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/reports/types` | List report types |
| POST | `/api/v1/reports` | Create new report |
| GET | `/api/v1/reports` | List user's reports |
| GET | `/api/v1/reports/{id}` | Get report details |
| GET | `/api/v1/reports/{id}/status` | Get generation status |
| GET | `/api/v1/reports/{id}/download` | Download report |
| DELETE | `/api/v1/reports/{id}` | Delete report |
| POST | `/api/v1/reports/{id}/regenerate` | Regenerate report |
| POST | `/api/v1/reports/schedule` | Schedule recurring |
| GET | `/api/v1/reports/templates` | List templates |

### Exports

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/exports/formats` | List export formats |
| GET | `/api/v1/exports/daily` | Export daily data |
| GET | `/api/v1/exports/monthly` | Export monthly data |
| GET | `/api/v1/exports/trades` | Export trade history |
| GET | `/api/v1/exports/portfolio` | Export portfolio snapshots |
| GET | `/api/v1/exports/equity-curve` | Export equity curve |
| POST | `/api/v1/exports/bulk` | Bulk export job |

### Alerts

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/alerts/metrics` | Available metrics |
| POST | `/api/v1/alerts` | Create alert |
| GET | `/api/v1/alerts` | List alerts |
| GET | `/api/v1/alerts/{id}` | Get alert details |
| PUT | `/api/v1/alerts/{id}` | Update alert |
| DELETE | `/api/v1/alerts/{id}` | Delete alert |
| POST | `/api/v1/alerts/{id}/enable` | Enable alert |
| POST | `/api/v1/alerts/{id}/disable` | Disable alert |
| POST | `/api/v1/alerts/{id}/test` | Test notification |
| GET | `/api/v1/alerts/{id}/history` | Trigger history |

## Performance Metrics

### Return Metrics
- Total Return / Total Return %
- CAGR (Compound Annual Growth Rate)
- Annualized Return
- Daily/Weekly/Monthly Returns
- YTD Return

### Risk-Adjusted Metrics
- Sharpe Ratio
- Sortino Ratio
- Calmar Ratio
- Omega Ratio
- Information Ratio

### Risk Metrics
- Maximum Drawdown
- Value at Risk (VaR 95%, 99%)
- Conditional VaR (CVaR)
- Volatility (30d, Annualized)
- Beta / Alpha

### Trade Metrics
- Win Rate
- Profit Factor
- Average Trade Return
- Largest Win / Loss
- Max Consecutive Wins/Losses
- Average Hold Time

### Distribution Metrics
- Skewness
- Kurtosis
- Recovery Factor

## Report Types

| Type | Description | Formats |
|------|-------------|---------|
| `performance` | Comprehensive performance analysis | PDF, JSON, XLSX |
| `trade_analysis` | Detailed trade breakdown | PDF, CSV, XLSX |
| `risk` | Risk metrics and stress testing | PDF, JSON |
| `portfolio` | Portfolio composition analysis | PDF, JSON, XLSX |
| `tax` | Tax-relevant trade summary | PDF, CSV, XLSX |
| `regulatory` | Compliance reporting | PDF, JSON |

## Data Models

### PerformanceSnapshot
Point-in-time performance capture with returns, risk metrics, and trade statistics.

### DailyPerformance
Aggregated daily metrics including P&L, trades, and benchmark comparison.

### MonthlyPerformance
Monthly aggregation with comprehensive metrics and YTD tracking.

### TradeAnalytics
Per-trade analytics with attribution, execution quality, and market conditions.

### AgentPerformance
AI agent signal tracking with hit rate and P&L contribution.

## Configuration

### Environment Variables

```bash
# Service
ANALYTICS_HOST=0.0.0.0
ANALYTICS_PORT=8010
DEBUG=false

# Database
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/analytics
TIMESERIES_URL=postgresql://postgres:postgres@localhost:5432/timeseries

# Redis
REDIS_URL=redis://localhost:6379/5

# Aggregation
SNAPSHOT_INTERVAL_MINUTES=15
RETENTION_DAYS_RAW=30
RETENTION_DAYS_AGGREGATED=365

# Performance
RISK_FREE_RATE=0.05
BENCHMARK_SYMBOL=BTCUSDT
```

## Development

### Prerequisites
- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- TimescaleDB (optional, for high-frequency data)

### Setup

```bash
# Clone and navigate
cd analytics-service

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env with your configuration

# Run database migrations
alembic upgrade head

# Start service
python main.py
```

### Docker

```bash
# Build image
docker build -t iq167-analytics-service:5.0.0 .

# Run container
docker run -d \
  --name analytics-service \
  -p 8010:8010 \
  -p 9110:9110 \
  -e DATABASE_URL=postgresql://... \
  -e REDIS_URL=redis://... \
  -v /data/reports:/data/reports \
  iq167-analytics-service:5.0.0
```

## Testing

```bash
# Run all tests
pytest

# With coverage
pytest --cov=src --cov-report=html

# Specific test file
pytest tests/test_performance.py -v
```

## Prometheus Metrics

| Metric | Type | Description |
|--------|------|-------------|
| `analytics_http_requests_total` | Counter | Total HTTP requests |
| `analytics_http_request_duration_seconds` | Histogram | Request duration |
| `analytics_reports_queued` | Gauge | Reports in queue |
| `analytics_aggregations_running` | Gauge | Active aggregations |

## Project Structure

```
analytics-service/
├── main.py                    # Application entry point
├── requirements.txt           # Python dependencies
├── Dockerfile                 # Container configuration
├── .env.example               # Environment template
├── README.md                  # This file
├── src/
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py          # Configuration settings
│   │   ├── database.py        # Database setup
│   │   └── redis.py           # Redis client
│   ├── models/
│   │   └── __init__.py        # Database models
│   ├── services/
│   │   ├── __init__.py
│   │   ├── performance_calculator.py
│   │   ├── data_aggregator.py
│   │   ├── report_generator.py
│   │   └── dashboard_service.py
│   └── api/
│       ├── __init__.py
│       ├── health.py
│       ├── dashboards.py
│       ├── performance.py
│       ├── reports.py
│       ├── exports.py
│       └── alerts.py
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_api.py
    └── test_services.py
```

## Integration

### Service Dependencies
- **Portfolio Service**: Position and portfolio data
- **Trading Service**: Trade execution data
- **Market Data Service**: Price data for benchmarking
- **Risk Service**: Risk calculations

### Kafka Topics (Consumed)
- `trades` - Trade execution events
- `orders` - Order events
- `positions` - Position updates
- `portfolio-updates` - Portfolio changes
- `agent-signals` - AI agent signals

## License

Proprietary - Maxam Capital Management LLC

© 2024 Maxam Capital Management LLC. All Rights Reserved.

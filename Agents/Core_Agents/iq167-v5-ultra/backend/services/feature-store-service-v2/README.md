# IQ-167 V5.0 ULTRA - Feature Store Service

## Overview

The Feature Store Service is a comprehensive platform for managing, storing, and serving features for the IQ-167 AI trading system's machine learning models. It provides both online (low-latency) and offline (batch) feature storage with support for 16+ asset classes.

**Port:** 8021 (HTTP) / 9121 (Metrics)

## Key Features

- **Online Feature Store**: Redis-backed low-latency feature serving (<50ms)
- **Offline Feature Store**: TimescaleDB for historical feature storage
- **Feature Groups**: Organize related features with common entity types
- **Feature Views**: Combine features from multiple groups for serving
- **Transformations**: Reusable feature transformations (standardize, normalize, etc.)
- **Materialization**: Automated pipeline from offline to online store
- **Statistics & Drift Detection**: Monitor feature distributions and detect drift
- **Training Datasets**: Generate ML training datasets from features
- **Scheduled Jobs**: Automated feature materialization with cron scheduling

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                      Feature Store Service                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                 │
│  │   Online    │  │   Offline   │  │  Feature    │                 │
│  │   Store     │  │   Store     │  │  Registry   │                 │
│  │  (Redis)    │  │(TimescaleDB)│  │ (PostgreSQL)│                 │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘                 │
│         │                │                │                         │
│         └────────────────┼────────────────┘                         │
│                          │                                          │
│  ┌───────────────────────┴───────────────────────┐                 │
│  │              Feature Serving API               │                 │
│  │  • get_online_features (sub-50ms latency)     │                 │
│  │  • get_historical_features                     │                 │
│  │  • batch_get_features                          │                 │
│  └───────────────────────────────────────────────┘                 │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Feature Serving (Low Latency)
- `GET /serving/online/{entity_type}/{entity_id}` - Get features for entity
- `POST /serving/online/batch` - Batch get features
- `POST /serving/online/write` - Write features to online store
- `GET /serving/view/{view_name}/{entity_id}` - Get features via view
- `GET /serving/agent/{agent_name}/{entity_id}` - Agent-specific features

### Feature Management
- `POST /feature-groups` - Create feature group
- `GET /feature-groups` - List feature groups
- `POST /features` - Create feature
- `POST /features/batch` - Batch create features
- `GET /features` - List features

### Transformations
- `POST /transformations` - Create transformation
- `POST /transformations/{id}/fit` - Fit transformation to data
- `POST /transformations/{id}/apply` - Apply transformation

### Feature Views
- `POST /feature-views` - Create feature view
- `GET /feature-views` - List feature views
- `POST /feature-views/{id}/activate` - Activate view

### Materialization
- `POST /materialization/jobs` - Create materialization job
- `GET /materialization/jobs` - List jobs
- `POST /materialization/jobs/{id}/cancel` - Cancel job
- `POST /materialization/jobs/{id}/retry` - Retry failed job

### Statistics & Drift
- `POST /statistics/compute` - Compute feature statistics
- `POST /statistics/drift/detect` - Detect distribution drift
- `GET /statistics/feature/{id}` - Get feature statistics history

### Training Datasets
- `POST /training-datasets` - Create training dataset
- `POST /training-datasets/{id}/generate` - Generate dataset

### Scheduled Jobs
- `POST /scheduled-jobs` - Create scheduled job
- `POST /scheduled-jobs/{id}/enable` - Enable job
- `POST /scheduled-jobs/{id}/trigger` - Manual trigger

## Agent Feature Namespaces

Each AI agent has a dedicated feature namespace:

| Agent | Prefix | Key Features |
|-------|--------|--------------|
| Sentiment | `sent_` | twitter_sentiment_score, fear_greed_index |
| Fundamental | `fund_` | tvl_usd, protocol_revenue_30d, pe_ratio |
| Technical | `tech_` | price_sma_20, rsi_14, macd_signal |
| Liquidity | `liq_` | bid_ask_spread, depth_imbalance |
| Portfolio | `port_` | position_size, sharpe_ratio |
| Risk | `risk_` | var_95, cvar_95, liquidity_risk |
| Master | `master_` | composite_score, confidence_level |

## Entity Types

- `asset` - Cryptocurrency/traditional asset
- `protocol` - DeFi protocol
- `wallet` - Blockchain wallet
- `pool` - Liquidity pool
- `user` - Platform user
- `order` - Trading order
- `position` - Open position

## Quick Start

```bash
# Start services
docker-compose up -d

# Check health
curl http://localhost:8021/health

# Write features
curl -X POST http://localhost:8021/serving/online/write \
  -H "Content-Type: application/json" \
  -d '{"entity_type": "asset", "entity_id": "SOL", "features": {"price": 150.25, "tvl": 50000000}}'

# Read features
curl http://localhost:8021/serving/online/asset/SOL
```

## Configuration

Key environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVICE_PORT` | 8021 | HTTP port |
| `METRICS_PORT` | 9121 | Prometheus metrics port |
| `DATABASE_URL` | - | PostgreSQL connection string |
| `REDIS_URL` | - | Redis connection string |
| `ONLINE_STORE_TTL_SECONDS` | 3600 | Default TTL for online features |
| `SERVING_TIMEOUT_MS` | 50 | Maximum serving latency target |
| `MAX_FEATURE_GROUPS` | 500 | Maximum feature groups |
| `MAX_FEATURES_PER_GROUP` | 200 | Maximum features per group |

## Performance Targets

- Online feature retrieval: <50ms (p99)
- Batch retrieval (100 entities): <200ms
- Feature write: <10ms
- Materialization throughput: 10,000 rows/sec

## Dependencies

- PostgreSQL 15 with TimescaleDB
- Redis 7
- Python 3.11+
- FastAPI
- SQLAlchemy 2.0
- Prometheus client

## Testing

```bash
# Run tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=. --cov-report=html
```

## Monitoring

Prometheus metrics available at `/metrics`:

- `feature_store_serving_latency_seconds` - Feature serving latency
- `feature_store_online_store_size` - Online store key count
- `feature_store_materialization_jobs_total` - Materialization job counts
- `feature_store_feature_groups_total` - Feature group count

## License

Proprietary - Maxam Capital Management LLC

---

© 2024 Maxam Capital Management LLC. All Rights Reserved.

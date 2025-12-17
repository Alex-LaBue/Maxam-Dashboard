# IQ-167 V5.0 ULTRA - Data Validation Service

## Overview

The Data Validation Service provides comprehensive data quality management for the IQ-167 trading platform, including schema validation, anomaly detection, quality scoring, and alerting across 16+ asset classes.

**Port:** 8022 (HTTP) | 9122 (Prometheus Metrics)

## Key Features

- **Schema Validation**: Define and enforce data schemas across sources
- **Validation Rules**: Customizable rules with severity levels
- **Expectation Suites**: Great Expectations-style data contracts
- **Anomaly Detection**: Multiple algorithms (Z-score, IQR, MAD, EWMA)
- **Data Profiling**: Automatic column statistics and distributions
- **Quality Scoring**: Multi-dimensional quality metrics
- **Quality SLAs**: Service level agreements with breach alerting
- **Scheduled Validation**: Cron-based automated validation jobs
- **Multi-channel Alerts**: Slack, email, PagerDuty, webhooks

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                    DATA VALIDATION SERVICE                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                 │
│  │   Schema    │  │  Anomaly    │  │   Quality   │                 │
│  │ Validation  │  │ Detection   │  │  Scoring    │                 │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘                 │
│         │                │                │                         │
│         └────────────────┼────────────────┘                         │
│                          │                                          │
│                          ▼                                          │
│  ┌─────────────────────────────────────────────────────────────────┐│
│  │               VALIDATION ENGINE                                 ││
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐           ││
│  │  │  Rules   │ │Expecttns │ │ Profiles │ │  Alerts  │           ││
│  │  │ Engine   │ │ Engine   │ │ Engine   │ │ Manager  │           ││
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘           ││
│  └─────────────────────────────────────────────────────────────────┘│
│                          │                                          │
│         ┌────────────────┼────────────────┐                         │
│         ▼                ▼                ▼                         │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                 │
│  │  PostgreSQL │  │    Redis    │  │   Kafka     │                 │
│  │  (Schemas)  │  │  (Cache)    │  │ (Streaming) │                 │
│  └─────────────┘  └─────────────┘  └─────────────┘                 │
└─────────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Schema Management
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/schemas` | Create a new schema |
| GET | `/schemas` | List all schemas |
| GET | `/schemas/{id}` | Get schema details |
| PUT | `/schemas/{id}` | Update schema |
| DELETE | `/schemas/{id}` | Delete schema |
| GET | `/schemas/types` | List schema types |

### Validation Rules
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/rules` | Create validation rule |
| GET | `/rules` | List rules |
| GET | `/rules/types` | List rule types |
| POST | `/rules/{id}/validate` | Run rule validation |

### Anomaly Detection
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/anomalies/detect` | Detect anomalies |
| GET | `/anomalies/methods` | List detection methods |
| POST | `/anomalies/detectors` | Create detector |
| GET | `/anomalies/detectors` | List detectors |
| GET | `/anomalies/stats` | Get anomaly statistics |

### Data Quality
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/quality/score` | Calculate quality score |
| GET | `/quality/dimensions` | List quality dimensions |
| GET | `/quality/scores` | List historical scores |
| POST | `/quality/rules` | Create quality rule |
| POST | `/quality/slas` | Create quality SLA |

### Alerting
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/alerts` | List alerts |
| POST | `/alerts` | Create alert |
| POST | `/alerts/{id}/acknowledge` | Acknowledge alert |
| POST | `/alerts/{id}/resolve` | Resolve alert |
| POST | `/alerts/channels` | Create alert channel |
| POST | `/alerts/rules` | Create alert rule |

### Scheduling
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/schedules` | Create schedule |
| GET | `/schedules` | List schedules |
| GET | `/schedules/upcoming` | List upcoming runs |
| POST | `/schedules/{id}/trigger` | Manual trigger |
| POST | `/schedules/validate-cron` | Validate cron expression |

## Quality Dimensions

| Dimension | Weight | Description |
|-----------|--------|-------------|
| Completeness | 25% | Presence of required data |
| Accuracy | 25% | Correctness of values |
| Consistency | 20% | Uniformity across datasets |
| Timeliness | 15% | Data freshness |
| Uniqueness | 15% | Absence of duplicates |

## Anomaly Detection Methods

| Method | Description | Use Case |
|--------|-------------|----------|
| Z-Score | Standard deviation based | Normally distributed data |
| IQR | Interquartile range | Robust to outliers |
| MAD | Median absolute deviation | Non-parametric |
| Moving Average | Windowed comparison | Time series |
| EWMA | Exponentially weighted | Recent data emphasis |

## Quick Start

```bash
# Start services
docker-compose up -d

# Verify health
curl http://localhost:8022/health

# Create a schema
curl -X POST http://localhost:8022/schemas \
  -H "Content-Type: application/json" \
  -d '{
    "name": "crypto_price",
    "fields": {
      "symbol": {"type": "string", "required": true},
      "price": {"type": "float", "required": true, "min": 0}
    }
  }'

# Detect anomalies
curl -X POST http://localhost:8022/anomalies/detect \
  -H "Content-Type: application/json" \
  -d '{
    "field": "price",
    "values": [100, 101, 99, 102, 500, 98, 103],
    "method": "zscore",
    "threshold": 3.0
  }'
```

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVICE_PORT` | 8022 | HTTP port |
| `METRICS_PORT` | 9122 | Prometheus metrics port |
| `DATABASE_URL` | postgresql://... | Database connection |
| `REDIS_URL` | redis://localhost:6379/14 | Redis connection |
| `VALIDATION_TIMEOUT_SECONDS` | 30 | Validation timeout |
| `ANOMALY_ZSCORE_THRESHOLD` | 3.0 | Default Z-score threshold |
| `QUALITY_THRESHOLD_WARNING` | 0.8 | Quality warning level |

## Performance Targets

| Metric | Target |
|--------|--------|
| Schema validation latency (p99) | < 50ms |
| Anomaly detection (1000 points) | < 100ms |
| Quality score calculation | < 200ms |
| Batch validation (10K records) | < 5s |

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=. --cov-report=html

# Run specific test class
pytest tests/test_api.py::TestAnomalyEndpoints -v
```

## Monitoring

### Prometheus Metrics
- `validation_total` - Total validations by schema/status
- `validation_duration_seconds` - Validation latency
- `anomalies_detected_total` - Anomalies by method/field
- `data_quality_score` - Current quality scores
- `alerts_sent_total` - Alerts by type/severity

## Dependencies

- PostgreSQL 15+
- Redis 7+
- Python 3.11+
- FastAPI
- SQLAlchemy 2.0
- scikit-learn (anomaly detection)

---

**Classification:** CONFIDENTIAL  
**© 2024 Maxam Capital Management LLC. All Rights Reserved.**

# IQ-167 V5.0 ULTRA - Workflow Orchestration Service

Comprehensive workflow definitions, task orchestration, DAG execution, and pipeline management for the IQ-167 multi-asset algorithmic trading platform.

## Overview

The Workflow Orchestration Service provides Airflow/Prefect-style workflow management capabilities for:

- **Workflow Definitions**: Define complex multi-step workflows with DAG structures
- **Task Management**: Create and configure tasks with various executors
- **Execution Engine**: Run workflows with full state tracking and error handling
- **Scheduling**: Cron-based scheduling with catchup and failure handling
- **Triggers**: Event-driven, webhook, and dependency-based workflow triggers
- **Monitoring**: Real-time metrics, events, and performance tracking

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                  WORKFLOW ORCHESTRATION SERVICE                      │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │
│  │  Workflow   │  │    Task     │  │   Schedule  │  │   Trigger   │ │
│  │ Definitions │  │ Definitions │  │   Manager   │  │   Manager   │ │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘ │
│         │                │                │                │         │
│         ▼                ▼                ▼                ▼         │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    EXECUTION ENGINE                           │   │
│  │  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐          │   │
│  │  │  DAG    │  │  State  │  │  Queue  │  │ Executor │          │   │
│  │  │ Runner  │  │ Manager │  │ Manager │  │  Pool    │          │   │
│  │  └─────────┘  └─────────┘  └─────────┘  └─────────┘          │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                              │                                       │
│                              ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    EXECUTORS                                  │   │
│  │  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐      │   │
│  │  │ Python │ │  HTTP  │ │ Agent  │ │Database│ │ Kafka  │      │   │
│  │  └────────┘ └────────┘ └────────┘ └────────┘ └────────┘      │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

## API Endpoints

| Category | Endpoint | Method | Description |
|----------|----------|--------|-------------|
| **Health** | `/health` | GET | Health check |
| | `/health/live` | GET | Liveness probe |
| | `/health/ready` | GET | Readiness probe |
| **Workflows** | `/workflows` | GET | List workflow definitions |
| | `/workflows` | POST | Create workflow |
| | `/workflows/{id}` | GET | Get workflow |
| | `/workflows/{id}` | PUT | Update workflow |
| | `/workflows/{id}` | DELETE | Delete workflow |
| | `/workflows/{id}/activate` | POST | Activate workflow |
| | `/workflows/{id}/publish` | POST | Publish workflow |
| | `/workflows/{id}/clone` | POST | Clone workflow |
| | `/workflows/{id}/dag` | GET | Get DAG visualization |
| | `/workflows/types` | GET | List workflow types |
| **Tasks** | `/tasks` | GET | List task definitions |
| | `/tasks` | POST | Create task |
| | `/tasks/{id}` | GET/PUT/DELETE | Manage task |
| | `/tasks/types` | GET | List task types |
| | `/tasks/executors` | GET | List executor types |
| **Runs** | `/runs` | GET | List workflow runs |
| | `/runs` | POST | Create/start run |
| | `/runs/{id}` | GET | Get run details |
| | `/runs/{id}/tasks` | GET | Get run tasks |
| | `/runs/{id}/dag` | GET | Get run DAG with status |
| | `/runs/{id}/start` | POST | Start pending run |
| | `/runs/{id}/pause` | POST | Pause running run |
| | `/runs/{id}/resume` | POST | Resume paused run |
| | `/runs/{id}/cancel` | POST | Cancel run |
| | `/runs/{id}/retry` | POST | Retry failed run |
| | `/runs/active` | GET | Get active runs |
| **Schedules** | `/schedules` | GET/POST | List/create schedules |
| | `/schedules/{id}` | GET/PUT/DELETE | Manage schedule |
| | `/schedules/{id}/enable` | POST | Enable schedule |
| | `/schedules/{id}/disable` | POST | Disable schedule |
| | `/schedules/{id}/trigger` | POST | Manually trigger |
| | `/schedules/upcoming` | GET | List upcoming runs |
| | `/schedules/validate-cron` | POST | Validate cron expression |
| **Triggers** | `/triggers` | GET/POST | List/create triggers |
| | `/triggers/{id}` | GET/PUT/DELETE | Manage trigger |
| | `/triggers/{id}/fire` | POST | Manually fire trigger |
| | `/triggers/webhook/{path}` | POST | Webhook endpoint |
| **Events** | `/events` | GET | List workflow events |
| | `/events/{id}` | GET | Get event details |
| | `/events/stats` | GET | Event statistics |
| **Artifacts** | `/artifacts` | GET | List artifacts |
| | `/artifacts/{id}` | GET | Get artifact |
| | `/artifacts/{id}/download` | GET | Download artifact |
| **Queues** | `/queues` | GET | List queue items |
| | `/queues/claim` | POST | Claim tasks |
| | `/queues/{id}/complete` | POST | Complete task |
| | `/queues/{id}/fail` | POST | Fail task |
| | `/queues/stats` | GET | Queue statistics |
| **Metrics** | `/metrics` | GET | List metrics |
| | `/metrics/summary` | GET | Metrics summary |
| | `/metrics/system` | GET | System metrics |
| | `/metrics/workflow/{id}` | GET | Workflow metrics |

## Workflow Types

| Type | Description | Category | Tasks |
|------|-------------|----------|-------|
| `trading_pipeline` | End-to-end trading workflow | Trading | data_ingestion → signal_generation → risk_assessment → execution |
| `data_pipeline` | Data ingestion and processing | Data | data_fetch → validation → transformation → storage |
| `agent_pipeline` | Multi-agent analysis workflow | AI | sentiment → technical → fundamental → synthesis |
| `risk_assessment` | Risk evaluation workflow | Risk | position_analysis → var_calculation → stress_testing |
| `rebalancing` | Portfolio rebalancing | Portfolio | target_calculation → trade_generation → execution |
| `backtesting` | Strategy backtesting | Research | data_prep → strategy_execution → performance_calc |
| `ml_training` | ML model training | ML | feature_extraction → training → evaluation → registration |
| `scheduled_report` | Automated reporting | Reporting | data_collection → metric_calc → report_gen → distribution |

## Task Executors

| Executor | Description | Use Cases |
|----------|-------------|-----------|
| `python` | Execute Python functions | Data processing, ML, calculations |
| `http` | Make HTTP requests | API calls, webhooks, external services |
| `agent` | Execute AI agent tasks | Sentiment, technical, fundamental analysis |
| `database` | Database operations | Queries, inserts, transactions |
| `kafka` | Kafka pub/sub | Event streaming, message passing |
| `shell` | Shell commands | System tasks, scripts |

## Quick Start

### Using Docker Compose

```bash
# Start all services
docker-compose up -d

# Start with Kafka (for event-driven workflows)
docker-compose --profile kafka up -d

# View logs
docker-compose logs -f workflow-orchestration-service

# Stop services
docker-compose down
```

### API Examples

```bash
# Create a workflow
curl -X POST http://localhost:8023/workflows \
  -H "Content-Type: application/json" \
  -d '{
    "name": "my-trading-pipeline",
    "workflow_type": "trading_pipeline",
    "dag_definition": {"nodes": []},
    "default_priority": "high"
  }'

# Start a workflow run
curl -X POST http://localhost:8023/runs \
  -H "Content-Type: application/json" \
  -d '{
    "workflow_id": "<workflow-id>",
    "params": {"symbol": "SOL/USD"},
    "priority": "high"
  }'

# Check run status
curl http://localhost:8023/runs/<run-id>

# Create a schedule
curl -X POST http://localhost:8023/schedules \
  -H "Content-Type: application/json" \
  -d '{
    "workflow_id": "<workflow-id>",
    "name": "hourly-trading",
    "cron_expression": "0 * * * *"
  }'
```

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVICE_PORT` | 8023 | HTTP service port |
| `METRICS_PORT` | 9123 | Prometheus metrics port |
| `DATABASE_URL` | postgresql+asyncpg://... | Database connection |
| `REDIS_URL` | redis://localhost:6379/15 | Redis connection |
| `KAFKA_BOOTSTRAP_SERVERS` | localhost:9092 | Kafka servers |
| `SCHEDULER_ENABLED` | true | Enable scheduler |
| `MAX_CONCURRENT_WORKFLOWS` | 100 | Max concurrent workflows |
| `MAX_CONCURRENT_TASKS` | 500 | Max concurrent tasks |
| `WORKFLOW_TIMEOUT_SECONDS` | 3600 | Default workflow timeout |
| `TASK_TIMEOUT_SECONDS` | 300 | Default task timeout |
| `DAG_MAX_NODES` | 500 | Max nodes per DAG |
| `DAG_PARALLELISM` | 16 | Max parallel task execution |

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=. --cov-report=html

# Run specific test class
pytest tests/test_api.py::TestWorkflowEndpoints -v
```

## Monitoring

### Prometheus Metrics

- `workflow_runs_total` - Total workflow runs by status
- `workflow_task_runs_total` - Total task runs by status
- `workflow_active_runs` - Currently active workflows
- `workflow_active_tasks` - Currently active tasks
- `workflow_queue_size` - Task queue depth
- `workflow_http_requests_total` - HTTP request count
- `workflow_http_request_duration_seconds` - Request latency

### Health Endpoints

- `/health` - Overall health status
- `/health/live` - Kubernetes liveness probe
- `/health/ready` - Kubernetes readiness probe
- `/prometheus` - Prometheus metrics endpoint

## Dependencies

- **Python**: 3.11+
- **PostgreSQL**: 15+
- **Redis**: 7+
- **Kafka**: 3.x (optional)

## License

© 2024 Maxam Capital Management LLC. All Rights Reserved.

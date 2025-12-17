# IQ-167 V5.0 ULTRA Agent Service

Multi-Agent AI Trading System with 7 specialized agents for cryptocurrency and traditional finance trading.

## Overview

The Agent Service implements a sophisticated multi-agent architecture where seven specialized AI agents collaborate to analyze markets, manage risk, and execute trades.

## Agents

### 1. Sentiment Agent
- NLP/LLM analysis of market sentiment
- Sources: Twitter, Reddit, Discord, News
- Outputs: Social score, news score, on-chain sentiment

### 2. Fundamental Agent
- Protocol metrics analysis (TVL, revenue, users)
- Tokenomics evaluation
- Fair value estimation

### 3. Technical Agent
- 50+ technical indicators
- Multi-timeframe analysis
- ML pattern recognition
- Support/resistance detection

### 4. Liquidity Agent
- Order book depth analysis
- Market impact estimation
- Execution strategy recommendation
- Venue optimization

### 5. Portfolio Agent
- Kelly Criterion position sizing
- Mean-variance optimization
- Rebalancing recommendations
- Correlation management

### 6. Risk Agent
- VaR/CVaR calculations
- Drawdown monitoring
- Smart contract risk assessment
- **VETO power** on risky trades

### 7. Master Integration Agent
- Signal aggregation
- Conflict resolution
- Confidence scoring
- Final decision synthesis

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    AGENT ORCHESTRATOR                        │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐       │
│  │SENTIMENT │ │FUNDMNTL  │ │TECHNICAL │ │LIQUIDITY │       │
│  │  AGENT   │ │  AGENT   │ │  AGENT   │ │  AGENT   │       │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘       │
│       │            │            │            │              │
│       └────────────┴─────┬──────┴────────────┘              │
│                          ▼                                   │
│  ┌──────────┐    ┌──────────────────┐    ┌──────────┐      │
│  │PORTFOLIO │◄───│ SIGNAL           │───►│   RISK   │      │
│  │  AGENT   │    │ AGGREGATION      │    │  AGENT   │      │
│  └────┬─────┘    └────────┬─────────┘    └────┬─────┘      │
│       │                   │                   │              │
│       └───────────────────┼───────────────────┘              │
│                           ▼                                  │
│                  ┌────────────────┐                          │
│                  │    MASTER      │                          │
│                  │ INTEGRATION    │                          │
│                  │    AGENT       │                          │
│                  └────────┬───────┘                          │
│                           │                                  │
│                           ▼                                  │
│                  ┌────────────────┐                          │
│                  │   TRADING      │                          │
│                  │   DECISION     │                          │
│                  └────────────────┘                          │
└─────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Health
- `GET /health` - Basic health check
- `GET /ready` - Readiness probe
- `GET /live` - Liveness probe
- `GET /metrics` - Prometheus metrics

### Agents
- `GET /api/v1/agents` - Orchestrator state
- `GET /api/v1/agents/list` - List all agents
- `GET /api/v1/agents/{type}` - Get agent state
- `PATCH /api/v1/agents/{type}` - Update agent config
- `POST /api/v1/agents/{type}/run` - Run agent on demand

### Signals
- `POST /api/v1/signals/generate` - Generate signals
- `POST /api/v1/signals/decision` - Generate trading decision
- `GET /api/v1/signals/pending` - Get pending decisions
- `GET /api/v1/signals/history` - Signal history
- `GET /api/v1/signals/stats` - Signal statistics

### Admin
- `GET /api/v1/admin/status` - System status
- `GET /api/v1/admin/config` - System configuration
- `POST /api/v1/admin/reset-stats` - Reset daily stats
- `GET /api/v1/admin/performance` - Performance metrics

## Installation

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -e .

# Copy environment file
cp .env.example .env
# Edit .env with your configuration

# Run the service
uvicorn src.main:app --host 0.0.0.0 --port 8005
```

## Docker

```bash
# Build image
docker build -t iq167-agent-service:5.0.0 .

# Run container
docker run -d \
  --name agent-service \
  -p 8005:8005 \
  --env-file .env \
  iq167-agent-service:5.0.0
```

## Configuration

Key configuration parameters:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `AGENT_CYCLE_INTERVAL_SECS` | 60 | Analysis cycle interval |
| `AGENT_CONFIDENCE_THRESHOLD` | 0.6 | Minimum confidence for signals |
| `AGENT_CONSENSUS_REQUIRED` | 4 | Agents needed for consensus |
| `RISK_MAX_VAR_PCT` | 0.05 | Maximum portfolio VaR |
| `RISK_MAX_DRAWDOWN_PCT` | 0.15 | Maximum drawdown trigger |
| `RISK_MAX_LEVERAGE` | 3.0 | Maximum leverage allowed |

## Signal Flow

1. **Market Data** → Fetched from Market Data Service
2. **Agent Analysis** → All agents analyze in parallel
3. **Signal Generation** → Each agent produces a signal
4. **Aggregation** → Master agent aggregates signals
5. **Risk Check** → Risk agent validates decision
6. **Decision** → Final trading decision generated
7. **Execution** → Decision sent to Trading Service

## Confidence & Consensus

| Action | Min Confidence | Consensus Required |
|--------|---------------|-------------------|
| Large Position | 85% | 5/6 agents |
| Medium Position | 70% | 4/6 agents |
| Small Position | 60% | 3/6 agents |
| Position Increase | 75% | 4/6 agents |
| Position Reduction | 50% | 2/6 agents |
| Emergency Exit | 40% | Risk veto only |

## License

Proprietary - Maxam Capital Management LLC

© 2024 Maxam Capital. All Rights Reserved.

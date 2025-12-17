# IQ-167 V5.0 ULTRA Backtesting Service

Event-driven backtesting framework with strategy optimization for the IQ-167 trading platform.

## Features

- **Event-Driven Engine**: Realistic simulation with proper order execution and fill modeling
- **Multi-Asset Support**: Backtest across multiple symbols and asset classes simultaneously
- **Built-in Strategies**: SMA Crossover, RSI Mean Reversion, Momentum, Bollinger Bands, Trend Following
- **Custom Strategies**: Support for user-defined strategies with full API access
- **Strategy Optimization**: Grid search, random search for parameter tuning
- **Comprehensive Metrics**: 40+ performance metrics including Sharpe, Sortino, Calmar, VaR/CVaR
- **Historical Data**: Integration with Binance, Coinbase, and internal market data service
- **Queue Management**: Concurrent backtest execution with Redis-based queue
- **Progress Tracking**: Real-time progress updates via Redis pub/sub
- **Results Persistence**: Full trade history, equity curves, and metrics in PostgreSQL

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                     BACKTESTING SERVICE                              │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐             │
│  │    API      │    │  Backtest   │    │    Data     │             │
│  │  Endpoints  │───▶│   Manager   │◀───│  Provider   │             │
│  └─────────────┘    └──────┬──────┘    └─────────────┘             │
│                            │                                        │
│                            ▼                                        │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                    BACKTEST ENGINE                           │   │
│  │  ┌───────────┐  ┌───────────┐  ┌───────────┐               │   │
│  │  │  Strategy │  │   Order   │  │ Portfolio │               │   │
│  │  │  Executor │  │  Manager  │  │  Tracker  │               │   │
│  │  └───────────┘  └───────────┘  └───────────┘               │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                            │                                        │
│                            ▼                                        │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐             │
│  │   Metrics   │    │   Results   │    │   Redis     │             │
│  │ Calculator  │───▶│  Storage    │───▶│   Cache     │             │
│  └─────────────┘    └─────────────┘    └─────────────┘             │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Health & Metrics

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Service health check |
| GET | `/ready` | Readiness with dependency checks |
| GET | `/live` | Liveness check |
| GET | `/metrics` | Prometheus metrics |
| GET | `/metrics/queue` | Queue status metrics |

### Backtests

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/backtests` | Create and queue backtest |
| GET | `/api/v1/backtests` | List user's backtests |
| GET | `/api/v1/backtests/{id}` | Get backtest details |
| GET | `/api/v1/backtests/{id}/progress` | Get real-time progress |
| GET | `/api/v1/backtests/{id}/results` | Get backtest results |
| GET | `/api/v1/backtests/{id}/trades` | Get trade history |
| GET | `/api/v1/backtests/{id}/equity-curve` | Get equity curve |
| POST | `/api/v1/backtests/{id}/cancel` | Cancel running backtest |
| POST | `/api/v1/backtests/{id}/clone` | Clone backtest config |
| DELETE | `/api/v1/backtests/{id}` | Delete backtest |

### Strategies

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/strategies/builtin` | List built-in strategies |
| GET | `/api/v1/strategies/builtin/{name}` | Get built-in strategy details |
| POST | `/api/v1/strategies` | Save custom strategy |
| GET | `/api/v1/strategies` | List user's strategies |
| GET | `/api/v1/strategies/{id}` | Get strategy details |
| PUT | `/api/v1/strategies/{id}` | Update strategy |
| DELETE | `/api/v1/strategies/{id}` | Delete strategy |

### Optimization

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/optimize` | Start optimization run |
| GET | `/api/v1/optimize` | List optimization runs |
| GET | `/api/v1/optimize/{id}` | Get optimization details |
| GET | `/api/v1/optimize/{id}/progress` | Get progress |
| GET | `/api/v1/optimize/{id}/results` | Get results |
| POST | `/api/v1/optimize/{id}/cancel` | Cancel optimization |

### Historical Data

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/data/historical` | Fetch OHLCV data |
| GET | `/api/v1/data/datasets` | List cached datasets |
| GET | `/api/v1/data/symbols` | List available symbols |
| GET | `/api/v1/data/exchanges` | List supported exchanges |
| GET | `/api/v1/data/timeframes` | List supported timeframes |
| POST | `/api/v1/data/synthetic` | Generate synthetic data |

## Built-in Strategies

### SMA Crossover
```python
{
    "strategy_name": "sma_crossover",
    "strategy_config": {
        "fast_period": 10,
        "slow_period": 30,
        "position_size": 0.95
    }
}
```

### RSI Mean Reversion
```python
{
    "strategy_name": "rsi_mean_reversion",
    "strategy_config": {
        "rsi_period": 14,
        "oversold": 30,
        "overbought": 70,
        "position_size": 0.5
    }
}
```

### Momentum
```python
{
    "strategy_name": "momentum",
    "strategy_config": {
        "lookback_period": 20,
        "momentum_threshold": 0.0,
        "max_position_size": 0.25,
        "rebalance_frequency": 5
    }
}
```

### Bollinger Band
```python
{
    "strategy_name": "bollinger_band",
    "strategy_config": {
        "period": 20,
        "std_dev": 2.0,
        "position_size": 0.5
    }
}
```

### Trend Following
```python
{
    "strategy_name": "trend_following",
    "strategy_config": {
        "fast_ema": 12,
        "slow_ema": 26,
        "atr_period": 14,
        "atr_multiplier": 2.0,
        "position_size": 0.9
    }
}
```

## Performance Metrics

The service calculates 40+ metrics including:

**Returns**
- Total Return, Total Return %
- CAGR (Compound Annual Growth Rate)
- Annualized Return, Annualized Volatility

**Risk Metrics**
- Sharpe Ratio, Sortino Ratio, Calmar Ratio
- Maximum Drawdown, Max Drawdown Duration
- VaR (95%, 99%), CVaR (95%)

**Trade Statistics**
- Total Trades, Win Rate
- Profit Factor
- Average Win/Loss
- Max Consecutive Wins/Losses

**Other**
- Alpha, Beta (vs benchmark)
- Average Exposure
- Total Commission/Slippage

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | - | PostgreSQL connection string |
| `REDIS_URL` | `redis://localhost:6379/4` | Redis connection string |
| `DEFAULT_INITIAL_CAPITAL` | `100000.0` | Default starting capital |
| `MAX_CONCURRENT_BACKTESTS` | `10` | Max parallel backtests |
| `RISK_FREE_RATE` | `0.05` | Annual risk-free rate for Sharpe |

## Development

### Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Redis 7+

### Setup

```bash
# Clone and navigate
cd backtesting-service

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your settings

# Run migrations
alembic upgrade head

# Start service
python main.py
```

### Docker

```bash
# Build image
docker build -t backtesting-service .

# Run container
docker run -d \
  --name backtesting \
  -p 8009:8009 \
  -p 9109:9109 \
  -e DATABASE_URL=postgresql://... \
  -e REDIS_URL=redis://... \
  backtesting-service
```

## Testing

```bash
# Run all tests
pytest

# With coverage
pytest --cov=src --cov-report=html

# Specific test file
pytest tests/test_engine.py -v
```

## Prometheus Metrics

| Metric | Type | Description |
|--------|------|-------------|
| `backtest_http_requests_total` | Counter | Total HTTP requests |
| `backtest_http_request_duration_seconds` | Histogram | Request latency |
| `backtests_queued` | Gauge | Pending backtests |
| `backtests_running` | Gauge | Active backtests |

## License

Proprietary - Maxam Capital Management LLC

---

**Version**: 5.0.0  
**Port**: 8009 (HTTP), 9109 (Metrics)  
**Service**: backtesting-service

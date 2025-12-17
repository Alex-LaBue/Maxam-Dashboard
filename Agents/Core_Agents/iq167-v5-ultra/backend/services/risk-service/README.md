# IQ-167 V5.0 ULTRA Risk Service

Comprehensive risk management service for the IQ-167 multi-asset trading platform.

## Features

- **VaR/CVaR Calculations**
  - Parametric (Variance-Covariance)
  - Historical Simulation
  - Monte Carlo Simulation
  - Position-level contribution analysis

- **Risk Limits Management**
  - Real-time limit monitoring
  - Customizable thresholds
  - Automatic alerting on breaches
  - Multi-level limits (portfolio, asset class, position)

- **Hedging Recommendations**
  - Delta hedging strategies
  - Portfolio insurance
  - Pairs trading suggestions
  - Diversification recommendations

- **Stress Testing**
  - Predefined scenarios (2008 crash, COVID, crypto winter)
  - Custom scenario support
  - Sensitivity analysis
  - Factor-based stress testing

- **Portfolio Greeks**
  - Delta, Gamma, Vega, Theta, Rho
  - Portfolio-level aggregation
  - Greeks limits enforcement

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Risk Service                                │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │     VaR      │  │   Limits     │  │   Hedging    │          │
│  │  Calculator  │  │   Manager    │  │   Service    │          │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘          │
│         │                  │                  │                  │
│         └──────────────────┼──────────────────┘                  │
│                            │                                     │
│                     ┌──────▼───────┐                            │
│                     │    Risk      │                            │
│                     │   Manager    │                            │
│                     └──────┬───────┘                            │
│                            │                                     │
│  ┌──────────────┐  ┌──────▼───────┐  ┌──────────────┐          │
│  │   Stress     │  │    API       │  │   Greeks     │          │
│  │   Testing    │  │   Layer      │  │  Calculator  │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Risk Analysis

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/risk/summary/{portfolio_id}` | Get comprehensive risk summary |
| POST | `/api/v1/risk/var` | Calculate VaR |
| GET | `/api/v1/risk/var/{portfolio_id}` | Get VaR for portfolio |
| GET | `/api/v1/risk/limits/{portfolio_id}` | Get risk limits status |
| PATCH | `/api/v1/risk/limits/{portfolio_id}` | Update risk limit |

### Alerts

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/risk/alerts/{portfolio_id}` | Get active alerts |
| POST | `/api/v1/risk/alerts/acknowledge` | Acknowledge alert |

### Stress Testing

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/risk/stress-test` | Run stress tests |
| GET | `/api/v1/risk/stress-test/{portfolio_id}` | Get stress test results |
| GET | `/api/v1/risk/sensitivity/{portfolio_id}` | Run sensitivity analysis |

### Hedging

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/risk/hedge` | Get hedge recommendations |
| POST | `/api/v1/risk/check-trade` | Check trade risk impact |

### Greeks

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/risk/greeks/{portfolio_id}` | Get portfolio Greeks |
| GET | `/api/v1/risk/correlation/{portfolio_id}` | Get correlation matrix |

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `RISK_HOST` | Server host | `0.0.0.0` |
| `RISK_PORT` | Server port | `8006` |
| `RISK_DATABASE_URL` | PostgreSQL connection URL | - |
| `RISK_REDIS_URL` | Redis connection URL | - |
| `RISK_KAFKA_BROKERS` | Kafka brokers | `localhost:9092` |
| `RISK_MAX_PORTFOLIO_VAR_PCT` | Max VaR limit | `0.05` |
| `RISK_MAX_DRAWDOWN_PCT` | Max drawdown limit | `0.15` |
| `RISK_MAX_LEVERAGE` | Max leverage limit | `3.0` |
| `RISK_HEDGING_ENABLED` | Enable hedging | `true` |
| `RISK_STRESS_TEST_ENABLED` | Enable stress tests | `true` |

### Risk Limits

Default limits can be configured per portfolio:

```python
{
    "max_portfolio_var_pct": 0.05,      # 5% max VaR
    "max_portfolio_cvar_pct": 0.08,     # 8% max CVaR
    "max_drawdown_pct": 0.15,           # 15% max drawdown
    "max_leverage": 3.0,                 # 3x max leverage
    "max_single_position_pct": 0.15,    # 15% max position
    "max_sector_concentration_pct": 0.40, # 40% max sector
    "max_counterparty_exposure_pct": 0.25 # 25% max counterparty
}
```

## Stress Test Scenarios

### Predefined Scenarios

| Scenario | Description | Crypto Impact | Equity Impact |
|----------|-------------|---------------|---------------|
| `market_crash_2008` | 2008 Financial Crisis | -80% | -50% |
| `covid_crash_2020` | March 2020 COVID crash | -50% | -35% |
| `crypto_winter_2022` | 2022 Crypto contagion | -70% | -15% |
| `flash_crash` | Sudden flash crash | -25% | -10% |
| `rate_shock` | +200bps rate spike | -15% | -20% |

### Custom Scenarios

```json
{
    "description": "Custom bear scenario",
    "shocks": {
        "crypto": -0.40,
        "equity": -0.25,
        "fixed_income": 0.05
    },
    "volatility_multiplier": 2.0
}
```

## Installation

### Using pip

```bash
pip install -e .
```

### Using Docker

```bash
docker build -t iq167-risk-service:5.0.0 .
docker run -d --name risk-service \
    -p 8006:8006 \
    --env-file .env \
    iq167-risk-service:5.0.0
```

## Development

### Running Locally

```bash
# Install dependencies
pip install -e ".[dev]"

# Run service
uvicorn src.main:app --reload --port 8006
```

### Running Tests

```bash
pytest tests/ -v --cov=src
```

## Dependencies

- **Python**: 3.11+
- **FastAPI**: Web framework
- **NumPy/SciPy**: Scientific computing
- **PostgreSQL**: Primary database
- **Redis**: Caching and pub/sub
- **Kafka**: Event streaming

## License

Proprietary - Maxam Capital Management LLC

## Version

5.0.0 - November 2024

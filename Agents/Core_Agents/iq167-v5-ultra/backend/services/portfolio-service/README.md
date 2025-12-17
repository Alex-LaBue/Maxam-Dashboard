# IQ-167 V5.0 ULTRA Portfolio Service

Portfolio management service for positions, P&L, NAV tracking, and performance metrics.

## Features

- **Portfolio Management**: Create, update, and manage multiple portfolios
- **Position Tracking**: Real-time position management with tax lot tracking
- **NAV Calculation**: Continuous Net Asset Value calculation and history
- **P&L Tracking**: Realized and unrealized P&L with multiple cost basis methods
- **Performance Metrics**: Sharpe ratio, Sortino ratio, max drawdown, and more
- **Transaction History**: Complete audit trail of all portfolio activities
- **Multi-Asset Support**: Crypto, equities, fixed income, commodities

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    PORTFOLIO SERVICE                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │  Portfolio  │  │  Position   │  │ Transaction │              │
│  │  Manager    │  │  Service    │  │  Service    │              │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘              │
│         │                │                │                      │
│         └────────────────┼────────────────┘                      │
│                          │                                       │
│  ┌─────────────┐  ┌──────┴──────┐  ┌─────────────┐              │
│  │    NAV      │  │    P&L      │  │ Performance │              │
│  │  Service    │  │  Service    │  │  Service    │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                      API Layer (FastAPI)                    ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
```

## API Endpoints

### Portfolios

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/portfolios` | Create portfolio |
| GET | `/api/v1/portfolios` | List portfolios |
| GET | `/api/v1/portfolios/{id}` | Get portfolio |
| PATCH | `/api/v1/portfolios/{id}` | Update portfolio |
| GET | `/api/v1/portfolios/{id}/summary` | Get portfolio summary |
| GET | `/api/v1/portfolios/{id}/allocation` | Get allocation breakdown |

### Positions

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/portfolios/{id}/positions` | List positions |
| GET | `/api/v1/portfolios/{id}/positions/{pos_id}` | Get position |
| PATCH | `/api/v1/portfolios/{id}/positions/{pos_id}` | Update position |
| GET | `/api/v1/portfolios/{id}/positions/{pos_id}/tax-lots` | Get tax lots |
| POST | `/api/v1/portfolios/{id}/positions/update-prices` | Update prices |

### Trading

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/portfolios/{id}/trade` | Execute trade |
| POST | `/api/v1/portfolios/{id}/positions/{pos_id}/close` | Close position |
| POST | `/api/v1/portfolios/{id}/deposit` | Deposit funds |
| POST | `/api/v1/portfolios/{id}/withdraw` | Withdraw funds |
| GET | `/api/v1/portfolios/{id}/cash` | Get cash balance |

### Transactions

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/portfolios/{id}/transactions` | List transactions |
| GET | `/api/v1/portfolios/{id}/transactions/{tx_id}` | Get transaction |
| GET | `/api/v1/portfolios/{id}/transactions/summary` | Trading summary |

### NAV & Performance

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/portfolios/{id}/nav` | Get current NAV |
| POST | `/api/v1/portfolios/{id}/nav/record` | Record NAV snapshot |
| GET | `/api/v1/portfolios/{id}/nav/history` | Get NAV history |
| GET | `/api/v1/portfolios/{id}/drawdown` | Get drawdown |
| GET | `/api/v1/portfolios/{id}/returns` | Get return series |
| GET | `/api/v1/portfolios/{id}/pnl` | Get P&L report |
| GET | `/api/v1/portfolios/{id}/pnl/daily` | Get daily P&L |
| GET | `/api/v1/portfolios/{id}/pnl/realized` | Get realized P&L |
| GET | `/api/v1/portfolios/{id}/performance` | Get performance metrics |
| GET | `/api/v1/portfolios/{id}/performance/history` | Performance history |
| GET | `/api/v1/portfolios/{id}/metrics` | All metrics summary |

### Health

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/ready` | Readiness probe |
| GET | `/live` | Liveness probe |

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `PORTFOLIO_HOST` | Server host | `0.0.0.0` |
| `PORTFOLIO_PORT` | Server port | `8007` |
| `PORTFOLIO_DATABASE_URL` | PostgreSQL connection | - |
| `PORTFOLIO_REDIS_URL` | Redis connection | - |
| `PORTFOLIO_KAFKA_BROKERS` | Kafka brokers | - |
| `PORTFOLIO_PNL_CALCULATION_METHOD` | Cost basis method | `fifo` |
| `PORTFOLIO_DEFAULT_BASE_CURRENCY` | Base currency | `USD` |

### P&L Calculation Methods

- **FIFO**: First In, First Out (default)
- **LIFO**: Last In, First Out
- **Average**: Average cost basis

### Fee Structure

| Fee Type | Default | Description |
|----------|---------|-------------|
| Trading Fee | 0.1% | Per-trade fee |
| Management Fee | 2% | Annual management fee |
| Performance Fee | 20% | Above high water mark |

## Data Models

### Portfolio

```json
{
  "id": "uuid",
  "name": "Main Portfolio",
  "portfolio_type": "trading",
  "base_currency": "USD",
  "initial_capital": 1000000,
  "current_nav": 1150000,
  "high_water_mark": 1200000,
  "is_active": true,
  "is_paper": false
}
```

### Position

```json
{
  "id": "uuid",
  "symbol": "SOL",
  "asset_class": "crypto",
  "side": "long",
  "quantity": 1000,
  "average_entry_price": 100.50,
  "current_price": 125.75,
  "market_value": 125750,
  "unrealized_pnl": 25250,
  "unrealized_pnl_pct": 25.12,
  "weight_pct": 10.93
}
```

### Performance Metrics

```json
{
  "total_return_pct": 15.5,
  "annualized_return_pct": 45.2,
  "volatility": 28.5,
  "sharpe_ratio": 1.58,
  "sortino_ratio": 2.15,
  "max_drawdown_pct": 12.3,
  "win_rate": 65.5,
  "profit_factor": 2.1
}
```

## Installation

### Using pip

```bash
pip install -r requirements.txt
```

### Using Docker

```bash
docker build -t iq167-portfolio-service .
docker run -p 8007:8007 --env-file .env iq167-portfolio-service
```

## Development

### Running Locally

```bash
# Install dependencies
pip install -r requirements.txt

# Run the service
uvicorn src.main:app --reload --port 8007
```

### Running Tests

```bash
pytest tests/ -v --cov=src
```

### Code Quality

```bash
# Format code
black src/ tests/

# Lint code
ruff src/ tests/

# Type checking
mypy src/
```

## Dependencies

- Python 3.11+
- FastAPI
- SQLAlchemy 2.0 (async)
- PostgreSQL
- Redis
- Apache Kafka
- NumPy/Pandas

## License

Proprietary - Maxam Capital Management LLC

## Version

5.0.0

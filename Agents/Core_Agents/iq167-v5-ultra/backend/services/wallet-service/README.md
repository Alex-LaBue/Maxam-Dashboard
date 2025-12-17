# IQ-167 V5.0 ULTRA - Wallet & Custody Service

Secure wallet management, custody integration, and transaction signing service for the IQ-167 multi-asset algorithmic trading platform.

## Overview

The Wallet & Custody Service provides enterprise-grade cryptocurrency wallet management with support for:

- **Multi-Chain Support**: Solana, Ethereum, Bitcoin, Polygon, Arbitrum, Optimism, BNB Chain
- **Custody Integration**: Fireblocks, BitGo, Ledger Vault, and internal custody
- **Multi-Signature Wallets**: Configurable M-of-N signature schemes
- **Secure Key Management**: HSM integration, encrypted key storage
- **Transaction Management**: Creation, signing, broadcasting, and monitoring
- **Withdrawal Workflows**: Approval workflows, limits, and whitelisting
- **Policy Engine**: Configurable withdrawal limits, velocity checks, and approvals

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Wallet & Custody Service                   │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐          │
│  │   Wallet    │  │ Transaction │  │  Withdrawal │          │
│  │   Service   │  │   Service   │  │   Service   │          │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘          │
│         │                │                │                  │
│  ┌──────┴────────────────┴────────────────┴──────┐          │
│  │              Policy Service                    │          │
│  └────────────────────┬──────────────────────────┘          │
│                       │                                      │
│  ┌────────────────────┴──────────────────────────┐          │
│  │             Signing Service                    │          │
│  └────────────────────┬──────────────────────────┘          │
│                       │                                      │
│  ┌────────────────────┴──────────────────────────┐          │
│  │           Custody Providers                    │          │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐      │          │
│  │  │Fireblocks│ │  BitGo   │ │ Internal │      │          │
│  │  └──────────┘ └──────────┘ └──────────┘      │          │
│  └───────────────────────────────────────────────┘          │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

## Features

### Wallet Management
- Create hot, warm, cold, and custody wallets
- Multi-signature wallet support (M-of-N)
- Address generation with BIP-44 derivation
- Balance tracking and synchronization
- Automatic sweeping from hot to cold wallets

### Transaction Handling
- Transaction creation with fee estimation
- Multi-signature transaction signing
- Blockchain broadcasting
- Confirmation monitoring
- Transaction status tracking

### Withdrawal Security
- Configurable daily/single transaction limits
- Multi-level approval workflows
- Address whitelisting with cooling periods
- Velocity checks and rate limiting
- 2FA requirement for withdrawals

### Custody Integration
- **Fireblocks**: Full API integration for institutional custody
- **BitGo**: Multi-signature wallet management
- **Ledger Vault**: Hardware security module integration
- **Internal**: Self-custody with encrypted key storage

## API Endpoints

### Health
- `GET /health` - Service health check
- `GET /ready` - Readiness probe
- `GET /live` - Liveness probe

### Wallets
- `POST /wallets` - Create new wallet
- `GET /wallets` - List wallets
- `GET /wallets/{wallet_id}` - Get wallet details
- `PUT /wallets/{wallet_id}` - Update wallet
- `GET /wallets/{wallet_id}/balances` - Get wallet balances

### Addresses
- `POST /addresses` - Generate new address
- `GET /addresses` - List addresses
- `GET /addresses/{address}` - Get address details

### Transactions
- `POST /transactions` - Create transaction
- `GET /transactions` - List transactions
- `GET /transactions/{tx_id}` - Get transaction details
- `POST /transactions/{tx_id}/submit` - Submit signed transaction
- `GET /transactions/{tx_id}/status` - Get transaction status

### Withdrawals
- `POST /withdrawals` - Request withdrawal
- `GET /withdrawals` - List withdrawals
- `GET /withdrawals/{id}` - Get withdrawal details
- `POST /withdrawals/{id}/approve` - Approve withdrawal
- `POST /withdrawals/{id}/reject` - Reject withdrawal
- `POST /withdrawals/{id}/cancel` - Cancel withdrawal

### Custody
- `GET /custody/providers` - List available providers
- `GET /custody/vaults` - List custody vaults
- `POST /custody/sync` - Sync with custody provider

### Policies
- `POST /policies` - Create policy
- `GET /policies` - List policies
- `PUT /policies/{id}` - Update policy
- `DELETE /policies/{id}` - Delete policy
- `POST /policies/evaluate` - Evaluate transaction against policies

### Signing
- `POST /signing/requests` - Create signing request
- `GET /signing/requests/{id}` - Get signing request
- `POST /signing/requests/{id}/sign` - Submit signature
- `GET /signing/requests/{id}/status` - Get signing status

## Setup

### Prerequisites
- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- Docker (optional)

### Installation

1. Clone the repository and navigate to the service directory:
```bash
cd backend/services/wallet-service
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or
.\venv\Scripts\activate  # Windows
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Configure environment:
```bash
cp .env.example .env
# Edit .env with your configuration
```

5. Initialize database:
```bash
# Create database
createdb iq167_wallet

# Run migrations (if using Alembic)
alembic upgrade head
```

6. Run the service:
```bash
python -m uvicorn main:app --host 0.0.0.0 --port 8013 --reload
```

### Docker

Build and run with Docker:
```bash
docker build -t iq167-wallet-service .
docker run -p 8013:8013 -p 9113:9113 --env-file .env iq167-wallet-service
```

Or use Docker Compose:
```bash
docker-compose up -d wallet-service
```

## Configuration

### Wallet Limits
```
HOT_WALLET_THRESHOLD_USD=100000.0   # Max value in hot wallet
COLD_WALLET_THRESHOLD_USD=1000000.0  # Threshold for cold storage
AUTO_SWEEP_ENABLED=true              # Enable automatic sweeping
```

### Withdrawal Limits
```
WITHDRAWAL_DAILY_LIMIT_USD=50000.0   # Daily withdrawal limit
WITHDRAWAL_SINGLE_LIMIT_USD=10000.0  # Single transaction limit
LARGE_WITHDRAWAL_THRESHOLD_USD=25000.0  # Threshold for additional approval
LARGE_WITHDRAWAL_APPROVALS=2         # Required approvals for large withdrawals
```

### Multi-Signature
```
MULTISIG_ENABLED=true
DEFAULT_REQUIRED_SIGNATURES=2        # M signatures required
DEFAULT_TOTAL_SIGNERS=3              # N total signers
```

## Security Considerations

### Key Management
- Private keys are encrypted at rest using AES-256-GCM
- HSM integration available for production deployments
- Key derivation uses PBKDF2 with 100,000 iterations

### Access Control
- JWT authentication for all endpoints
- Role-based access control (RBAC)
- API key support for service-to-service communication

### Audit Trail
- All operations logged to audit table
- 7-year retention for regulatory compliance
- Tamper-evident logging with checksums

### Rate Limiting
- Per-user withdrawal limits
- Velocity checks for suspicious activity
- IP-based rate limiting

## Monitoring

### Prometheus Metrics
Available at `GET /metrics`:

- `wallet_requests_total` - Total HTTP requests
- `wallet_request_latency_seconds` - Request latency
- `wallet_balance_usd` - Wallet balances in USD
- `wallet_transactions_total` - Transaction counts
- `wallet_pending_withdrawals` - Pending withdrawal count
- `wallet_signing_operations_total` - Signing operations
- `wallet_custody_operations_total` - Custody provider operations
- `wallet_security_events_total` - Security events

### Health Checks
- `/health` - Basic health check
- `/ready` - Checks database and Redis connectivity
- `/live` - Kubernetes liveness probe

## Testing

Run tests:
```bash
# All tests
pytest

# With coverage
pytest --cov=. --cov-report=html

# Specific test file
pytest tests/test_services.py
```

## License

Proprietary - © 2024 Maxam Capital Management LLC. All Rights Reserved.

## Support

For issues or questions, contact the IQ-167 development team.

# =============================================================================
# IQ-167 V5.0 ULTRA - Makefile
# =============================================================================
# © 2024-2025 Maxam Capital Management LLC
# =============================================================================

.PHONY: help build start stop restart logs clean test migrate seed dev prod

# Default target
help:
	@echo "IQ-167 V5.0 ULTRA - Available Commands"
	@echo "========================================"
	@echo ""
	@echo "Infrastructure:"
	@echo "  make infra-up        Start infrastructure services (databases, kafka, redis)"
	@echo "  make infra-down      Stop infrastructure services"
	@echo "  make infra-logs      View infrastructure logs"
	@echo ""
	@echo "Development:"
	@echo "  make dev             Start all services in development mode"
	@echo "  make dev-frontend    Start frontend in development mode"
	@echo "  make dev-backend     Start backend services only"
	@echo ""
	@echo "Production:"
	@echo "  make prod            Build and start production containers"
	@echo "  make prod-build      Build production images"
	@echo ""
	@echo "Database:"
	@echo "  make migrate         Run database migrations"
	@echo "  make migrate-down    Rollback migrations"
	@echo "  make seed            Seed database with initial data"
	@echo "  make db-reset        Reset all databases (WARNING: destroys data)"
	@echo ""
	@echo "Testing:"
	@echo "  make test            Run all tests"
	@echo "  make test-unit       Run unit tests"
	@echo "  make test-integration Run integration tests"
	@echo "  make test-e2e        Run end-to-end tests"
	@echo "  make test-coverage   Run tests with coverage"
	@echo ""
	@echo "Utilities:"
	@echo "  make logs            View all service logs"
	@echo "  make logs-service    View logs for specific service (SERVICE=name)"
	@echo "  make clean           Clean up containers and volumes"
	@echo "  make clean-all       Clean everything including images"
	@echo "  make status          Show service status"
	@echo "  make shell           Open shell in service (SERVICE=name)"
	@echo ""
	@echo "Monitoring:"
	@echo "  make monitoring-up   Start monitoring stack (Prometheus, Grafana)"
	@echo "  make monitoring-down Stop monitoring stack"
	@echo ""
	@echo "Tools:"
	@echo "  make tools-up        Start development tools (pgAdmin, Kafka UI, etc.)"
	@echo "  make tools-down      Stop development tools"

# =============================================================================
# INFRASTRUCTURE
# =============================================================================

infra-up:
	@echo "Starting infrastructure services..."
	docker-compose up -d postgres timescaledb redis mongodb clickhouse zookeeper kafka minio
	@echo "Waiting for services to be healthy..."
	@sleep 10
	@echo "Infrastructure services started!"

infra-down:
	@echo "Stopping infrastructure services..."
	docker-compose stop postgres timescaledb redis mongodb clickhouse zookeeper kafka minio

infra-logs:
	docker-compose logs -f postgres timescaledb redis mongodb clickhouse kafka

# =============================================================================
# DEVELOPMENT
# =============================================================================

dev: infra-up
	@echo "Starting all services in development mode..."
	docker-compose up -d
	@echo "Services started! Access dashboard at http://localhost:5173"

dev-frontend:
	@echo "Starting frontend in development mode..."
	cd frontend && npm install && npm run dev

dev-backend: infra-up
	@echo "Starting backend services..."
	docker-compose up -d kong auth-service user-service portfolio-service trading-service \
		market-data-service risk-service analytics-service notification-service agent-orchestrator

# =============================================================================
# PRODUCTION
# =============================================================================

prod-build:
	@echo "Building production images..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml build

prod: prod-build
	@echo "Starting production services..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# =============================================================================
# DATABASE
# =============================================================================

migrate:
	@echo "Running database migrations..."
	@docker-compose exec -T postgres psql -U iq167 -d iq167 < data/migrations/init.sql
	@docker-compose exec -T timescaledb psql -U iq167 -d iq167_timeseries < data/migrations/timescale-init.sql
	@echo "Migrations completed!"

migrate-down:
	@echo "Rolling back migrations..."
	@echo "Not implemented yet - please use manual rollback"

seed:
	@echo "Seeding database..."
	@docker-compose exec -T postgres psql -U iq167 -d iq167 < data/seeds/seed.sql
	@echo "Database seeded!"

db-reset:
	@echo "WARNING: This will destroy all data!"
	@read -p "Are you sure? (yes/no): " confirm && [ "$$confirm" = "yes" ]
	@echo "Resetting databases..."
	docker-compose down -v
	docker volume rm $$(docker volume ls -q | grep iq167) 2>/dev/null || true
	$(MAKE) infra-up
	$(MAKE) migrate
	$(MAKE) seed
	@echo "Database reset complete!"

# =============================================================================
# TESTING
# =============================================================================

test:
	@echo "Running all tests..."
	$(MAKE) test-unit
	$(MAKE) test-integration

test-unit:
	@echo "Running unit tests..."
	cd backend/services/auth-service && go test ./... -v
	cd backend/services/trading-service && cargo test
	cd backend/services/user-service && pytest tests/unit -v
	cd frontend && npm test

test-integration:
	@echo "Running integration tests..."
	cd tests/integration && pytest -v

test-e2e:
	@echo "Running end-to-end tests..."
	cd tests/e2e && npm run test

test-coverage:
	@echo "Running tests with coverage..."
	cd backend/services/auth-service && go test ./... -coverprofile=coverage.out
	cd backend/services/trading-service && cargo tarpaulin
	cd backend/services/user-service && pytest --cov=app tests/

# =============================================================================
# UTILITIES
# =============================================================================

logs:
	docker-compose logs -f

logs-service:
	docker-compose logs -f $(SERVICE)

status:
	@echo "Service Status:"
	@echo "==============="
	docker-compose ps

clean:
	@echo "Cleaning up containers..."
	docker-compose down
	docker system prune -f

clean-all:
	@echo "Cleaning everything..."
	docker-compose down -v --rmi all
	docker system prune -af

shell:
	docker-compose exec $(SERVICE) /bin/sh

# =============================================================================
# MONITORING
# =============================================================================

monitoring-up:
	@echo "Starting monitoring stack..."
	docker-compose --profile monitoring up -d prometheus grafana loki jaeger
	@echo "Monitoring started!"
	@echo "  Grafana: http://localhost:3000 (admin/admin)"
	@echo "  Prometheus: http://localhost:9090"
	@echo "  Jaeger: http://localhost:16686"

monitoring-down:
	docker-compose --profile monitoring stop prometheus grafana loki jaeger

# =============================================================================
# DEVELOPMENT TOOLS
# =============================================================================

tools-up:
	@echo "Starting development tools..."
	docker-compose --profile tools up -d redis-commander kafka-ui pgadmin
	@echo "Tools started!"
	@echo "  pgAdmin: http://localhost:5050"
	@echo "  Redis Commander: http://localhost:8081"
	@echo "  Kafka UI: http://localhost:8082"

tools-down:
	docker-compose --profile tools stop redis-commander kafka-ui pgadmin

# =============================================================================
# KUBERNETES
# =============================================================================

k8s-deploy:
	@echo "Deploying to Kubernetes..."
	kubectl apply -f infrastructure/kubernetes/

k8s-delete:
	@echo "Removing from Kubernetes..."
	kubectl delete -f infrastructure/kubernetes/

helm-install:
	@echo "Installing via Helm..."
	helm install iq167 ./infrastructure/helm/iq167 -n trading --create-namespace

helm-upgrade:
	@echo "Upgrading Helm release..."
	helm upgrade iq167 ./infrastructure/helm/iq167 -n trading

helm-uninstall:
	@echo "Uninstalling Helm release..."
	helm uninstall iq167 -n trading

# =============================================================================
# CODE QUALITY
# =============================================================================

lint:
	@echo "Running linters..."
	cd frontend && npm run lint
	cd backend/services/auth-service && golangci-lint run
	cd backend/services/trading-service && cargo clippy
	cd backend/services/user-service && ruff check .

format:
	@echo "Formatting code..."
	cd frontend && npm run format
	cd backend/services/auth-service && gofmt -w .
	cd backend/services/trading-service && cargo fmt
	cd backend/services/user-service && ruff format .

# =============================================================================
# DOCUMENTATION
# =============================================================================

docs:
	@echo "Generating documentation..."
	cd docs && mkdocs serve

docs-build:
	@echo "Building documentation..."
	cd docs && mkdocs build

# =============================================================================
# SECURITY
# =============================================================================

security-scan:
	@echo "Running security scans..."
	trivy image iq167-auth-service:latest
	trivy image iq167-trading-service:latest
	cd frontend && npm audit

secrets-check:
	@echo "Checking for secrets..."
	gitleaks detect --source . -v

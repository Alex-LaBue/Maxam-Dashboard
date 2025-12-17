# IQ-167 V5.0 ULTRA - Experiment Tracking Service
# Multi-stage Dockerfile

# ================================================================
# Stage 1: Builder
# ================================================================
FROM python:3.11-slim as builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ================================================================
# Stage 2: Production
# ================================================================
FROM python:3.11-slim as production

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user
RUN groupadd -r experiments && useradd -r -g experiments experiments

# Create directories
RUN mkdir -p /data/experiments /data/artifacts /data/checkpoints && \
    chown -R experiments:experiments /data

# Copy application code
COPY --chown=experiments:experiments . .

# Switch to non-root user
USER experiments

# Expose ports
EXPOSE 8020 9120

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8020/health/live || exit 1

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SERVICE_PORT=8020 \
    METRICS_PORT=9120 \
    WORKERS=4

# Run application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8020"]

# ================================================================
# Stage 3: Development
# ================================================================
FROM production as development

USER root

# Install development tools
RUN pip install --no-cache-dir \
    debugpy \
    watchfiles \
    ipython

USER experiments

# Enable hot reload
ENV DEBUG=true
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8020", "--reload"]

# ================================================================
# Stage 4: Test
# ================================================================
FROM production as test

USER root

# Install test dependencies
RUN pip install --no-cache-dir \
    pytest \
    pytest-asyncio \
    pytest-cov \
    pytest-mock \
    factory-boy \
    faker

USER experiments

# Run tests
CMD ["pytest", "-v", "--cov=.", "--cov-report=term-missing", "tests/"]

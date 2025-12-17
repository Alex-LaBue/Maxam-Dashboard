# IQ-167 V5.0 ULTRA - Model Registry Service
# Multi-stage Dockerfile

# ================================================================
# Builder Stage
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
# Production Stage
# ================================================================
FROM python:3.11-slim as production

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user
RUN groupadd -r modelregistry && useradd -r -g modelregistry modelregistry

# Create directories
RUN mkdir -p /app/data /app/logs /data/models && \
    chown -R modelregistry:modelregistry /app /data

# Copy application code
COPY --chown=modelregistry:modelregistry . .

# Switch to non-root user
USER modelregistry

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    SERVICE_PORT=8019 \
    METRICS_PORT=9119

# Expose ports
EXPOSE 8019 9119

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8019/health || exit 1

# Run the application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8019", "--workers", "4"]

# ================================================================
# Development Stage
# ================================================================
FROM production as development

USER root

# Install development dependencies
RUN pip install --no-cache-dir \
    debugpy==1.8.0 \
    watchfiles==0.21.0 \
    ipython==8.20.0

# Switch back to non-root user
USER modelregistry

# Enable hot reload
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8019", "--reload"]

# ================================================================
# Test Stage
# ================================================================
FROM production as test

USER root

# Install test dependencies
RUN pip install --no-cache-dir \
    pytest==7.4.4 \
    pytest-asyncio==0.23.3 \
    pytest-cov==4.1.0 \
    pytest-mock==3.12.0

USER modelregistry

# Run tests
CMD ["pytest", "-v", "--cov=.", "--cov-report=term-missing"]

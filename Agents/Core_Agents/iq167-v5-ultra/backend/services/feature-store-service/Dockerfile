# IQ-167 V5.0 ULTRA - Feature Store Service
# Multi-stage Docker build

# ============================================================
# Stage 1: Builder
# ============================================================
FROM python:3.11-slim as builder

# Set working directory
WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ============================================================
# Stage 2: Production
# ============================================================
FROM python:3.11-slim as production

# Set working directory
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
RUN groupadd -r featurestore && useradd -r -g featurestore featurestore

# Copy application code
COPY --chown=featurestore:featurestore . .

# Create directories
RUN mkdir -p /app/logs /app/data /app/cache && \
    chown -R featurestore:featurestore /app

# Switch to non-root user
USER featurestore

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SERVICE_NAME=feature-store-service \
    SERVICE_PORT=8018 \
    METRICS_PORT=9118 \
    LOG_LEVEL=INFO

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8018/health || exit 1

# Expose ports
EXPOSE 8018 9118

# Run application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8018", "--workers", "4"]

# ============================================================
# Stage 3: Development
# ============================================================
FROM production as development

USER root

# Install development dependencies
RUN pip install --no-cache-dir \
    debugpy \
    watchfiles \
    ipython

USER featurestore

# Override command for development with hot reload
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8018", "--reload"]

# ============================================================
# Stage 4: Test
# ============================================================
FROM production as test

USER root

# Install test dependencies
RUN pip install --no-cache-dir \
    pytest \
    pytest-asyncio \
    pytest-cov \
    httpx \
    faker

USER featurestore

# Run tests
CMD ["pytest", "-v", "--cov=.", "--cov-report=term-missing"]

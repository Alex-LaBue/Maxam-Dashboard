# IQ-167 V5.0 ULTRA - ML Training Service Dockerfile
# Multi-stage build for optimized production image

# ============================================================
# Stage 1: Builder
# ============================================================
FROM python:3.11-slim as builder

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
RUN pip install --no-cache-dir --upgrade pip wheel setuptools && \
    pip install --no-cache-dir -r requirements.txt

# ============================================================
# Stage 2: Production
# ============================================================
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
RUN groupadd -r mlservice && useradd -r -g mlservice mlservice

# Copy application code
COPY --chown=mlservice:mlservice . .

# Create necessary directories
RUN mkdir -p /app/logs /app/models /app/data /app/artifacts && \
    chown -R mlservice:mlservice /app

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    SERVICE_NAME=ml-training-service \
    SERVICE_PORT=8017 \
    METRICS_PORT=9117 \
    LOG_LEVEL=INFO

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:${SERVICE_PORT}/health || exit 1

# Switch to non-root user
USER mlservice

# Expose ports
EXPOSE ${SERVICE_PORT} ${METRICS_PORT}

# Default command
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8017", "--workers", "4"]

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

USER mlservice

# Override command for development with hot reload
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8017", "--reload"]

# ============================================================
# Stage 4: GPU Support
# ============================================================
FROM nvidia/cuda:12.1.0-runtime-ubuntu22.04 as gpu

WORKDIR /app

# Install Python and dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.11 \
    python3.11-venv \
    python3-pip \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create symlinks
RUN ln -s /usr/bin/python3.11 /usr/bin/python

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install GPU-specific packages
RUN pip install --no-cache-dir \
    torch==2.1.2+cu121 \
    --extra-index-url https://download.pytorch.org/whl/cu121

# Create non-root user
RUN groupadd -r mlservice && useradd -r -g mlservice mlservice

# Copy application code
COPY --chown=mlservice:mlservice . .

# Create directories
RUN mkdir -p /app/logs /app/models /app/data /app/artifacts && \
    chown -R mlservice:mlservice /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    SERVICE_NAME=ml-training-service \
    SERVICE_PORT=8017 \
    NVIDIA_VISIBLE_DEVICES=all \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility

USER mlservice

EXPOSE 8017 9117

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8017", "--workers", "2"]

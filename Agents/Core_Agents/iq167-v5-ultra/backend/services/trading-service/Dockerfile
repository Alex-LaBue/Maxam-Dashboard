# ==============================================================================
# IQ-167 V5.0 ULTRA Trading Service - Dockerfile
# High-Performance Rust-based Order Management System
# ==============================================================================

# Stage 1: Build environment
FROM rust:1.75-bookworm AS builder

# Install dependencies for Solana SDK and rdkafka
RUN apt-get update && apt-get install -y \
    pkg-config \
    libssl-dev \
    libsasl2-dev \
    cmake \
    build-essential \
    clang \
    && rm -rf /var/lib/apt/lists/*

# Create build directory
WORKDIR /app

# Copy Cargo files first for dependency caching
COPY Cargo.toml Cargo.lock* ./

# Create dummy main.rs to build dependencies
RUN mkdir -p src && \
    echo "fn main() {}" > src/main.rs && \
    cargo build --release && \
    rm -rf src

# Copy actual source code
COPY src ./src

# Build release binary
RUN touch src/main.rs && \
    cargo build --release --locked

# Strip debug symbols for smaller binary
RUN strip target/release/trading-service

# ==============================================================================
# Stage 2: Runtime environment
# ==============================================================================

FROM debian:bookworm-slim AS runtime

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    ca-certificates \
    libssl3 \
    libsasl2-2 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r trading && useradd -r -g trading trading

# Create app directory
WORKDIR /app

# Copy binary from builder
COPY --from=builder /app/target/release/trading-service /app/trading-service

# Copy config files if any
COPY config/ /app/config/

# Set ownership
RUN chown -R trading:trading /app

# Switch to non-root user
USER trading

# Expose ports
EXPOSE 8003

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8003/health || exit 1

# Set environment variables
ENV RUST_LOG=trading_service=info,tower_http=info
ENV RUST_BACKTRACE=1

# Run the service
ENTRYPOINT ["/app/trading-service"]

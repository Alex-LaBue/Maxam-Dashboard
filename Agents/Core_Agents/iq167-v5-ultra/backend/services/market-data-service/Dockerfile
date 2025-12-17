# IQ-167 V5.0 ULTRA Market Data Service
# Multi-stage build for optimized production image

# ============================================================================
# Stage 1: Build
# ============================================================================
FROM rust:1.75-bookworm AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y \
    pkg-config \
    libssl-dev \
    libsasl2-dev \
    cmake \
    clang \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy Cargo files first for dependency caching
COPY Cargo.toml Cargo.lock* ./

# Create dummy source for dependency compilation
RUN mkdir src && \
    echo 'fn main() { println!("Placeholder"); }' > src/main.rs

# Build dependencies only (for caching)
RUN cargo build --release && \
    rm -rf src target/release/deps/market_data_service*

# Copy actual source code
COPY src ./src
COPY config ./config

# Build the application
RUN cargo build --release

# Strip debug symbols
RUN strip target/release/market-data-service

# ============================================================================
# Stage 2: Runtime
# ============================================================================
FROM debian:bookworm-slim AS runtime

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    ca-certificates \
    libssl3 \
    libsasl2-2 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -r -s /bin/false -m -d /app marketdata

WORKDIR /app

# Copy binary from builder
COPY --from=builder /app/target/release/market-data-service /app/market-data-service

# Copy configuration
COPY --from=builder /app/config /app/config

# Set ownership
RUN chown -R marketdata:marketdata /app

# Switch to non-root user
USER marketdata

# Expose port
EXPOSE 8004

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8004/health || exit 1

# Set environment variables
ENV RUST_LOG=info
ENV RUST_BACKTRACE=1
ENV RUN_MODE=production

# Run the service
CMD ["./market-data-service"]

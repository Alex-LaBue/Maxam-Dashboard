# IQ-167 V5.0 ULTRA API Gateway
# Multi-stage Docker build

# =============================================================================
# Builder Stage
# =============================================================================
FROM golang:1.22-alpine AS builder

WORKDIR /app

# Install build dependencies
RUN apk add --no-cache git ca-certificates tzdata

# Copy go mod files
COPY go.mod go.sum ./
RUN go mod download

# Copy source code
COPY . .

# Build the application
RUN CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build \
    -ldflags="-w -s -X main.Version=5.0.0 -X main.BuildTime=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    -o /app/api-gateway \
    ./cmd/server

# =============================================================================
# Runtime Stage
# =============================================================================
FROM alpine:3.19 AS runtime

WORKDIR /app

# Install runtime dependencies
RUN apk add --no-cache ca-certificates tzdata curl

# Create non-root user
RUN addgroup -S gateway && adduser -S gateway -G gateway

# Copy binary from builder
COPY --from=builder /app/api-gateway /app/api-gateway

# Copy config if exists
COPY --from=builder /app/config /app/config 2>/dev/null || true

# Set ownership
RUN chown -R gateway:gateway /app

# Switch to non-root user
USER gateway

# Environment variables
ENV GATEWAY_HOST=0.0.0.0 \
    GATEWAY_PORT=8080 \
    GIN_MODE=release

# Expose ports
EXPOSE 8080 9100

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Run the application
ENTRYPOINT ["/app/api-gateway"]

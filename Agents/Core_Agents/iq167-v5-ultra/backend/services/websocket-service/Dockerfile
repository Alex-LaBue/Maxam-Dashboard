# Build stage
FROM golang:1.22-alpine AS builder

# Install build dependencies
RUN apk add --no-cache git ca-certificates tzdata

# Set working directory
WORKDIR /app

# Copy go mod files
COPY go.mod go.sum* ./

# Download dependencies
RUN go mod download

# Copy source code
COPY . .

# Build the application
RUN CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build \
    -ldflags="-w -s -X main.Version=5.0.0 -X main.BuildTime=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    -o /app/websocket-service \
    ./cmd/server

# Runtime stage
FROM alpine:3.19

# Install runtime dependencies
RUN apk add --no-cache ca-certificates tzdata curl

# Create non-root user
RUN addgroup -g 1000 -S websocket && \
    adduser -u 1000 -S websocket -G websocket

# Set working directory
WORKDIR /app

# Copy binary from builder
COPY --from=builder /app/websocket-service .

# Set ownership
RUN chown -R websocket:websocket /app

# Switch to non-root user
USER websocket

# Expose ports
# 8090: WebSocket/HTTP API
# 9101: Prometheus metrics
EXPOSE 8090 9101

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8090/health || exit 1

# Run the service
CMD ["./websocket-service"]

// Package main is the entry point for the IQ-167 API Gateway.
package main

import (
	"context"
	"fmt"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/prometheus/client_golang/prometheus/promhttp"
	"github.com/rs/zerolog"
	"github.com/rs/zerolog/log"
	"github.com/maxam-capital/iq167-api-gateway/internal/auth"
	"github.com/maxam-capital/iq167-api-gateway/internal/config"
	"github.com/maxam-capital/iq167-api-gateway/internal/proxy"
	"github.com/maxam-capital/iq167-api-gateway/internal/ratelimit"
	"github.com/maxam-capital/iq167-api-gateway/internal/router"
)

// Version information
var (
	Version   = "5.0.0"
	BuildTime = "unknown"
	GitCommit = "unknown"
)

func main() {
	// Initialize logger
	setupLogger()

	log.Info().
		Str("version", Version).
		Str("build_time", BuildTime).
		Str("git_commit", GitCommit).
		Msg("Starting IQ-167 API Gateway")

	// Load configuration
	cfg := config.Load()
	log.Info().
		Str("host", cfg.Server.Host).
		Int("port", cfg.Server.Port).
		Bool("debug", cfg.Server.Debug).
		Msg("Configuration loaded")

	// Initialize components
	serviceProxy, err := proxy.NewServiceProxy(cfg.Services)
	if err != nil {
		log.Fatal().Err(err).Msg("Failed to create service proxy")
	}

	jwtManager := auth.NewJWTManager(cfg.Auth)
	apiKeyValidator := auth.NewAPIKeyValidator()
	rateLimiter := ratelimit.NewInMemoryLimiter(cfg.RateLimit)

	// Create router
	r := router.NewRouter(cfg, serviceProxy, jwtManager, apiKeyValidator, rateLimiter)
	engine := r.Setup()

	// Create HTTP server
	addr := fmt.Sprintf("%s:%d", cfg.Server.Host, cfg.Server.Port)
	server := &http.Server{
		Addr:         addr,
		Handler:      engine,
		ReadTimeout:  cfg.Server.ReadTimeout,
		WriteTimeout: cfg.Server.WriteTimeout,
	}

	// Start metrics server if enabled
	if cfg.Metrics.Enabled {
		go startMetricsServer(cfg.Metrics.Port, cfg.Metrics.Path)
	}

	// Start health check background task
	go startHealthChecker(serviceProxy)

	// Start server in goroutine
	go func() {
		log.Info().Str("addr", addr).Msg("Starting HTTP server")
		if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatal().Err(err).Msg("Failed to start server")
		}
	}()

	// Wait for interrupt signal
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit

	log.Info().Msg("Shutting down server...")

	// Graceful shutdown
	ctx, cancel := context.WithTimeout(context.Background(), cfg.Server.ShutdownTimeout)
	defer cancel()

	if err := server.Shutdown(ctx); err != nil {
		log.Error().Err(err).Msg("Server forced to shutdown")
	}

	log.Info().Msg("Server exited")
}

func setupLogger() {
	zerolog.TimeFieldFormat = zerolog.TimeFormatUnix

	// Use pretty logging in development
	if os.Getenv("GATEWAY_DEBUG") == "true" {
		log.Logger = log.Output(zerolog.ConsoleWriter{Out: os.Stderr})
	}

	// Set log level
	level := os.Getenv("LOG_LEVEL")
	switch level {
	case "debug":
		zerolog.SetGlobalLevel(zerolog.DebugLevel)
	case "warn":
		zerolog.SetGlobalLevel(zerolog.WarnLevel)
	case "error":
		zerolog.SetGlobalLevel(zerolog.ErrorLevel)
	default:
		zerolog.SetGlobalLevel(zerolog.InfoLevel)
	}
}

func startMetricsServer(port int, path string) {
	mux := http.NewServeMux()
	mux.Handle(path, promhttp.Handler())

	addr := fmt.Sprintf(":%d", port)
	log.Info().Str("addr", addr).Str("path", path).Msg("Starting metrics server")

	if err := http.ListenAndServe(addr, mux); err != nil {
		log.Error().Err(err).Msg("Metrics server failed")
	}
}

func startHealthChecker(proxy *proxy.ServiceProxy) {
	ticker := time.NewTicker(30 * time.Second)
	defer ticker.Stop()

	for {
		<-ticker.C
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		health := proxy.HealthCheck(ctx)
		cancel()

		healthyCount := 0
		for name, status := range health {
			if status.Healthy {
				healthyCount++
			} else {
				log.Warn().
					Str("service", name).
					Str("error", status.Error).
					Bool("circuit_open", status.CircuitOpen).
					Msg("Service unhealthy")
			}
		}

		log.Debug().
			Int("healthy", healthyCount).
			Int("total", len(health)).
			Msg("Health check completed")
	}
}

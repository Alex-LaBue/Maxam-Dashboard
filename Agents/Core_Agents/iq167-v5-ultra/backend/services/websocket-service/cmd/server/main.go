package main

import (
	"context"
	"fmt"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/prometheus/client_golang/prometheus/promhttp"
	"github.com/rs/zerolog"
	"github.com/rs/zerolog/log"

	"github.com/maxam-capital/iq167-websocket/internal/auth"
	"github.com/maxam-capital/iq167-websocket/internal/config"
	"github.com/maxam-capital/iq167-websocket/internal/handlers"
	"github.com/maxam-capital/iq167-websocket/internal/hub"
	"github.com/maxam-capital/iq167-websocket/internal/middleware"
)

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
		Msg("Starting IQ-167 WebSocket Service")

	// Load configuration
	cfg := config.Load()

	// Set Gin mode
	if cfg.Server.Debug {
		gin.SetMode(gin.DebugMode)
	} else {
		gin.SetMode(gin.ReleaseMode)
	}

	// Create WebSocket hub
	wsHub := hub.NewHub(&cfg.WebSocket)

	// Create auth handler
	authHandler := auth.NewAuthHandler(&cfg.Auth)

	// Create HTTP handler
	handler := handlers.NewHandler(cfg, wsHub, authHandler)

	// Create Gin router
	router := setupRouter(cfg, handler)

	// Create HTTP server
	server := &http.Server{
		Addr:         fmt.Sprintf("%s:%d", cfg.Server.Host, cfg.Server.Port),
		Handler:      router,
		ReadTimeout:  cfg.Server.ReadTimeout,
		WriteTimeout: cfg.Server.WriteTimeout,
	}

	// Start hub in background
	go wsHub.Run()

	// Start metrics server if enabled
	if cfg.Metrics.Enabled {
		go startMetricsServer(cfg.Metrics.Port, cfg.Metrics.Path)
	}

	// Start HTTP server in background
	go func() {
		log.Info().
			Str("host", cfg.Server.Host).
			Int("port", cfg.Server.Port).
			Msg("HTTP server starting")

		if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatal().Err(err).Msg("HTTP server failed")
		}
	}()

	// Wait for shutdown signal
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit

	log.Info().Msg("Shutdown signal received")

	// Graceful shutdown
	ctx, cancel := context.WithTimeout(context.Background(), cfg.Server.ShutdownTimeout)
	defer cancel()

	// Stop hub
	wsHub.Stop()

	// Shutdown HTTP server
	if err := server.Shutdown(ctx); err != nil {
		log.Error().Err(err).Msg("Server shutdown error")
	}

	log.Info().Msg("WebSocket service stopped")
}

func setupLogger() {
	// Configure zerolog
	zerolog.TimeFieldFormat = zerolog.TimeFormatUnixMs

	// Get log level from environment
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

	// Use console writer in debug mode
	if os.Getenv("WS_DEBUG") == "true" {
		log.Logger = log.Output(zerolog.ConsoleWriter{Out: os.Stdout, TimeFormat: time.RFC3339})
	}
}

func setupRouter(cfg *config.Config, handler *handlers.Handler) *gin.Engine {
	router := gin.New()

	// Global middleware
	router.Use(middleware.Recovery())
	router.Use(middleware.RequestID())
	router.Use(middleware.Logger())
	router.Use(middleware.CORS(cfg.WebSocket.Origins, true))
	router.Use(middleware.SecureHeaders())

	// Health endpoints (no auth)
	router.GET("/health", handler.HandleHealth)
	router.GET("/ready", handler.HandleReady)
	router.GET("/live", handler.HandleLive)

	// WebSocket endpoint
	router.GET("/ws", handler.HandleWebSocket)

	// API endpoints
	api := router.Group("/api/v1")
	{
		// Public endpoints
		api.GET("/stats", handler.HandleStats)
		api.GET("/subscriptions", handler.HandleSubscriptions)

		// Admin endpoints (would require auth in production)
		admin := api.Group("/admin")
		{
			admin.GET("/clients", handler.HandleClients)
			admin.POST("/broadcast", handler.HandleBroadcast)
			admin.DELETE("/clients/:id", handler.HandleDisconnect)
		}
	}

	return router
}

func startMetricsServer(port int, path string) {
	mux := http.NewServeMux()
	mux.Handle(path, promhttp.Handler())

	server := &http.Server{
		Addr:    fmt.Sprintf(":%d", port),
		Handler: mux,
	}

	log.Info().
		Int("port", port).
		Str("path", path).
		Msg("Metrics server starting")

	if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
		log.Error().Err(err).Msg("Metrics server failed")
	}
}

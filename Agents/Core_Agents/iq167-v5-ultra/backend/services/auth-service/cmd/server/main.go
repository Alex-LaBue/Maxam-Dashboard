// =============================================================================
// IQ-167 V5.0 ULTRA - Auth Service
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// Main entry point for authentication and authorization service
// =============================================================================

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
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/config"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/handlers"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/middleware"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/repository"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/service"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/pkg/jwt"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/pkg/mfa"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/pkg/password"
	"go.uber.org/zap"
)

func main() {
	// Initialize logger
	logger, err := initLogger()
	if err != nil {
		fmt.Printf("Failed to initialize logger: %v\n", err)
		os.Exit(1)
	}
	defer logger.Sync()

	logger.Info("Starting IQ-167 V5.0 ULTRA Auth Service",
		zap.String("version", "5.0.0"),
		zap.String("service", "auth-service"),
	)

	// Load configuration
	cfg, err := config.Load()
	if err != nil {
		logger.Fatal("Failed to load configuration", zap.Error(err))
	}

	logger.Info("Configuration loaded",
		zap.String("environment", cfg.Environment),
		zap.Int("port", cfg.Server.Port),
	)

	// Initialize database connection
	db, err := repository.NewPostgresDB(cfg.Database)
	if err != nil {
		logger.Fatal("Failed to connect to database", zap.Error(err))
	}
	defer db.Close()
	logger.Info("Database connection established")

	// Initialize Redis connection
	redisClient, err := repository.NewRedisClient(cfg.Redis)
	if err != nil {
		logger.Fatal("Failed to connect to Redis", zap.Error(err))
	}
	defer redisClient.Close()
	logger.Info("Redis connection established")

	// Initialize repositories
	userRepo := repository.NewUserRepository(db)
	sessionRepo := repository.NewSessionRepository(db, redisClient)
	apiKeyRepo := repository.NewAPIKeyRepository(db)
	auditRepo := repository.NewAuditRepository(db)
	mfaRepo := repository.NewMFARepository(db)
	refreshTokenRepo := repository.NewRefreshTokenRepository(db, redisClient)

	// Initialize packages
	passwordManager := password.NewManager(cfg.Password)
	jwtManager := jwt.NewManager(cfg.JWT)
	mfaManager := mfa.NewManager(cfg.MFA)

	// Initialize services
	authService := service.NewAuthService(
		userRepo,
		sessionRepo,
		refreshTokenRepo,
		mfaRepo,
		auditRepo,
		passwordManager,
		jwtManager,
		mfaManager,
		redisClient,
		logger,
		cfg,
	)

	userService := service.NewUserService(
		userRepo,
		auditRepo,
		passwordManager,
		logger,
	)

	apiKeyService := service.NewAPIKeyService(
		apiKeyRepo,
		auditRepo,
		logger,
	)

	sessionService := service.NewSessionService(
		sessionRepo,
		auditRepo,
		logger,
	)

	// Initialize handlers
	authHandler := handlers.NewAuthHandler(authService, logger)
	userHandler := handlers.NewUserHandler(userService, logger)
	apiKeyHandler := handlers.NewAPIKeyHandler(apiKeyService, logger)
	sessionHandler := handlers.NewSessionHandler(sessionService, logger)
	healthHandler := handlers.NewHealthHandler(db, redisClient)

	// Setup Gin router
	if cfg.Environment == "production" {
		gin.SetMode(gin.ReleaseMode)
	}

	router := gin.New()

	// Global middleware
	router.Use(gin.Recovery())
	router.Use(middleware.RequestID())
	router.Use(middleware.Logger(logger))
	router.Use(middleware.CORS(cfg.CORS))
	router.Use(middleware.RateLimiter(redisClient, cfg.RateLimit))
	router.Use(middleware.SecurityHeaders())

	// Health endpoints (no auth required)
	router.GET("/health", healthHandler.Health)
	router.GET("/ready", healthHandler.Ready)
	router.GET("/metrics", healthHandler.Metrics)

	// API v1 routes
	v1 := router.Group("/api/v1/auth")
	{
		// Public routes (no auth required)
		public := v1.Group("")
		{
			public.POST("/register", authHandler.Register)
			public.POST("/login", authHandler.Login)
			public.POST("/refresh", authHandler.RefreshToken)
			public.POST("/forgot-password", authHandler.ForgotPassword)
			public.POST("/reset-password", authHandler.ResetPassword)
			public.POST("/verify-email", authHandler.VerifyEmail)
			public.POST("/resend-verification", authHandler.ResendVerification)
		}

		// MFA routes (partial auth - after password, before full login)
		mfaRoutes := v1.Group("/mfa")
		mfaRoutes.Use(middleware.MFATokenAuth(jwtManager))
		{
			mfaRoutes.POST("/verify", authHandler.VerifyMFA)
			mfaRoutes.POST("/backup-code", authHandler.UseBackupCode)
		}

		// Protected routes (full auth required)
		protected := v1.Group("")
		protected.Use(middleware.JWTAuth(jwtManager))
		{
			// Session management
			protected.POST("/logout", authHandler.Logout)
			protected.POST("/logout-all", authHandler.LogoutAll)
			protected.GET("/sessions", sessionHandler.ListSessions)
			protected.DELETE("/sessions/:id", sessionHandler.RevokeSession)

			// Profile
			protected.GET("/profile", authHandler.GetProfile)
			protected.PUT("/profile", authHandler.UpdateProfile)
			protected.POST("/change-password", authHandler.ChangePassword)

			// MFA setup
			protected.GET("/mfa/status", authHandler.GetMFAStatus)
			protected.POST("/mfa/setup", authHandler.SetupMFA)
			protected.POST("/mfa/enable", authHandler.EnableMFA)
			protected.POST("/mfa/disable", authHandler.DisableMFA)
			protected.POST("/mfa/backup-codes", authHandler.GenerateBackupCodes)

			// API Keys
			protected.GET("/api-keys", apiKeyHandler.ListAPIKeys)
			protected.POST("/api-keys", apiKeyHandler.CreateAPIKey)
			protected.GET("/api-keys/:id", apiKeyHandler.GetAPIKey)
			protected.DELETE("/api-keys/:id", apiKeyHandler.RevokeAPIKey)
			protected.PUT("/api-keys/:id", apiKeyHandler.UpdateAPIKey)
		}

		// Admin routes (admin role required)
		admin := v1.Group("/admin")
		admin.Use(middleware.JWTAuth(jwtManager))
		admin.Use(middleware.RequireRole("admin", "owner", "system_admin"))
		{
			// User management
			admin.GET("/users", userHandler.ListUsers)
			admin.GET("/users/:id", userHandler.GetUser)
			admin.POST("/users", userHandler.CreateUser)
			admin.PUT("/users/:id", userHandler.UpdateUser)
			admin.DELETE("/users/:id", userHandler.DeleteUser)
			admin.POST("/users/:id/suspend", userHandler.SuspendUser)
			admin.POST("/users/:id/activate", userHandler.ActivateUser)
			admin.POST("/users/:id/reset-password", userHandler.AdminResetPassword)
			admin.PUT("/users/:id/role", userHandler.ChangeUserRole)

			// Session management
			admin.GET("/users/:id/sessions", sessionHandler.ListUserSessions)
			admin.DELETE("/users/:id/sessions", sessionHandler.RevokeAllUserSessions)

			// Audit logs
			admin.GET("/audit-logs", userHandler.GetAuditLogs)
		}
	}

	// Create HTTP server
	srv := &http.Server{
		Addr:         fmt.Sprintf(":%d", cfg.Server.Port),
		Handler:      router,
		ReadTimeout:  cfg.Server.ReadTimeout,
		WriteTimeout: cfg.Server.WriteTimeout,
		IdleTimeout:  cfg.Server.IdleTimeout,
	}

	// Start server in goroutine
	go func() {
		logger.Info("Starting HTTP server",
			zap.String("address", srv.Addr),
		)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			logger.Fatal("Failed to start server", zap.Error(err))
		}
	}()

	// Graceful shutdown
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit
	logger.Info("Shutting down server...")

	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()

	if err := srv.Shutdown(ctx); err != nil {
		logger.Fatal("Server forced to shutdown", zap.Error(err))
	}

	logger.Info("Server exited gracefully")
}

func initLogger() (*zap.Logger, error) {
	env := os.Getenv("ENVIRONMENT")
	if env == "production" {
		return zap.NewProduction()
	}
	return zap.NewDevelopment()
}

// Package router provides HTTP routing for the API Gateway.
package router

import (
	"github.com/gin-gonic/gin"
	"github.com/maxam-capital/iq167-api-gateway/internal/auth"
	"github.com/maxam-capital/iq167-api-gateway/internal/config"
	"github.com/maxam-capital/iq167-api-gateway/internal/handlers"
	"github.com/maxam-capital/iq167-api-gateway/internal/middleware"
	"github.com/maxam-capital/iq167-api-gateway/internal/proxy"
	"github.com/maxam-capital/iq167-api-gateway/internal/ratelimit"
)

// Router holds the router dependencies.
type Router struct {
	engine          *gin.Engine
	config          *config.Config
	proxy           *proxy.ServiceProxy
	jwtManager      *auth.JWTManager
	apiKeyValidator *auth.APIKeyValidator
	rateLimiter     ratelimit.RateLimiter
}

// NewRouter creates a new router.
func NewRouter(
	cfg *config.Config,
	serviceProxy *proxy.ServiceProxy,
	jwtManager *auth.JWTManager,
	apiKeyValidator *auth.APIKeyValidator,
	rateLimiter ratelimit.RateLimiter,
) *Router {
	if cfg.Server.Debug {
		gin.SetMode(gin.DebugMode)
	} else {
		gin.SetMode(gin.ReleaseMode)
	}

	engine := gin.New()

	return &Router{
		engine:          engine,
		config:          cfg,
		proxy:           serviceProxy,
		jwtManager:      jwtManager,
		apiKeyValidator: apiKeyValidator,
		rateLimiter:     rateLimiter,
	}
}

// Setup configures all routes.
func (r *Router) Setup() *gin.Engine {
	// Global middleware
	r.engine.Use(middleware.Recovery())
	r.engine.Use(middleware.RequestID())
	r.engine.Use(middleware.Logger())
	r.engine.Use(middleware.Metrics())
	r.engine.Use(middleware.CORS(r.config.CORS))
	r.engine.Use(middleware.SecureHeaders())
	r.engine.Use(middleware.RequestSize(10 * 1024 * 1024)) // 10MB max

	// Create handlers
	healthHandler := handlers.NewHealthHandler(r.proxy)
	proxyHandler := handlers.NewProxyHandler(r.proxy)
	gatewayHandler := handlers.NewGatewayHandler(r.jwtManager, r.apiKeyValidator, r.config)

	// Health endpoints (no auth required)
	r.engine.GET("/health", healthHandler.Health)
	r.engine.GET("/ready", healthHandler.Ready)
	r.engine.GET("/live", healthHandler.Live)
	r.engine.GET("/services/health", healthHandler.ServicesHealth)

	// Public API routes (no auth required)
	public := r.engine.Group("/api/v1")
	{
		// Auth endpoints - proxy to auth service
		public.POST("/auth/login", proxyHandler.ProxyToService("auth", "/api/v1/auth/login"))
		public.POST("/auth/register", proxyHandler.ProxyToService("auth", "/api/v1/auth/register"))
		public.POST("/auth/refresh", proxyHandler.ProxyToService("auth", "/api/v1/auth/refresh"))
		public.POST("/auth/forgot-password", proxyHandler.ProxyToService("auth", "/api/v1/auth/forgot-password"))

		// Public market data
		public.GET("/market/prices", proxyHandler.ProxyToService("market", "/api/v1/prices"))
		public.GET("/market/prices/:symbol", proxyHandler.ProxyToService("market", "/api/v1/prices/:symbol"))
	}

	// Rate-limited API routes
	rateLimited := r.engine.Group("/api/v1")
	rateLimited.Use(middleware.RateLimit(r.rateLimiter, r.config.RateLimit))
	rateLimited.Use(middleware.OptionalAuth(r.jwtManager, r.apiKeyValidator, r.config.Auth))
	{
		// Market data (rate limited but optionally authenticated)
		rateLimited.GET("/market/orderbook/:symbol", proxyHandler.ProxyToService("market", "/api/v1/orderbook/:symbol"))
		rateLimited.GET("/market/trades/:symbol", proxyHandler.ProxyToService("market", "/api/v1/trades/:symbol"))
		rateLimited.GET("/market/candles/:symbol", proxyHandler.ProxyToService("market", "/api/v1/candles/:symbol"))
	}

	// Protected API routes (auth required)
	protected := r.engine.Group("/api/v1")
	protected.Use(middleware.RateLimit(r.rateLimiter, r.config.RateLimit))
	protected.Use(middleware.Auth(r.jwtManager, r.apiKeyValidator, r.config.Auth))
	{
		// User management
		protected.GET("/users/me", proxyHandler.ProxyToService("user", "/api/v1/users/me"))
		protected.PATCH("/users/me", proxyHandler.ProxyToService("user", "/api/v1/users/me"))
		protected.GET("/users/me/preferences", proxyHandler.ProxyToService("user", "/api/v1/users/me/preferences"))
		protected.PUT("/users/me/preferences", proxyHandler.ProxyToService("user", "/api/v1/users/me/preferences"))

		// Portfolio management
		protected.POST("/portfolios", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios"))
		protected.GET("/portfolios", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios"))
		protected.GET("/portfolios/:id", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id"))
		protected.PATCH("/portfolios/:id", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id"))
		protected.GET("/portfolios/:id/summary", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/summary"))
		protected.GET("/portfolios/:id/positions", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/positions"))
		protected.GET("/portfolios/:id/transactions", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/transactions"))
		protected.POST("/portfolios/:id/trade", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/trade"))
		protected.POST("/portfolios/:id/deposit", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/deposit"))
		protected.POST("/portfolios/:id/withdraw", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/withdraw"))
		protected.GET("/portfolios/:id/nav", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/nav"))
		protected.GET("/portfolios/:id/pnl", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/pnl"))
		protected.GET("/portfolios/:id/performance", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/performance"))
		protected.GET("/portfolios/:id/allocation", proxyHandler.ProxyToService("portfolio", "/api/v1/portfolios/:id/allocation"))

		// Trading
		protected.POST("/orders", proxyHandler.ProxyToService("trading", "/api/v1/orders"))
		protected.GET("/orders", proxyHandler.ProxyToService("trading", "/api/v1/orders"))
		protected.GET("/orders/:id", proxyHandler.ProxyToService("trading", "/api/v1/orders/:id"))
		protected.DELETE("/orders/:id", proxyHandler.ProxyToService("trading", "/api/v1/orders/:id"))
		protected.GET("/orders/:id/status", proxyHandler.ProxyToService("trading", "/api/v1/orders/:id/status"))

		// Risk management
		protected.GET("/risk/portfolio/:id", proxyHandler.ProxyToService("risk", "/api/v1/risk/portfolio/:id"))
		protected.GET("/risk/portfolio/:id/var", proxyHandler.ProxyToService("risk", "/api/v1/risk/portfolio/:id/var"))
		protected.GET("/risk/portfolio/:id/stress", proxyHandler.ProxyToService("risk", "/api/v1/risk/portfolio/:id/stress"))
		protected.GET("/risk/limits", proxyHandler.ProxyToService("risk", "/api/v1/limits"))
		protected.POST("/risk/limits", proxyHandler.ProxyToService("risk", "/api/v1/limits"))

		// Agent signals
		protected.GET("/agents/signals", proxyHandler.ProxyToService("agent", "/api/v1/signals"))
		protected.GET("/agents/signals/:symbol", proxyHandler.ProxyToService("agent", "/api/v1/signals/:symbol"))
		protected.GET("/agents/sentiment/:symbol", proxyHandler.ProxyToService("agent", "/api/v1/sentiment/:symbol"))
		protected.GET("/agents/technical/:symbol", proxyHandler.ProxyToService("agent", "/api/v1/technical/:symbol"))
		protected.GET("/agents/fundamental/:symbol", proxyHandler.ProxyToService("agent", "/api/v1/fundamental/:symbol"))

		// Gateway-specific endpoints
		protected.POST("/gateway/tokens/refresh", gatewayHandler.RefreshToken)
		protected.POST("/gateway/api-keys", gatewayHandler.CreateAPIKey)
		protected.GET("/gateway/api-keys", gatewayHandler.ListAPIKeys)
		protected.DELETE("/gateway/api-keys/:id", gatewayHandler.RevokeAPIKey)
	}

	// Admin routes (admin role required)
	admin := r.engine.Group("/api/v1/admin")
	admin.Use(middleware.RateLimit(r.rateLimiter, r.config.RateLimit))
	admin.Use(middleware.Auth(r.jwtManager, r.apiKeyValidator, r.config.Auth))
	admin.Use(middleware.RequireRoles("admin"))
	{
		// User management
		admin.GET("/users", proxyHandler.ProxyToService("user", "/api/v1/admin/users"))
		admin.GET("/users/:id", proxyHandler.ProxyToService("user", "/api/v1/admin/users/:id"))
		admin.PATCH("/users/:id", proxyHandler.ProxyToService("user", "/api/v1/admin/users/:id"))
		admin.DELETE("/users/:id", proxyHandler.ProxyToService("user", "/api/v1/admin/users/:id"))

		// System management
		admin.GET("/system/stats", gatewayHandler.SystemStats)
		admin.POST("/system/cache/clear", gatewayHandler.ClearCache)

		// Service management
		admin.GET("/services", healthHandler.ServicesHealth)
		admin.POST("/services/:name/reset", gatewayHandler.ResetServiceCircuit)
	}

	// WebSocket routes
	ws := r.engine.Group("/ws")
	ws.Use(middleware.OptionalAuth(r.jwtManager, r.apiKeyValidator, r.config.Auth))
	{
		// Market data streams
		ws.GET("/market/prices", proxyHandler.ProxyWebSocket("market", "/ws/prices"))
		ws.GET("/market/orderbook/:symbol", proxyHandler.ProxyWebSocket("market", "/ws/orderbook/:symbol"))
		ws.GET("/market/trades/:symbol", proxyHandler.ProxyWebSocket("market", "/ws/trades/:symbol"))

		// Agent signals stream
		ws.GET("/agents/signals", proxyHandler.ProxyWebSocket("agent", "/ws/signals"))
	}

	return r.engine
}

// Engine returns the gin engine.
func (r *Router) Engine() *gin.Engine {
	return r.engine
}

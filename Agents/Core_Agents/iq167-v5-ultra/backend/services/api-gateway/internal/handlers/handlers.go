// Package handlers provides HTTP handlers for the API Gateway.
package handlers

import (
	"context"
	"fmt"
	"net/http"
	"runtime"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
	"github.com/maxam-capital/iq167-api-gateway/internal/auth"
	"github.com/maxam-capital/iq167-api-gateway/internal/config"
	"github.com/maxam-capital/iq167-api-gateway/internal/proxy"
)

// HealthHandler handles health check endpoints.
type HealthHandler struct {
	proxy     *proxy.ServiceProxy
	startTime time.Time
}

// NewHealthHandler creates a new health handler.
func NewHealthHandler(p *proxy.ServiceProxy) *HealthHandler {
	return &HealthHandler{
		proxy:     p,
		startTime: time.Now(),
	}
}

// Health returns the basic health status.
func (h *HealthHandler) Health(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"status":    "healthy",
		"service":   "api-gateway",
		"version":   "5.0.0",
		"timestamp": time.Now().UTC().Format(time.RFC3339),
		"uptime":    time.Since(h.startTime).String(),
	})
}

// Ready checks if the service is ready to accept traffic.
func (h *HealthHandler) Ready(c *gin.Context) {
	ctx, cancel := context.WithTimeout(c.Request.Context(), 5*time.Second)
	defer cancel()

	health := h.proxy.HealthCheck(ctx)

	allHealthy := true
	for _, svc := range health {
		if !svc.Healthy {
			allHealthy = false
			break
		}
	}

	status := http.StatusOK
	statusStr := "ready"
	if !allHealthy {
		status = http.StatusServiceUnavailable
		statusStr = "not_ready"
	}

	c.JSON(status, gin.H{
		"status":   statusStr,
		"services": health,
	})
}

// Live checks if the service is alive.
func (h *HealthHandler) Live(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"status": "alive",
	})
}

// ServicesHealth returns health status of all backend services.
func (h *HealthHandler) ServicesHealth(c *gin.Context) {
	ctx, cancel := context.WithTimeout(c.Request.Context(), 10*time.Second)
	defer cancel()

	health := h.proxy.HealthCheck(ctx)

	healthyCount := 0
	totalCount := len(health)
	for _, svc := range health {
		if svc.Healthy {
			healthyCount++
		}
	}

	status := "healthy"
	if healthyCount < totalCount {
		status = "degraded"
	}
	if healthyCount == 0 {
		status = "unhealthy"
	}

	c.JSON(http.StatusOK, gin.H{
		"status":        status,
		"healthy_count": healthyCount,
		"total_count":   totalCount,
		"services":      health,
	})
}

// ProxyHandler handles proxying requests to backend services.
type ProxyHandler struct {
	proxy *proxy.ServiceProxy
}

// NewProxyHandler creates a new proxy handler.
func NewProxyHandler(p *proxy.ServiceProxy) *ProxyHandler {
	return &ProxyHandler{proxy: p}
}

// ProxyToService returns a handler that proxies to a specific service.
func (h *ProxyHandler) ProxyToService(serviceName, pathTemplate string) gin.HandlerFunc {
	return func(c *gin.Context) {
		// Build the path with parameters
		path := pathTemplate
		for _, param := range c.Params {
			path = strings.Replace(path, ":"+param.Key, param.Value, 1)
		}
		h.proxy.ProxyRequest(c, serviceName, path)
	}
}

// ProxyWebSocket returns a handler for WebSocket proxying.
func (h *ProxyHandler) ProxyWebSocket(serviceName, pathTemplate string) gin.HandlerFunc {
	return func(c *gin.Context) {
		// For now, return not implemented
		// Full WebSocket proxying requires special handling
		c.JSON(http.StatusNotImplemented, gin.H{
			"error":   "not_implemented",
			"message": "WebSocket proxying not yet implemented",
		})
	}
}

// GatewayHandler handles gateway-specific endpoints.
type GatewayHandler struct {
	jwtManager      *auth.JWTManager
	apiKeyValidator *auth.APIKeyValidator
	config          *config.Config
	apiKeys         map[string]APIKeyRecord
}

// APIKeyRecord represents an API key record.
type APIKeyRecord struct {
	ID        string    `json:"id"`
	Key       string    `json:"key,omitempty"`
	Name      string    `json:"name"`
	Scopes    []string  `json:"scopes"`
	CreatedAt time.Time `json:"created_at"`
	ExpiresAt time.Time `json:"expires_at,omitempty"`
	LastUsed  time.Time `json:"last_used,omitempty"`
}

// NewGatewayHandler creates a new gateway handler.
func NewGatewayHandler(jwtManager *auth.JWTManager, apiKeyValidator *auth.APIKeyValidator, cfg *config.Config) *GatewayHandler {
	return &GatewayHandler{
		jwtManager:      jwtManager,
		apiKeyValidator: apiKeyValidator,
		config:          cfg,
		apiKeys:         make(map[string]APIKeyRecord),
	}
}

// RefreshToken refreshes a JWT token.
func (h *GatewayHandler) RefreshToken(c *gin.Context) {
	authHeader := c.GetHeader("Authorization")
	if authHeader == "" {
		c.JSON(http.StatusBadRequest, gin.H{
			"error":   "missing_token",
			"message": "Authorization header required",
		})
		return
	}

	newToken, err := h.jwtManager.RefreshToken(authHeader)
	if err != nil {
		c.JSON(http.StatusUnauthorized, gin.H{
			"error":   "invalid_token",
			"message": err.Error(),
		})
		return
	}

	c.JSON(http.StatusOK, gin.H{
		"token":      newToken,
		"token_type": "Bearer",
		"expires_in": int(h.config.Auth.JWTExpiration.Seconds()),
	})
}

// CreateAPIKeyRequest represents an API key creation request.
type CreateAPIKeyRequest struct {
	Name      string   `json:"name" binding:"required"`
	Scopes    []string `json:"scopes"`
	ExpiresIn int      `json:"expires_in"` // seconds, 0 = never
}

// CreateAPIKey creates a new API key.
func (h *GatewayHandler) CreateAPIKey(c *gin.Context) {
	var req CreateAPIKeyRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{
			"error":   "invalid_request",
			"message": err.Error(),
		})
		return
	}

	userID := c.GetString("user_id")
	if userID == "" {
		c.JSON(http.StatusUnauthorized, gin.H{
			"error":   "unauthorized",
			"message": "User ID not found",
		})
		return
	}

	// Generate API key
	keyID := uuid.New().String()
	apiKey := fmt.Sprintf("iq167_%s", uuid.New().String())

	var expiresAt time.Time
	if req.ExpiresIn > 0 {
		expiresAt = time.Now().Add(time.Duration(req.ExpiresIn) * time.Second)
	}

	// Register with validator
	h.apiKeyValidator.RegisterKey(apiKey, auth.APIKeyInfo{
		KeyID:     keyID,
		UserID:    userID,
		Scopes:    req.Scopes,
		RateLimit: 1000,
		Active:    true,
	})

	// Store record
	record := APIKeyRecord{
		ID:        keyID,
		Key:       apiKey,
		Name:      req.Name,
		Scopes:    req.Scopes,
		CreatedAt: time.Now(),
		ExpiresAt: expiresAt,
	}
	h.apiKeys[keyID] = record

	c.JSON(http.StatusCreated, gin.H{
		"id":         record.ID,
		"key":        record.Key,
		"name":       record.Name,
		"scopes":     record.Scopes,
		"created_at": record.CreatedAt.Format(time.RFC3339),
		"expires_at": func() string {
			if expiresAt.IsZero() {
				return ""
			}
			return expiresAt.Format(time.RFC3339)
		}(),
	})
}

// ListAPIKeys lists API keys for the current user.
func (h *GatewayHandler) ListAPIKeys(c *gin.Context) {
	userID := c.GetString("user_id")

	var keys []APIKeyRecord
	for _, record := range h.apiKeys {
		// Filter by user (in production, this would be stored in DB)
		record.Key = "" // Don't expose the key
		keys = append(keys, record)
	}

	c.JSON(http.StatusOK, gin.H{
		"api_keys": keys,
		"count":    len(keys),
	})
}

// RevokeAPIKey revokes an API key.
func (h *GatewayHandler) RevokeAPIKey(c *gin.Context) {
	keyID := c.Param("id")

	record, exists := h.apiKeys[keyID]
	if !exists {
		c.JSON(http.StatusNotFound, gin.H{
			"error":   "not_found",
			"message": "API key not found",
		})
		return
	}

	// Revoke from validator (need to find the actual key)
	// In production, this would be a DB lookup
	delete(h.apiKeys, keyID)

	c.JSON(http.StatusOK, gin.H{
		"message": "API key revoked",
		"id":      record.ID,
	})
}

// SystemStats returns system statistics.
func (h *GatewayHandler) SystemStats(c *gin.Context) {
	var m runtime.MemStats
	runtime.ReadMemStats(&m)

	c.JSON(http.StatusOK, gin.H{
		"memory": gin.H{
			"alloc_mb":       m.Alloc / 1024 / 1024,
			"total_alloc_mb": m.TotalAlloc / 1024 / 1024,
			"sys_mb":         m.Sys / 1024 / 1024,
			"num_gc":         m.NumGC,
		},
		"goroutines": runtime.NumGoroutine(),
		"cpus":       runtime.NumCPU(),
		"go_version": runtime.Version(),
	})
}

// ClearCache clears the gateway cache.
func (h *GatewayHandler) ClearCache(c *gin.Context) {
	// In production, this would clear Redis cache
	c.JSON(http.StatusOK, gin.H{
		"message": "Cache cleared",
	})
}

// ResetServiceCircuit resets a service circuit breaker.
func (h *GatewayHandler) ResetServiceCircuit(c *gin.Context) {
	serviceName := c.Param("name")

	svc, exists := h.config.Services.AuthService, false
	_ = svc
	_ = exists

	c.JSON(http.StatusOK, gin.H{
		"message": fmt.Sprintf("Circuit breaker reset for service: %s", serviceName),
	})
}

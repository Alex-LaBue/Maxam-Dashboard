// Package middleware provides HTTP middleware for the API Gateway.
package middleware

import (
	"fmt"
	"net/http"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promauto"
	"github.com/rs/zerolog/log"
	"github.com/maxam-capital/iq167-api-gateway/internal/auth"
	"github.com/maxam-capital/iq167-api-gateway/internal/config"
	"github.com/maxam-capital/iq167-api-gateway/internal/ratelimit"
)

// Prometheus metrics
var (
	httpRequestsTotal = promauto.NewCounterVec(
		prometheus.CounterOpts{
			Name: "gateway_http_requests_total",
			Help: "Total number of HTTP requests",
		},
		[]string{"method", "path", "status"},
	)

	httpRequestDuration = promauto.NewHistogramVec(
		prometheus.HistogramOpts{
			Name:    "gateway_http_request_duration_seconds",
			Help:    "HTTP request duration in seconds",
			Buckets: prometheus.DefBuckets,
		},
		[]string{"method", "path"},
	)

	httpRequestsInFlight = promauto.NewGauge(
		prometheus.GaugeOpts{
			Name: "gateway_http_requests_in_flight",
			Help: "Number of HTTP requests currently being processed",
		},
	)

	rateLimitHits = promauto.NewCounterVec(
		prometheus.CounterOpts{
			Name: "gateway_rate_limit_hits_total",
			Help: "Total number of rate limit hits",
		},
		[]string{"key_type"},
	)
)

// RequestID adds a unique request ID to each request.
func RequestID() gin.HandlerFunc {
	return func(c *gin.Context) {
		requestID := c.GetHeader("X-Request-ID")
		if requestID == "" {
			requestID = uuid.New().String()
		}
		c.Set("request_id", requestID)
		c.Header("X-Request-ID", requestID)
		c.Next()
	}
}

// Logger logs HTTP requests with zerolog.
func Logger() gin.HandlerFunc {
	return func(c *gin.Context) {
		start := time.Now()
		path := c.Request.URL.Path
		raw := c.Request.URL.RawQuery

		c.Next()

		latency := time.Since(start)
		clientIP := c.ClientIP()
		method := c.Request.Method
		statusCode := c.Writer.Status()
		errorMessage := c.Errors.ByType(gin.ErrorTypePrivate).String()

		if raw != "" {
			path = path + "?" + raw
		}

		event := log.Info()
		if statusCode >= 500 {
			event = log.Error()
		} else if statusCode >= 400 {
			event = log.Warn()
		}

		event.
			Str("request_id", c.GetString("request_id")).
			Str("client_ip", clientIP).
			Str("method", method).
			Str("path", path).
			Int("status", statusCode).
			Dur("latency", latency).
			Str("user_agent", c.Request.UserAgent()).
			Int("body_size", c.Writer.Size())

		if errorMessage != "" {
			event.Str("error", errorMessage)
		}

		event.Msg("HTTP request")
	}
}

// Metrics collects Prometheus metrics.
func Metrics() gin.HandlerFunc {
	return func(c *gin.Context) {
		httpRequestsInFlight.Inc()
		defer httpRequestsInFlight.Dec()

		start := time.Now()
		path := c.FullPath()
		if path == "" {
			path = "unknown"
		}

		c.Next()

		duration := time.Since(start).Seconds()
		status := fmt.Sprintf("%d", c.Writer.Status())

		httpRequestsTotal.WithLabelValues(c.Request.Method, path, status).Inc()
		httpRequestDuration.WithLabelValues(c.Request.Method, path).Observe(duration)
	}
}

// Recovery recovers from panics and returns 500.
func Recovery() gin.HandlerFunc {
	return func(c *gin.Context) {
		defer func() {
			if err := recover(); err != nil {
				log.Error().
					Str("request_id", c.GetString("request_id")).
					Interface("error", err).
					Msg("Panic recovered")

				c.AbortWithStatusJSON(http.StatusInternalServerError, gin.H{
					"error":      "internal_error",
					"message":    "An internal error occurred",
					"request_id": c.GetString("request_id"),
				})
			}
		}()
		c.Next()
	}
}

// CORS handles Cross-Origin Resource Sharing.
func CORS(cfg config.CORSConfig) gin.HandlerFunc {
	return func(c *gin.Context) {
		origin := c.Request.Header.Get("Origin")

		// Check if origin is allowed
		allowedOrigin := ""
		for _, o := range cfg.AllowOrigins {
			if o == "*" || o == origin {
				allowedOrigin = origin
				break
			}
		}

		if allowedOrigin == "" && len(cfg.AllowOrigins) > 0 {
			allowedOrigin = cfg.AllowOrigins[0]
		}

		c.Header("Access-Control-Allow-Origin", allowedOrigin)
		c.Header("Access-Control-Allow-Methods", strings.Join(cfg.AllowMethods, ", "))
		c.Header("Access-Control-Allow-Headers", strings.Join(cfg.AllowHeaders, ", "))
		c.Header("Access-Control-Expose-Headers", strings.Join(cfg.ExposeHeaders, ", "))
		c.Header("Access-Control-Max-Age", fmt.Sprintf("%.0f", cfg.MaxAge.Seconds()))

		if cfg.AllowCredentials {
			c.Header("Access-Control-Allow-Credentials", "true")
		}

		// Handle preflight
		if c.Request.Method == "OPTIONS" {
			c.AbortWithStatus(http.StatusNoContent)
			return
		}

		c.Next()
	}
}

// Auth authenticates requests using JWT or API key.
func Auth(jwtManager *auth.JWTManager, apiKeyValidator *auth.APIKeyValidator, cfg config.AuthConfig) gin.HandlerFunc {
	return func(c *gin.Context) {
		if !cfg.EnableAuth {
			c.Next()
			return
		}

		// Try JWT first
		authHeader := c.GetHeader("Authorization")
		if authHeader != "" {
			claims, err := jwtManager.ValidateToken(authHeader)
			if err == nil {
				c.Set("user_id", claims.UserID)
				c.Set("user_email", claims.Email)
				c.Set("user_roles", strings.Join(claims.Roles, ","))
				c.Set("user_scopes", strings.Join(claims.Scopes, ","))
				c.Set("auth_type", "jwt")
				c.Next()
				return
			}
		}

		// Try API key
		apiKey := c.GetHeader(cfg.APIKeyHeader)
		if apiKey != "" {
			info, err := apiKeyValidator.ValidateAPIKey(apiKey)
			if err == nil {
				c.Set("user_id", info.UserID)
				c.Set("api_key_id", info.KeyID)
				c.Set("user_scopes", strings.Join(info.Scopes, ","))
				c.Set("auth_type", "api_key")
				c.Next()
				return
			}
		}

		c.AbortWithStatusJSON(http.StatusUnauthorized, gin.H{
			"error":   "unauthorized",
			"message": "Valid authentication required",
		})
	}
}

// OptionalAuth sets user context if authenticated but doesn't require it.
func OptionalAuth(jwtManager *auth.JWTManager, apiKeyValidator *auth.APIKeyValidator, cfg config.AuthConfig) gin.HandlerFunc {
	return func(c *gin.Context) {
		// Try JWT
		authHeader := c.GetHeader("Authorization")
		if authHeader != "" {
			claims, err := jwtManager.ValidateToken(authHeader)
			if err == nil {
				c.Set("user_id", claims.UserID)
				c.Set("user_email", claims.Email)
				c.Set("user_roles", strings.Join(claims.Roles, ","))
				c.Set("auth_type", "jwt")
			}
		}

		// Try API key
		apiKey := c.GetHeader(cfg.APIKeyHeader)
		if apiKey != "" && c.GetString("user_id") == "" {
			info, err := apiKeyValidator.ValidateAPIKey(apiKey)
			if err == nil {
				c.Set("user_id", info.UserID)
				c.Set("api_key_id", info.KeyID)
				c.Set("auth_type", "api_key")
			}
		}

		c.Next()
	}
}

// RequireRoles requires the user to have specific roles.
func RequireRoles(roles ...string) gin.HandlerFunc {
	return func(c *gin.Context) {
		userRoles := c.GetString("user_roles")
		if userRoles == "" {
			c.AbortWithStatusJSON(http.StatusForbidden, gin.H{
				"error":   "forbidden",
				"message": "Insufficient permissions",
			})
			return
		}

		userRoleList := strings.Split(userRoles, ",")
		hasRole := false
		for _, required := range roles {
			for _, userRole := range userRoleList {
				if userRole == required {
					hasRole = true
					break
				}
			}
			if hasRole {
				break
			}
		}

		if !hasRole {
			c.AbortWithStatusJSON(http.StatusForbidden, gin.H{
				"error":   "forbidden",
				"message": "Required role not found",
			})
			return
		}

		c.Next()
	}
}

// RateLimit applies rate limiting to requests.
func RateLimit(limiter ratelimit.RateLimiter, cfg config.RateLimitConfig) gin.HandlerFunc {
	return func(c *gin.Context) {
		if !cfg.Enabled {
			c.Next()
			return
		}

		// Determine rate limit key
		var key string
		keyType := "ip"

		if cfg.ByUser {
			if userID := c.GetString("user_id"); userID != "" {
				key = "user:" + userID
				keyType = "user"
			}
		}

		if key == "" && cfg.ByAPIKey {
			if apiKeyID := c.GetString("api_key_id"); apiKeyID != "" {
				key = "apikey:" + apiKeyID
				keyType = "api_key"
			}
		}

		if key == "" && cfg.ByIP {
			key = "ip:" + c.ClientIP()
			keyType = "ip"
		}

		if key == "" {
			c.Next()
			return
		}

		allowed, info, err := limiter.Allow(c.Request.Context(), key)
		if err != nil {
			log.Error().Err(err).Str("key", key).Msg("Rate limit error")
			c.Next()
			return
		}

		// Set rate limit headers
		c.Header("X-RateLimit-Limit", fmt.Sprintf("%d", info.Limit))
		c.Header("X-RateLimit-Remaining", fmt.Sprintf("%d", info.Remaining))
		c.Header("X-RateLimit-Reset", fmt.Sprintf("%d", info.Reset.Unix()))

		if !allowed {
			rateLimitHits.WithLabelValues(keyType).Inc()
			c.Header("Retry-After", fmt.Sprintf("%.0f", info.RetryAfter.Seconds()))
			c.AbortWithStatusJSON(http.StatusTooManyRequests, gin.H{
				"error":       "rate_limited",
				"message":     "Too many requests",
				"retry_after": info.RetryAfter.Seconds(),
			})
			return
		}

		c.Next()
	}
}

// Timeout sets a timeout for request processing.
func Timeout(timeout time.Duration) gin.HandlerFunc {
	return func(c *gin.Context) {
		// Create a channel to signal completion
		done := make(chan struct{})

		go func() {
			c.Next()
			close(done)
		}()

		select {
		case <-done:
			return
		case <-time.After(timeout):
			c.AbortWithStatusJSON(http.StatusGatewayTimeout, gin.H{
				"error":   "timeout",
				"message": "Request timed out",
			})
		}
	}
}

// SecureHeaders adds security-related headers.
func SecureHeaders() gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Header("X-Content-Type-Options", "nosniff")
		c.Header("X-Frame-Options", "DENY")
		c.Header("X-XSS-Protection", "1; mode=block")
		c.Header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
		c.Header("Content-Security-Policy", "default-src 'self'")
		c.Header("Referrer-Policy", "strict-origin-when-cross-origin")
		c.Next()
	}
}

// RequestSize limits the size of request bodies.
func RequestSize(maxSize int64) gin.HandlerFunc {
	return func(c *gin.Context) {
		if c.Request.ContentLength > maxSize {
			c.AbortWithStatusJSON(http.StatusRequestEntityTooLarge, gin.H{
				"error":   "request_too_large",
				"message": fmt.Sprintf("Request body must be less than %d bytes", maxSize),
			})
			return
		}
		c.Next()
	}
}

// IPWhitelist restricts access to whitelisted IPs.
func IPWhitelist(allowedIPs []string) gin.HandlerFunc {
	ipSet := make(map[string]bool)
	for _, ip := range allowedIPs {
		ipSet[ip] = true
	}

	return func(c *gin.Context) {
		clientIP := c.ClientIP()
		if !ipSet[clientIP] {
			c.AbortWithStatusJSON(http.StatusForbidden, gin.H{
				"error":   "forbidden",
				"message": "IP address not allowed",
			})
			return
		}
		c.Next()
	}
}

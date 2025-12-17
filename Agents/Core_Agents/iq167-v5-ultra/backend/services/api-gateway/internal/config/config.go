// Package config provides configuration management for the API Gateway.
package config

import (
	"os"
	"strconv"
	"strings"
	"time"
)

// Config holds all configuration for the API Gateway.
type Config struct {
	Server     ServerConfig
	Auth       AuthConfig
	RateLimit  RateLimitConfig
	Services   ServicesConfig
	Redis      RedisConfig
	Metrics    MetricsConfig
	CORS       CORSConfig
	CircuitBreaker CircuitBreakerConfig
}

// ServerConfig holds server-related configuration.
type ServerConfig struct {
	Host            string
	Port            int
	ReadTimeout     time.Duration
	WriteTimeout    time.Duration
	ShutdownTimeout time.Duration
	Debug           bool
}

// AuthConfig holds authentication configuration.
type AuthConfig struct {
	JWTSecret     string
	JWTAlgorithm  string
	JWTExpiration time.Duration
	APIKeyHeader  string
	EnableAuth    bool
}

// RateLimitConfig holds rate limiting configuration.
type RateLimitConfig struct {
	Enabled         bool
	RequestsPerSec  int
	BurstSize       int
	ByIP            bool
	ByUser          bool
	ByAPIKey        bool
	WindowSize      time.Duration
	CleanupInterval time.Duration
}

// ServicesConfig holds backend service URLs.
type ServicesConfig struct {
	AuthService      ServiceConfig
	UserService      ServiceConfig
	TradingService   ServiceConfig
	MarketData       ServiceConfig
	AgentService     ServiceConfig
	RiskService      ServiceConfig
	PortfolioService ServiceConfig
}

// ServiceConfig holds individual service configuration.
type ServiceConfig struct {
	URL            string
	Timeout        time.Duration
	MaxRetries     int
	RetryDelay     time.Duration
	HealthEndpoint string
}

// RedisConfig holds Redis configuration.
type RedisConfig struct {
	URL          string
	Password     string
	DB           int
	PoolSize     int
	MinIdleConns int
	MaxRetries   int
}

// MetricsConfig holds metrics configuration.
type MetricsConfig struct {
	Enabled bool
	Port    int
	Path    string
}

// CORSConfig holds CORS configuration.
type CORSConfig struct {
	AllowOrigins     []string
	AllowMethods     []string
	AllowHeaders     []string
	ExposeHeaders    []string
	AllowCredentials bool
	MaxAge           time.Duration
}

// CircuitBreakerConfig holds circuit breaker configuration.
type CircuitBreakerConfig struct {
	Enabled          bool
	MaxRequests      uint32
	Interval         time.Duration
	Timeout          time.Duration
	FailureThreshold uint32
}

// Load loads configuration from environment variables.
func Load() *Config {
	return &Config{
		Server: ServerConfig{
			Host:            getEnv("GATEWAY_HOST", "0.0.0.0"),
			Port:            getEnvInt("GATEWAY_PORT", 8080),
			ReadTimeout:     getEnvDuration("GATEWAY_READ_TIMEOUT", 30*time.Second),
			WriteTimeout:    getEnvDuration("GATEWAY_WRITE_TIMEOUT", 30*time.Second),
			ShutdownTimeout: getEnvDuration("GATEWAY_SHUTDOWN_TIMEOUT", 10*time.Second),
			Debug:           getEnvBool("GATEWAY_DEBUG", false),
		},
		Auth: AuthConfig{
			JWTSecret:     getEnv("GATEWAY_JWT_SECRET", "your-secret-key-at-least-32-chars"),
			JWTAlgorithm:  getEnv("GATEWAY_JWT_ALGORITHM", "HS256"),
			JWTExpiration: getEnvDuration("GATEWAY_JWT_EXPIRATION", 60*time.Minute),
			APIKeyHeader:  getEnv("GATEWAY_API_KEY_HEADER", "X-API-Key"),
			EnableAuth:    getEnvBool("GATEWAY_ENABLE_AUTH", true),
		},
		RateLimit: RateLimitConfig{
			Enabled:         getEnvBool("GATEWAY_RATE_LIMIT_ENABLED", true),
			RequestsPerSec:  getEnvInt("GATEWAY_RATE_LIMIT_RPS", 100),
			BurstSize:       getEnvInt("GATEWAY_RATE_LIMIT_BURST", 200),
			ByIP:            getEnvBool("GATEWAY_RATE_LIMIT_BY_IP", true),
			ByUser:          getEnvBool("GATEWAY_RATE_LIMIT_BY_USER", true),
			ByAPIKey:        getEnvBool("GATEWAY_RATE_LIMIT_BY_API_KEY", true),
			WindowSize:      getEnvDuration("GATEWAY_RATE_LIMIT_WINDOW", time.Minute),
			CleanupInterval: getEnvDuration("GATEWAY_RATE_LIMIT_CLEANUP", 5*time.Minute),
		},
		Services: ServicesConfig{
			AuthService: ServiceConfig{
				URL:            getEnv("AUTH_SERVICE_URL", "http://localhost:8001"),
				Timeout:        getEnvDuration("AUTH_SERVICE_TIMEOUT", 10*time.Second),
				MaxRetries:     getEnvInt("AUTH_SERVICE_MAX_RETRIES", 3),
				RetryDelay:     getEnvDuration("AUTH_SERVICE_RETRY_DELAY", 100*time.Millisecond),
				HealthEndpoint: "/health",
			},
			UserService: ServiceConfig{
				URL:            getEnv("USER_SERVICE_URL", "http://localhost:8002"),
				Timeout:        getEnvDuration("USER_SERVICE_TIMEOUT", 10*time.Second),
				MaxRetries:     getEnvInt("USER_SERVICE_MAX_RETRIES", 3),
				RetryDelay:     getEnvDuration("USER_SERVICE_RETRY_DELAY", 100*time.Millisecond),
				HealthEndpoint: "/health",
			},
			TradingService: ServiceConfig{
				URL:            getEnv("TRADING_SERVICE_URL", "http://localhost:8003"),
				Timeout:        getEnvDuration("TRADING_SERVICE_TIMEOUT", 30*time.Second),
				MaxRetries:     getEnvInt("TRADING_SERVICE_MAX_RETRIES", 3),
				RetryDelay:     getEnvDuration("TRADING_SERVICE_RETRY_DELAY", 100*time.Millisecond),
				HealthEndpoint: "/health",
			},
			MarketData: ServiceConfig{
				URL:            getEnv("MARKET_DATA_SERVICE_URL", "http://localhost:8004"),
				Timeout:        getEnvDuration("MARKET_DATA_SERVICE_TIMEOUT", 10*time.Second),
				MaxRetries:     getEnvInt("MARKET_DATA_SERVICE_MAX_RETRIES", 3),
				RetryDelay:     getEnvDuration("MARKET_DATA_SERVICE_RETRY_DELAY", 100*time.Millisecond),
				HealthEndpoint: "/health",
			},
			AgentService: ServiceConfig{
				URL:            getEnv("AGENT_SERVICE_URL", "http://localhost:8005"),
				Timeout:        getEnvDuration("AGENT_SERVICE_TIMEOUT", 60*time.Second),
				MaxRetries:     getEnvInt("AGENT_SERVICE_MAX_RETRIES", 2),
				RetryDelay:     getEnvDuration("AGENT_SERVICE_RETRY_DELAY", 200*time.Millisecond),
				HealthEndpoint: "/health",
			},
			RiskService: ServiceConfig{
				URL:            getEnv("RISK_SERVICE_URL", "http://localhost:8006"),
				Timeout:        getEnvDuration("RISK_SERVICE_TIMEOUT", 30*time.Second),
				MaxRetries:     getEnvInt("RISK_SERVICE_MAX_RETRIES", 3),
				RetryDelay:     getEnvDuration("RISK_SERVICE_RETRY_DELAY", 100*time.Millisecond),
				HealthEndpoint: "/health",
			},
			PortfolioService: ServiceConfig{
				URL:            getEnv("PORTFOLIO_SERVICE_URL", "http://localhost:8007"),
				Timeout:        getEnvDuration("PORTFOLIO_SERVICE_TIMEOUT", 15*time.Second),
				MaxRetries:     getEnvInt("PORTFOLIO_SERVICE_MAX_RETRIES", 3),
				RetryDelay:     getEnvDuration("PORTFOLIO_SERVICE_RETRY_DELAY", 100*time.Millisecond),
				HealthEndpoint: "/health",
			},
		},
		Redis: RedisConfig{
			URL:          getEnv("GATEWAY_REDIS_URL", "redis://localhost:6379/0"),
			Password:     getEnv("GATEWAY_REDIS_PASSWORD", ""),
			DB:           getEnvInt("GATEWAY_REDIS_DB", 0),
			PoolSize:     getEnvInt("GATEWAY_REDIS_POOL_SIZE", 10),
			MinIdleConns: getEnvInt("GATEWAY_REDIS_MIN_IDLE", 5),
			MaxRetries:   getEnvInt("GATEWAY_REDIS_MAX_RETRIES", 3),
		},
		Metrics: MetricsConfig{
			Enabled: getEnvBool("GATEWAY_METRICS_ENABLED", true),
			Port:    getEnvInt("GATEWAY_METRICS_PORT", 9100),
			Path:    getEnv("GATEWAY_METRICS_PATH", "/metrics"),
		},
		CORS: CORSConfig{
			AllowOrigins:     getEnvSlice("GATEWAY_CORS_ORIGINS", []string{"*"}),
			AllowMethods:     getEnvSlice("GATEWAY_CORS_METHODS", []string{"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}),
			AllowHeaders:     getEnvSlice("GATEWAY_CORS_HEADERS", []string{"Origin", "Content-Type", "Accept", "Authorization", "X-API-Key", "X-Request-ID"}),
			ExposeHeaders:    getEnvSlice("GATEWAY_CORS_EXPOSE", []string{"X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"}),
			AllowCredentials: getEnvBool("GATEWAY_CORS_CREDENTIALS", true),
			MaxAge:           getEnvDuration("GATEWAY_CORS_MAX_AGE", 12*time.Hour),
		},
		CircuitBreaker: CircuitBreakerConfig{
			Enabled:          getEnvBool("GATEWAY_CIRCUIT_BREAKER_ENABLED", true),
			MaxRequests:      uint32(getEnvInt("GATEWAY_CIRCUIT_BREAKER_MAX_REQUESTS", 5)),
			Interval:         getEnvDuration("GATEWAY_CIRCUIT_BREAKER_INTERVAL", 60*time.Second),
			Timeout:          getEnvDuration("GATEWAY_CIRCUIT_BREAKER_TIMEOUT", 30*time.Second),
			FailureThreshold: uint32(getEnvInt("GATEWAY_CIRCUIT_BREAKER_THRESHOLD", 5)),
		},
	}
}

// Helper functions

func getEnv(key, defaultValue string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return defaultValue
}

func getEnvInt(key string, defaultValue int) int {
	if value := os.Getenv(key); value != "" {
		if i, err := strconv.Atoi(value); err == nil {
			return i
		}
	}
	return defaultValue
}

func getEnvBool(key string, defaultValue bool) bool {
	if value := os.Getenv(key); value != "" {
		if b, err := strconv.ParseBool(value); err == nil {
			return b
		}
	}
	return defaultValue
}

func getEnvDuration(key string, defaultValue time.Duration) time.Duration {
	if value := os.Getenv(key); value != "" {
		if d, err := time.ParseDuration(value); err == nil {
			return d
		}
	}
	return defaultValue
}

func getEnvSlice(key string, defaultValue []string) []string {
	if value := os.Getenv(key); value != "" {
		return strings.Split(value, ",")
	}
	return defaultValue
}

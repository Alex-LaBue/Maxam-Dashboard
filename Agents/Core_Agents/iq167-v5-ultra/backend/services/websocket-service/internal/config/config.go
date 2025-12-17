package config

import (
	"os"
	"strconv"
	"strings"
	"time"
)

// Config holds all configuration for the WebSocket service
type Config struct {
	Server    ServerConfig
	WebSocket WebSocketConfig
	Auth      AuthConfig
	Redis     RedisConfig
	Kafka     KafkaConfig
	Metrics   MetricsConfig
	Services  ServicesConfig
}

// ServerConfig holds HTTP server configuration
type ServerConfig struct {
	Host            string
	Port            int
	ReadTimeout     time.Duration
	WriteTimeout    time.Duration
	ShutdownTimeout time.Duration
	Debug           bool
}

// WebSocketConfig holds WebSocket-specific configuration
type WebSocketConfig struct {
	ReadBufferSize    int
	WriteBufferSize   int
	MaxMessageSize    int64
	PingInterval      time.Duration
	PongTimeout       time.Duration
	WriteTimeout      time.Duration
	MaxConnections    int
	MaxSubsPerConn    int
	EnableCompression bool
	Origins           []string
}

// AuthConfig holds authentication configuration
type AuthConfig struct {
	JWTSecret        string
	JWTAlgorithm     string
	APIKeyHeader     string
	EnableAuth       bool
	AllowAnonymous   bool
	AnonymousPrefix  string
}

// RedisConfig holds Redis configuration for pub/sub and state
type RedisConfig struct {
	URL          string
	Password     string
	DB           int
	PoolSize     int
	MinIdleConns int
	MaxRetries   int
	DialTimeout  time.Duration
	ReadTimeout  time.Duration
	WriteTimeout time.Duration
}

// KafkaConfig holds Kafka configuration for event streaming
type KafkaConfig struct {
	Brokers       []string
	ConsumerGroup string
	Topics        KafkaTopics
	EnableTLS     bool
	Username      string
	Password      string
}

// KafkaTopics defines Kafka topic names
type KafkaTopics struct {
	MarketData     string
	OrderUpdates   string
	AgentSignals   string
	Notifications  string
	PortfolioUpdates string
}

// MetricsConfig holds metrics configuration
type MetricsConfig struct {
	Enabled bool
	Port    int
	Path    string
}

// ServicesConfig holds backend service URLs
type ServicesConfig struct {
	MarketDataURL  string
	TradingURL     string
	AgentURL       string
	PortfolioURL   string
}

// Load loads configuration from environment variables
func Load() *Config {
	return &Config{
		Server: ServerConfig{
			Host:            getEnv("WS_HOST", "0.0.0.0"),
			Port:            getEnvInt("WS_PORT", 8090),
			ReadTimeout:     getEnvDuration("WS_READ_TIMEOUT", 30*time.Second),
			WriteTimeout:    getEnvDuration("WS_WRITE_TIMEOUT", 30*time.Second),
			ShutdownTimeout: getEnvDuration("WS_SHUTDOWN_TIMEOUT", 10*time.Second),
			Debug:           getEnvBool("WS_DEBUG", false),
		},
		WebSocket: WebSocketConfig{
			ReadBufferSize:    getEnvInt("WS_READ_BUFFER_SIZE", 4096),
			WriteBufferSize:   getEnvInt("WS_WRITE_BUFFER_SIZE", 4096),
			MaxMessageSize:    int64(getEnvInt("WS_MAX_MESSAGE_SIZE", 65536)),
			PingInterval:      getEnvDuration("WS_PING_INTERVAL", 30*time.Second),
			PongTimeout:       getEnvDuration("WS_PONG_TIMEOUT", 60*time.Second),
			WriteTimeout:      getEnvDuration("WS_WRITE_TIMEOUT", 10*time.Second),
			MaxConnections:    getEnvInt("WS_MAX_CONNECTIONS", 10000),
			MaxSubsPerConn:    getEnvInt("WS_MAX_SUBS_PER_CONN", 100),
			EnableCompression: getEnvBool("WS_ENABLE_COMPRESSION", true),
			Origins:           getEnvSlice("WS_ALLOWED_ORIGINS", []string{"*"}),
		},
		Auth: AuthConfig{
			JWTSecret:       getEnv("WS_JWT_SECRET", ""),
			JWTAlgorithm:    getEnv("WS_JWT_ALGORITHM", "HS256"),
			APIKeyHeader:    getEnv("WS_API_KEY_HEADER", "X-API-Key"),
			EnableAuth:      getEnvBool("WS_ENABLE_AUTH", true),
			AllowAnonymous:  getEnvBool("WS_ALLOW_ANONYMOUS", false),
			AnonymousPrefix: getEnv("WS_ANONYMOUS_PREFIX", "anon_"),
		},
		Redis: RedisConfig{
			URL:          getEnv("WS_REDIS_URL", "redis://localhost:6379/0"),
			Password:     getEnv("WS_REDIS_PASSWORD", ""),
			DB:           getEnvInt("WS_REDIS_DB", 0),
			PoolSize:     getEnvInt("WS_REDIS_POOL_SIZE", 20),
			MinIdleConns: getEnvInt("WS_REDIS_MIN_IDLE", 5),
			MaxRetries:   getEnvInt("WS_REDIS_MAX_RETRIES", 3),
			DialTimeout:  getEnvDuration("WS_REDIS_DIAL_TIMEOUT", 5*time.Second),
			ReadTimeout:  getEnvDuration("WS_REDIS_READ_TIMEOUT", 3*time.Second),
			WriteTimeout: getEnvDuration("WS_REDIS_WRITE_TIMEOUT", 3*time.Second),
		},
		Kafka: KafkaConfig{
			Brokers:       getEnvSlice("WS_KAFKA_BROKERS", []string{"localhost:9092"}),
			ConsumerGroup: getEnv("WS_KAFKA_CONSUMER_GROUP", "websocket-service"),
			Topics: KafkaTopics{
				MarketData:       getEnv("WS_KAFKA_TOPIC_MARKET", "market-data"),
				OrderUpdates:     getEnv("WS_KAFKA_TOPIC_ORDERS", "order-updates"),
				AgentSignals:     getEnv("WS_KAFKA_TOPIC_AGENTS", "agent-signals"),
				Notifications:    getEnv("WS_KAFKA_TOPIC_NOTIFICATIONS", "notifications"),
				PortfolioUpdates: getEnv("WS_KAFKA_TOPIC_PORTFOLIO", "portfolio-updates"),
			},
			EnableTLS: getEnvBool("WS_KAFKA_TLS", false),
			Username:  getEnv("WS_KAFKA_USERNAME", ""),
			Password:  getEnv("WS_KAFKA_PASSWORD", ""),
		},
		Metrics: MetricsConfig{
			Enabled: getEnvBool("WS_METRICS_ENABLED", true),
			Port:    getEnvInt("WS_METRICS_PORT", 9101),
			Path:    getEnv("WS_METRICS_PATH", "/metrics"),
		},
		Services: ServicesConfig{
			MarketDataURL: getEnv("MARKET_DATA_SERVICE_URL", "http://localhost:8004"),
			TradingURL:    getEnv("TRADING_SERVICE_URL", "http://localhost:8003"),
			AgentURL:      getEnv("AGENT_SERVICE_URL", "http://localhost:8005"),
			PortfolioURL:  getEnv("PORTFOLIO_SERVICE_URL", "http://localhost:8007"),
		},
	}
}

// Helper functions

func getEnv(key, defaultValue string) string {
	if value, exists := os.LookupEnv(key); exists {
		return value
	}
	return defaultValue
}

func getEnvInt(key string, defaultValue int) int {
	if value, exists := os.LookupEnv(key); exists {
		if intValue, err := strconv.Atoi(value); err == nil {
			return intValue
		}
	}
	return defaultValue
}

func getEnvBool(key string, defaultValue bool) bool {
	if value, exists := os.LookupEnv(key); exists {
		if boolValue, err := strconv.ParseBool(value); err == nil {
			return boolValue
		}
	}
	return defaultValue
}

func getEnvDuration(key string, defaultValue time.Duration) time.Duration {
	if value, exists := os.LookupEnv(key); exists {
		if duration, err := time.ParseDuration(value); err == nil {
			return duration
		}
	}
	return defaultValue
}

func getEnvSlice(key string, defaultValue []string) []string {
	if value, exists := os.LookupEnv(key); exists {
		return strings.Split(value, ",")
	}
	return defaultValue
}

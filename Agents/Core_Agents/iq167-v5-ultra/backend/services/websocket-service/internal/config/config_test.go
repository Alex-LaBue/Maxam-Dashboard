package config

import (
	"os"
	"testing"
	"time"
)

func TestLoad_Defaults(t *testing.T) {
	// Clear any existing environment variables
	envVars := []string{
		"WS_HOST", "WS_PORT", "WS_DEBUG",
		"WS_MAX_CONNECTIONS", "WS_MAX_SUBS_PER_CONN",
		"WS_JWT_SECRET", "WS_ENABLE_AUTH",
	}
	for _, v := range envVars {
		os.Unsetenv(v)
	}

	cfg := Load()

	// Server defaults
	if cfg.Server.Host != "0.0.0.0" {
		t.Errorf("Expected host '0.0.0.0', got '%s'", cfg.Server.Host)
	}
	if cfg.Server.Port != 8090 {
		t.Errorf("Expected port 8090, got %d", cfg.Server.Port)
	}
	if cfg.Server.Debug != false {
		t.Error("Expected debug to be false by default")
	}

	// WebSocket defaults
	if cfg.WebSocket.MaxConnections != 10000 {
		t.Errorf("Expected max connections 10000, got %d", cfg.WebSocket.MaxConnections)
	}
	if cfg.WebSocket.MaxSubsPerConn != 100 {
		t.Errorf("Expected max subs per conn 100, got %d", cfg.WebSocket.MaxSubsPerConn)
	}
	if cfg.WebSocket.PingInterval != 30*time.Second {
		t.Errorf("Expected ping interval 30s, got %v", cfg.WebSocket.PingInterval)
	}

	// Auth defaults
	if cfg.Auth.EnableAuth != true {
		t.Error("Expected auth to be enabled by default")
	}
	if cfg.Auth.AllowAnonymous != false {
		t.Error("Expected anonymous to be disabled by default")
	}

	// Metrics defaults
	if cfg.Metrics.Enabled != true {
		t.Error("Expected metrics to be enabled by default")
	}
	if cfg.Metrics.Port != 9101 {
		t.Errorf("Expected metrics port 9101, got %d", cfg.Metrics.Port)
	}
}

func TestLoad_EnvironmentOverrides(t *testing.T) {
	// Set environment variables
	os.Setenv("WS_HOST", "127.0.0.1")
	os.Setenv("WS_PORT", "9090")
	os.Setenv("WS_DEBUG", "true")
	os.Setenv("WS_MAX_CONNECTIONS", "5000")
	os.Setenv("WS_JWT_SECRET", "test-secret-key")
	os.Setenv("WS_ENABLE_AUTH", "false")
	defer func() {
		os.Unsetenv("WS_HOST")
		os.Unsetenv("WS_PORT")
		os.Unsetenv("WS_DEBUG")
		os.Unsetenv("WS_MAX_CONNECTIONS")
		os.Unsetenv("WS_JWT_SECRET")
		os.Unsetenv("WS_ENABLE_AUTH")
	}()

	cfg := Load()

	if cfg.Server.Host != "127.0.0.1" {
		t.Errorf("Expected host '127.0.0.1', got '%s'", cfg.Server.Host)
	}
	if cfg.Server.Port != 9090 {
		t.Errorf("Expected port 9090, got %d", cfg.Server.Port)
	}
	if cfg.Server.Debug != true {
		t.Error("Expected debug to be true")
	}
	if cfg.WebSocket.MaxConnections != 5000 {
		t.Errorf("Expected max connections 5000, got %d", cfg.WebSocket.MaxConnections)
	}
	if cfg.Auth.JWTSecret != "test-secret-key" {
		t.Errorf("Expected JWT secret 'test-secret-key', got '%s'", cfg.Auth.JWTSecret)
	}
	if cfg.Auth.EnableAuth != false {
		t.Error("Expected auth to be disabled")
	}
}

func TestGetEnv(t *testing.T) {
	os.Setenv("TEST_VAR", "test_value")
	defer os.Unsetenv("TEST_VAR")

	// Existing variable
	result := getEnv("TEST_VAR", "default")
	if result != "test_value" {
		t.Errorf("Expected 'test_value', got '%s'", result)
	}

	// Non-existing variable
	result = getEnv("NON_EXISTING_VAR", "default")
	if result != "default" {
		t.Errorf("Expected 'default', got '%s'", result)
	}
}

func TestGetEnvInt(t *testing.T) {
	os.Setenv("TEST_INT", "42")
	defer os.Unsetenv("TEST_INT")

	// Valid integer
	result := getEnvInt("TEST_INT", 0)
	if result != 42 {
		t.Errorf("Expected 42, got %d", result)
	}

	// Non-existing variable
	result = getEnvInt("NON_EXISTING_INT", 100)
	if result != 100 {
		t.Errorf("Expected 100, got %d", result)
	}

	// Invalid integer
	os.Setenv("TEST_INVALID_INT", "not_a_number")
	defer os.Unsetenv("TEST_INVALID_INT")
	result = getEnvInt("TEST_INVALID_INT", 50)
	if result != 50 {
		t.Errorf("Expected 50 for invalid int, got %d", result)
	}
}

func TestGetEnvBool(t *testing.T) {
	tests := []struct {
		value    string
		expected bool
	}{
		{"true", true},
		{"false", false},
		{"1", true},
		{"0", false},
		{"TRUE", true},
		{"FALSE", false},
	}

	for _, tt := range tests {
		os.Setenv("TEST_BOOL", tt.value)
		result := getEnvBool("TEST_BOOL", !tt.expected)
		if result != tt.expected {
			t.Errorf("For value '%s', expected %v, got %v", tt.value, tt.expected, result)
		}
		os.Unsetenv("TEST_BOOL")
	}

	// Non-existing variable
	result := getEnvBool("NON_EXISTING_BOOL", true)
	if result != true {
		t.Errorf("Expected true for non-existing, got %v", result)
	}
}

func TestGetEnvDuration(t *testing.T) {
	os.Setenv("TEST_DURATION", "5m")
	defer os.Unsetenv("TEST_DURATION")

	// Valid duration
	result := getEnvDuration("TEST_DURATION", time.Second)
	if result != 5*time.Minute {
		t.Errorf("Expected 5m, got %v", result)
	}

	// Non-existing variable
	result = getEnvDuration("NON_EXISTING_DURATION", 10*time.Second)
	if result != 10*time.Second {
		t.Errorf("Expected 10s, got %v", result)
	}

	// Invalid duration
	os.Setenv("TEST_INVALID_DURATION", "invalid")
	defer os.Unsetenv("TEST_INVALID_DURATION")
	result = getEnvDuration("TEST_INVALID_DURATION", 30*time.Second)
	if result != 30*time.Second {
		t.Errorf("Expected 30s for invalid duration, got %v", result)
	}
}

func TestGetEnvSlice(t *testing.T) {
	os.Setenv("TEST_SLICE", "a,b,c")
	defer os.Unsetenv("TEST_SLICE")

	// Valid slice
	result := getEnvSlice("TEST_SLICE", []string{"default"})
	if len(result) != 3 || result[0] != "a" || result[1] != "b" || result[2] != "c" {
		t.Errorf("Expected [a,b,c], got %v", result)
	}

	// Non-existing variable
	result = getEnvSlice("NON_EXISTING_SLICE", []string{"x", "y"})
	if len(result) != 2 || result[0] != "x" {
		t.Errorf("Expected [x,y], got %v", result)
	}
}

func TestLoad_RedisConfig(t *testing.T) {
	os.Setenv("WS_REDIS_URL", "redis://custom:6380/1")
	os.Setenv("WS_REDIS_POOL_SIZE", "50")
	defer func() {
		os.Unsetenv("WS_REDIS_URL")
		os.Unsetenv("WS_REDIS_POOL_SIZE")
	}()

	cfg := Load()

	if cfg.Redis.URL != "redis://custom:6380/1" {
		t.Errorf("Expected Redis URL 'redis://custom:6380/1', got '%s'", cfg.Redis.URL)
	}
	if cfg.Redis.PoolSize != 50 {
		t.Errorf("Expected pool size 50, got %d", cfg.Redis.PoolSize)
	}
}

func TestLoad_KafkaConfig(t *testing.T) {
	os.Setenv("WS_KAFKA_BROKERS", "kafka1:9092,kafka2:9092")
	os.Setenv("WS_KAFKA_CONSUMER_GROUP", "test-group")
	defer func() {
		os.Unsetenv("WS_KAFKA_BROKERS")
		os.Unsetenv("WS_KAFKA_CONSUMER_GROUP")
	}()

	cfg := Load()

	if len(cfg.Kafka.Brokers) != 2 {
		t.Errorf("Expected 2 Kafka brokers, got %d", len(cfg.Kafka.Brokers))
	}
	if cfg.Kafka.ConsumerGroup != "test-group" {
		t.Errorf("Expected consumer group 'test-group', got '%s'", cfg.Kafka.ConsumerGroup)
	}
}

func TestLoad_ServicesConfig(t *testing.T) {
	os.Setenv("MARKET_DATA_SERVICE_URL", "http://market:8004")
	os.Setenv("TRADING_SERVICE_URL", "http://trading:8003")
	defer func() {
		os.Unsetenv("MARKET_DATA_SERVICE_URL")
		os.Unsetenv("TRADING_SERVICE_URL")
	}()

	cfg := Load()

	if cfg.Services.MarketDataURL != "http://market:8004" {
		t.Errorf("Expected market data URL 'http://market:8004', got '%s'", cfg.Services.MarketDataURL)
	}
	if cfg.Services.TradingURL != "http://trading:8003" {
		t.Errorf("Expected trading URL 'http://trading:8003', got '%s'", cfg.Services.TradingURL)
	}
}

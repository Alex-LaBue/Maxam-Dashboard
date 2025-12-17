package config

import (
	"os"
	"testing"
	"time"
)

func TestLoad_Defaults(t *testing.T) {
	// Clear any environment variables
	os.Clearenv()

	cfg := Load()

	// Check server defaults
	if cfg.Server.Host != "0.0.0.0" {
		t.Errorf("Expected Host '0.0.0.0', got '%s'", cfg.Server.Host)
	}

	if cfg.Server.Port != 8080 {
		t.Errorf("Expected Port 8080, got %d", cfg.Server.Port)
	}

	if cfg.Server.Debug {
		t.Error("Expected Debug false by default")
	}

	// Check auth defaults
	if cfg.Auth.JWTAlgorithm != "HS256" {
		t.Errorf("Expected JWTAlgorithm 'HS256', got '%s'", cfg.Auth.JWTAlgorithm)
	}

	if cfg.Auth.JWTExpiration != 60*time.Minute {
		t.Errorf("Expected JWTExpiration 60m, got %v", cfg.Auth.JWTExpiration)
	}

	// Check rate limit defaults
	if !cfg.RateLimit.Enabled {
		t.Error("Expected RateLimit.Enabled true by default")
	}

	if cfg.RateLimit.RequestsPerSec != 100 {
		t.Errorf("Expected RequestsPerSec 100, got %d", cfg.RateLimit.RequestsPerSec)
	}

	// Check metrics defaults
	if !cfg.Metrics.Enabled {
		t.Error("Expected Metrics.Enabled true by default")
	}

	if cfg.Metrics.Port != 9100 {
		t.Errorf("Expected Metrics.Port 9100, got %d", cfg.Metrics.Port)
	}
}

func TestLoad_EnvironmentOverrides(t *testing.T) {
	// Set environment variables
	os.Setenv("GATEWAY_HOST", "127.0.0.1")
	os.Setenv("GATEWAY_PORT", "9090")
	os.Setenv("GATEWAY_DEBUG", "true")
	os.Setenv("GATEWAY_RATE_LIMIT_RPS", "500")
	os.Setenv("GATEWAY_JWT_EXPIRATION", "120m")
	defer func() {
		os.Unsetenv("GATEWAY_HOST")
		os.Unsetenv("GATEWAY_PORT")
		os.Unsetenv("GATEWAY_DEBUG")
		os.Unsetenv("GATEWAY_RATE_LIMIT_RPS")
		os.Unsetenv("GATEWAY_JWT_EXPIRATION")
	}()

	cfg := Load()

	if cfg.Server.Host != "127.0.0.1" {
		t.Errorf("Expected Host '127.0.0.1', got '%s'", cfg.Server.Host)
	}

	if cfg.Server.Port != 9090 {
		t.Errorf("Expected Port 9090, got %d", cfg.Server.Port)
	}

	if !cfg.Server.Debug {
		t.Error("Expected Debug true")
	}

	if cfg.RateLimit.RequestsPerSec != 500 {
		t.Errorf("Expected RequestsPerSec 500, got %d", cfg.RateLimit.RequestsPerSec)
	}

	if cfg.Auth.JWTExpiration != 120*time.Minute {
		t.Errorf("Expected JWTExpiration 120m, got %v", cfg.Auth.JWTExpiration)
	}
}

func TestLoad_ServiceURLs(t *testing.T) {
	os.Setenv("AUTH_SERVICE_URL", "http://auth:8001")
	os.Setenv("USER_SERVICE_URL", "http://user:8002")
	os.Setenv("TRADING_SERVICE_URL", "http://trading:8003")
	defer func() {
		os.Unsetenv("AUTH_SERVICE_URL")
		os.Unsetenv("USER_SERVICE_URL")
		os.Unsetenv("TRADING_SERVICE_URL")
	}()

	cfg := Load()

	if cfg.Services.AuthService.URL != "http://auth:8001" {
		t.Errorf("Expected AuthService URL 'http://auth:8001', got '%s'", cfg.Services.AuthService.URL)
	}

	if cfg.Services.UserService.URL != "http://user:8002" {
		t.Errorf("Expected UserService URL 'http://user:8002', got '%s'", cfg.Services.UserService.URL)
	}

	if cfg.Services.TradingService.URL != "http://trading:8003" {
		t.Errorf("Expected TradingService URL 'http://trading:8003', got '%s'", cfg.Services.TradingService.URL)
	}
}

func TestGetEnv(t *testing.T) {
	os.Setenv("TEST_VAR", "test_value")
	defer os.Unsetenv("TEST_VAR")

	value := getEnv("TEST_VAR", "default")
	if value != "test_value" {
		t.Errorf("Expected 'test_value', got '%s'", value)
	}

	value = getEnv("NONEXISTENT_VAR", "default")
	if value != "default" {
		t.Errorf("Expected 'default', got '%s'", value)
	}
}

func TestGetEnvInt(t *testing.T) {
	os.Setenv("TEST_INT", "42")
	defer os.Unsetenv("TEST_INT")

	value := getEnvInt("TEST_INT", 10)
	if value != 42 {
		t.Errorf("Expected 42, got %d", value)
	}

	value = getEnvInt("NONEXISTENT_INT", 10)
	if value != 10 {
		t.Errorf("Expected 10, got %d", value)
	}

	// Test invalid int
	os.Setenv("TEST_INVALID_INT", "not_a_number")
	defer os.Unsetenv("TEST_INVALID_INT")

	value = getEnvInt("TEST_INVALID_INT", 10)
	if value != 10 {
		t.Errorf("Expected default 10 for invalid int, got %d", value)
	}
}

func TestGetEnvBool(t *testing.T) {
	os.Setenv("TEST_BOOL_TRUE", "true")
	os.Setenv("TEST_BOOL_FALSE", "false")
	defer func() {
		os.Unsetenv("TEST_BOOL_TRUE")
		os.Unsetenv("TEST_BOOL_FALSE")
	}()

	if !getEnvBool("TEST_BOOL_TRUE", false) {
		t.Error("Expected true")
	}

	if getEnvBool("TEST_BOOL_FALSE", true) {
		t.Error("Expected false")
	}

	if !getEnvBool("NONEXISTENT_BOOL", true) {
		t.Error("Expected default true")
	}
}

func TestGetEnvDuration(t *testing.T) {
	os.Setenv("TEST_DURATION", "5m")
	defer os.Unsetenv("TEST_DURATION")

	value := getEnvDuration("TEST_DURATION", time.Second)
	if value != 5*time.Minute {
		t.Errorf("Expected 5m, got %v", value)
	}

	value = getEnvDuration("NONEXISTENT_DURATION", time.Hour)
	if value != time.Hour {
		t.Errorf("Expected 1h, got %v", value)
	}
}

func TestGetEnvSlice(t *testing.T) {
	os.Setenv("TEST_SLICE", "a,b,c")
	defer os.Unsetenv("TEST_SLICE")

	value := getEnvSlice("TEST_SLICE", []string{"default"})
	if len(value) != 3 {
		t.Errorf("Expected 3 elements, got %d", len(value))
	}

	if value[0] != "a" || value[1] != "b" || value[2] != "c" {
		t.Errorf("Expected [a,b,c], got %v", value)
	}

	value = getEnvSlice("NONEXISTENT_SLICE", []string{"default"})
	if len(value) != 1 || value[0] != "default" {
		t.Errorf("Expected [default], got %v", value)
	}
}

func TestCORSConfig(t *testing.T) {
	os.Clearenv()
	cfg := Load()

	if len(cfg.CORS.AllowOrigins) == 0 {
		t.Error("Expected default CORS origins")
	}

	if cfg.CORS.AllowOrigins[0] != "*" {
		t.Errorf("Expected default origin '*', got '%s'", cfg.CORS.AllowOrigins[0])
	}

	if !cfg.CORS.AllowCredentials {
		t.Error("Expected AllowCredentials true by default")
	}
}

func TestCircuitBreakerConfig(t *testing.T) {
	os.Clearenv()
	cfg := Load()

	if !cfg.CircuitBreaker.Enabled {
		t.Error("Expected CircuitBreaker.Enabled true by default")
	}

	if cfg.CircuitBreaker.FailureThreshold != 5 {
		t.Errorf("Expected FailureThreshold 5, got %d", cfg.CircuitBreaker.FailureThreshold)
	}

	if cfg.CircuitBreaker.Timeout != 30*time.Second {
		t.Errorf("Expected Timeout 30s, got %v", cfg.CircuitBreaker.Timeout)
	}
}

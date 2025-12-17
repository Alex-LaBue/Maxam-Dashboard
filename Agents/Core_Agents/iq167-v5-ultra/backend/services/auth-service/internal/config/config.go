// =============================================================================
// IQ-167 V5.0 ULTRA - Auth Service Configuration
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// =============================================================================

package config

import (
	"fmt"
	"strings"
	"time"

	"github.com/spf13/viper"
)

// Config holds all configuration for the auth service
type Config struct {
	Environment string       `mapstructure:"environment"`
	Server      ServerConfig `mapstructure:"server"`
	Database    DBConfig     `mapstructure:"database"`
	Redis       RedisConfig  `mapstructure:"redis"`
	JWT         JWTConfig    `mapstructure:"jwt"`
	MFA         MFAConfig    `mapstructure:"mfa"`
	Password    PasswordConfig `mapstructure:"password"`
	RateLimit   RateLimitConfig `mapstructure:"rate_limit"`
	CORS        CORSConfig   `mapstructure:"cors"`
	Email       EmailConfig  `mapstructure:"email"`
}

// ServerConfig holds server-specific configuration
type ServerConfig struct {
	Port         int           `mapstructure:"port"`
	ReadTimeout  time.Duration `mapstructure:"read_timeout"`
	WriteTimeout time.Duration `mapstructure:"write_timeout"`
	IdleTimeout  time.Duration `mapstructure:"idle_timeout"`
}

// DBConfig holds database configuration
type DBConfig struct {
	Host            string        `mapstructure:"host"`
	Port            int           `mapstructure:"port"`
	Database        string        `mapstructure:"database"`
	User            string        `mapstructure:"user"`
	Password        string        `mapstructure:"password"`
	SSLMode         string        `mapstructure:"ssl_mode"`
	MaxOpenConns    int           `mapstructure:"max_open_conns"`
	MaxIdleConns    int           `mapstructure:"max_idle_conns"`
	ConnMaxLifetime time.Duration `mapstructure:"conn_max_lifetime"`
	ConnMaxIdleTime time.Duration `mapstructure:"conn_max_idle_time"`
}

// ConnectionString returns the PostgreSQL connection string
func (c DBConfig) ConnectionString() string {
	return fmt.Sprintf(
		"postgres://%s:%s@%s:%d/%s?sslmode=%s",
		c.User, c.Password, c.Host, c.Port, c.Database, c.SSLMode,
	)
}

// RedisConfig holds Redis configuration
type RedisConfig struct {
	Host     string `mapstructure:"host"`
	Port     int    `mapstructure:"port"`
	Password string `mapstructure:"password"`
	DB       int    `mapstructure:"db"`
}

// Address returns the Redis address
func (c RedisConfig) Address() string {
	return fmt.Sprintf("%s:%d", c.Host, c.Port)
}

// JWTConfig holds JWT configuration
type JWTConfig struct {
	Secret              string        `mapstructure:"secret"`
	AccessTokenExpiry   time.Duration `mapstructure:"access_token_expiry"`
	RefreshTokenExpiry  time.Duration `mapstructure:"refresh_token_expiry"`
	MFATokenExpiry      time.Duration `mapstructure:"mfa_token_expiry"`
	Issuer              string        `mapstructure:"issuer"`
	Audience            string        `mapstructure:"audience"`
	SigningMethod       string        `mapstructure:"signing_method"`
}

// MFAConfig holds MFA configuration
type MFAConfig struct {
	Enabled           bool   `mapstructure:"enabled"`
	Issuer            string `mapstructure:"issuer"`
	SecretLength      int    `mapstructure:"secret_length"`
	BackupCodeCount   int    `mapstructure:"backup_code_count"`
	BackupCodeLength  int    `mapstructure:"backup_code_length"`
	TOTPPeriod        int    `mapstructure:"totp_period"`
	TOTPDigits        int    `mapstructure:"totp_digits"`
	TOTPSkew          int    `mapstructure:"totp_skew"`
}

// PasswordConfig holds password policy configuration
type PasswordConfig struct {
	MinLength         int           `mapstructure:"min_length"`
	RequireUppercase  bool          `mapstructure:"require_uppercase"`
	RequireLowercase  bool          `mapstructure:"require_lowercase"`
	RequireNumber     bool          `mapstructure:"require_number"`
	RequireSpecial    bool          `mapstructure:"require_special"`
	MaxAge            time.Duration `mapstructure:"max_age"`
	HistoryCount      int           `mapstructure:"history_count"`
	LockoutThreshold  int           `mapstructure:"lockout_threshold"`
	LockoutDuration   time.Duration `mapstructure:"lockout_duration"`
	Argon2Memory      uint32        `mapstructure:"argon2_memory"`
	Argon2Iterations  uint32        `mapstructure:"argon2_iterations"`
	Argon2Parallelism uint8         `mapstructure:"argon2_parallelism"`
	Argon2SaltLength  uint32        `mapstructure:"argon2_salt_length"`
	Argon2KeyLength   uint32        `mapstructure:"argon2_key_length"`
}

// RateLimitConfig holds rate limiting configuration
type RateLimitConfig struct {
	Enabled            bool          `mapstructure:"enabled"`
	RequestsPerMinute  int           `mapstructure:"requests_per_minute"`
	RequestsPerHour    int           `mapstructure:"requests_per_hour"`
	LoginAttemptsLimit int           `mapstructure:"login_attempts_limit"`
	LoginWindowMinutes int           `mapstructure:"login_window_minutes"`
	BurstSize          int           `mapstructure:"burst_size"`
	CleanupInterval    time.Duration `mapstructure:"cleanup_interval"`
}

// CORSConfig holds CORS configuration
type CORSConfig struct {
	AllowedOrigins   []string `mapstructure:"allowed_origins"`
	AllowedMethods   []string `mapstructure:"allowed_methods"`
	AllowedHeaders   []string `mapstructure:"allowed_headers"`
	ExposedHeaders   []string `mapstructure:"exposed_headers"`
	AllowCredentials bool     `mapstructure:"allow_credentials"`
	MaxAge           int      `mapstructure:"max_age"`
}

// EmailConfig holds email configuration
type EmailConfig struct {
	Provider          string `mapstructure:"provider"`
	SendGridAPIKey    string `mapstructure:"sendgrid_api_key"`
	FromEmail         string `mapstructure:"from_email"`
	FromName          string `mapstructure:"from_name"`
	VerificationURL   string `mapstructure:"verification_url"`
	PasswordResetURL  string `mapstructure:"password_reset_url"`
}

// Load loads configuration from environment variables and config files
func Load() (*Config, error) {
	v := viper.New()

	// Set defaults
	setDefaults(v)

	// Read from environment variables
	v.SetEnvPrefix("AUTH")
	v.SetEnvKeyReplacer(strings.NewReplacer(".", "_"))
	v.AutomaticEnv()

	// Also check common environment variable names
	bindEnvVars(v)

	// Optionally read from config file
	v.SetConfigName("config")
	v.SetConfigType("yaml")
	v.AddConfigPath(".")
	v.AddConfigPath("./config")
	v.AddConfigPath("/etc/auth-service")

	if err := v.ReadInConfig(); err != nil {
		// Config file not found is okay, we'll use env vars
		if _, ok := err.(viper.ConfigFileNotFoundError); !ok {
			return nil, fmt.Errorf("error reading config file: %w", err)
		}
	}

	var cfg Config
	if err := v.Unmarshal(&cfg); err != nil {
		return nil, fmt.Errorf("error unmarshaling config: %w", err)
	}

	// Validate configuration
	if err := validate(&cfg); err != nil {
		return nil, fmt.Errorf("configuration validation failed: %w", err)
	}

	return &cfg, nil
}

func setDefaults(v *viper.Viper) {
	// Environment
	v.SetDefault("environment", "development")

	// Server
	v.SetDefault("server.port", 8001)
	v.SetDefault("server.read_timeout", 30*time.Second)
	v.SetDefault("server.write_timeout", 30*time.Second)
	v.SetDefault("server.idle_timeout", 120*time.Second)

	// Database
	v.SetDefault("database.host", "localhost")
	v.SetDefault("database.port", 5432)
	v.SetDefault("database.database", "iq167")
	v.SetDefault("database.user", "iq167")
	v.SetDefault("database.password", "iq167_secure_password")
	v.SetDefault("database.ssl_mode", "disable")
	v.SetDefault("database.max_open_conns", 25)
	v.SetDefault("database.max_idle_conns", 10)
	v.SetDefault("database.conn_max_lifetime", 1*time.Hour)
	v.SetDefault("database.conn_max_idle_time", 30*time.Minute)

	// Redis
	v.SetDefault("redis.host", "localhost")
	v.SetDefault("redis.port", 6379)
	v.SetDefault("redis.password", "")
	v.SetDefault("redis.db", 0)

	// JWT
	v.SetDefault("jwt.secret", "your-super-secret-jwt-key-change-me")
	v.SetDefault("jwt.access_token_expiry", 15*time.Minute)
	v.SetDefault("jwt.refresh_token_expiry", 7*24*time.Hour)
	v.SetDefault("jwt.mfa_token_expiry", 5*time.Minute)
	v.SetDefault("jwt.issuer", "iq167-v5-ultra")
	v.SetDefault("jwt.audience", "iq167-api")
	v.SetDefault("jwt.signing_method", "HS256")

	// MFA
	v.SetDefault("mfa.enabled", true)
	v.SetDefault("mfa.issuer", "Maxam Capital IQ-167")
	v.SetDefault("mfa.secret_length", 32)
	v.SetDefault("mfa.backup_code_count", 10)
	v.SetDefault("mfa.backup_code_length", 8)
	v.SetDefault("mfa.totp_period", 30)
	v.SetDefault("mfa.totp_digits", 6)
	v.SetDefault("mfa.totp_skew", 1)

	// Password
	v.SetDefault("password.min_length", 12)
	v.SetDefault("password.require_uppercase", true)
	v.SetDefault("password.require_lowercase", true)
	v.SetDefault("password.require_number", true)
	v.SetDefault("password.require_special", true)
	v.SetDefault("password.max_age", 90*24*time.Hour)
	v.SetDefault("password.history_count", 5)
	v.SetDefault("password.lockout_threshold", 5)
	v.SetDefault("password.lockout_duration", 30*time.Minute)
	v.SetDefault("password.argon2_memory", 65536)
	v.SetDefault("password.argon2_iterations", 3)
	v.SetDefault("password.argon2_parallelism", 4)
	v.SetDefault("password.argon2_salt_length", 16)
	v.SetDefault("password.argon2_key_length", 32)

	// Rate Limiting
	v.SetDefault("rate_limit.enabled", true)
	v.SetDefault("rate_limit.requests_per_minute", 100)
	v.SetDefault("rate_limit.requests_per_hour", 1000)
	v.SetDefault("rate_limit.login_attempts_limit", 5)
	v.SetDefault("rate_limit.login_window_minutes", 15)
	v.SetDefault("rate_limit.burst_size", 20)
	v.SetDefault("rate_limit.cleanup_interval", 10*time.Minute)

	// CORS
	v.SetDefault("cors.allowed_origins", []string{"http://localhost:5173", "http://localhost:3000"})
	v.SetDefault("cors.allowed_methods", []string{"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
	v.SetDefault("cors.allowed_headers", []string{"Authorization", "Content-Type", "X-Request-ID"})
	v.SetDefault("cors.exposed_headers", []string{"X-Request-ID", "X-RateLimit-Remaining"})
	v.SetDefault("cors.allow_credentials", true)
	v.SetDefault("cors.max_age", 3600)

	// Email
	v.SetDefault("email.provider", "sendgrid")
	v.SetDefault("email.from_email", "noreply@maxamcapital.com")
	v.SetDefault("email.from_name", "IQ-167 System")
	v.SetDefault("email.verification_url", "http://localhost:5173/verify-email")
	v.SetDefault("email.password_reset_url", "http://localhost:5173/reset-password")
}

func bindEnvVars(v *viper.Viper) {
	// Bind common environment variable names
	v.BindEnv("environment", "ENVIRONMENT")
	v.BindEnv("server.port", "SERVICE_PORT", "PORT")
	
	v.BindEnv("database.host", "POSTGRES_HOST", "DB_HOST")
	v.BindEnv("database.port", "POSTGRES_PORT", "DB_PORT")
	v.BindEnv("database.database", "POSTGRES_DB", "DB_NAME")
	v.BindEnv("database.user", "POSTGRES_USER", "DB_USER")
	v.BindEnv("database.password", "POSTGRES_PASSWORD", "DB_PASSWORD")
	
	v.BindEnv("redis.host", "REDIS_HOST")
	v.BindEnv("redis.port", "REDIS_PORT")
	v.BindEnv("redis.password", "REDIS_PASSWORD")
	
	v.BindEnv("jwt.secret", "JWT_SECRET")
	v.BindEnv("jwt.access_token_expiry", "JWT_EXPIRY")
	v.BindEnv("jwt.refresh_token_expiry", "REFRESH_TOKEN_EXPIRY")
	
	v.BindEnv("email.sendgrid_api_key", "SENDGRID_API_KEY")
}

func validate(cfg *Config) error {
	if cfg.JWT.Secret == "your-super-secret-jwt-key-change-me" && cfg.Environment == "production" {
		return fmt.Errorf("JWT secret must be changed in production")
	}

	if len(cfg.JWT.Secret) < 32 {
		return fmt.Errorf("JWT secret must be at least 32 characters")
	}

	if cfg.Password.MinLength < 8 {
		return fmt.Errorf("minimum password length must be at least 8")
	}

	return nil
}

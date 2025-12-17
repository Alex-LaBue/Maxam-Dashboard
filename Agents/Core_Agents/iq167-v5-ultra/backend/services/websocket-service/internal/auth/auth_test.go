package auth

import (
	"testing"
	"time"

	"github.com/maxam-capital/iq167-websocket/internal/config"
)

func newTestAuthConfig() *config.AuthConfig {
	return &config.AuthConfig{
		JWTSecret:       "test-secret-key-at-least-32-characters-long",
		JWTAlgorithm:    "HS256",
		APIKeyHeader:    "X-API-Key",
		EnableAuth:      true,
		AllowAnonymous:  false,
		AnonymousPrefix: "anon_",
	}
}

func TestNewAuthHandler(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	if handler == nil {
		t.Fatal("Expected non-nil handler")
	}

	if handler.jwtAlgorithm != "HS256" {
		t.Errorf("Expected algorithm HS256, got %s", handler.jwtAlgorithm)
	}
}

func TestAuthHandler_GenerateAndValidateToken(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	// Generate token
	token, err := handler.GenerateToken("user-123", "test@example.com", []string{"admin"}, []string{"read"}, time.Hour)
	if err != nil {
		t.Fatalf("Failed to generate token: %v", err)
	}

	if token == "" {
		t.Fatal("Expected non-empty token")
	}

	// Validate token
	userID, roles, err := handler.ValidateToken(token)
	if err != nil {
		t.Fatalf("Failed to validate token: %v", err)
	}

	if userID != "user-123" {
		t.Errorf("Expected userID 'user-123', got '%s'", userID)
	}

	if len(roles) != 1 || roles[0] != "admin" {
		t.Errorf("Expected roles ['admin'], got %v", roles)
	}
}

func TestAuthHandler_ValidateToken_WithBearerPrefix(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	token, _ := handler.GenerateToken("user-123", "test@example.com", []string{"user"}, nil, time.Hour)

	// Validate with Bearer prefix
	userID, _, err := handler.ValidateToken("Bearer " + token)
	if err != nil {
		t.Fatalf("Failed to validate token with Bearer prefix: %v", err)
	}

	if userID != "user-123" {
		t.Errorf("Expected userID 'user-123', got '%s'", userID)
	}
}

func TestAuthHandler_ValidateToken_Expired(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	// Generate expired token
	token, _ := handler.GenerateToken("user-123", "test@example.com", []string{"user"}, nil, -time.Hour)

	// Validate should fail
	_, _, err := handler.ValidateToken(token)
	if err != ErrExpiredToken {
		t.Errorf("Expected ErrExpiredToken, got %v", err)
	}
}

func TestAuthHandler_ValidateToken_Invalid(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	_, _, err := handler.ValidateToken("invalid-token")
	if err != ErrInvalidToken {
		t.Errorf("Expected ErrInvalidToken, got %v", err)
	}
}

func TestAuthHandler_ValidateToken_Missing(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	_, _, err := handler.ValidateToken("")
	if err != ErrMissingToken {
		t.Errorf("Expected ErrMissingToken, got %v", err)
	}
}

func TestAuthHandler_APIKey(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	// Register API key
	handler.RegisterAPIKey("test-api-key-12345", &APIKeyInfo{
		KeyID:     "key-1",
		UserID:    "user-456",
		Roles:     []string{"trader"},
		Scopes:    []string{"read", "trade"},
		RateLimit: 1000,
		Active:    true,
	})

	// Validate API key
	userID, roles, err := handler.ValidateAPIKey("test-api-key-12345")
	if err != nil {
		t.Fatalf("Failed to validate API key: %v", err)
	}

	if userID != "user-456" {
		t.Errorf("Expected userID 'user-456', got '%s'", userID)
	}

	if len(roles) != 1 || roles[0] != "trader" {
		t.Errorf("Expected roles ['trader'], got %v", roles)
	}
}

func TestAuthHandler_APIKey_Invalid(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	_, _, err := handler.ValidateAPIKey("invalid-key")
	if err != ErrInvalidAPIKey {
		t.Errorf("Expected ErrInvalidAPIKey, got %v", err)
	}
}

func TestAuthHandler_APIKey_Missing(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	_, _, err := handler.ValidateAPIKey("")
	if err != ErrMissingAPIKey {
		t.Errorf("Expected ErrMissingAPIKey, got %v", err)
	}
}

func TestAuthHandler_RevokeAPIKey(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	// Register and then revoke
	handler.RegisterAPIKey("test-key", &APIKeyInfo{
		UserID: "user-1",
		Active: true,
	})

	handler.RevokeAPIKey("test-key")

	// Should fail now
	_, _, err := handler.ValidateAPIKey("test-key")
	if err != ErrInvalidAPIKey {
		t.Errorf("Expected ErrInvalidAPIKey after revocation, got %v", err)
	}
}

func TestAuthHandler_APIKey_Expired(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	// Register expired API key
	handler.RegisterAPIKey("expired-key", &APIKeyInfo{
		UserID:    "user-1",
		Active:    true,
		ExpiresAt: time.Now().Add(-time.Hour),
	})

	_, _, err := handler.ValidateAPIKey("expired-key")
	if err != ErrExpiredToken {
		t.Errorf("Expected ErrExpiredToken for expired API key, got %v", err)
	}
}

func TestAuthHandler_APIKey_Inactive(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	// Register inactive API key
	handler.RegisterAPIKey("inactive-key", &APIKeyInfo{
		UserID: "user-1",
		Active: false,
	})

	_, _, err := handler.ValidateAPIKey("inactive-key")
	if err != ErrInvalidAPIKey {
		t.Errorf("Expected ErrInvalidAPIKey for inactive key, got %v", err)
	}
}

func TestTokenAuthMiddleware_ExtractFromHeaders(t *testing.T) {
	cfg := newTestAuthConfig()
	cfg.AllowAnonymous = true
	handler := NewAuthHandler(cfg)
	middleware := NewTokenAuthMiddleware(handler, cfg)

	// Generate valid token
	token, _ := handler.GenerateToken("user-123", "test@example.com", []string{"user"}, nil, time.Hour)

	// Test with valid token
	creds := middleware.ExtractFromHeaders(token, "")
	if !creds.IsAuthed {
		t.Error("Expected IsAuthed true with valid token")
	}
	if creds.UserID != "user-123" {
		t.Errorf("Expected UserID 'user-123', got '%s'", creds.UserID)
	}

	// Test with no credentials (anonymous allowed)
	creds = middleware.ExtractFromHeaders("", "")
	if !creds.IsAnon {
		t.Error("Expected IsAnon true when no credentials")
	}
}

func TestTokenAuthMiddleware_ExtractFromHeaders_APIKey(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)
	middleware := NewTokenAuthMiddleware(handler, cfg)

	// Register API key
	handler.RegisterAPIKey("api-key-xyz", &APIKeyInfo{
		UserID: "api-user",
		Roles:  []string{"service"},
		Active: true,
	})

	// Test with API key
	creds := middleware.ExtractFromHeaders("", "api-key-xyz")
	if !creds.IsAuthed {
		t.Error("Expected IsAuthed true with valid API key")
	}
	if creds.UserID != "api-user" {
		t.Errorf("Expected UserID 'api-user', got '%s'", creds.UserID)
	}
}

func TestGetAPIKeyInfo(t *testing.T) {
	cfg := newTestAuthConfig()
	handler := NewAuthHandler(cfg)

	handler.RegisterAPIKey("info-key", &APIKeyInfo{
		KeyID:     "key-info",
		UserID:    "user-info",
		RateLimit: 500,
		Active:    true,
	})

	info, exists := handler.GetAPIKeyInfo("info-key")
	if !exists {
		t.Fatal("Expected API key info to exist")
	}

	if info.KeyID != "key-info" {
		t.Errorf("Expected KeyID 'key-info', got '%s'", info.KeyID)
	}

	if info.RateLimit != 500 {
		t.Errorf("Expected RateLimit 500, got %d", info.RateLimit)
	}
}

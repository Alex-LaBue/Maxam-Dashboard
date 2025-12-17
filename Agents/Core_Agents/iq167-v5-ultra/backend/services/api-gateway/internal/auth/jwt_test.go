package auth

import (
	"testing"
	"time"

	"github.com/maxam-capital/iq167-api-gateway/internal/config"
)

func TestJWTManager_GenerateAndValidateToken(t *testing.T) {
	cfg := config.AuthConfig{
		JWTSecret:     "test-secret-key-at-least-32-chars",
		JWTAlgorithm:  "HS256",
		JWTExpiration: time.Hour,
	}

	manager := NewJWTManager(cfg)

	// Generate token
	token, err := manager.GenerateToken("user123", "test@example.com", []string{"user"}, []string{"read", "write"})
	if err != nil {
		t.Fatalf("Failed to generate token: %v", err)
	}

	if token == "" {
		t.Fatal("Generated token is empty")
	}

	// Validate token
	claims, err := manager.ValidateToken(token)
	if err != nil {
		t.Fatalf("Failed to validate token: %v", err)
	}

	if claims.UserID != "user123" {
		t.Errorf("Expected UserID 'user123', got '%s'", claims.UserID)
	}

	if claims.Email != "test@example.com" {
		t.Errorf("Expected Email 'test@example.com', got '%s'", claims.Email)
	}

	if !claims.HasRole("user") {
		t.Error("Expected claims to have 'user' role")
	}

	if !claims.HasScope("read") {
		t.Error("Expected claims to have 'read' scope")
	}
}

func TestJWTManager_ValidateToken_WithBearerPrefix(t *testing.T) {
	cfg := config.AuthConfig{
		JWTSecret:     "test-secret-key-at-least-32-chars",
		JWTAlgorithm:  "HS256",
		JWTExpiration: time.Hour,
	}

	manager := NewJWTManager(cfg)

	token, _ := manager.GenerateToken("user123", "test@example.com", []string{"user"}, []string{})

	// Validate with Bearer prefix
	claims, err := manager.ValidateToken("Bearer " + token)
	if err != nil {
		t.Fatalf("Failed to validate token with Bearer prefix: %v", err)
	}

	if claims.UserID != "user123" {
		t.Errorf("Expected UserID 'user123', got '%s'", claims.UserID)
	}
}

func TestJWTManager_ValidateToken_Invalid(t *testing.T) {
	cfg := config.AuthConfig{
		JWTSecret:     "test-secret-key-at-least-32-chars",
		JWTAlgorithm:  "HS256",
		JWTExpiration: time.Hour,
	}

	manager := NewJWTManager(cfg)

	// Test invalid token
	_, err := manager.ValidateToken("invalid-token")
	if err == nil {
		t.Error("Expected error for invalid token")
	}
}

func TestJWTManager_ValidateToken_Empty(t *testing.T) {
	cfg := config.AuthConfig{
		JWTSecret:     "test-secret-key-at-least-32-chars",
		JWTAlgorithm:  "HS256",
		JWTExpiration: time.Hour,
	}

	manager := NewJWTManager(cfg)

	// Test empty token
	_, err := manager.ValidateToken("")
	if err != ErrMissingToken {
		t.Errorf("Expected ErrMissingToken, got %v", err)
	}
}

func TestJWTManager_RefreshToken(t *testing.T) {
	cfg := config.AuthConfig{
		JWTSecret:     "test-secret-key-at-least-32-chars",
		JWTAlgorithm:  "HS256",
		JWTExpiration: time.Hour,
	}

	manager := NewJWTManager(cfg)

	// Generate original token
	originalToken, _ := manager.GenerateToken("user123", "test@example.com", []string{"user"}, []string{"read"})

	// Refresh token
	newToken, err := manager.RefreshToken(originalToken)
	if err != nil {
		t.Fatalf("Failed to refresh token: %v", err)
	}

	if newToken == "" {
		t.Fatal("Refreshed token is empty")
	}

	if newToken == originalToken {
		t.Error("Refreshed token should be different from original")
	}

	// Validate new token
	claims, err := manager.ValidateToken(newToken)
	if err != nil {
		t.Fatalf("Failed to validate refreshed token: %v", err)
	}

	if claims.UserID != "user123" {
		t.Errorf("Expected UserID 'user123', got '%s'", claims.UserID)
	}
}

func TestClaims_HasRole(t *testing.T) {
	claims := &Claims{
		Roles: []string{"admin", "user", "trader"},
	}

	if !claims.HasRole("admin") {
		t.Error("Expected HasRole('admin') to be true")
	}

	if !claims.HasRole("user") {
		t.Error("Expected HasRole('user') to be true")
	}

	if claims.HasRole("superuser") {
		t.Error("Expected HasRole('superuser') to be false")
	}
}

func TestClaims_HasAnyRole(t *testing.T) {
	claims := &Claims{
		Roles: []string{"user", "trader"},
	}

	if !claims.HasAnyRole("admin", "user") {
		t.Error("Expected HasAnyRole('admin', 'user') to be true")
	}

	if claims.HasAnyRole("admin", "superuser") {
		t.Error("Expected HasAnyRole('admin', 'superuser') to be false")
	}
}

func TestClaims_HasAllRoles(t *testing.T) {
	claims := &Claims{
		Roles: []string{"admin", "user", "trader"},
	}

	if !claims.HasAllRoles("admin", "user") {
		t.Error("Expected HasAllRoles('admin', 'user') to be true")
	}

	if claims.HasAllRoles("admin", "superuser") {
		t.Error("Expected HasAllRoles('admin', 'superuser') to be false")
	}
}

func TestClaims_IsAdmin(t *testing.T) {
	adminClaims := &Claims{Roles: []string{"admin", "user"}}
	userClaims := &Claims{Roles: []string{"user"}}

	if !adminClaims.IsAdmin() {
		t.Error("Expected admin claims IsAdmin() to be true")
	}

	if userClaims.IsAdmin() {
		t.Error("Expected user claims IsAdmin() to be false")
	}
}

func TestAPIKeyValidator(t *testing.T) {
	validator := NewAPIKeyValidator()

	// Register a key
	validator.RegisterKey("test-api-key-123", APIKeyInfo{
		KeyID:     "key1",
		UserID:    "user123",
		Scopes:    []string{"read", "write"},
		RateLimit: 1000,
		Active:    true,
	})

	// Validate valid key
	info, err := validator.ValidateAPIKey("test-api-key-123")
	if err != nil {
		t.Fatalf("Failed to validate API key: %v", err)
	}

	if info.UserID != "user123" {
		t.Errorf("Expected UserID 'user123', got '%s'", info.UserID)
	}

	// Validate invalid key
	_, err = validator.ValidateAPIKey("invalid-key")
	if err != ErrInvalidToken {
		t.Errorf("Expected ErrInvalidToken, got %v", err)
	}

	// Validate empty key
	_, err = validator.ValidateAPIKey("")
	if err != ErrMissingToken {
		t.Errorf("Expected ErrMissingToken, got %v", err)
	}
}

func TestAPIKeyValidator_RevokeKey(t *testing.T) {
	validator := NewAPIKeyValidator()

	validator.RegisterKey("test-api-key", APIKeyInfo{
		KeyID:  "key1",
		Active: true,
	})

	// Revoke the key
	validator.RevokeKey("test-api-key")

	// Try to validate revoked key
	_, err := validator.ValidateAPIKey("test-api-key")
	if err != ErrInvalidToken {
		t.Errorf("Expected ErrInvalidToken for revoked key, got %v", err)
	}
}

// Package auth provides authentication and authorization functionality.
package auth

import (
	"errors"
	"strings"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"github.com/google/uuid"
	"github.com/maxam-capital/iq167-api-gateway/internal/config"
)

var (
	ErrInvalidToken     = errors.New("invalid token")
	ErrExpiredToken     = errors.New("token has expired")
	ErrMissingToken     = errors.New("missing authorization token")
	ErrInvalidClaims    = errors.New("invalid token claims")
	ErrInvalidSignature = errors.New("invalid token signature")
)

// Claims represents the JWT claims structure.
type Claims struct {
	UserID    string   `json:"user_id"`
	Email     string   `json:"email"`
	Roles     []string `json:"roles"`
	Scopes    []string `json:"scopes"`
	TokenType string   `json:"token_type"`
	jwt.RegisteredClaims
}

// JWTManager handles JWT operations.
type JWTManager struct {
	secretKey     []byte
	algorithm     string
	expiration    time.Duration
	issuer        string
}

// NewJWTManager creates a new JWT manager.
func NewJWTManager(cfg config.AuthConfig) *JWTManager {
	return &JWTManager{
		secretKey:  []byte(cfg.JWTSecret),
		algorithm:  cfg.JWTAlgorithm,
		expiration: cfg.JWTExpiration,
		issuer:     "iq167-api-gateway",
	}
}

// GenerateToken generates a new JWT token.
func (m *JWTManager) GenerateToken(userID, email string, roles, scopes []string) (string, error) {
	now := time.Now()
	
	claims := Claims{
		UserID:    userID,
		Email:     email,
		Roles:     roles,
		Scopes:    scopes,
		TokenType: "access",
		RegisteredClaims: jwt.RegisteredClaims{
			ID:        uuid.New().String(),
			Subject:   userID,
			Issuer:    m.issuer,
			IssuedAt:  jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(m.expiration)),
			NotBefore: jwt.NewNumericDate(now),
		},
	}

	token := jwt.NewWithClaims(m.getSigningMethod(), claims)
	return token.SignedString(m.secretKey)
}

// ValidateToken validates a JWT token and returns the claims.
func (m *JWTManager) ValidateToken(tokenString string) (*Claims, error) {
	// Remove "Bearer " prefix if present
	tokenString = strings.TrimPrefix(tokenString, "Bearer ")
	tokenString = strings.TrimSpace(tokenString)

	if tokenString == "" {
		return nil, ErrMissingToken
	}

	token, err := jwt.ParseWithClaims(tokenString, &Claims{}, func(token *jwt.Token) (interface{}, error) {
		// Verify signing method
		if token.Method.Alg() != m.algorithm {
			return nil, ErrInvalidSignature
		}
		return m.secretKey, nil
	})

	if err != nil {
		if errors.Is(err, jwt.ErrTokenExpired) {
			return nil, ErrExpiredToken
		}
		return nil, ErrInvalidToken
	}

	claims, ok := token.Claims.(*Claims)
	if !ok || !token.Valid {
		return nil, ErrInvalidClaims
	}

	return claims, nil
}

// RefreshToken generates a new token from an existing valid token.
func (m *JWTManager) RefreshToken(tokenString string) (string, error) {
	claims, err := m.ValidateToken(tokenString)
	if err != nil {
		return "", err
	}

	return m.GenerateToken(claims.UserID, claims.Email, claims.Roles, claims.Scopes)
}

// getSigningMethod returns the JWT signing method based on algorithm.
func (m *JWTManager) getSigningMethod() jwt.SigningMethod {
	switch m.algorithm {
	case "HS256":
		return jwt.SigningMethodHS256
	case "HS384":
		return jwt.SigningMethodHS384
	case "HS512":
		return jwt.SigningMethodHS512
	default:
		return jwt.SigningMethodHS256
	}
}

// HasRole checks if the claims contain a specific role.
func (c *Claims) HasRole(role string) bool {
	for _, r := range c.Roles {
		if r == role {
			return true
		}
	}
	return false
}

// HasScope checks if the claims contain a specific scope.
func (c *Claims) HasScope(scope string) bool {
	for _, s := range c.Scopes {
		if s == scope {
			return true
		}
	}
	return false
}

// HasAnyRole checks if the claims contain any of the specified roles.
func (c *Claims) HasAnyRole(roles ...string) bool {
	for _, role := range roles {
		if c.HasRole(role) {
			return true
		}
	}
	return false
}

// HasAllRoles checks if the claims contain all of the specified roles.
func (c *Claims) HasAllRoles(roles ...string) bool {
	for _, role := range roles {
		if !c.HasRole(role) {
			return false
		}
	}
	return true
}

// IsAdmin checks if the user has admin role.
func (c *Claims) IsAdmin() bool {
	return c.HasRole("admin")
}

// APIKeyValidator validates API keys.
type APIKeyValidator struct {
	validKeys map[string]APIKeyInfo
}

// APIKeyInfo holds information about an API key.
type APIKeyInfo struct {
	KeyID     string
	UserID    string
	Scopes    []string
	RateLimit int
	Active    bool
}

// NewAPIKeyValidator creates a new API key validator.
func NewAPIKeyValidator() *APIKeyValidator {
	return &APIKeyValidator{
		validKeys: make(map[string]APIKeyInfo),
	}
}

// ValidateAPIKey validates an API key and returns its info.
func (v *APIKeyValidator) ValidateAPIKey(apiKey string) (*APIKeyInfo, error) {
	if apiKey == "" {
		return nil, ErrMissingToken
	}

	info, exists := v.validKeys[apiKey]
	if !exists {
		return nil, ErrInvalidToken
	}

	if !info.Active {
		return nil, ErrInvalidToken
	}

	return &info, nil
}

// RegisterKey registers a new API key.
func (v *APIKeyValidator) RegisterKey(apiKey string, info APIKeyInfo) {
	v.validKeys[apiKey] = info
}

// RevokeKey revokes an API key.
func (v *APIKeyValidator) RevokeKey(apiKey string) {
	if info, exists := v.validKeys[apiKey]; exists {
		info.Active = false
		v.validKeys[apiKey] = info
	}
}

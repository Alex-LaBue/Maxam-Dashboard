package auth

import (
	"errors"
	"strings"
	"sync"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"github.com/rs/zerolog/log"

	"github.com/maxam-capital/iq167-websocket/internal/config"
)

// Errors
var (
	ErrInvalidToken    = errors.New("invalid token")
	ErrExpiredToken    = errors.New("token expired")
	ErrMissingToken    = errors.New("missing token")
	ErrInvalidClaims   = errors.New("invalid claims")
	ErrInvalidAPIKey   = errors.New("invalid API key")
	ErrMissingAPIKey   = errors.New("missing API key")
)

// Claims represents JWT claims
type Claims struct {
	UserID    string   `json:"user_id"`
	Email     string   `json:"email,omitempty"`
	Roles     []string `json:"roles"`
	Scopes    []string `json:"scopes,omitempty"`
	TokenType string   `json:"token_type,omitempty"`
	jwt.RegisteredClaims
}

// APIKeyInfo represents API key information
type APIKeyInfo struct {
	KeyID     string
	UserID    string
	Roles     []string
	Scopes    []string
	RateLimit int
	Active    bool
	ExpiresAt time.Time
}

// AuthHandler handles authentication for WebSocket connections
type AuthHandler struct {
	jwtSecret    []byte
	jwtAlgorithm string
	apiKeys      map[string]*APIKeyInfo
	apiKeysMu    sync.RWMutex
}

// NewAuthHandler creates a new auth handler
func NewAuthHandler(cfg *config.AuthConfig) *AuthHandler {
	return &AuthHandler{
		jwtSecret:    []byte(cfg.JWTSecret),
		jwtAlgorithm: cfg.JWTAlgorithm,
		apiKeys:      make(map[string]*APIKeyInfo),
	}
}

// ValidateToken validates a JWT token and returns user info
func (h *AuthHandler) ValidateToken(tokenString string) (string, []string, error) {
	if tokenString == "" {
		return "", nil, ErrMissingToken
	}

	// Remove Bearer prefix if present
	tokenString = strings.TrimPrefix(tokenString, "Bearer ")
	tokenString = strings.TrimSpace(tokenString)

	// Parse token
	token, err := jwt.ParseWithClaims(tokenString, &Claims{}, func(token *jwt.Token) (interface{}, error) {
		// Validate signing method
		if token.Method.Alg() != h.jwtAlgorithm {
			return nil, ErrInvalidToken
		}
		return h.jwtSecret, nil
	})

	if err != nil {
		if errors.Is(err, jwt.ErrTokenExpired) {
			return "", nil, ErrExpiredToken
		}
		log.Debug().Err(err).Msg("Token parsing failed")
		return "", nil, ErrInvalidToken
	}

	// Extract claims
	claims, ok := token.Claims.(*Claims)
	if !ok || !token.Valid {
		return "", nil, ErrInvalidClaims
	}

	// Check expiration
	if claims.ExpiresAt != nil && claims.ExpiresAt.Time.Before(time.Now()) {
		return "", nil, ErrExpiredToken
	}

	return claims.UserID, claims.Roles, nil
}

// ValidateAPIKey validates an API key and returns user info
func (h *AuthHandler) ValidateAPIKey(apiKey string) (string, []string, error) {
	if apiKey == "" {
		return "", nil, ErrMissingAPIKey
	}

	h.apiKeysMu.RLock()
	info, exists := h.apiKeys[apiKey]
	h.apiKeysMu.RUnlock()

	if !exists {
		return "", nil, ErrInvalidAPIKey
	}

	if !info.Active {
		return "", nil, ErrInvalidAPIKey
	}

	// Check expiration
	if !info.ExpiresAt.IsZero() && info.ExpiresAt.Before(time.Now()) {
		return "", nil, ErrExpiredToken
	}

	return info.UserID, info.Roles, nil
}

// RegisterAPIKey registers a new API key
func (h *AuthHandler) RegisterAPIKey(key string, info *APIKeyInfo) {
	h.apiKeysMu.Lock()
	h.apiKeys[key] = info
	h.apiKeysMu.Unlock()

	log.Info().
		Str("key_id", info.KeyID).
		Str("user_id", info.UserID).
		Msg("API key registered")
}

// RevokeAPIKey revokes an API key
func (h *AuthHandler) RevokeAPIKey(key string) {
	h.apiKeysMu.Lock()
	delete(h.apiKeys, key)
	h.apiKeysMu.Unlock()

	log.Info().
		Str("key", key[:8]+"...").
		Msg("API key revoked")
}

// GetAPIKeyInfo returns API key information
func (h *AuthHandler) GetAPIKeyInfo(key string) (*APIKeyInfo, bool) {
	h.apiKeysMu.RLock()
	defer h.apiKeysMu.RUnlock()

	info, exists := h.apiKeys[key]
	return info, exists
}

// GenerateToken generates a JWT token (for testing purposes)
func (h *AuthHandler) GenerateToken(userID, email string, roles, scopes []string, expiration time.Duration) (string, error) {
	now := time.Now()
	claims := &Claims{
		UserID:    userID,
		Email:     email,
		Roles:     roles,
		Scopes:    scopes,
		TokenType: "access",
		RegisteredClaims: jwt.RegisteredClaims{
			Subject:   userID,
			IssuedAt:  jwt.NewNumericDate(now),
			NotBefore: jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(expiration)),
			Issuer:    "iq167-websocket-service",
		},
	}

	token := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	return token.SignedString(h.jwtSecret)
}

// TokenAuthMiddleware provides token authentication for HTTP endpoints
type TokenAuthMiddleware struct {
	handler      *AuthHandler
	allowAnon    bool
	anonPrefix   string
	apiKeyHeader string
}

// NewTokenAuthMiddleware creates a new token auth middleware
func NewTokenAuthMiddleware(handler *AuthHandler, cfg *config.AuthConfig) *TokenAuthMiddleware {
	return &TokenAuthMiddleware{
		handler:      handler,
		allowAnon:    cfg.AllowAnonymous,
		anonPrefix:   cfg.AnonymousPrefix,
		apiKeyHeader: cfg.APIKeyHeader,
	}
}

// ExtractCredentials extracts authentication credentials from HTTP request
type ExtractedCredentials struct {
	Token     string
	APIKey    string
	UserID    string
	Roles     []string
	IsAuthed  bool
	IsAnon    bool
	Error     error
}

// ExtractFromHeaders extracts credentials from HTTP headers
func (m *TokenAuthMiddleware) ExtractFromHeaders(authHeader, apiKeyHeader string) *ExtractedCredentials {
	creds := &ExtractedCredentials{}

	// Try JWT token first
	if authHeader != "" {
		creds.Token = authHeader
		userID, roles, err := m.handler.ValidateToken(authHeader)
		if err == nil {
			creds.UserID = userID
			creds.Roles = roles
			creds.IsAuthed = true
			return creds
		}
		creds.Error = err
	}

	// Try API key
	if apiKeyHeader != "" {
		creds.APIKey = apiKeyHeader
		userID, roles, err := m.handler.ValidateAPIKey(apiKeyHeader)
		if err == nil {
			creds.UserID = userID
			creds.Roles = roles
			creds.IsAuthed = true
			creds.Error = nil
			return creds
		}
		creds.Error = err
	}

	// Allow anonymous if configured
	if m.allowAnon {
		creds.IsAnon = true
		creds.UserID = m.anonPrefix + generateAnonymousID()
		creds.Roles = []string{"anonymous"}
		creds.Error = nil
		return creds
	}

	if creds.Error == nil {
		creds.Error = ErrMissingToken
	}
	return creds
}

// Helper to generate anonymous ID
func generateAnonymousID() string {
	return time.Now().Format("20060102150405") + randomString(6)
}

func randomString(n int) string {
	const charset = "abcdefghijklmnopqrstuvwxyz0123456789"
	b := make([]byte, n)
	for i := range b {
		b[i] = charset[time.Now().UnixNano()%int64(len(charset))]
	}
	return string(b)
}

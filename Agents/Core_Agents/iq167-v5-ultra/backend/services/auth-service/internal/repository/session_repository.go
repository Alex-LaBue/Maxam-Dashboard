// =============================================================================
// IQ-167 V5.0 ULTRA - Session Repository
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// =============================================================================

package repository

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/redis/go-redis/v9"
)

// SessionRepository handles session database operations
type SessionRepository struct {
	db    *pgxpool.Pool
	redis *redis.Client
}

// NewSessionRepository creates a new session repository
func NewSessionRepository(db *pgxpool.Pool, redis *redis.Client) *SessionRepository {
	return &SessionRepository{db: db, redis: redis}
}

// Session represents a user session
type Session struct {
	ID             uuid.UUID
	UserID         uuid.UUID
	TokenHash      string
	DeviceType     *string
	DeviceName     *string
	Browser        *string
	OS             *string
	IPAddress      *string
	Location       map[string]interface{}
	IsActive       bool
	LastActivityAt time.Time
	ExpiresAt      time.Time
	CreatedAt      time.Time
}

// Create creates a new session
func (r *SessionRepository) Create(ctx context.Context, session *Session) error {
	query := `
		INSERT INTO users.sessions (
			id, user_id, token_hash, device_type, device_name, browser, os,
			ip_address, location, is_active, last_activity_at, expires_at, created_at
		) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
	`

	locationJSON, _ := json.Marshal(session.Location)

	_, err := r.db.Exec(ctx, query,
		session.ID,
		session.UserID,
		session.TokenHash,
		session.DeviceType,
		session.DeviceName,
		session.Browser,
		session.OS,
		session.IPAddress,
		locationJSON,
		session.IsActive,
		session.LastActivityAt,
		session.ExpiresAt,
		session.CreatedAt,
	)

	if err != nil {
		return err
	}

	// Cache session in Redis for fast lookups
	return r.cacheSession(ctx, session)
}

// GetByID retrieves a session by ID
func (r *SessionRepository) GetByID(ctx context.Context, id uuid.UUID) (*Session, error) {
	// Try Redis first
	session, err := r.getCachedSession(ctx, id)
	if err == nil && session != nil {
		return session, nil
	}

	// Fall back to database
	query := `
		SELECT id, user_id, token_hash, device_type, device_name, browser, os,
			   ip_address, location, is_active, last_activity_at, expires_at, created_at
		FROM users.sessions
		WHERE id = $1
	`

	session = &Session{}
	var locationJSON []byte

	err = r.db.QueryRow(ctx, query, id).Scan(
		&session.ID,
		&session.UserID,
		&session.TokenHash,
		&session.DeviceType,
		&session.DeviceName,
		&session.Browser,
		&session.OS,
		&session.IPAddress,
		&locationJSON,
		&session.IsActive,
		&session.LastActivityAt,
		&session.ExpiresAt,
		&session.CreatedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	if locationJSON != nil {
		json.Unmarshal(locationJSON, &session.Location)
	}

	// Cache for future lookups
	r.cacheSession(ctx, session)

	return session, nil
}

// GetByTokenHash retrieves a session by token hash
func (r *SessionRepository) GetByTokenHash(ctx context.Context, tokenHash string) (*Session, error) {
	query := `
		SELECT id, user_id, token_hash, device_type, device_name, browser, os,
			   ip_address, location, is_active, last_activity_at, expires_at, created_at
		FROM users.sessions
		WHERE token_hash = $1 AND is_active = true AND expires_at > NOW()
	`

	session := &Session{}
	var locationJSON []byte

	err := r.db.QueryRow(ctx, query, tokenHash).Scan(
		&session.ID,
		&session.UserID,
		&session.TokenHash,
		&session.DeviceType,
		&session.DeviceName,
		&session.Browser,
		&session.OS,
		&session.IPAddress,
		&locationJSON,
		&session.IsActive,
		&session.LastActivityAt,
		&session.ExpiresAt,
		&session.CreatedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	if locationJSON != nil {
		json.Unmarshal(locationJSON, &session.Location)
	}

	return session, nil
}

// ListByUserID retrieves all sessions for a user
func (r *SessionRepository) ListByUserID(ctx context.Context, userID uuid.UUID) ([]*Session, error) {
	query := `
		SELECT id, user_id, token_hash, device_type, device_name, browser, os,
			   ip_address, location, is_active, last_activity_at, expires_at, created_at
		FROM users.sessions
		WHERE user_id = $1
		ORDER BY last_activity_at DESC
	`

	rows, err := r.db.Query(ctx, query, userID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var sessions []*Session
	for rows.Next() {
		session := &Session{}
		var locationJSON []byte

		err := rows.Scan(
			&session.ID,
			&session.UserID,
			&session.TokenHash,
			&session.DeviceType,
			&session.DeviceName,
			&session.Browser,
			&session.OS,
			&session.IPAddress,
			&locationJSON,
			&session.IsActive,
			&session.LastActivityAt,
			&session.ExpiresAt,
			&session.CreatedAt,
		)
		if err != nil {
			return nil, err
		}

		if locationJSON != nil {
			json.Unmarshal(locationJSON, &session.Location)
		}

		sessions = append(sessions, session)
	}

	return sessions, nil
}

// UpdateLastActivity updates the last activity timestamp
func (r *SessionRepository) UpdateLastActivity(ctx context.Context, id uuid.UUID) error {
	query := `UPDATE users.sessions SET last_activity_at = NOW() WHERE id = $1`
	_, err := r.db.Exec(ctx, query, id)
	return err
}

// Revoke revokes a session
func (r *SessionRepository) Revoke(ctx context.Context, id uuid.UUID) error {
	query := `UPDATE users.sessions SET is_active = false WHERE id = $1`
	_, err := r.db.Exec(ctx, query, id)
	if err != nil {
		return err
	}

	// Remove from cache
	return r.removeCachedSession(ctx, id)
}

// RevokeAllForUser revokes all sessions for a user
func (r *SessionRepository) RevokeAllForUser(ctx context.Context, userID uuid.UUID) error {
	// Get all session IDs first
	sessions, err := r.ListByUserID(ctx, userID)
	if err != nil {
		return err
	}

	query := `UPDATE users.sessions SET is_active = false WHERE user_id = $1`
	_, err = r.db.Exec(ctx, query, userID)
	if err != nil {
		return err
	}

	// Remove all from cache
	for _, session := range sessions {
		r.removeCachedSession(ctx, session.ID)
	}

	return nil
}

// RevokeAllExcept revokes all sessions for a user except the specified one
func (r *SessionRepository) RevokeAllExcept(ctx context.Context, userID, exceptID uuid.UUID) error {
	query := `UPDATE users.sessions SET is_active = false WHERE user_id = $1 AND id != $2`
	_, err := r.db.Exec(ctx, query, userID, exceptID)
	return err
}

// DeleteExpired deletes expired sessions
func (r *SessionRepository) DeleteExpired(ctx context.Context) (int64, error) {
	query := `DELETE FROM users.sessions WHERE expires_at < NOW() OR (is_active = false AND created_at < NOW() - INTERVAL '30 days')`
	result, err := r.db.Exec(ctx, query)
	if err != nil {
		return 0, err
	}
	return result.RowsAffected(), nil
}

// CountActiveByUserID counts active sessions for a user
func (r *SessionRepository) CountActiveByUserID(ctx context.Context, userID uuid.UUID) (int, error) {
	query := `SELECT COUNT(*) FROM users.sessions WHERE user_id = $1 AND is_active = true AND expires_at > NOW()`
	var count int
	err := r.db.QueryRow(ctx, query, userID).Scan(&count)
	return count, err
}

// Redis caching helpers

func (r *SessionRepository) cacheSession(ctx context.Context, session *Session) error {
	key := fmt.Sprintf("session:%s", session.ID)
	data, err := json.Marshal(session)
	if err != nil {
		return err
	}

	ttl := time.Until(session.ExpiresAt)
	if ttl <= 0 {
		return nil
	}

	return r.redis.Set(ctx, key, data, ttl).Err()
}

func (r *SessionRepository) getCachedSession(ctx context.Context, id uuid.UUID) (*Session, error) {
	key := fmt.Sprintf("session:%s", id)
	data, err := r.redis.Get(ctx, key).Bytes()
	if err != nil {
		return nil, err
	}

	var session Session
	if err := json.Unmarshal(data, &session); err != nil {
		return nil, err
	}

	return &session, nil
}

func (r *SessionRepository) removeCachedSession(ctx context.Context, id uuid.UUID) error {
	key := fmt.Sprintf("session:%s", id)
	return r.redis.Del(ctx, key).Err()
}

// =============================================================================
// REFRESH TOKEN REPOSITORY
// =============================================================================

// RefreshTokenRepository handles refresh token database operations
type RefreshTokenRepository struct {
	db    *pgxpool.Pool
	redis *redis.Client
}

// NewRefreshTokenRepository creates a new refresh token repository
func NewRefreshTokenRepository(db *pgxpool.Pool, redis *redis.Client) *RefreshTokenRepository {
	return &RefreshTokenRepository{db: db, redis: redis}
}

// RefreshToken represents a refresh token
type RefreshToken struct {
	ID         uuid.UUID
	UserID     uuid.UUID
	TokenHash  string
	DeviceInfo map[string]interface{}
	IPAddress  *string
	UserAgent  *string
	ExpiresAt  time.Time
	RevokedAt  *time.Time
	CreatedAt  time.Time
}

// Create creates a new refresh token
func (r *RefreshTokenRepository) Create(ctx context.Context, token *RefreshToken) error {
	query := `
		INSERT INTO auth.refresh_tokens (
			id, user_id, token_hash, device_info, ip_address, user_agent, expires_at, created_at
		) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
	`

	deviceInfoJSON, _ := json.Marshal(token.DeviceInfo)

	_, err := r.db.Exec(ctx, query,
		token.ID,
		token.UserID,
		token.TokenHash,
		deviceInfoJSON,
		token.IPAddress,
		token.UserAgent,
		token.ExpiresAt,
		token.CreatedAt,
	)

	if err != nil {
		return err
	}

	// Add to blacklist check set in Redis
	return r.markAsValid(ctx, token.TokenHash, token.ExpiresAt)
}

// GetByTokenHash retrieves a refresh token by token hash
func (r *RefreshTokenRepository) GetByTokenHash(ctx context.Context, tokenHash string) (*RefreshToken, error) {
	// Check if revoked in Redis first
	isRevoked, _ := r.isRevoked(ctx, tokenHash)
	if isRevoked {
		return nil, ErrNotFound
	}

	query := `
		SELECT id, user_id, token_hash, device_info, ip_address, user_agent, expires_at, revoked_at, created_at
		FROM auth.refresh_tokens
		WHERE token_hash = $1 AND revoked_at IS NULL AND expires_at > NOW()
	`

	token := &RefreshToken{}
	var deviceInfoJSON []byte

	err := r.db.QueryRow(ctx, query, tokenHash).Scan(
		&token.ID,
		&token.UserID,
		&token.TokenHash,
		&deviceInfoJSON,
		&token.IPAddress,
		&token.UserAgent,
		&token.ExpiresAt,
		&token.RevokedAt,
		&token.CreatedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	if deviceInfoJSON != nil {
		json.Unmarshal(deviceInfoJSON, &token.DeviceInfo)
	}

	return token, nil
}

// Revoke revokes a refresh token
func (r *RefreshTokenRepository) Revoke(ctx context.Context, tokenHash string) error {
	query := `UPDATE auth.refresh_tokens SET revoked_at = NOW() WHERE token_hash = $1`
	_, err := r.db.Exec(ctx, query, tokenHash)
	if err != nil {
		return err
	}

	// Add to revoked set in Redis
	return r.markAsRevoked(ctx, tokenHash)
}

// RevokeAllForUser revokes all refresh tokens for a user
func (r *RefreshTokenRepository) RevokeAllForUser(ctx context.Context, userID uuid.UUID) error {
	// Get all tokens first for Redis cleanup
	query := `SELECT token_hash FROM auth.refresh_tokens WHERE user_id = $1 AND revoked_at IS NULL`
	rows, err := r.db.Query(ctx, query, userID)
	if err != nil {
		return err
	}

	var tokenHashes []string
	for rows.Next() {
		var hash string
		if err := rows.Scan(&hash); err != nil {
			rows.Close()
			return err
		}
		tokenHashes = append(tokenHashes, hash)
	}
	rows.Close()

	// Revoke in database
	updateQuery := `UPDATE auth.refresh_tokens SET revoked_at = NOW() WHERE user_id = $1 AND revoked_at IS NULL`
	_, err = r.db.Exec(ctx, updateQuery, userID)
	if err != nil {
		return err
	}

	// Mark all as revoked in Redis
	for _, hash := range tokenHashes {
		r.markAsRevoked(ctx, hash)
	}

	return nil
}

// DeleteExpired deletes expired refresh tokens
func (r *RefreshTokenRepository) DeleteExpired(ctx context.Context) (int64, error) {
	query := `DELETE FROM auth.refresh_tokens WHERE expires_at < NOW() - INTERVAL '7 days'`
	result, err := r.db.Exec(ctx, query)
	if err != nil {
		return 0, err
	}
	return result.RowsAffected(), nil
}

// Redis helpers for fast revocation checks

func (r *RefreshTokenRepository) markAsValid(ctx context.Context, tokenHash string, expiresAt time.Time) error {
	key := fmt.Sprintf("refresh_token:%s", tokenHash)
	ttl := time.Until(expiresAt)
	if ttl <= 0 {
		return nil
	}
	return r.redis.Set(ctx, key, "valid", ttl).Err()
}

func (r *RefreshTokenRepository) markAsRevoked(ctx context.Context, tokenHash string) error {
	key := fmt.Sprintf("refresh_token:%s", tokenHash)
	// Keep revoked status for 7 days
	return r.redis.Set(ctx, key, "revoked", 7*24*time.Hour).Err()
}

func (r *RefreshTokenRepository) isRevoked(ctx context.Context, tokenHash string) (bool, error) {
	key := fmt.Sprintf("refresh_token:%s", tokenHash)
	val, err := r.redis.Get(ctx, key).Result()
	if err == redis.Nil {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	return val == "revoked", nil
}

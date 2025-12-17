// =============================================================================
// IQ-167 V5.0 ULTRA - API Key & Audit Repositories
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
)

// =============================================================================
// API KEY REPOSITORY
// =============================================================================

// APIKeyRepository handles API key database operations
type APIKeyRepository struct {
	db *pgxpool.Pool
}

// NewAPIKeyRepository creates a new API key repository
func NewAPIKeyRepository(db *pgxpool.Pool) *APIKeyRepository {
	return &APIKeyRepository{db: db}
}

// APIKey represents an API key
type APIKey struct {
	ID               uuid.UUID
	UserID           uuid.UUID
	Name             string
	KeyHash          string
	KeyPrefix        string
	Permissions      []string
	RateLimitPerMin  int
	RateLimitPerHour int
	IsActive         bool
	LastUsedAt       *time.Time
	ExpiresAt        *time.Time
	CreatedAt        time.Time
	UpdatedAt        time.Time
}

// Create creates a new API key
func (r *APIKeyRepository) Create(ctx context.Context, key *APIKey) error {
	query := `
		INSERT INTO auth.api_keys (
			id, user_id, name, key_hash, key_prefix, permissions,
			rate_limit_per_minute, rate_limit_per_hour, is_active, expires_at, created_at, updated_at
		) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
	`

	permissionsJSON, _ := json.Marshal(key.Permissions)

	_, err := r.db.Exec(ctx, query,
		key.ID,
		key.UserID,
		key.Name,
		key.KeyHash,
		key.KeyPrefix,
		permissionsJSON,
		key.RateLimitPerMin,
		key.RateLimitPerHour,
		key.IsActive,
		key.ExpiresAt,
		key.CreatedAt,
		key.UpdatedAt,
	)

	return err
}

// GetByID retrieves an API key by ID
func (r *APIKeyRepository) GetByID(ctx context.Context, id uuid.UUID) (*APIKey, error) {
	query := `
		SELECT id, user_id, name, key_hash, key_prefix, permissions,
			   rate_limit_per_minute, rate_limit_per_hour, is_active,
			   last_used_at, expires_at, created_at, updated_at
		FROM auth.api_keys
		WHERE id = $1
	`

	key := &APIKey{}
	var permissionsJSON []byte

	err := r.db.QueryRow(ctx, query, id).Scan(
		&key.ID,
		&key.UserID,
		&key.Name,
		&key.KeyHash,
		&key.KeyPrefix,
		&permissionsJSON,
		&key.RateLimitPerMin,
		&key.RateLimitPerHour,
		&key.IsActive,
		&key.LastUsedAt,
		&key.ExpiresAt,
		&key.CreatedAt,
		&key.UpdatedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	if permissionsJSON != nil {
		json.Unmarshal(permissionsJSON, &key.Permissions)
	}

	return key, nil
}

// GetByKeyHash retrieves an API key by key hash
func (r *APIKeyRepository) GetByKeyHash(ctx context.Context, keyHash string) (*APIKey, error) {
	query := `
		SELECT id, user_id, name, key_hash, key_prefix, permissions,
			   rate_limit_per_minute, rate_limit_per_hour, is_active,
			   last_used_at, expires_at, created_at, updated_at
		FROM auth.api_keys
		WHERE key_hash = $1 AND is_active = true AND (expires_at IS NULL OR expires_at > NOW())
	`

	key := &APIKey{}
	var permissionsJSON []byte

	err := r.db.QueryRow(ctx, query, keyHash).Scan(
		&key.ID,
		&key.UserID,
		&key.Name,
		&key.KeyHash,
		&key.KeyPrefix,
		&permissionsJSON,
		&key.RateLimitPerMin,
		&key.RateLimitPerHour,
		&key.IsActive,
		&key.LastUsedAt,
		&key.ExpiresAt,
		&key.CreatedAt,
		&key.UpdatedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	if permissionsJSON != nil {
		json.Unmarshal(permissionsJSON, &key.Permissions)
	}

	return key, nil
}

// ListByUserID retrieves all API keys for a user
func (r *APIKeyRepository) ListByUserID(ctx context.Context, userID uuid.UUID) ([]*APIKey, error) {
	query := `
		SELECT id, user_id, name, key_hash, key_prefix, permissions,
			   rate_limit_per_minute, rate_limit_per_hour, is_active,
			   last_used_at, expires_at, created_at, updated_at
		FROM auth.api_keys
		WHERE user_id = $1
		ORDER BY created_at DESC
	`

	rows, err := r.db.Query(ctx, query, userID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var keys []*APIKey
	for rows.Next() {
		key := &APIKey{}
		var permissionsJSON []byte

		err := rows.Scan(
			&key.ID,
			&key.UserID,
			&key.Name,
			&key.KeyHash,
			&key.KeyPrefix,
			&permissionsJSON,
			&key.RateLimitPerMin,
			&key.RateLimitPerHour,
			&key.IsActive,
			&key.LastUsedAt,
			&key.ExpiresAt,
			&key.CreatedAt,
			&key.UpdatedAt,
		)
		if err != nil {
			return nil, err
		}

		if permissionsJSON != nil {
			json.Unmarshal(permissionsJSON, &key.Permissions)
		}

		keys = append(keys, key)
	}

	return keys, nil
}

// Update updates an API key
func (r *APIKeyRepository) Update(ctx context.Context, key *APIKey) error {
	query := `
		UPDATE auth.api_keys SET
			name = $2,
			permissions = $3,
			rate_limit_per_minute = $4,
			rate_limit_per_hour = $5,
			is_active = $6,
			updated_at = $7
		WHERE id = $1
	`

	permissionsJSON, _ := json.Marshal(key.Permissions)

	result, err := r.db.Exec(ctx, query,
		key.ID,
		key.Name,
		permissionsJSON,
		key.RateLimitPerMin,
		key.RateLimitPerHour,
		key.IsActive,
		key.UpdatedAt,
	)

	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// UpdateLastUsed updates the last used timestamp
func (r *APIKeyRepository) UpdateLastUsed(ctx context.Context, id uuid.UUID) error {
	query := `UPDATE auth.api_keys SET last_used_at = NOW() WHERE id = $1`
	_, err := r.db.Exec(ctx, query, id)
	return err
}

// Revoke revokes an API key
func (r *APIKeyRepository) Revoke(ctx context.Context, id uuid.UUID) error {
	query := `UPDATE auth.api_keys SET is_active = false, updated_at = NOW() WHERE id = $1`
	result, err := r.db.Exec(ctx, query, id)
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// Delete deletes an API key
func (r *APIKeyRepository) Delete(ctx context.Context, id uuid.UUID) error {
	query := `DELETE FROM auth.api_keys WHERE id = $1`
	result, err := r.db.Exec(ctx, query, id)
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// CountByUserID counts API keys for a user
func (r *APIKeyRepository) CountByUserID(ctx context.Context, userID uuid.UUID) (int, error) {
	query := `SELECT COUNT(*) FROM auth.api_keys WHERE user_id = $1 AND is_active = true`
	var count int
	err := r.db.QueryRow(ctx, query, userID).Scan(&count)
	return count, err
}

// =============================================================================
// AUDIT REPOSITORY
// =============================================================================

// AuditRepository handles audit log database operations
type AuditRepository struct {
	db *pgxpool.Pool
}

// NewAuditRepository creates a new audit repository
func NewAuditRepository(db *pgxpool.Pool) *AuditRepository {
	return &AuditRepository{db: db}
}

// AuditLog represents an audit log entry
type AuditLog struct {
	ID           uuid.UUID
	UserID       *uuid.UUID
	SessionID    *uuid.UUID
	Action       string
	ResourceType string
	ResourceID   *uuid.UUID
	OldValues    map[string]interface{}
	NewValues    map[string]interface{}
	IPAddress    *string
	UserAgent    *string
	RequestID    *string
	Success      bool
	ErrorMessage *string
	CreatedAt    time.Time
}

// Create creates a new audit log entry
func (r *AuditRepository) Create(ctx context.Context, log *AuditLog) error {
	query := `
		INSERT INTO audit.logs (
			id, user_id, session_id, action, resource_type, resource_id,
			old_values, new_values, ip_address, user_agent, request_id,
			success, error_message, created_at
		) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
	`

	oldValuesJSON, _ := json.Marshal(log.OldValues)
	newValuesJSON, _ := json.Marshal(log.NewValues)

	_, err := r.db.Exec(ctx, query,
		log.ID,
		log.UserID,
		log.SessionID,
		log.Action,
		log.ResourceType,
		log.ResourceID,
		oldValuesJSON,
		newValuesJSON,
		log.IPAddress,
		log.UserAgent,
		log.RequestID,
		log.Success,
		log.ErrorMessage,
		log.CreatedAt,
	)

	return err
}

// List retrieves audit logs with filters
func (r *AuditRepository) List(ctx context.Context, filter AuditFilter) ([]*AuditLog, int64, error) {
	query := `
		SELECT id, user_id, session_id, action, resource_type, resource_id,
			   old_values, new_values, ip_address, user_agent, request_id,
			   success, error_message, created_at
		FROM audit.logs
		WHERE 1=1
	`

	countQuery := `SELECT COUNT(*) FROM audit.logs WHERE 1=1`

	args := make([]interface{}, 0)
	argCount := 1

	// Add filters
	if filter.UserID != "" {
		query += fmt.Sprintf(" AND user_id = $%d", argCount)
		countQuery += fmt.Sprintf(" AND user_id = $%d", argCount)
		args = append(args, filter.UserID)
		argCount++
	}

	if filter.Action != "" {
		query += fmt.Sprintf(" AND action = $%d", argCount)
		countQuery += fmt.Sprintf(" AND action = $%d", argCount)
		args = append(args, filter.Action)
		argCount++
	}

	if filter.ResourceType != "" {
		query += fmt.Sprintf(" AND resource_type = $%d", argCount)
		countQuery += fmt.Sprintf(" AND resource_type = $%d", argCount)
		args = append(args, filter.ResourceType)
		argCount++
	}

	if filter.Success != nil {
		query += fmt.Sprintf(" AND success = $%d", argCount)
		countQuery += fmt.Sprintf(" AND success = $%d", argCount)
		args = append(args, *filter.Success)
		argCount++
	}

	if filter.FromDate != "" {
		query += fmt.Sprintf(" AND created_at >= $%d", argCount)
		countQuery += fmt.Sprintf(" AND created_at >= $%d", argCount)
		args = append(args, filter.FromDate)
		argCount++
	}

	if filter.ToDate != "" {
		query += fmt.Sprintf(" AND created_at <= $%d", argCount)
		countQuery += fmt.Sprintf(" AND created_at <= $%d", argCount)
		args = append(args, filter.ToDate)
		argCount++
	}

	// Get total count
	var total int64
	err := r.db.QueryRow(ctx, countQuery, args...).Scan(&total)
	if err != nil {
		return nil, 0, err
	}

	// Add sorting and pagination
	query += " ORDER BY created_at DESC"
	query += fmt.Sprintf(" LIMIT $%d OFFSET $%d", argCount, argCount+1)
	args = append(args, filter.PageSize, filter.GetOffset())

	// Execute query
	rows, err := r.db.Query(ctx, query, args...)
	if err != nil {
		return nil, 0, err
	}
	defer rows.Close()

	var logs []*AuditLog
	for rows.Next() {
		log := &AuditLog{}
		var oldValuesJSON, newValuesJSON []byte

		err := rows.Scan(
			&log.ID,
			&log.UserID,
			&log.SessionID,
			&log.Action,
			&log.ResourceType,
			&log.ResourceID,
			&oldValuesJSON,
			&newValuesJSON,
			&log.IPAddress,
			&log.UserAgent,
			&log.RequestID,
			&log.Success,
			&log.ErrorMessage,
			&log.CreatedAt,
		)
		if err != nil {
			return nil, 0, err
		}

		if oldValuesJSON != nil {
			json.Unmarshal(oldValuesJSON, &log.OldValues)
		}
		if newValuesJSON != nil {
			json.Unmarshal(newValuesJSON, &log.NewValues)
		}

		logs = append(logs, log)
	}

	return logs, total, nil
}

// AuditFilter for listing audit logs
type AuditFilter struct {
	Page         int
	PageSize     int
	UserID       string
	Action       string
	ResourceType string
	Success      *bool
	FromDate     string
	ToDate       string
}

func (f *AuditFilter) GetOffset() int {
	return (f.Page - 1) * f.PageSize
}

// LogAction is a helper to quickly log an action
func (r *AuditRepository) LogAction(ctx context.Context, userID *uuid.UUID, action, resourceType string, resourceID *uuid.UUID, success bool, errMsg *string, ipAddress, userAgent, requestID *string) error {
	log := &AuditLog{
		ID:           uuid.New(),
		UserID:       userID,
		Action:       action,
		ResourceType: resourceType,
		ResourceID:   resourceID,
		Success:      success,
		ErrorMessage: errMsg,
		IPAddress:    ipAddress,
		UserAgent:    userAgent,
		RequestID:    requestID,
		CreatedAt:    time.Now(),
	}

	return r.Create(ctx, log)
}

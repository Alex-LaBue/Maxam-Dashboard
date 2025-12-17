// =============================================================================
// IQ-167 V5.0 ULTRA - MFA Repository
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// =============================================================================

package repository

import (
	"context"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/lib/pq"
)

// MFARepository handles MFA configuration database operations
type MFARepository struct {
	db *pgxpool.Pool
}

// NewMFARepository creates a new MFA repository
func NewMFARepository(db *pgxpool.Pool) *MFARepository {
	return &MFARepository{db: db}
}

// MFAConfig represents MFA configuration for a user
type MFAConfig struct {
	ID              uuid.UUID
	UserID          uuid.UUID
	MFAType         string
	SecretEncrypted *string
	PhoneNumber     *string
	BackupCodesHash []string
	IsEnabled       bool
	VerifiedAt      *time.Time
	CreatedAt       time.Time
	UpdatedAt       time.Time
}

// Create creates a new MFA configuration
func (r *MFARepository) Create(ctx context.Context, config *MFAConfig) error {
	query := `
		INSERT INTO auth.mfa_configs (
			id, user_id, mfa_type, secret_encrypted, phone_number,
			backup_codes_hash, is_enabled, verified_at, created_at, updated_at
		) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
	`

	_, err := r.db.Exec(ctx, query,
		config.ID,
		config.UserID,
		config.MFAType,
		config.SecretEncrypted,
		config.PhoneNumber,
		pq.Array(config.BackupCodesHash),
		config.IsEnabled,
		config.VerifiedAt,
		config.CreatedAt,
		config.UpdatedAt,
	)

	return err
}

// GetByUserID retrieves MFA configuration for a user
func (r *MFARepository) GetByUserID(ctx context.Context, userID uuid.UUID) (*MFAConfig, error) {
	query := `
		SELECT id, user_id, mfa_type, secret_encrypted, phone_number,
			   backup_codes_hash, is_enabled, verified_at, created_at, updated_at
		FROM auth.mfa_configs
		WHERE user_id = $1
	`

	config := &MFAConfig{}
	err := r.db.QueryRow(ctx, query, userID).Scan(
		&config.ID,
		&config.UserID,
		&config.MFAType,
		&config.SecretEncrypted,
		&config.PhoneNumber,
		pq.Array(&config.BackupCodesHash),
		&config.IsEnabled,
		&config.VerifiedAt,
		&config.CreatedAt,
		&config.UpdatedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	return config, nil
}

// Update updates an MFA configuration
func (r *MFARepository) Update(ctx context.Context, config *MFAConfig) error {
	query := `
		UPDATE auth.mfa_configs SET
			mfa_type = $2,
			secret_encrypted = $3,
			phone_number = $4,
			backup_codes_hash = $5,
			is_enabled = $6,
			verified_at = $7,
			updated_at = $8
		WHERE id = $1
	`

	result, err := r.db.Exec(ctx, query,
		config.ID,
		config.MFAType,
		config.SecretEncrypted,
		config.PhoneNumber,
		pq.Array(config.BackupCodesHash),
		config.IsEnabled,
		config.VerifiedAt,
		config.UpdatedAt,
	)

	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// UpdateBackupCodes updates only the backup codes
func (r *MFARepository) UpdateBackupCodes(ctx context.Context, userID uuid.UUID, codesHash []string) error {
	query := `
		UPDATE auth.mfa_configs SET
			backup_codes_hash = $2,
			updated_at = NOW()
		WHERE user_id = $1
	`

	result, err := r.db.Exec(ctx, query, userID, pq.Array(codesHash))
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// Enable enables MFA for a user
func (r *MFARepository) Enable(ctx context.Context, userID uuid.UUID) error {
	query := `
		UPDATE auth.mfa_configs SET
			is_enabled = true,
			verified_at = NOW(),
			updated_at = NOW()
		WHERE user_id = $1
	`

	result, err := r.db.Exec(ctx, query, userID)
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	// Also update user's mfa_enabled flag
	userQuery := `UPDATE users.users SET mfa_enabled = true, updated_at = NOW() WHERE id = $1`
	_, err = r.db.Exec(ctx, userQuery, userID)

	return err
}

// Disable disables MFA for a user
func (r *MFARepository) Disable(ctx context.Context, userID uuid.UUID) error {
	query := `
		UPDATE auth.mfa_configs SET
			is_enabled = false,
			updated_at = NOW()
		WHERE user_id = $1
	`

	result, err := r.db.Exec(ctx, query, userID)
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	// Also update user's mfa_enabled flag
	userQuery := `UPDATE users.users SET mfa_enabled = false, updated_at = NOW() WHERE id = $1`
	_, err = r.db.Exec(ctx, userQuery, userID)

	return err
}

// Delete deletes MFA configuration for a user
func (r *MFARepository) Delete(ctx context.Context, userID uuid.UUID) error {
	query := `DELETE FROM auth.mfa_configs WHERE user_id = $1`
	result, err := r.db.Exec(ctx, query, userID)
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// Exists checks if MFA configuration exists for a user
func (r *MFARepository) Exists(ctx context.Context, userID uuid.UUID) (bool, error) {
	query := `SELECT EXISTS(SELECT 1 FROM auth.mfa_configs WHERE user_id = $1)`
	var exists bool
	err := r.db.QueryRow(ctx, query, userID).Scan(&exists)
	return exists, err
}

// IsEnabled checks if MFA is enabled for a user
func (r *MFARepository) IsEnabled(ctx context.Context, userID uuid.UUID) (bool, error) {
	query := `SELECT is_enabled FROM auth.mfa_configs WHERE user_id = $1`
	var enabled bool
	err := r.db.QueryRow(ctx, query, userID).Scan(&enabled)
	if err == pgx.ErrNoRows {
		return false, nil
	}
	return enabled, err
}

// GetBackupCodesCount returns the number of remaining backup codes
func (r *MFARepository) GetBackupCodesCount(ctx context.Context, userID uuid.UUID) (int, error) {
	query := `SELECT COALESCE(array_length(backup_codes_hash, 1), 0) FROM auth.mfa_configs WHERE user_id = $1`
	var count int
	err := r.db.QueryRow(ctx, query, userID).Scan(&count)
	if err == pgx.ErrNoRows {
		return 0, nil
	}
	return count, err
}

// =============================================================================
// LOGIN ATTEMPT REPOSITORY
// =============================================================================

// LoginAttemptRepository handles login attempt tracking
type LoginAttemptRepository struct {
	db *pgxpool.Pool
}

// NewLoginAttemptRepository creates a new login attempt repository
func NewLoginAttemptRepository(db *pgxpool.Pool) *LoginAttemptRepository {
	return &LoginAttemptRepository{db: db}
}

// LoginAttempt represents a login attempt
type LoginAttempt struct {
	ID            uuid.UUID
	UserID        *uuid.UUID
	Email         *string
	IPAddress     string
	UserAgent     *string
	Success       bool
	FailureReason *string
	MFAUsed       bool
	CreatedAt     time.Time
}

// Create creates a new login attempt record
func (r *LoginAttemptRepository) Create(ctx context.Context, attempt *LoginAttempt) error {
	query := `
		INSERT INTO auth.login_attempts (
			id, user_id, email, ip_address, user_agent, success, failure_reason, mfa_used, created_at
		) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
	`

	_, err := r.db.Exec(ctx, query,
		attempt.ID,
		attempt.UserID,
		attempt.Email,
		attempt.IPAddress,
		attempt.UserAgent,
		attempt.Success,
		attempt.FailureReason,
		attempt.MFAUsed,
		attempt.CreatedAt,
	)

	return err
}

// CountRecentFailures counts recent failed login attempts for an IP or email
func (r *LoginAttemptRepository) CountRecentFailures(ctx context.Context, identifier string, identifierType string, duration time.Duration) (int, error) {
	var query string
	if identifierType == "ip" {
		query = `SELECT COUNT(*) FROM auth.login_attempts WHERE ip_address = $1 AND success = false AND created_at > $2`
	} else {
		query = `SELECT COUNT(*) FROM auth.login_attempts WHERE email = $1 AND success = false AND created_at > $2`
	}

	since := time.Now().Add(-duration)
	var count int
	err := r.db.QueryRow(ctx, query, identifier, since).Scan(&count)
	return count, err
}

// GetRecentByUserID retrieves recent login attempts for a user
func (r *LoginAttemptRepository) GetRecentByUserID(ctx context.Context, userID uuid.UUID, limit int) ([]*LoginAttempt, error) {
	query := `
		SELECT id, user_id, email, ip_address, user_agent, success, failure_reason, mfa_used, created_at
		FROM auth.login_attempts
		WHERE user_id = $1
		ORDER BY created_at DESC
		LIMIT $2
	`

	rows, err := r.db.Query(ctx, query, userID, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var attempts []*LoginAttempt
	for rows.Next() {
		attempt := &LoginAttempt{}
		err := rows.Scan(
			&attempt.ID,
			&attempt.UserID,
			&attempt.Email,
			&attempt.IPAddress,
			&attempt.UserAgent,
			&attempt.Success,
			&attempt.FailureReason,
			&attempt.MFAUsed,
			&attempt.CreatedAt,
		)
		if err != nil {
			return nil, err
		}
		attempts = append(attempts, attempt)
	}

	return attempts, nil
}

// DeleteOldAttempts deletes login attempts older than the specified duration
func (r *LoginAttemptRepository) DeleteOldAttempts(ctx context.Context, olderThan time.Duration) (int64, error) {
	query := `DELETE FROM auth.login_attempts WHERE created_at < $1`
	result, err := r.db.Exec(ctx, query, time.Now().Add(-olderThan))
	if err != nil {
		return 0, err
	}
	return result.RowsAffected(), nil
}

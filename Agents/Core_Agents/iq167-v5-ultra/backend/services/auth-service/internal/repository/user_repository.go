// =============================================================================
// IQ-167 V5.0 ULTRA - Auth Service Repository
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// Database connection and repositories
// =============================================================================

package repository

import (
	"context"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/config"
	"github.com/redis/go-redis/v9"
)

// NewPostgresDB creates a new PostgreSQL connection pool
func NewPostgresDB(cfg config.DBConfig) (*pgxpool.Pool, error) {
	poolConfig, err := pgxpool.ParseConfig(cfg.ConnectionString())
	if err != nil {
		return nil, fmt.Errorf("failed to parse connection string: %w", err)
	}

	poolConfig.MaxConns = int32(cfg.MaxOpenConns)
	poolConfig.MinConns = int32(cfg.MaxIdleConns)
	poolConfig.MaxConnLifetime = cfg.ConnMaxLifetime
	poolConfig.MaxConnIdleTime = cfg.ConnMaxIdleTime

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	pool, err := pgxpool.NewWithConfig(ctx, poolConfig)
	if err != nil {
		return nil, fmt.Errorf("failed to create connection pool: %w", err)
	}

	// Test connection
	if err := pool.Ping(ctx); err != nil {
		return nil, fmt.Errorf("failed to ping database: %w", err)
	}

	return pool, nil
}

// NewRedisClient creates a new Redis client
func NewRedisClient(cfg config.RedisConfig) (*redis.Client, error) {
	client := redis.NewClient(&redis.Options{
		Addr:     cfg.Address(),
		Password: cfg.Password,
		DB:       cfg.DB,
	})

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	if err := client.Ping(ctx).Err(); err != nil {
		return nil, fmt.Errorf("failed to connect to Redis: %w", err)
	}

	return client, nil
}

// =============================================================================
// USER REPOSITORY
// =============================================================================

// UserRepository handles user database operations
type UserRepository struct {
	db *pgxpool.Pool
}

// NewUserRepository creates a new user repository
func NewUserRepository(db *pgxpool.Pool) *UserRepository {
	return &UserRepository{db: db}
}

// Create creates a new user
func (r *UserRepository) Create(ctx context.Context, user *User) error {
	query := `
		INSERT INTO users.users (
			id, email, password_hash, first_name, last_name, phone,
			role, status, email_verified, mfa_enabled, preferences, metadata,
			created_at, updated_at
		) VALUES (
			$1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14
		)
	`

	_, err := r.db.Exec(ctx, query,
		user.ID,
		user.Email,
		user.PasswordHash,
		user.FirstName,
		user.LastName,
		user.Phone,
		user.Role,
		user.Status,
		user.EmailVerified,
		user.MFAEnabled,
		user.Preferences,
		user.Metadata,
		user.CreatedAt,
		user.UpdatedAt,
	)

	return err
}

// GetByID retrieves a user by ID
func (r *UserRepository) GetByID(ctx context.Context, id string) (*User, error) {
	query := `
		SELECT 
			id, email, password_hash, first_name, last_name, phone,
			role, status, email_verified, email_verified_at, mfa_enabled,
			failed_login_attempts, locked_until, last_login_at, last_login_ip,
			password_changed_at, preferences, metadata, created_at, updated_at, deleted_at
		FROM users.users
		WHERE id = $1 AND deleted_at IS NULL
	`

	var user User
	err := r.db.QueryRow(ctx, query, id).Scan(
		&user.ID,
		&user.Email,
		&user.PasswordHash,
		&user.FirstName,
		&user.LastName,
		&user.Phone,
		&user.Role,
		&user.Status,
		&user.EmailVerified,
		&user.EmailVerifiedAt,
		&user.MFAEnabled,
		&user.FailedLoginAttempts,
		&user.LockedUntil,
		&user.LastLoginAt,
		&user.LastLoginIP,
		&user.PasswordChangedAt,
		&user.Preferences,
		&user.Metadata,
		&user.CreatedAt,
		&user.UpdatedAt,
		&user.DeletedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	return &user, nil
}

// GetByEmail retrieves a user by email
func (r *UserRepository) GetByEmail(ctx context.Context, email string) (*User, error) {
	query := `
		SELECT 
			id, email, password_hash, first_name, last_name, phone,
			role, status, email_verified, email_verified_at, mfa_enabled,
			failed_login_attempts, locked_until, last_login_at, last_login_ip,
			password_changed_at, preferences, metadata, created_at, updated_at, deleted_at
		FROM users.users
		WHERE email = $1 AND deleted_at IS NULL
	`

	var user User
	err := r.db.QueryRow(ctx, query, email).Scan(
		&user.ID,
		&user.Email,
		&user.PasswordHash,
		&user.FirstName,
		&user.LastName,
		&user.Phone,
		&user.Role,
		&user.Status,
		&user.EmailVerified,
		&user.EmailVerifiedAt,
		&user.MFAEnabled,
		&user.FailedLoginAttempts,
		&user.LockedUntil,
		&user.LastLoginAt,
		&user.LastLoginIP,
		&user.PasswordChangedAt,
		&user.Preferences,
		&user.Metadata,
		&user.CreatedAt,
		&user.UpdatedAt,
		&user.DeletedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, ErrNotFound
	}
	if err != nil {
		return nil, err
	}

	return &user, nil
}

// Update updates a user
func (r *UserRepository) Update(ctx context.Context, user *User) error {
	query := `
		UPDATE users.users SET
			first_name = $2,
			last_name = $3,
			phone = $4,
			role = $5,
			status = $6,
			email_verified = $7,
			email_verified_at = $8,
			mfa_enabled = $9,
			failed_login_attempts = $10,
			locked_until = $11,
			last_login_at = $12,
			last_login_ip = $13,
			password_changed_at = $14,
			preferences = $15,
			metadata = $16,
			updated_at = $17
		WHERE id = $1 AND deleted_at IS NULL
	`

	result, err := r.db.Exec(ctx, query,
		user.ID,
		user.FirstName,
		user.LastName,
		user.Phone,
		user.Role,
		user.Status,
		user.EmailVerified,
		user.EmailVerifiedAt,
		user.MFAEnabled,
		user.FailedLoginAttempts,
		user.LockedUntil,
		user.LastLoginAt,
		user.LastLoginIP,
		user.PasswordChangedAt,
		user.Preferences,
		user.Metadata,
		user.UpdatedAt,
	)

	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// UpdatePassword updates a user's password
func (r *UserRepository) UpdatePassword(ctx context.Context, userID, passwordHash string) error {
	query := `
		UPDATE users.users SET
			password_hash = $2,
			password_changed_at = NOW(),
			updated_at = NOW()
		WHERE id = $1 AND deleted_at IS NULL
	`

	result, err := r.db.Exec(ctx, query, userID, passwordHash)
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// IncrementFailedAttempts increments the failed login attempts counter
func (r *UserRepository) IncrementFailedAttempts(ctx context.Context, userID string) error {
	query := `
		UPDATE users.users SET
			failed_login_attempts = failed_login_attempts + 1,
			updated_at = NOW()
		WHERE id = $1 AND deleted_at IS NULL
	`

	_, err := r.db.Exec(ctx, query, userID)
	return err
}

// ResetFailedAttempts resets the failed login attempts counter
func (r *UserRepository) ResetFailedAttempts(ctx context.Context, userID string) error {
	query := `
		UPDATE users.users SET
			failed_login_attempts = 0,
			locked_until = NULL,
			updated_at = NOW()
		WHERE id = $1 AND deleted_at IS NULL
	`

	_, err := r.db.Exec(ctx, query, userID)
	return err
}

// LockAccount locks a user account until the specified time
func (r *UserRepository) LockAccount(ctx context.Context, userID string, until time.Time) error {
	query := `
		UPDATE users.users SET
			locked_until = $2,
			updated_at = NOW()
		WHERE id = $1 AND deleted_at IS NULL
	`

	_, err := r.db.Exec(ctx, query, userID, until)
	return err
}

// UpdateLastLogin updates the last login timestamp and IP
func (r *UserRepository) UpdateLastLogin(ctx context.Context, userID, ip string) error {
	query := `
		UPDATE users.users SET
			last_login_at = NOW(),
			last_login_ip = $2,
			failed_login_attempts = 0,
			locked_until = NULL,
			updated_at = NOW()
		WHERE id = $1 AND deleted_at IS NULL
	`

	_, err := r.db.Exec(ctx, query, userID, ip)
	return err
}

// SoftDelete soft deletes a user
func (r *UserRepository) SoftDelete(ctx context.Context, userID string) error {
	query := `
		UPDATE users.users SET
			deleted_at = NOW(),
			status = 'deactivated',
			updated_at = NOW()
		WHERE id = $1 AND deleted_at IS NULL
	`

	result, err := r.db.Exec(ctx, query, userID)
	if err != nil {
		return err
	}

	if result.RowsAffected() == 0 {
		return ErrNotFound
	}

	return nil
}

// List retrieves a list of users with filters
func (r *UserRepository) List(ctx context.Context, filter UserFilter) ([]*User, int64, error) {
	// Build query with filters
	query := `
		SELECT 
			id, email, password_hash, first_name, last_name, phone,
			role, status, email_verified, email_verified_at, mfa_enabled,
			failed_login_attempts, locked_until, last_login_at, last_login_ip,
			password_changed_at, preferences, metadata, created_at, updated_at, deleted_at
		FROM users.users
		WHERE deleted_at IS NULL
	`

	countQuery := `SELECT COUNT(*) FROM users.users WHERE deleted_at IS NULL`

	args := make([]interface{}, 0)
	argCount := 1

	// Add filters
	if filter.Role != "" {
		query += fmt.Sprintf(" AND role = $%d", argCount)
		countQuery += fmt.Sprintf(" AND role = $%d", argCount)
		args = append(args, filter.Role)
		argCount++
	}

	if filter.Status != "" {
		query += fmt.Sprintf(" AND status = $%d", argCount)
		countQuery += fmt.Sprintf(" AND status = $%d", argCount)
		args = append(args, filter.Status)
		argCount++
	}

	if filter.Search != "" {
		query += fmt.Sprintf(" AND (email ILIKE $%d OR first_name ILIKE $%d OR last_name ILIKE $%d)", argCount, argCount, argCount)
		countQuery += fmt.Sprintf(" AND (email ILIKE $%d OR first_name ILIKE $%d OR last_name ILIKE $%d)", argCount, argCount, argCount)
		args = append(args, "%"+filter.Search+"%")
		argCount++
	}

	// Get total count
	var total int64
	err := r.db.QueryRow(ctx, countQuery, args...).Scan(&total)
	if err != nil {
		return nil, 0, err
	}

	// Add sorting and pagination
	sortBy := "created_at"
	if filter.SortBy != "" {
		sortBy = filter.SortBy
	}
	sortDir := "DESC"
	if filter.SortDir == "asc" {
		sortDir = "ASC"
	}

	query += fmt.Sprintf(" ORDER BY %s %s", sortBy, sortDir)
	query += fmt.Sprintf(" LIMIT $%d OFFSET $%d", argCount, argCount+1)
	args = append(args, filter.PageSize, filter.GetOffset())

	// Execute query
	rows, err := r.db.Query(ctx, query, args...)
	if err != nil {
		return nil, 0, err
	}
	defer rows.Close()

	var users []*User
	for rows.Next() {
		var user User
		err := rows.Scan(
			&user.ID,
			&user.Email,
			&user.PasswordHash,
			&user.FirstName,
			&user.LastName,
			&user.Phone,
			&user.Role,
			&user.Status,
			&user.EmailVerified,
			&user.EmailVerifiedAt,
			&user.MFAEnabled,
			&user.FailedLoginAttempts,
			&user.LockedUntil,
			&user.LastLoginAt,
			&user.LastLoginIP,
			&user.PasswordChangedAt,
			&user.Preferences,
			&user.Metadata,
			&user.CreatedAt,
			&user.UpdatedAt,
			&user.DeletedAt,
		)
		if err != nil {
			return nil, 0, err
		}
		users = append(users, &user)
	}

	return users, total, nil
}

// EmailExists checks if an email already exists
func (r *UserRepository) EmailExists(ctx context.Context, email string) (bool, error) {
	query := `SELECT EXISTS(SELECT 1 FROM users.users WHERE email = $1 AND deleted_at IS NULL)`
	
	var exists bool
	err := r.db.QueryRow(ctx, query, email).Scan(&exists)
	return exists, err
}

// User is imported from models
type User = struct {
	ID                  string
	Email               string
	PasswordHash        string
	FirstName           interface{}
	LastName            interface{}
	Phone               interface{}
	Role                string
	Status              string
	EmailVerified       bool
	EmailVerifiedAt     interface{}
	MFAEnabled          bool
	FailedLoginAttempts int
	LockedUntil         interface{}
	LastLoginAt         interface{}
	LastLoginIP         interface{}
	PasswordChangedAt   interface{}
	Preferences         interface{}
	Metadata            interface{}
	CreatedAt           time.Time
	UpdatedAt           time.Time
	DeletedAt           interface{}
}

// UserFilter for listing users
type UserFilter struct {
	Page     int
	PageSize int
	SortBy   string
	SortDir  string
	Role     string
	Status   string
	Search   string
}

func (f *UserFilter) GetOffset() int {
	return (f.Page - 1) * f.PageSize
}

// Errors
var (
	ErrNotFound = fmt.Errorf("record not found")
)

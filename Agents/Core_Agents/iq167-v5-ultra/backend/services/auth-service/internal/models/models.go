// =============================================================================
// IQ-167 V5.0 ULTRA - Auth Service Models
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// =============================================================================

package models

import (
	"database/sql"
	"encoding/json"
	"time"

	"github.com/google/uuid"
)

// UserRole represents user roles in the system
type UserRole string

const (
	RoleOwner           UserRole = "owner"
	RoleAdmin           UserRole = "admin"
	RolePortfolioManager UserRole = "portfolio_manager"
	RoleTrader          UserRole = "trader"
	RoleAnalyst         UserRole = "analyst"
	RoleRiskOfficer     UserRole = "risk_officer"
	RoleSecurityAdmin   UserRole = "security_admin"
	RoleSystemAdmin     UserRole = "system_admin"
	RoleInvestor        UserRole = "investor"
	RoleReadonly        UserRole = "readonly"
)

// ValidRoles returns all valid user roles
func ValidRoles() []UserRole {
	return []UserRole{
		RoleOwner,
		RoleAdmin,
		RolePortfolioManager,
		RoleTrader,
		RoleAnalyst,
		RoleRiskOfficer,
		RoleSecurityAdmin,
		RoleSystemAdmin,
		RoleInvestor,
		RoleReadonly,
	}
}

// IsValidRole checks if a role is valid
func IsValidRole(role string) bool {
	for _, r := range ValidRoles() {
		if string(r) == role {
			return true
		}
	}
	return false
}

// UserStatus represents user account status
type UserStatus string

const (
	StatusPending     UserStatus = "pending"
	StatusActive      UserStatus = "active"
	StatusSuspended   UserStatus = "suspended"
	StatusDeactivated UserStatus = "deactivated"
)

// MFAType represents MFA method types
type MFAType string

const (
	MFATypeNone        MFAType = ""
	MFATypeTOTP        MFAType = "totp"
	MFATypeSMS         MFAType = "sms"
	MFATypeHardwareKey MFAType = "hardware_key"
	MFATypeEmail       MFAType = "email"
)

// User represents a user in the system
type User struct {
	ID                  uuid.UUID      `json:"id" db:"id"`
	Email               string         `json:"email" db:"email"`
	PasswordHash        string         `json:"-" db:"password_hash"`
	FirstName           sql.NullString `json:"first_name,omitempty" db:"first_name"`
	LastName            sql.NullString `json:"last_name,omitempty" db:"last_name"`
	Phone               sql.NullString `json:"phone,omitempty" db:"phone"`
	Role                UserRole       `json:"role" db:"role"`
	Status              UserStatus     `json:"status" db:"status"`
	EmailVerified       bool           `json:"email_verified" db:"email_verified"`
	EmailVerifiedAt     sql.NullTime   `json:"email_verified_at,omitempty" db:"email_verified_at"`
	MFAEnabled          bool           `json:"mfa_enabled" db:"mfa_enabled"`
	FailedLoginAttempts int            `json:"failed_login_attempts" db:"failed_login_attempts"`
	LockedUntil         sql.NullTime   `json:"locked_until,omitempty" db:"locked_until"`
	LastLoginAt         sql.NullTime   `json:"last_login_at,omitempty" db:"last_login_at"`
	LastLoginIP         sql.NullString `json:"last_login_ip,omitempty" db:"last_login_ip"`
	PasswordChangedAt   sql.NullTime   `json:"password_changed_at,omitempty" db:"password_changed_at"`
	Preferences         JSONB          `json:"preferences,omitempty" db:"preferences"`
	Metadata            JSONB          `json:"metadata,omitempty" db:"metadata"`
	CreatedAt           time.Time      `json:"created_at" db:"created_at"`
	UpdatedAt           time.Time      `json:"updated_at" db:"updated_at"`
	DeletedAt           sql.NullTime   `json:"-" db:"deleted_at"`
}

// IsLocked returns whether the user account is currently locked
func (u *User) IsLocked() bool {
	if !u.LockedUntil.Valid {
		return false
	}
	return u.LockedUntil.Time.After(time.Now())
}

// CanLogin returns whether the user can log in
func (u *User) CanLogin() bool {
	return u.Status == StatusActive && !u.IsLocked()
}

// FullName returns the user's full name
func (u *User) FullName() string {
	firstName := ""
	lastName := ""
	if u.FirstName.Valid {
		firstName = u.FirstName.String
	}
	if u.LastName.Valid {
		lastName = u.LastName.String
	}
	if firstName == "" && lastName == "" {
		return u.Email
	}
	return firstName + " " + lastName
}

// Session represents a user session
type Session struct {
	ID             uuid.UUID      `json:"id" db:"id"`
	UserID         uuid.UUID      `json:"user_id" db:"user_id"`
	TokenHash      string         `json:"-" db:"token_hash"`
	DeviceType     sql.NullString `json:"device_type,omitempty" db:"device_type"`
	DeviceName     sql.NullString `json:"device_name,omitempty" db:"device_name"`
	Browser        sql.NullString `json:"browser,omitempty" db:"browser"`
	OS             sql.NullString `json:"os,omitempty" db:"os"`
	IPAddress      sql.NullString `json:"ip_address,omitempty" db:"ip_address"`
	Location       JSONB          `json:"location,omitempty" db:"location"`
	IsActive       bool           `json:"is_active" db:"is_active"`
	LastActivityAt time.Time      `json:"last_activity_at" db:"last_activity_at"`
	ExpiresAt      time.Time      `json:"expires_at" db:"expires_at"`
	CreatedAt      time.Time      `json:"created_at" db:"created_at"`
}

// IsExpired returns whether the session has expired
func (s *Session) IsExpired() bool {
	return time.Now().After(s.ExpiresAt)
}

// RefreshToken represents a refresh token
type RefreshToken struct {
	ID         uuid.UUID      `json:"id" db:"id"`
	UserID     uuid.UUID      `json:"user_id" db:"user_id"`
	TokenHash  string         `json:"-" db:"token_hash"`
	DeviceInfo JSONB          `json:"device_info,omitempty" db:"device_info"`
	IPAddress  sql.NullString `json:"ip_address,omitempty" db:"ip_address"`
	UserAgent  sql.NullString `json:"user_agent,omitempty" db:"user_agent"`
	ExpiresAt  time.Time      `json:"expires_at" db:"expires_at"`
	RevokedAt  sql.NullTime   `json:"revoked_at,omitempty" db:"revoked_at"`
	CreatedAt  time.Time      `json:"created_at" db:"created_at"`
}

// IsValid returns whether the refresh token is still valid
func (r *RefreshToken) IsValid() bool {
	return !r.RevokedAt.Valid && time.Now().Before(r.ExpiresAt)
}

// APIKey represents an API key
type APIKey struct {
	ID               uuid.UUID      `json:"id" db:"id"`
	UserID           uuid.UUID      `json:"user_id" db:"user_id"`
	Name             string         `json:"name" db:"name"`
	KeyHash          string         `json:"-" db:"key_hash"`
	KeyPrefix        string         `json:"key_prefix" db:"key_prefix"`
	Permissions      JSONB          `json:"permissions" db:"permissions"`
	RateLimitPerMin  int            `json:"rate_limit_per_minute" db:"rate_limit_per_minute"`
	RateLimitPerHour int            `json:"rate_limit_per_hour" db:"rate_limit_per_hour"`
	IsActive         bool           `json:"is_active" db:"is_active"`
	LastUsedAt       sql.NullTime   `json:"last_used_at,omitempty" db:"last_used_at"`
	ExpiresAt        sql.NullTime   `json:"expires_at,omitempty" db:"expires_at"`
	CreatedAt        time.Time      `json:"created_at" db:"created_at"`
	UpdatedAt        time.Time      `json:"updated_at" db:"updated_at"`
}

// IsExpired returns whether the API key has expired
func (a *APIKey) IsExpired() bool {
	if !a.ExpiresAt.Valid {
		return false
	}
	return time.Now().After(a.ExpiresAt.Time)
}

// IsValid returns whether the API key is valid for use
func (a *APIKey) IsValid() bool {
	return a.IsActive && !a.IsExpired()
}

// MFAConfig represents MFA configuration for a user
type MFAConfig struct {
	ID              uuid.UUID      `json:"id" db:"id"`
	UserID          uuid.UUID      `json:"user_id" db:"user_id"`
	MFAType         MFAType        `json:"mfa_type" db:"mfa_type"`
	SecretEncrypted sql.NullString `json:"-" db:"secret_encrypted"`
	PhoneNumber     sql.NullString `json:"phone_number,omitempty" db:"phone_number"`
	BackupCodesHash []string       `json:"-" db:"backup_codes_hash"`
	IsEnabled       bool           `json:"is_enabled" db:"is_enabled"`
	VerifiedAt      sql.NullTime   `json:"verified_at,omitempty" db:"verified_at"`
	CreatedAt       time.Time      `json:"created_at" db:"created_at"`
	UpdatedAt       time.Time      `json:"updated_at" db:"updated_at"`
}

// LoginAttempt represents a login attempt (for audit)
type LoginAttempt struct {
	ID            uuid.UUID      `json:"id" db:"id"`
	UserID        uuid.NullUUID  `json:"user_id,omitempty" db:"user_id"`
	Email         sql.NullString `json:"email,omitempty" db:"email"`
	IPAddress     string         `json:"ip_address" db:"ip_address"`
	UserAgent     sql.NullString `json:"user_agent,omitempty" db:"user_agent"`
	Success       bool           `json:"success" db:"success"`
	FailureReason sql.NullString `json:"failure_reason,omitempty" db:"failure_reason"`
	MFAUsed       bool           `json:"mfa_used" db:"mfa_used"`
	CreatedAt     time.Time      `json:"created_at" db:"created_at"`
}

// AuditLog represents an audit log entry
type AuditLog struct {
	ID           uuid.UUID     `json:"id" db:"id"`
	UserID       uuid.NullUUID `json:"user_id,omitempty" db:"user_id"`
	SessionID    uuid.NullUUID `json:"session_id,omitempty" db:"session_id"`
	Action       string        `json:"action" db:"action"`
	ResourceType string        `json:"resource_type" db:"resource_type"`
	ResourceID   uuid.NullUUID `json:"resource_id,omitempty" db:"resource_id"`
	OldValues    JSONB         `json:"old_values,omitempty" db:"old_values"`
	NewValues    JSONB         `json:"new_values,omitempty" db:"new_values"`
	IPAddress    sql.NullString `json:"ip_address,omitempty" db:"ip_address"`
	UserAgent    sql.NullString `json:"user_agent,omitempty" db:"user_agent"`
	RequestID    sql.NullString `json:"request_id,omitempty" db:"request_id"`
	Success      bool          `json:"success" db:"success"`
	ErrorMessage sql.NullString `json:"error_message,omitempty" db:"error_message"`
	CreatedAt    time.Time     `json:"created_at" db:"created_at"`
}

// Permission represents a system permission
type Permission struct {
	ID          uuid.UUID      `json:"id" db:"id"`
	Name        string         `json:"name" db:"name"`
	Description sql.NullString `json:"description,omitempty" db:"description"`
	Category    sql.NullString `json:"category,omitempty" db:"category"`
	CreatedAt   time.Time      `json:"created_at" db:"created_at"`
}

// JSONB is a wrapper for JSON data
type JSONB map[string]interface{}

// Scan implements the sql.Scanner interface
func (j *JSONB) Scan(value interface{}) error {
	if value == nil {
		*j = make(JSONB)
		return nil
	}
	
	bytes, ok := value.([]byte)
	if !ok {
		return nil
	}
	
	return json.Unmarshal(bytes, j)
}

// Value returns the JSON value for database storage
func (j JSONB) Value() (interface{}, error) {
	if j == nil {
		return nil, nil
	}
	return json.Marshal(j)
}

// PasswordHistory represents password history for a user (for preventing reuse)
type PasswordHistory struct {
	ID           uuid.UUID `json:"id" db:"id"`
	UserID       uuid.UUID `json:"user_id" db:"user_id"`
	PasswordHash string    `json:"-" db:"password_hash"`
	CreatedAt    time.Time `json:"created_at" db:"created_at"`
}

// EmailVerificationToken represents an email verification token
type EmailVerificationToken struct {
	ID        uuid.UUID `json:"id" db:"id"`
	UserID    uuid.UUID `json:"user_id" db:"user_id"`
	Token     string    `json:"-" db:"token"`
	ExpiresAt time.Time `json:"expires_at" db:"expires_at"`
	UsedAt    sql.NullTime `json:"used_at,omitempty" db:"used_at"`
	CreatedAt time.Time `json:"created_at" db:"created_at"`
}

// PasswordResetToken represents a password reset token
type PasswordResetToken struct {
	ID        uuid.UUID `json:"id" db:"id"`
	UserID    uuid.UUID `json:"user_id" db:"user_id"`
	TokenHash string    `json:"-" db:"token_hash"`
	ExpiresAt time.Time `json:"expires_at" db:"expires_at"`
	UsedAt    sql.NullTime `json:"used_at,omitempty" db:"used_at"`
	CreatedAt time.Time `json:"created_at" db:"created_at"`
}

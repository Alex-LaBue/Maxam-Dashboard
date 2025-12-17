// =============================================================================
// IQ-167 V5.0 ULTRA - Auth Service DTOs
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// Request and Response Data Transfer Objects
// =============================================================================

package models

import (
	"time"

	"github.com/google/uuid"
)

// =============================================================================
// AUTHENTICATION REQUESTS
// =============================================================================

// RegisterRequest represents a user registration request
type RegisterRequest struct {
	Email     string `json:"email" binding:"required,email,max=255"`
	Password  string `json:"password" binding:"required,min=12,max=128"`
	FirstName string `json:"first_name" binding:"max=100"`
	LastName  string `json:"last_name" binding:"max=100"`
	Phone     string `json:"phone" binding:"max=20"`
}

// LoginRequest represents a login request
type LoginRequest struct {
	Email    string `json:"email" binding:"required,email"`
	Password string `json:"password" binding:"required"`
	DeviceInfo *DeviceInfo `json:"device_info,omitempty"`
}

// DeviceInfo contains information about the client device
type DeviceInfo struct {
	DeviceType string `json:"device_type,omitempty"`
	DeviceName string `json:"device_name,omitempty"`
	Browser    string `json:"browser,omitempty"`
	OS         string `json:"os,omitempty"`
}

// MFAVerifyRequest represents an MFA verification request
type MFAVerifyRequest struct {
	Code string `json:"code" binding:"required,len=6"`
}

// BackupCodeRequest represents a backup code verification request
type BackupCodeRequest struct {
	Code string `json:"code" binding:"required,len=8"`
}

// RefreshTokenRequest represents a token refresh request
type RefreshTokenRequest struct {
	RefreshToken string `json:"refresh_token" binding:"required"`
}

// ForgotPasswordRequest represents a forgot password request
type ForgotPasswordRequest struct {
	Email string `json:"email" binding:"required,email"`
}

// ResetPasswordRequest represents a password reset request
type ResetPasswordRequest struct {
	Token       string `json:"token" binding:"required"`
	NewPassword string `json:"new_password" binding:"required,min=12,max=128"`
}

// ChangePasswordRequest represents a password change request
type ChangePasswordRequest struct {
	CurrentPassword string `json:"current_password" binding:"required"`
	NewPassword     string `json:"new_password" binding:"required,min=12,max=128"`
}

// VerifyEmailRequest represents an email verification request
type VerifyEmailRequest struct {
	Token string `json:"token" binding:"required"`
}

// ResendVerificationRequest represents a request to resend verification email
type ResendVerificationRequest struct {
	Email string `json:"email" binding:"required,email"`
}

// =============================================================================
// MFA REQUESTS
// =============================================================================

// SetupMFARequest represents an MFA setup request
type SetupMFARequest struct {
	Type MFAType `json:"type" binding:"required,oneof=totp sms email"`
	PhoneNumber string `json:"phone_number,omitempty"` // Required for SMS
}

// EnableMFARequest represents an MFA enable request
type EnableMFARequest struct {
	Code string `json:"code" binding:"required,len=6"`
}

// DisableMFARequest represents an MFA disable request
type DisableMFARequest struct {
	Password string `json:"password" binding:"required"`
	Code     string `json:"code" binding:"required,len=6"`
}

// =============================================================================
// USER MANAGEMENT REQUESTS
// =============================================================================

// CreateUserRequest represents an admin user creation request
type CreateUserRequest struct {
	Email     string   `json:"email" binding:"required,email,max=255"`
	Password  string   `json:"password" binding:"required,min=12,max=128"`
	FirstName string   `json:"first_name" binding:"max=100"`
	LastName  string   `json:"last_name" binding:"max=100"`
	Phone     string   `json:"phone" binding:"max=20"`
	Role      UserRole `json:"role" binding:"required"`
}

// UpdateUserRequest represents a user update request
type UpdateUserRequest struct {
	FirstName *string `json:"first_name,omitempty"`
	LastName  *string `json:"last_name,omitempty"`
	Phone     *string `json:"phone,omitempty"`
}

// ChangeRoleRequest represents a role change request
type ChangeRoleRequest struct {
	Role UserRole `json:"role" binding:"required"`
}

// UpdateProfileRequest represents a profile update request
type UpdateProfileRequest struct {
	FirstName   *string `json:"first_name,omitempty"`
	LastName    *string `json:"last_name,omitempty"`
	Phone       *string `json:"phone,omitempty"`
	Preferences *JSONB  `json:"preferences,omitempty"`
}

// =============================================================================
// API KEY REQUESTS
// =============================================================================

// CreateAPIKeyRequest represents an API key creation request
type CreateAPIKeyRequest struct {
	Name             string   `json:"name" binding:"required,min=1,max=100"`
	Permissions      []string `json:"permissions"`
	RateLimitPerMin  int      `json:"rate_limit_per_minute,omitempty"`
	RateLimitPerHour int      `json:"rate_limit_per_hour,omitempty"`
	ExpiresInDays    int      `json:"expires_in_days,omitempty"` // 0 = never expires
}

// UpdateAPIKeyRequest represents an API key update request
type UpdateAPIKeyRequest struct {
	Name             *string  `json:"name,omitempty"`
	Permissions      []string `json:"permissions,omitempty"`
	RateLimitPerMin  *int     `json:"rate_limit_per_minute,omitempty"`
	RateLimitPerHour *int     `json:"rate_limit_per_hour,omitempty"`
	IsActive         *bool    `json:"is_active,omitempty"`
}

// =============================================================================
// AUTHENTICATION RESPONSES
// =============================================================================

// AuthResponse represents an authentication response
type AuthResponse struct {
	User         *UserResponse `json:"user"`
	AccessToken  string        `json:"access_token"`
	RefreshToken string        `json:"refresh_token"`
	ExpiresAt    time.Time     `json:"expires_at"`
	TokenType    string        `json:"token_type"`
}

// MFARequiredResponse represents a response when MFA is required
type MFARequiredResponse struct {
	MFAToken  string  `json:"mfa_token"`
	MFAType   MFAType `json:"mfa_type"`
	ExpiresAt time.Time `json:"expires_at"`
	Message   string  `json:"message"`
}

// TokenResponse represents a token refresh response
type TokenResponse struct {
	AccessToken  string    `json:"access_token"`
	RefreshToken string    `json:"refresh_token"`
	ExpiresAt    time.Time `json:"expires_at"`
	TokenType    string    `json:"token_type"`
}

// =============================================================================
// USER RESPONSES
// =============================================================================

// UserResponse represents a user in API responses
type UserResponse struct {
	ID              uuid.UUID  `json:"id"`
	Email           string     `json:"email"`
	FirstName       string     `json:"first_name,omitempty"`
	LastName        string     `json:"last_name,omitempty"`
	Phone           string     `json:"phone,omitempty"`
	Role            UserRole   `json:"role"`
	Status          UserStatus `json:"status"`
	EmailVerified   bool       `json:"email_verified"`
	MFAEnabled      bool       `json:"mfa_enabled"`
	LastLoginAt     *time.Time `json:"last_login_at,omitempty"`
	PasswordExpired bool       `json:"password_expired,omitempty"`
	Preferences     JSONB      `json:"preferences,omitempty"`
	CreatedAt       time.Time  `json:"created_at"`
	UpdatedAt       time.Time  `json:"updated_at"`
}

// ToUserResponse converts a User model to UserResponse
func (u *User) ToResponse() *UserResponse {
	resp := &UserResponse{
		ID:            u.ID,
		Email:         u.Email,
		Role:          u.Role,
		Status:        u.Status,
		EmailVerified: u.EmailVerified,
		MFAEnabled:    u.MFAEnabled,
		Preferences:   u.Preferences,
		CreatedAt:     u.CreatedAt,
		UpdatedAt:     u.UpdatedAt,
	}
	
	if u.FirstName.Valid {
		resp.FirstName = u.FirstName.String
	}
	if u.LastName.Valid {
		resp.LastName = u.LastName.String
	}
	if u.Phone.Valid {
		resp.Phone = u.Phone.String
	}
	if u.LastLoginAt.Valid {
		resp.LastLoginAt = &u.LastLoginAt.Time
	}
	
	return resp
}

// UserListResponse represents a list of users with pagination
type UserListResponse struct {
	Users      []*UserResponse `json:"users"`
	Total      int64           `json:"total"`
	Page       int             `json:"page"`
	PageSize   int             `json:"page_size"`
	TotalPages int             `json:"total_pages"`
}

// =============================================================================
// MFA RESPONSES
// =============================================================================

// MFAStatusResponse represents MFA status
type MFAStatusResponse struct {
	Enabled        bool    `json:"enabled"`
	Type           MFAType `json:"type,omitempty"`
	HasBackupCodes bool    `json:"has_backup_codes"`
	PhoneNumber    string  `json:"phone_number,omitempty"` // Masked
}

// MFASetupResponse represents MFA setup response
type MFASetupResponse struct {
	Secret      string `json:"secret,omitempty"`
	QRCode      string `json:"qr_code,omitempty"` // Base64 encoded QR code
	OTPAuthURL  string `json:"otpauth_url,omitempty"`
	PhoneNumber string `json:"phone_number,omitempty"`
	Message     string `json:"message"`
}

// BackupCodesResponse represents backup codes response
type BackupCodesResponse struct {
	BackupCodes []string `json:"backup_codes"`
	Message     string   `json:"message"`
}

// =============================================================================
// SESSION RESPONSES
// =============================================================================

// SessionResponse represents a session in API responses
type SessionResponse struct {
	ID             uuid.UUID  `json:"id"`
	DeviceType     string     `json:"device_type,omitempty"`
	DeviceName     string     `json:"device_name,omitempty"`
	Browser        string     `json:"browser,omitempty"`
	OS             string     `json:"os,omitempty"`
	IPAddress      string     `json:"ip_address,omitempty"`
	Location       JSONB      `json:"location,omitempty"`
	IsActive       bool       `json:"is_active"`
	IsCurrent      bool       `json:"is_current"`
	LastActivityAt time.Time  `json:"last_activity_at"`
	CreatedAt      time.Time  `json:"created_at"`
}

// SessionListResponse represents a list of sessions
type SessionListResponse struct {
	Sessions []*SessionResponse `json:"sessions"`
	Total    int                `json:"total"`
}

// =============================================================================
// API KEY RESPONSES
// =============================================================================

// APIKeyResponse represents an API key in API responses
type APIKeyResponse struct {
	ID               uuid.UUID  `json:"id"`
	Name             string     `json:"name"`
	KeyPrefix        string     `json:"key_prefix"`
	Key              string     `json:"key,omitempty"` // Only returned on creation
	Permissions      []string   `json:"permissions"`
	RateLimitPerMin  int        `json:"rate_limit_per_minute"`
	RateLimitPerHour int        `json:"rate_limit_per_hour"`
	IsActive         bool       `json:"is_active"`
	LastUsedAt       *time.Time `json:"last_used_at,omitempty"`
	ExpiresAt        *time.Time `json:"expires_at,omitempty"`
	CreatedAt        time.Time  `json:"created_at"`
}

// APIKeyListResponse represents a list of API keys
type APIKeyListResponse struct {
	APIKeys []*APIKeyResponse `json:"api_keys"`
	Total   int               `json:"total"`
}

// =============================================================================
// AUDIT LOG RESPONSES
// =============================================================================

// AuditLogResponse represents an audit log entry in API responses
type AuditLogResponse struct {
	ID           uuid.UUID  `json:"id"`
	UserID       *uuid.UUID `json:"user_id,omitempty"`
	UserEmail    string     `json:"user_email,omitempty"`
	Action       string     `json:"action"`
	ResourceType string     `json:"resource_type"`
	ResourceID   *uuid.UUID `json:"resource_id,omitempty"`
	IPAddress    string     `json:"ip_address,omitempty"`
	Success      bool       `json:"success"`
	ErrorMessage string     `json:"error_message,omitempty"`
	CreatedAt    time.Time  `json:"created_at"`
}

// AuditLogListResponse represents a list of audit logs
type AuditLogListResponse struct {
	Logs       []*AuditLogResponse `json:"logs"`
	Total      int64               `json:"total"`
	Page       int                 `json:"page"`
	PageSize   int                 `json:"page_size"`
	TotalPages int                 `json:"total_pages"`
}

// =============================================================================
// ERROR RESPONSES
// =============================================================================

// ErrorResponse represents an API error response
type ErrorResponse struct {
	Error   string            `json:"error"`
	Code    string            `json:"code,omitempty"`
	Details map[string]string `json:"details,omitempty"`
}

// ValidationError represents a validation error
type ValidationError struct {
	Field   string `json:"field"`
	Message string `json:"message"`
}

// ValidationErrorResponse represents validation errors
type ValidationErrorResponse struct {
	Error   string            `json:"error"`
	Code    string            `json:"code"`
	Errors  []ValidationError `json:"errors"`
}

// =============================================================================
// HEALTH RESPONSES
// =============================================================================

// HealthResponse represents a health check response
type HealthResponse struct {
	Status    string `json:"status"`
	Service   string `json:"service"`
	Version   string `json:"version"`
	Timestamp string `json:"timestamp"`
}

// ReadyResponse represents a readiness check response
type ReadyResponse struct {
	Status string `json:"status"`
	Checks map[string]CheckResult `json:"checks"`
}

// CheckResult represents a single health check result
type CheckResult struct {
	Status  string `json:"status"`
	Latency string `json:"latency,omitempty"`
	Error   string `json:"error,omitempty"`
}

// =============================================================================
// PAGINATION
// =============================================================================

// PaginationParams represents pagination parameters
type PaginationParams struct {
	Page     int    `form:"page" binding:"min=1"`
	PageSize int    `form:"page_size" binding:"min=1,max=100"`
	SortBy   string `form:"sort_by"`
	SortDir  string `form:"sort_dir" binding:"omitempty,oneof=asc desc"`
}

// GetOffset returns the offset for pagination
func (p *PaginationParams) GetOffset() int {
	return (p.Page - 1) * p.PageSize
}

// SetDefaults sets default pagination values
func (p *PaginationParams) SetDefaults() {
	if p.Page == 0 {
		p.Page = 1
	}
	if p.PageSize == 0 {
		p.PageSize = 20
	}
	if p.SortDir == "" {
		p.SortDir = "desc"
	}
}

// =============================================================================
// FILTERS
// =============================================================================

// UserFilter represents filters for user listing
type UserFilter struct {
	PaginationParams
	Role     string `form:"role"`
	Status   string `form:"status"`
	Search   string `form:"search"`
	FromDate string `form:"from_date"`
	ToDate   string `form:"to_date"`
}

// AuditLogFilter represents filters for audit log listing
type AuditLogFilter struct {
	PaginationParams
	UserID       string `form:"user_id"`
	Action       string `form:"action"`
	ResourceType string `form:"resource_type"`
	Success      *bool  `form:"success"`
	FromDate     string `form:"from_date"`
	ToDate       string `form:"to_date"`
}

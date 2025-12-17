// =============================================================================
// IQ-167 V5.0 ULTRA - Auth Service
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// Core authentication service logic
// =============================================================================

package service

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"time"

	"github.com/google/uuid"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/config"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/models"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/repository"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/pkg/jwt"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/pkg/mfa"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/pkg/password"
	"github.com/redis/go-redis/v9"
	"go.uber.org/zap"
)

// AuthService handles authentication operations
type AuthService struct {
	userRepo         *repository.UserRepository
	sessionRepo      *repository.SessionRepository
	refreshTokenRepo *repository.RefreshTokenRepository
	mfaRepo          *repository.MFARepository
	auditRepo        *repository.AuditRepository
	passwordManager  *password.Manager
	jwtManager       *jwt.Manager
	mfaManager       *mfa.Manager
	redis            *redis.Client
	logger           *zap.Logger
	cfg              *config.Config
}

// NewAuthService creates a new auth service
func NewAuthService(
	userRepo *repository.UserRepository,
	sessionRepo *repository.SessionRepository,
	refreshTokenRepo *repository.RefreshTokenRepository,
	mfaRepo *repository.MFARepository,
	auditRepo *repository.AuditRepository,
	passwordManager *password.Manager,
	jwtManager *jwt.Manager,
	mfaManager *mfa.Manager,
	redis *redis.Client,
	logger *zap.Logger,
	cfg *config.Config,
) *AuthService {
	return &AuthService{
		userRepo:         userRepo,
		sessionRepo:      sessionRepo,
		refreshTokenRepo: refreshTokenRepo,
		mfaRepo:          mfaRepo,
		auditRepo:        auditRepo,
		passwordManager:  passwordManager,
		jwtManager:       jwtManager,
		mfaManager:       mfaManager,
		redis:            redis,
		logger:           logger,
		cfg:              cfg,
	}
}

// Register registers a new user
func (s *AuthService) Register(ctx context.Context, req *models.RegisterRequest, ip, userAgent string) (*models.UserResponse, error) {
	// Validate password
	if validationErrors := s.passwordManager.Validate(req.Password); len(validationErrors) > 0 {
		return nil, &ValidationError{Errors: validationErrors}
	}

	// Check if email exists
	exists, err := s.userRepo.EmailExists(ctx, req.Email)
	if err != nil {
		s.logger.Error("Failed to check email existence", zap.Error(err))
		return nil, ErrInternalServer
	}
	if exists {
		return nil, ErrEmailExists
	}

	// Hash password
	passwordHash, err := s.passwordManager.Hash(req.Password)
	if err != nil {
		s.logger.Error("Failed to hash password", zap.Error(err))
		return nil, ErrInternalServer
	}

	// Create user
	now := time.Now()
	user := &models.User{
		ID:           uuid.New(),
		Email:        req.Email,
		PasswordHash: passwordHash,
		Role:         models.RoleReadonly, // Default role
		Status:       models.StatusPending,
		CreatedAt:    now,
		UpdatedAt:    now,
	}

	if req.FirstName != "" {
		user.FirstName = sql.NullString{String: req.FirstName, Valid: true}
	}
	if req.LastName != "" {
		user.LastName = sql.NullString{String: req.LastName, Valid: true}
	}
	if req.Phone != "" {
		user.Phone = sql.NullString{String: req.Phone, Valid: true}
	}

	if err := s.userRepo.Create(ctx, user); err != nil {
		s.logger.Error("Failed to create user", zap.Error(err))
		return nil, ErrInternalServer
	}

	// Log audit
	s.logAudit(ctx, &user.ID, "user.register", "user", &user.ID, true, nil, &ip, &userAgent, nil)

	// TODO: Send verification email

	return user.ToResponse(), nil
}

// Login authenticates a user
func (s *AuthService) Login(ctx context.Context, req *models.LoginRequest, ip, userAgent string) (*models.AuthResponse, *models.MFARequiredResponse, error) {
	// Get user by email
	user, err := s.userRepo.GetByEmail(ctx, req.Email)
	if err != nil {
		if errors.Is(err, repository.ErrNotFound) {
			s.logFailedLogin(ctx, nil, &req.Email, ip, &userAgent, "user_not_found")
			return nil, nil, ErrInvalidCredentials
		}
		s.logger.Error("Failed to get user", zap.Error(err))
		return nil, nil, ErrInternalServer
	}

	// Check if account is locked
	if user.IsLocked() {
		s.logFailedLogin(ctx, &user.ID, &req.Email, ip, &userAgent, "account_locked")
		return nil, nil, ErrAccountLocked
	}

	// Check account status
	if !user.CanLogin() {
		s.logFailedLogin(ctx, &user.ID, &req.Email, ip, &userAgent, "account_inactive")
		return nil, nil, ErrAccountInactive
	}

	// Verify password
	valid, err := s.passwordManager.Verify(req.Password, user.PasswordHash)
	if err != nil || !valid {
		// Increment failed attempts
		s.userRepo.IncrementFailedAttempts(ctx, user.ID.String())

		// Lock account if threshold reached
		if user.FailedLoginAttempts+1 >= s.cfg.Password.LockoutThreshold {
			lockUntil := time.Now().Add(s.cfg.Password.LockoutDuration)
			s.userRepo.LockAccount(ctx, user.ID.String(), lockUntil)
		}

		s.logFailedLogin(ctx, &user.ID, &req.Email, ip, &userAgent, "invalid_password")
		return nil, nil, ErrInvalidCredentials
	}

	// Check if MFA is required
	if user.MFAEnabled {
		mfaConfig, err := s.mfaRepo.GetByUserID(ctx, user.ID)
		if err == nil && mfaConfig.IsEnabled {
			// Generate MFA token
			mfaToken, expiresAt, err := s.jwtManager.GenerateMFAToken(jwt.TokenPayload{
				UserID: user.ID,
				Email:  user.Email,
				Role:   string(user.Role),
			})
			if err != nil {
				s.logger.Error("Failed to generate MFA token", zap.Error(err))
				return nil, nil, ErrInternalServer
			}

			return nil, &models.MFARequiredResponse{
				MFAToken:  mfaToken,
				MFAType:   mfaConfig.MFAType,
				ExpiresAt: expiresAt,
				Message:   "MFA verification required",
			}, nil
		}
	}

	// Complete login
	return s.completeLogin(ctx, user, req.DeviceInfo, ip, userAgent)
}

// VerifyMFA verifies MFA code and completes login
func (s *AuthService) VerifyMFA(ctx context.Context, userID uuid.UUID, code string, deviceInfo *models.DeviceInfo, ip, userAgent string) (*models.AuthResponse, error) {
	// Get MFA config
	mfaConfig, err := s.mfaRepo.GetByUserID(ctx, userID)
	if err != nil {
		return nil, ErrMFANotConfigured
	}

	// Verify code based on MFA type
	switch mfaConfig.MFAType {
	case "totp":
		if mfaConfig.SecretEncrypted == nil {
			return nil, ErrMFANotConfigured
		}
		// Decrypt secret (in production, use proper encryption key)
		secret, err := s.mfaManager.DecryptSecret(*mfaConfig.SecretEncrypted, []byte(s.cfg.JWT.Secret))
		if err != nil {
			s.logger.Error("Failed to decrypt MFA secret", zap.Error(err))
			return nil, ErrInternalServer
		}

		valid, err := s.mfaManager.ValidateTOTPWithSkew(code, secret)
		if err != nil || !valid {
			return nil, ErrInvalidMFACode
		}

	default:
		return nil, ErrMFANotConfigured
	}

	// Get user
	user, err := s.userRepo.GetByID(ctx, userID.String())
	if err != nil {
		return nil, ErrInternalServer
	}

	// Convert repository user to models user
	modelUser := s.repoUserToModelUser(user)

	// Complete login
	return s.completeLogin(ctx, modelUser, deviceInfo, ip, userAgent)
}

// UseBackupCode verifies a backup code and completes login
func (s *AuthService) UseBackupCode(ctx context.Context, userID uuid.UUID, code string, deviceInfo *models.DeviceInfo, ip, userAgent string) (*models.AuthResponse, error) {
	// Get MFA config
	mfaConfig, err := s.mfaRepo.GetByUserID(ctx, userID)
	if err != nil {
		return nil, ErrMFANotConfigured
	}

	// Parse and verify backup code
	parsedCode := mfa.ParseBackupCode(code)
	updatedCodes, found := s.mfaManager.FindAndRemoveBackupCode(parsedCode, mfaConfig.BackupCodesHash)
	if !found {
		return nil, ErrInvalidBackupCode
	}

	// Update backup codes
	if err := s.mfaRepo.UpdateBackupCodes(ctx, userID, updatedCodes); err != nil {
		s.logger.Error("Failed to update backup codes", zap.Error(err))
		return nil, ErrInternalServer
	}

	// Get user
	user, err := s.userRepo.GetByID(ctx, userID.String())
	if err != nil {
		return nil, ErrInternalServer
	}

	modelUser := s.repoUserToModelUser(user)

	// Complete login
	return s.completeLogin(ctx, modelUser, deviceInfo, ip, userAgent)
}

// completeLogin completes the login process
func (s *AuthService) completeLogin(ctx context.Context, user *models.User, deviceInfo *models.DeviceInfo, ip, userAgent string) (*models.AuthResponse, error) {
	// Create session
	sessionID := uuid.New()
	session := &repository.Session{
		ID:             sessionID,
		UserID:         user.ID,
		TokenHash:      jwt.HashToken(sessionID.String()),
		IsActive:       true,
		LastActivityAt: time.Now(),
		ExpiresAt:      time.Now().Add(s.cfg.JWT.RefreshTokenExpiry),
		CreatedAt:      time.Now(),
	}

	if deviceInfo != nil {
		session.DeviceType = &deviceInfo.DeviceType
		session.DeviceName = &deviceInfo.DeviceName
		session.Browser = &deviceInfo.Browser
		session.OS = &deviceInfo.OS
	}
	session.IPAddress = &ip

	if err := s.sessionRepo.Create(ctx, session); err != nil {
		s.logger.Error("Failed to create session", zap.Error(err))
		return nil, ErrInternalServer
	}

	// Generate tokens
	payload := jwt.TokenPayload{
		UserID:    user.ID,
		Email:     user.Email,
		Role:      string(user.Role),
		SessionID: sessionID,
	}

	accessToken, accessExpiry, err := s.jwtManager.GenerateAccessToken(payload)
	if err != nil {
		s.logger.Error("Failed to generate access token", zap.Error(err))
		return nil, ErrInternalServer
	}

	refreshToken, refreshExpiry, err := s.jwtManager.GenerateRefreshToken(payload)
	if err != nil {
		s.logger.Error("Failed to generate refresh token", zap.Error(err))
		return nil, ErrInternalServer
	}

	// Store refresh token
	refreshTokenRecord := &repository.RefreshToken{
		ID:        uuid.New(),
		UserID:    user.ID,
		TokenHash: jwt.HashToken(refreshToken),
		IPAddress: &ip,
		UserAgent: &userAgent,
		ExpiresAt: refreshExpiry,
		CreatedAt: time.Now(),
	}

	if err := s.refreshTokenRepo.Create(ctx, refreshTokenRecord); err != nil {
		s.logger.Error("Failed to store refresh token", zap.Error(err))
		return nil, ErrInternalServer
	}

	// Update last login
	s.userRepo.UpdateLastLogin(ctx, user.ID.String(), ip)

	// Log audit
	s.logAudit(ctx, &user.ID, "user.login", "session", &sessionID, true, nil, &ip, &userAgent, nil)

	return &models.AuthResponse{
		User:         user.ToResponse(),
		AccessToken:  accessToken,
		RefreshToken: refreshToken,
		ExpiresAt:    accessExpiry,
		TokenType:    "Bearer",
	}, nil
}

// RefreshToken refreshes access and refresh tokens
func (s *AuthService) RefreshToken(ctx context.Context, refreshTokenStr, ip, userAgent string) (*models.TokenResponse, error) {
	// Validate refresh token
	claims, err := s.jwtManager.ValidateRefreshToken(refreshTokenStr)
	if err != nil {
		return nil, ErrInvalidRefreshToken
	}

	// Check if refresh token is revoked
	tokenHash := jwt.HashToken(refreshTokenStr)
	_, err = s.refreshTokenRepo.GetByTokenHash(ctx, tokenHash)
	if err != nil {
		return nil, ErrInvalidRefreshToken
	}

	// Revoke old refresh token
	s.refreshTokenRepo.Revoke(ctx, tokenHash)

	// Generate new tokens
	payload := jwt.TokenPayload{
		UserID:    claims.UserID,
		Email:     claims.Email,
		Role:      claims.Role,
		SessionID: claims.SessionID,
	}

	accessToken, accessExpiry, err := s.jwtManager.GenerateAccessToken(payload)
	if err != nil {
		s.logger.Error("Failed to generate access token", zap.Error(err))
		return nil, ErrInternalServer
	}

	newRefreshToken, refreshExpiry, err := s.jwtManager.GenerateRefreshToken(payload)
	if err != nil {
		s.logger.Error("Failed to generate refresh token", zap.Error(err))
		return nil, ErrInternalServer
	}

	// Store new refresh token
	refreshTokenRecord := &repository.RefreshToken{
		ID:        uuid.New(),
		UserID:    claims.UserID,
		TokenHash: jwt.HashToken(newRefreshToken),
		IPAddress: &ip,
		UserAgent: &userAgent,
		ExpiresAt: refreshExpiry,
		CreatedAt: time.Now(),
	}

	if err := s.refreshTokenRepo.Create(ctx, refreshTokenRecord); err != nil {
		s.logger.Error("Failed to store refresh token", zap.Error(err))
		return nil, ErrInternalServer
	}

	return &models.TokenResponse{
		AccessToken:  accessToken,
		RefreshToken: newRefreshToken,
		ExpiresAt:    accessExpiry,
		TokenType:    "Bearer",
	}, nil
}

// Logout logs out a user from the current session
func (s *AuthService) Logout(ctx context.Context, sessionID uuid.UUID, userID uuid.UUID, ip, userAgent string) error {
	// Revoke session
	if err := s.sessionRepo.Revoke(ctx, sessionID); err != nil {
		s.logger.Error("Failed to revoke session", zap.Error(err))
		return ErrInternalServer
	}

	// Log audit
	s.logAudit(ctx, &userID, "user.logout", "session", &sessionID, true, nil, &ip, &userAgent, nil)

	return nil
}

// LogoutAll logs out a user from all sessions
func (s *AuthService) LogoutAll(ctx context.Context, userID uuid.UUID, ip, userAgent string) error {
	// Revoke all sessions
	if err := s.sessionRepo.RevokeAllForUser(ctx, userID); err != nil {
		s.logger.Error("Failed to revoke all sessions", zap.Error(err))
		return ErrInternalServer
	}

	// Revoke all refresh tokens
	if err := s.refreshTokenRepo.RevokeAllForUser(ctx, userID); err != nil {
		s.logger.Error("Failed to revoke all refresh tokens", zap.Error(err))
		return ErrInternalServer
	}

	// Log audit
	s.logAudit(ctx, &userID, "user.logout_all", "user", &userID, true, nil, &ip, &userAgent, nil)

	return nil
}

// GetProfile gets the current user's profile
func (s *AuthService) GetProfile(ctx context.Context, userID uuid.UUID) (*models.UserResponse, error) {
	user, err := s.userRepo.GetByID(ctx, userID.String())
	if err != nil {
		if errors.Is(err, repository.ErrNotFound) {
			return nil, ErrUserNotFound
		}
		return nil, ErrInternalServer
	}

	modelUser := s.repoUserToModelUser(user)
	return modelUser.ToResponse(), nil
}

// ChangePassword changes the user's password
func (s *AuthService) ChangePassword(ctx context.Context, userID uuid.UUID, currentPassword, newPassword, ip, userAgent string) error {
	// Get user
	user, err := s.userRepo.GetByID(ctx, userID.String())
	if err != nil {
		return ErrUserNotFound
	}

	// Verify current password
	valid, err := s.passwordManager.Verify(currentPassword, user.PasswordHash)
	if err != nil || !valid {
		return ErrInvalidCredentials
	}

	// Validate new password
	if validationErrors := s.passwordManager.Validate(newPassword); len(validationErrors) > 0 {
		return &ValidationError{Errors: validationErrors}
	}

	// Hash new password
	passwordHash, err := s.passwordManager.Hash(newPassword)
	if err != nil {
		return ErrInternalServer
	}

	// Update password
	if err := s.userRepo.UpdatePassword(ctx, userID.String(), passwordHash); err != nil {
		return ErrInternalServer
	}

	// Invalidate all other sessions (security measure)
	// Current session should remain valid

	// Log audit
	s.logAudit(ctx, &userID, "user.password_changed", "user", &userID, true, nil, &ip, &userAgent, nil)

	return nil
}

// Helper methods

func (s *AuthService) logFailedLogin(ctx context.Context, userID *uuid.UUID, email *string, ip string, userAgent *string, reason string) {
	s.logAudit(ctx, userID, "user.login_failed", "auth", nil, false, &reason, &ip, userAgent, nil)
}

func (s *AuthService) logAudit(ctx context.Context, userID *uuid.UUID, action, resourceType string, resourceID *uuid.UUID, success bool, errMsg *string, ip, userAgent, requestID *string) {
	go func() {
		s.auditRepo.LogAction(context.Background(), userID, action, resourceType, resourceID, success, errMsg, ip, userAgent, requestID)
	}()
}

func (s *AuthService) repoUserToModelUser(user *repository.User) *models.User {
	return &models.User{
		ID:                  uuid.MustParse(user.ID),
		Email:               user.Email,
		PasswordHash:        user.PasswordHash,
		Role:                models.UserRole(user.Role),
		Status:              models.UserStatus(user.Status),
		EmailVerified:       user.EmailVerified,
		MFAEnabled:          user.MFAEnabled,
		FailedLoginAttempts: user.FailedLoginAttempts,
		CreatedAt:           user.CreatedAt,
		UpdatedAt:           user.UpdatedAt,
	}
}

// ValidationError represents validation errors
type ValidationError struct {
	Errors []password.ValidationError
}

func (e *ValidationError) Error() string {
	return fmt.Sprintf("validation failed: %d errors", len(e.Errors))
}

// Errors
var (
	ErrInternalServer      = errors.New("internal server error")
	ErrEmailExists         = errors.New("email already exists")
	ErrInvalidCredentials  = errors.New("invalid email or password")
	ErrAccountLocked       = errors.New("account is locked")
	ErrAccountInactive     = errors.New("account is not active")
	ErrUserNotFound        = errors.New("user not found")
	ErrInvalidRefreshToken = errors.New("invalid refresh token")
	ErrMFANotConfigured    = errors.New("MFA not configured")
	ErrInvalidMFACode      = errors.New("invalid MFA code")
	ErrInvalidBackupCode   = errors.New("invalid backup code")
)

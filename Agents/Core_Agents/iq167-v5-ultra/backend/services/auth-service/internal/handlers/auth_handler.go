// =============================================================================
// IQ-167 V5.0 ULTRA - Auth Handlers
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// =============================================================================

package handlers

import (
	"errors"
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/middleware"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/models"
	"github.com/maxam-capital/iq167-v5-ultra/auth-service/internal/service"
	"go.uber.org/zap"
)

// AuthHandler handles authentication requests
type AuthHandler struct {
	authService *service.AuthService
	logger      *zap.Logger
}

// NewAuthHandler creates a new auth handler
func NewAuthHandler(authService *service.AuthService, logger *zap.Logger) *AuthHandler {
	return &AuthHandler{
		authService: authService,
		logger:      logger,
	}
}

// Register handles user registration
// @Summary Register a new user
// @Tags Authentication
// @Accept json
// @Produce json
// @Param request body models.RegisterRequest true "Registration details"
// @Success 201 {object} models.UserResponse
// @Failure 400 {object} models.ErrorResponse
// @Failure 409 {object} models.ErrorResponse
// @Router /api/v1/auth/register [post]
func (h *AuthHandler) Register(c *gin.Context) {
	var req models.RegisterRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, models.ErrorResponse{
			Error: "Invalid request body",
			Code:  "INVALID_REQUEST",
		})
		return
	}

	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	user, err := h.authService.Register(c.Request.Context(), &req, ip, userAgent)
	if err != nil {
		h.handleError(c, err)
		return
	}

	c.JSON(http.StatusCreated, user)
}

// Login handles user login
// @Summary Login user
// @Tags Authentication
// @Accept json
// @Produce json
// @Param request body models.LoginRequest true "Login credentials"
// @Success 200 {object} models.AuthResponse
// @Success 202 {object} models.MFARequiredResponse
// @Failure 400 {object} models.ErrorResponse
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/login [post]
func (h *AuthHandler) Login(c *gin.Context) {
	var req models.LoginRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, models.ErrorResponse{
			Error: "Invalid request body",
			Code:  "INVALID_REQUEST",
		})
		return
	}

	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	authResp, mfaResp, err := h.authService.Login(c.Request.Context(), &req, ip, userAgent)
	if err != nil {
		h.handleError(c, err)
		return
	}

	// MFA required
	if mfaResp != nil {
		c.JSON(http.StatusAccepted, mfaResp)
		return
	}

	c.JSON(http.StatusOK, authResp)
}

// VerifyMFA handles MFA verification
// @Summary Verify MFA code
// @Tags Authentication
// @Accept json
// @Produce json
// @Param Authorization header string true "MFA Token" 
// @Param request body models.MFAVerifyRequest true "MFA code"
// @Success 200 {object} models.AuthResponse
// @Failure 400 {object} models.ErrorResponse
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/mfa/verify [post]
func (h *AuthHandler) VerifyMFA(c *gin.Context) {
	var req models.MFAVerifyRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, models.ErrorResponse{
			Error: "Invalid request body",
			Code:  "INVALID_REQUEST",
		})
		return
	}

	userID, ok := middleware.GetUserID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Unauthorized",
			Code:  "UNAUTHORIZED",
		})
		return
	}

	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	authResp, err := h.authService.VerifyMFA(c.Request.Context(), userID, req.Code, nil, ip, userAgent)
	if err != nil {
		h.handleError(c, err)
		return
	}

	c.JSON(http.StatusOK, authResp)
}

// UseBackupCode handles backup code verification
// @Summary Use backup code for MFA
// @Tags Authentication
// @Accept json
// @Produce json
// @Param Authorization header string true "MFA Token"
// @Param request body models.BackupCodeRequest true "Backup code"
// @Success 200 {object} models.AuthResponse
// @Failure 400 {object} models.ErrorResponse
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/mfa/backup-code [post]
func (h *AuthHandler) UseBackupCode(c *gin.Context) {
	var req models.BackupCodeRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, models.ErrorResponse{
			Error: "Invalid request body",
			Code:  "INVALID_REQUEST",
		})
		return
	}

	userID, ok := middleware.GetUserID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Unauthorized",
			Code:  "UNAUTHORIZED",
		})
		return
	}

	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	authResp, err := h.authService.UseBackupCode(c.Request.Context(), userID, req.Code, nil, ip, userAgent)
	if err != nil {
		h.handleError(c, err)
		return
	}

	c.JSON(http.StatusOK, authResp)
}

// RefreshToken handles token refresh
// @Summary Refresh access token
// @Tags Authentication
// @Accept json
// @Produce json
// @Param request body models.RefreshTokenRequest true "Refresh token"
// @Success 200 {object} models.TokenResponse
// @Failure 400 {object} models.ErrorResponse
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/refresh [post]
func (h *AuthHandler) RefreshToken(c *gin.Context) {
	var req models.RefreshTokenRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, models.ErrorResponse{
			Error: "Invalid request body",
			Code:  "INVALID_REQUEST",
		})
		return
	}

	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	tokenResp, err := h.authService.RefreshToken(c.Request.Context(), req.RefreshToken, ip, userAgent)
	if err != nil {
		h.handleError(c, err)
		return
	}

	c.JSON(http.StatusOK, tokenResp)
}

// Logout handles user logout
// @Summary Logout user
// @Tags Authentication
// @Security BearerAuth
// @Success 204
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/logout [post]
func (h *AuthHandler) Logout(c *gin.Context) {
	userID, ok := middleware.GetUserID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Unauthorized",
			Code:  "UNAUTHORIZED",
		})
		return
	}

	sessionID, _ := middleware.GetSessionID(c)
	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	if err := h.authService.Logout(c.Request.Context(), sessionID, userID, ip, userAgent); err != nil {
		h.handleError(c, err)
		return
	}

	c.Status(http.StatusNoContent)
}

// LogoutAll handles logout from all sessions
// @Summary Logout from all sessions
// @Tags Authentication
// @Security BearerAuth
// @Success 204
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/logout-all [post]
func (h *AuthHandler) LogoutAll(c *gin.Context) {
	userID, ok := middleware.GetUserID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Unauthorized",
			Code:  "UNAUTHORIZED",
		})
		return
	}

	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	if err := h.authService.LogoutAll(c.Request.Context(), userID, ip, userAgent); err != nil {
		h.handleError(c, err)
		return
	}

	c.Status(http.StatusNoContent)
}

// GetProfile handles getting user profile
// @Summary Get current user profile
// @Tags Authentication
// @Security BearerAuth
// @Produce json
// @Success 200 {object} models.UserResponse
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/profile [get]
func (h *AuthHandler) GetProfile(c *gin.Context) {
	userID, ok := middleware.GetUserID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Unauthorized",
			Code:  "UNAUTHORIZED",
		})
		return
	}

	user, err := h.authService.GetProfile(c.Request.Context(), userID)
	if err != nil {
		h.handleError(c, err)
		return
	}

	c.JSON(http.StatusOK, user)
}

// UpdateProfile handles updating user profile
// @Summary Update current user profile
// @Tags Authentication
// @Security BearerAuth
// @Accept json
// @Produce json
// @Param request body models.UpdateProfileRequest true "Profile update"
// @Success 200 {object} models.UserResponse
// @Failure 400 {object} models.ErrorResponse
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/profile [put]
func (h *AuthHandler) UpdateProfile(c *gin.Context) {
	// TODO: Implement
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// ChangePassword handles password change
// @Summary Change password
// @Tags Authentication
// @Security BearerAuth
// @Accept json
// @Produce json
// @Param request body models.ChangePasswordRequest true "Password change"
// @Success 204
// @Failure 400 {object} models.ErrorResponse
// @Failure 401 {object} models.ErrorResponse
// @Router /api/v1/auth/change-password [post]
func (h *AuthHandler) ChangePassword(c *gin.Context) {
	var req models.ChangePasswordRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, models.ErrorResponse{
			Error: "Invalid request body",
			Code:  "INVALID_REQUEST",
		})
		return
	}

	userID, ok := middleware.GetUserID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Unauthorized",
			Code:  "UNAUTHORIZED",
		})
		return
	}

	ip := middleware.GetClientIP(c)
	userAgent := c.Request.UserAgent()

	if err := h.authService.ChangePassword(c.Request.Context(), userID, req.CurrentPassword, req.NewPassword, ip, userAgent); err != nil {
		h.handleError(c, err)
		return
	}

	c.Status(http.StatusNoContent)
}

// ForgotPassword handles forgot password requests
func (h *AuthHandler) ForgotPassword(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// ResetPassword handles password reset
func (h *AuthHandler) ResetPassword(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// VerifyEmail handles email verification
func (h *AuthHandler) VerifyEmail(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// ResendVerification handles resending verification email
func (h *AuthHandler) ResendVerification(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// MFA Handlers

// GetMFAStatus returns MFA status for the user
func (h *AuthHandler) GetMFAStatus(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// SetupMFA initiates MFA setup
func (h *AuthHandler) SetupMFA(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// EnableMFA enables MFA after verification
func (h *AuthHandler) EnableMFA(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// DisableMFA disables MFA
func (h *AuthHandler) DisableMFA(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// GenerateBackupCodes generates new backup codes
func (h *AuthHandler) GenerateBackupCodes(c *gin.Context) {
	c.JSON(http.StatusNotImplemented, models.ErrorResponse{
		Error: "Not implemented",
		Code:  "NOT_IMPLEMENTED",
	})
}

// handleError handles service errors and returns appropriate HTTP responses
func (h *AuthHandler) handleError(c *gin.Context, err error) {
	var validationErr *service.ValidationError
	if errors.As(err, &validationErr) {
		c.JSON(http.StatusBadRequest, models.ValidationErrorResponse{
			Error:  "Validation failed",
			Code:   "VALIDATION_ERROR",
			Errors: toValidationErrors(validationErr.Errors),
		})
		return
	}

	switch err {
	case service.ErrEmailExists:
		c.JSON(http.StatusConflict, models.ErrorResponse{
			Error: "Email already exists",
			Code:  "EMAIL_EXISTS",
		})
	case service.ErrInvalidCredentials:
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Invalid email or password",
			Code:  "INVALID_CREDENTIALS",
		})
	case service.ErrAccountLocked:
		c.JSON(http.StatusForbidden, models.ErrorResponse{
			Error: "Account is locked. Please try again later.",
			Code:  "ACCOUNT_LOCKED",
		})
	case service.ErrAccountInactive:
		c.JSON(http.StatusForbidden, models.ErrorResponse{
			Error: "Account is not active",
			Code:  "ACCOUNT_INACTIVE",
		})
	case service.ErrUserNotFound:
		c.JSON(http.StatusNotFound, models.ErrorResponse{
			Error: "User not found",
			Code:  "USER_NOT_FOUND",
		})
	case service.ErrInvalidRefreshToken:
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Invalid refresh token",
			Code:  "INVALID_REFRESH_TOKEN",
		})
	case service.ErrMFANotConfigured:
		c.JSON(http.StatusBadRequest, models.ErrorResponse{
			Error: "MFA not configured",
			Code:  "MFA_NOT_CONFIGURED",
		})
	case service.ErrInvalidMFACode:
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Invalid MFA code",
			Code:  "INVALID_MFA_CODE",
		})
	case service.ErrInvalidBackupCode:
		c.JSON(http.StatusUnauthorized, models.ErrorResponse{
			Error: "Invalid backup code",
			Code:  "INVALID_BACKUP_CODE",
		})
	default:
		h.logger.Error("Internal server error", zap.Error(err))
		c.JSON(http.StatusInternalServerError, models.ErrorResponse{
			Error: "Internal server error",
			Code:  "INTERNAL_ERROR",
		})
	}
}

func toValidationErrors(errs []password.ValidationError) []models.ValidationError {
	result := make([]models.ValidationError, len(errs))
	for i, err := range errs {
		result[i] = models.ValidationError{
			Field:   err.Code,
			Message: err.Message,
		}
	}
	return result
}

// Import password package
type password = struct{}

func init() {
	// Placeholder to avoid import issues
	_ = uuid.New()
}

package handlers

import (
	"encoding/json"
	"net/http"
	"runtime"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/gorilla/websocket"
	"github.com/rs/zerolog/log"

	"github.com/maxam-capital/iq167-websocket/internal/auth"
	"github.com/maxam-capital/iq167-websocket/internal/config"
	"github.com/maxam-capital/iq167-websocket/internal/hub"
	"github.com/maxam-capital/iq167-websocket/pkg/protocol"
)

// Handler holds dependencies for HTTP handlers
type Handler struct {
	config       *config.Config
	hub          *hub.Hub
	authHandler  *auth.AuthHandler
	authMiddleware *auth.TokenAuthMiddleware
	upgrader     websocket.Upgrader
	startTime    time.Time
}

// NewHandler creates a new handler
func NewHandler(cfg *config.Config, h *hub.Hub, authHandler *auth.AuthHandler) *Handler {
	upgrader := websocket.Upgrader{
		ReadBufferSize:    cfg.WebSocket.ReadBufferSize,
		WriteBufferSize:   cfg.WebSocket.WriteBufferSize,
		EnableCompression: cfg.WebSocket.EnableCompression,
		CheckOrigin:       makeOriginChecker(cfg.WebSocket.Origins),
	}

	return &Handler{
		config:       cfg,
		hub:          h,
		authHandler:  authHandler,
		authMiddleware: auth.NewTokenAuthMiddleware(authHandler, &cfg.Auth),
		upgrader:     upgrader,
		startTime:    time.Now(),
	}
}

// HandleWebSocket handles WebSocket upgrade requests
func (h *Handler) HandleWebSocket(c *gin.Context) {
	// Extract authentication from query params or headers
	token := c.Query("token")
	if token == "" {
		token = c.GetHeader("Authorization")
	}
	apiKey := c.GetHeader(h.config.Auth.APIKeyHeader)
	if apiKey == "" {
		apiKey = c.Query("api_key")
	}

	// Validate credentials
	creds := h.authMiddleware.ExtractFromHeaders(token, apiKey)
	
	// Check if auth is required
	if h.config.Auth.EnableAuth && !creds.IsAuthed && !creds.IsAnon {
		log.Warn().
			Str("remote_addr", c.ClientIP()).
			Err(creds.Error).
			Msg("WebSocket connection rejected: authentication required")
		c.JSON(http.StatusUnauthorized, gin.H{
			"error": "Authentication required",
			"code":  4001,
		})
		return
	}

	// Upgrade connection
	conn, err := h.upgrader.Upgrade(c.Writer, c.Request, nil)
	if err != nil {
		log.Error().
			Err(err).
			Str("remote_addr", c.ClientIP()).
			Msg("Failed to upgrade WebSocket connection")
		return
	}

	// Create client
	client := hub.NewClient(h.hub, conn, creds.UserID, creds.Roles)

	log.Info().
		Str("client_id", client.ID).
		Str("user_id", client.UserID).
		Str("remote_addr", c.ClientIP()).
		Bool("authenticated", creds.IsAuthed).
		Msg("WebSocket connection established")

	// Register client
	h.hub.Register(client)

	// Create message handler
	msgHandler := hub.NewDefaultMessageHandler(h.hub, h.config.Auth.EnableAuth, h.authHandler)

	// Start read/write pumps
	go client.WritePump()
	client.ReadPump(msgHandler)
}

// HandleHealth returns service health status
func (h *Handler) HandleHealth(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"status":    "healthy",
		"service":   "websocket-service",
		"version":   "5.0.0",
		"timestamp": time.Now().Unix(),
		"uptime":    time.Since(h.startTime).String(),
	})
}

// HandleReady returns readiness status
func (h *Handler) HandleReady(c *gin.Context) {
	// Check if hub is running
	clientCount := h.hub.GetClientCount()
	
	c.JSON(http.StatusOK, gin.H{
		"status":      "ready",
		"connections": clientCount,
	})
}

// HandleLive returns liveness status
func (h *Handler) HandleLive(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"status": "alive",
	})
}

// HandleStats returns WebSocket statistics
func (h *Handler) HandleStats(c *gin.Context) {
	stats := h.hub.GetStats()

	var memStats runtime.MemStats
	runtime.ReadMemStats(&memStats)

	c.JSON(http.StatusOK, gin.H{
		"connections": gin.H{
			"total":  stats.TotalConnections,
			"active": stats.ActiveConnections,
		},
		"subscriptions": stats.TotalSubscriptions,
		"messages": gin.H{
			"sent":     stats.MessagesSent,
			"received": stats.MessagesReceived,
		},
		"bytes": gin.H{
			"sent":     stats.BytesSent,
			"received": stats.BytesReceived,
		},
		"errors":   stats.Errors,
		"uptime":   time.Since(stats.StartTime).String(),
		"start_time": stats.StartTime.Unix(),
		"memory": gin.H{
			"alloc_mb":       memStats.Alloc / 1024 / 1024,
			"total_alloc_mb": memStats.TotalAlloc / 1024 / 1024,
			"sys_mb":         memStats.Sys / 1024 / 1024,
			"num_gc":         memStats.NumGC,
		},
		"runtime": gin.H{
			"goroutines": runtime.NumGoroutine(),
			"cpus":       runtime.NumCPU(),
			"go_version": runtime.Version(),
		},
	})
}

// HandleSubscriptions returns current subscription counts
func (h *Handler) HandleSubscriptions(c *gin.Context) {
	// This would typically iterate through subscriptions
	// For now, return total count
	stats := h.hub.GetStats()

	c.JSON(http.StatusOK, gin.H{
		"total": stats.TotalSubscriptions,
	})
}

// HandleBroadcast allows admin to broadcast messages
func (h *Handler) HandleBroadcast(c *gin.Context) {
	var req struct {
		Channel string      `json:"channel" binding:"required"`
		Symbol  string      `json:"symbol"`
		Data    interface{} `json:"data" binding:"required"`
		UserID  string      `json:"user_id"` // If set, only send to this user
	}

	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{
			"error": err.Error(),
		})
		return
	}

	// Convert data to JSON
	data, err := json.Marshal(map[string]interface{}{
		"type":      "data",
		"channel":   req.Channel,
		"symbol":    req.Symbol,
		"data":      req.Data,
		"timestamp": time.Now().UnixMilli(),
	})
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{
			"error": "Failed to marshal message",
		})
		return
	}

	if req.UserID != "" {
		h.hub.BroadcastToUser(req.UserID, data)
	} else {
		h.hub.Broadcast(&hub.BroadcastMessage{
			Channel: protocol.Channel(req.Channel),
			Symbol:  req.Symbol,
			Data:    data,
		})
	}

	c.JSON(http.StatusOK, gin.H{
		"status":  "sent",
		"channel": req.Channel,
		"symbol":  req.Symbol,
	})
}

// HandleClients returns connected client info (admin only)
func (h *Handler) HandleClients(c *gin.Context) {
	stats := h.hub.GetStats()

	c.JSON(http.StatusOK, gin.H{
		"active_connections": stats.ActiveConnections,
		"total_connections":  stats.TotalConnections,
	})
}

// HandleDisconnect disconnects a specific client (admin only)
func (h *Handler) HandleDisconnect(c *gin.Context) {
	clientID := c.Param("id")
	
	client, exists := h.hub.GetClient(clientID)
	if !exists {
		c.JSON(http.StatusNotFound, gin.H{
			"error": "Client not found",
		})
		return
	}

	// Close connection
	client.Conn.Close()
	h.hub.Unregister(client)

	c.JSON(http.StatusOK, gin.H{
		"status":    "disconnected",
		"client_id": clientID,
	})
}

// Helper to create origin checker
func makeOriginChecker(origins []string) func(*http.Request) bool {
	// Allow all origins if "*" is in the list
	for _, origin := range origins {
		if origin == "*" {
			return func(r *http.Request) bool {
				return true
			}
		}
	}

	// Check against allowed origins
	allowedOrigins := make(map[string]bool)
	for _, origin := range origins {
		allowedOrigins[origin] = true
	}

	return func(r *http.Request) bool {
		origin := r.Header.Get("Origin")
		return allowedOrigins[origin]
	}
}



package hub

import (
	"context"
	"encoding/json"
	"sync"
	"time"

	"github.com/google/uuid"
	"github.com/gorilla/websocket"
	"github.com/rs/zerolog/log"

	"github.com/maxam-capital/iq167-websocket/internal/config"
	"github.com/maxam-capital/iq167-websocket/pkg/protocol"
)

// Client represents a connected WebSocket client
type Client struct {
	ID            string
	UserID        string
	Roles         []string
	Conn          *websocket.Conn
	Hub           *Hub
	Send          chan []byte
	Subscriptions map[string]bool // channel:symbol subscriptions
	IsAuthed      bool
	ConnectedAt   time.Time
	LastActivity  time.Time
	mu            sync.RWMutex
}

// Subscription represents a topic subscription
type Subscription struct {
	Channel  protocol.Channel
	Symbol   string
	Interval string // For candles
	Depth    int    // For orderbook
}

// Hub maintains the set of active clients and broadcasts messages
type Hub struct {
	// Configuration
	config *config.WebSocketConfig

	// Registered clients
	clients    map[string]*Client
	clientsMu  sync.RWMutex

	// Channel subscriptions: channel:symbol -> set of client IDs
	subscriptions map[string]map[string]bool
	subsMu        sync.RWMutex

	// User connections: userID -> set of client IDs
	userClients map[string]map[string]bool
	userMu      sync.RWMutex

	// Channels for client management
	register   chan *Client
	unregister chan *Client

	// Channel for broadcasting messages
	broadcast chan *BroadcastMessage

	// Stats
	stats     *HubStats
	statsMu   sync.RWMutex

	// Context for shutdown
	ctx    context.Context
	cancel context.CancelFunc
}

// BroadcastMessage represents a message to broadcast
type BroadcastMessage struct {
	Channel protocol.Channel
	Symbol  string
	Data    []byte
	UserID  string // If set, only send to this user's connections
}

// HubStats holds hub statistics
type HubStats struct {
	TotalConnections   int64
	ActiveConnections  int
	TotalSubscriptions int
	MessagesSent       int64
	MessagesReceived   int64
	BytesSent          int64
	BytesReceived      int64
	Errors             int64
	StartTime          time.Time
}

// NewHub creates a new Hub
func NewHub(cfg *config.WebSocketConfig) *Hub {
	ctx, cancel := context.WithCancel(context.Background())

	return &Hub{
		config:        cfg,
		clients:       make(map[string]*Client),
		subscriptions: make(map[string]map[string]bool),
		userClients:   make(map[string]map[string]bool),
		register:      make(chan *Client, 256),
		unregister:    make(chan *Client, 256),
		broadcast:     make(chan *BroadcastMessage, 4096),
		stats: &HubStats{
			StartTime: time.Now(),
		},
		ctx:    ctx,
		cancel: cancel,
	}
}

// Run starts the hub's main loop
func (h *Hub) Run() {
	log.Info().Msg("WebSocket hub started")

	ticker := time.NewTicker(30 * time.Second)
	defer ticker.Stop()

	for {
		select {
		case <-h.ctx.Done():
			log.Info().Msg("WebSocket hub shutting down")
			h.closeAllClients()
			return

		case client := <-h.register:
			h.registerClient(client)

		case client := <-h.unregister:
			h.unregisterClient(client)

		case message := <-h.broadcast:
			h.broadcastMessage(message)

		case <-ticker.C:
			h.cleanupStaleConnections()
		}
	}
}

// Stop stops the hub
func (h *Hub) Stop() {
	h.cancel()
}

// Register registers a new client
func (h *Hub) Register(client *Client) {
	h.register <- client
}

// Unregister unregisters a client
func (h *Hub) Unregister(client *Client) {
	h.unregister <- client
}

// Broadcast sends a message to all subscribers of a channel
func (h *Hub) Broadcast(msg *BroadcastMessage) {
	select {
	case h.broadcast <- msg:
	default:
		log.Warn().Msg("Broadcast channel full, dropping message")
		h.incrementErrors()
	}
}

// BroadcastToUser sends a message to all connections of a specific user
func (h *Hub) BroadcastToUser(userID string, data []byte) {
	h.userMu.RLock()
	clientIDs, exists := h.userClients[userID]
	h.userMu.RUnlock()

	if !exists {
		return
	}

	h.clientsMu.RLock()
	for clientID := range clientIDs {
		if client, ok := h.clients[clientID]; ok {
			select {
			case client.Send <- data:
				h.incrementBytesSent(int64(len(data)))
			default:
				log.Warn().
					Str("client_id", clientID).
					Str("user_id", userID).
					Msg("Client send buffer full")
			}
		}
	}
	h.clientsMu.RUnlock()
}

// BroadcastToAll sends a message to all connected clients
func (h *Hub) BroadcastToAll(data []byte) {
	h.clientsMu.RLock()
	for _, client := range h.clients {
		select {
		case client.Send <- data:
			h.incrementBytesSent(int64(len(data)))
		default:
			log.Warn().
				Str("client_id", client.ID).
				Msg("Client send buffer full")
		}
	}
	h.clientsMu.RUnlock()
}

func (h *Hub) registerClient(client *Client) {
	h.clientsMu.Lock()
	
	// Check connection limit
	if len(h.clients) >= h.config.MaxConnections {
		h.clientsMu.Unlock()
		log.Warn().
			Str("client_id", client.ID).
			Int("max_connections", h.config.MaxConnections).
			Msg("Connection limit reached, rejecting client")
		client.Conn.Close()
		return
	}

	h.clients[client.ID] = client
	h.clientsMu.Unlock()

	// Track user connections
	if client.UserID != "" {
		h.userMu.Lock()
		if h.userClients[client.UserID] == nil {
			h.userClients[client.UserID] = make(map[string]bool)
		}
		h.userClients[client.UserID][client.ID] = true
		h.userMu.Unlock()
	}

	h.statsMu.Lock()
	h.stats.TotalConnections++
	h.stats.ActiveConnections = len(h.clients)
	h.statsMu.Unlock()

	log.Info().
		Str("client_id", client.ID).
		Str("user_id", client.UserID).
		Int("active_connections", len(h.clients)).
		Msg("Client registered")
}

func (h *Hub) unregisterClient(client *Client) {
	h.clientsMu.Lock()
	if _, ok := h.clients[client.ID]; !ok {
		h.clientsMu.Unlock()
		return
	}
	delete(h.clients, client.ID)
	h.clientsMu.Unlock()

	// Remove from user tracking
	if client.UserID != "" {
		h.userMu.Lock()
		if clients, ok := h.userClients[client.UserID]; ok {
			delete(clients, client.ID)
			if len(clients) == 0 {
				delete(h.userClients, client.UserID)
			}
		}
		h.userMu.Unlock()
	}

	// Remove all subscriptions
	client.mu.RLock()
	for subKey := range client.Subscriptions {
		h.subsMu.Lock()
		if clients, ok := h.subscriptions[subKey]; ok {
			delete(clients, client.ID)
			if len(clients) == 0 {
				delete(h.subscriptions, subKey)
			}
		}
		h.subsMu.Unlock()
	}
	client.mu.RUnlock()

	// Close send channel
	close(client.Send)

	h.statsMu.Lock()
	h.stats.ActiveConnections = len(h.clients)
	h.statsMu.Unlock()

	log.Info().
		Str("client_id", client.ID).
		Str("user_id", client.UserID).
		Int("active_connections", len(h.clients)).
		Msg("Client unregistered")
}

func (h *Hub) broadcastMessage(msg *BroadcastMessage) {
	subKey := makeSubKey(msg.Channel, msg.Symbol)

	h.subsMu.RLock()
	clientIDs, exists := h.subscriptions[subKey]
	h.subsMu.RUnlock()

	if !exists || len(clientIDs) == 0 {
		return
	}

	h.clientsMu.RLock()
	for clientID := range clientIDs {
		client, ok := h.clients[clientID]
		if !ok {
			continue
		}

		// If message is user-specific, check user ID
		if msg.UserID != "" && client.UserID != msg.UserID {
			continue
		}

		select {
		case client.Send <- msg.Data:
			h.incrementMessagesSent()
			h.incrementBytesSent(int64(len(msg.Data)))
		default:
			log.Warn().
				Str("client_id", clientID).
				Msg("Client send buffer full, dropping message")
		}
	}
	h.clientsMu.RUnlock()
}

// Subscribe subscribes a client to a channel
func (h *Hub) Subscribe(client *Client, channel protocol.Channel, symbol string) error {
	client.mu.Lock()
	if len(client.Subscriptions) >= h.config.MaxSubsPerConn {
		client.mu.Unlock()
		return ErrSubscriptionLimit
	}

	subKey := makeSubKey(channel, symbol)
	client.Subscriptions[subKey] = true
	client.mu.Unlock()

	h.subsMu.Lock()
	if h.subscriptions[subKey] == nil {
		h.subscriptions[subKey] = make(map[string]bool)
	}
	h.subscriptions[subKey][client.ID] = true
	h.subsMu.Unlock()

	h.updateSubscriptionCount()

	log.Debug().
		Str("client_id", client.ID).
		Str("channel", string(channel)).
		Str("symbol", symbol).
		Msg("Client subscribed")

	return nil
}

// Unsubscribe unsubscribes a client from a channel
func (h *Hub) Unsubscribe(client *Client, channel protocol.Channel, symbol string) {
	subKey := makeSubKey(channel, symbol)

	client.mu.Lock()
	delete(client.Subscriptions, subKey)
	client.mu.Unlock()

	h.subsMu.Lock()
	if clients, ok := h.subscriptions[subKey]; ok {
		delete(clients, client.ID)
		if len(clients) == 0 {
			delete(h.subscriptions, subKey)
		}
	}
	h.subsMu.Unlock()

	h.updateSubscriptionCount()

	log.Debug().
		Str("client_id", client.ID).
		Str("channel", string(channel)).
		Str("symbol", symbol).
		Msg("Client unsubscribed")
}

// GetClientSubscriptions returns a client's subscriptions
func (h *Hub) GetClientSubscriptions(clientID string) []string {
	h.clientsMu.RLock()
	client, ok := h.clients[clientID]
	h.clientsMu.RUnlock()

	if !ok {
		return nil
	}

	client.mu.RLock()
	defer client.mu.RUnlock()

	subs := make([]string, 0, len(client.Subscriptions))
	for sub := range client.Subscriptions {
		subs = append(subs, sub)
	}
	return subs
}

// GetSubscriberCount returns the number of subscribers for a channel
func (h *Hub) GetSubscriberCount(channel protocol.Channel, symbol string) int {
	subKey := makeSubKey(channel, symbol)

	h.subsMu.RLock()
	defer h.subsMu.RUnlock()

	if clients, ok := h.subscriptions[subKey]; ok {
		return len(clients)
	}
	return 0
}

// GetStats returns hub statistics
func (h *Hub) GetStats() HubStats {
	h.statsMu.RLock()
	defer h.statsMu.RUnlock()
	return *h.stats
}

// GetClientCount returns the number of connected clients
func (h *Hub) GetClientCount() int {
	h.clientsMu.RLock()
	defer h.clientsMu.RUnlock()
	return len(h.clients)
}

// GetClient returns a client by ID
func (h *Hub) GetClient(clientID string) (*Client, bool) {
	h.clientsMu.RLock()
	defer h.clientsMu.RUnlock()
	client, ok := h.clients[clientID]
	return client, ok
}

// AuthenticateClient updates client authentication
func (h *Hub) AuthenticateClient(clientID, userID string, roles []string) {
	h.clientsMu.Lock()
	client, ok := h.clients[clientID]
	if !ok {
		h.clientsMu.Unlock()
		return
	}

	oldUserID := client.UserID
	client.UserID = userID
	client.Roles = roles
	client.IsAuthed = true
	h.clientsMu.Unlock()

	// Update user tracking
	h.userMu.Lock()
	if oldUserID != "" && oldUserID != userID {
		if clients, ok := h.userClients[oldUserID]; ok {
			delete(clients, clientID)
			if len(clients) == 0 {
				delete(h.userClients, oldUserID)
			}
		}
	}
	if h.userClients[userID] == nil {
		h.userClients[userID] = make(map[string]bool)
	}
	h.userClients[userID][clientID] = true
	h.userMu.Unlock()

	log.Info().
		Str("client_id", clientID).
		Str("user_id", userID).
		Msg("Client authenticated")
}

func (h *Hub) closeAllClients() {
	h.clientsMu.Lock()
	defer h.clientsMu.Unlock()

	for _, client := range h.clients {
		client.Conn.Close()
	}
}

func (h *Hub) cleanupStaleConnections() {
	now := time.Now()
	staleThreshold := 5 * time.Minute

	h.clientsMu.RLock()
	var staleClients []*Client
	for _, client := range h.clients {
		if now.Sub(client.LastActivity) > staleThreshold {
			staleClients = append(staleClients, client)
		}
	}
	h.clientsMu.RUnlock()

	for _, client := range staleClients {
		log.Info().
			Str("client_id", client.ID).
			Str("user_id", client.UserID).
			Time("last_activity", client.LastActivity).
			Msg("Closing stale connection")
		client.Conn.Close()
		h.Unregister(client)
	}
}

func (h *Hub) updateSubscriptionCount() {
	h.subsMu.RLock()
	count := 0
	for _, clients := range h.subscriptions {
		count += len(clients)
	}
	h.subsMu.RUnlock()

	h.statsMu.Lock()
	h.stats.TotalSubscriptions = count
	h.statsMu.Unlock()
}

func (h *Hub) incrementMessagesSent() {
	h.statsMu.Lock()
	h.stats.MessagesSent++
	h.statsMu.Unlock()
}

func (h *Hub) IncrementMessagesReceived() {
	h.statsMu.Lock()
	h.stats.MessagesReceived++
	h.statsMu.Unlock()
}

func (h *Hub) incrementBytesSent(n int64) {
	h.statsMu.Lock()
	h.stats.BytesSent += n
	h.statsMu.Unlock()
}

func (h *Hub) IncrementBytesReceived(n int64) {
	h.statsMu.Lock()
	h.stats.BytesReceived += n
	h.statsMu.Unlock()
}

func (h *Hub) incrementErrors() {
	h.statsMu.Lock()
	h.stats.Errors++
	h.statsMu.Unlock()
}

// Helper functions

func makeSubKey(channel protocol.Channel, symbol string) string {
	if symbol == "" {
		return string(channel)
	}
	return string(channel) + ":" + symbol
}

// NewClient creates a new client
func NewClient(hub *Hub, conn *websocket.Conn, userID string, roles []string) *Client {
	now := time.Now()
	return &Client{
		ID:            uuid.New().String(),
		UserID:        userID,
		Roles:         roles,
		Conn:          conn,
		Hub:           hub,
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		IsAuthed:      userID != "",
		ConnectedAt:   now,
		LastActivity:  now,
	}
}

// SendMessage sends a message to the client
func (c *Client) SendMessage(msg *protocol.Message) error {
	data, err := json.Marshal(msg)
	if err != nil {
		return err
	}

	select {
	case c.Send <- data:
		return nil
	default:
		return ErrSendBufferFull
	}
}

// UpdateActivity updates the client's last activity time
func (c *Client) UpdateActivity() {
	c.mu.Lock()
	c.LastActivity = time.Now()
	c.mu.Unlock()
}

// GetSubscriptionCount returns the number of subscriptions
func (c *Client) GetSubscriptionCount() int {
	c.mu.RLock()
	defer c.mu.RUnlock()
	return len(c.Subscriptions)
}

// HasRole checks if client has a specific role
func (c *Client) HasRole(role string) bool {
	for _, r := range c.Roles {
		if r == role {
			return true
		}
	}
	return false
}

// Errors
var (
	ErrSubscriptionLimit = &HubError{Code: protocol.ErrCodeSubscriptionLimit, Message: "Subscription limit reached"}
	ErrSendBufferFull    = &HubError{Code: protocol.ErrCodeInternalError, Message: "Send buffer full"}
)

// HubError represents a hub error
type HubError struct {
	Code    int
	Message string
}

func (e *HubError) Error() string {
	return e.Message
}

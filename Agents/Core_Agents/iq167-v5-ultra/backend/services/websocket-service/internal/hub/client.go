package hub

import (
	"encoding/json"
	"time"

	"github.com/gorilla/websocket"
	"github.com/rs/zerolog/log"

	"github.com/maxam-capital/iq167-websocket/internal/config"
	"github.com/maxam-capital/iq167-websocket/pkg/protocol"
)

// ClientHandler handles individual client connections
type ClientHandler struct {
	config *config.WebSocketConfig
	hub    *Hub
}

// NewClientHandler creates a new client handler
func NewClientHandler(cfg *config.WebSocketConfig, hub *Hub) *ClientHandler {
	return &ClientHandler{
		config: cfg,
		hub:    hub,
	}
}

// ReadPump pumps messages from the WebSocket connection to the hub
func (c *Client) ReadPump(handler MessageHandler) {
	defer func() {
		c.Hub.Unregister(c)
		c.Conn.Close()
	}()

	c.Conn.SetReadLimit(c.Hub.config.MaxMessageSize)
	c.Conn.SetReadDeadline(time.Now().Add(c.Hub.config.PongTimeout))
	c.Conn.SetPongHandler(func(string) error {
		c.Conn.SetReadDeadline(time.Now().Add(c.Hub.config.PongTimeout))
		c.UpdateActivity()
		return nil
	})

	for {
		_, message, err := c.Conn.ReadMessage()
		if err != nil {
			if websocket.IsUnexpectedCloseError(err, websocket.CloseGoingAway, websocket.CloseAbnormalClosure, websocket.CloseNormalClosure) {
				log.Error().
					Err(err).
					Str("client_id", c.ID).
					Str("user_id", c.UserID).
					Msg("WebSocket read error")
			}
			break
		}

		c.UpdateActivity()
		c.Hub.IncrementMessagesReceived()
		c.Hub.IncrementBytesReceived(int64(len(message)))

		// Parse and handle message
		var msg protocol.Message
		if err := json.Unmarshal(message, &msg); err != nil {
			log.Warn().
				Err(err).
				Str("client_id", c.ID).
				Msg("Invalid message format")
			c.sendError(protocol.ErrCodeInvalidMessage, "Invalid message format", err.Error())
			continue
		}

		// Handle message
		handler.HandleMessage(c, &msg)
	}
}

// WritePump pumps messages from the hub to the WebSocket connection
func (c *Client) WritePump() {
	ticker := time.NewTicker(c.Hub.config.PingInterval)
	defer func() {
		ticker.Stop()
		c.Conn.Close()
	}()

	for {
		select {
		case message, ok := <-c.Send:
			c.Conn.SetWriteDeadline(time.Now().Add(c.Hub.config.WriteTimeout))
			if !ok {
				// Hub closed the channel
				c.Conn.WriteMessage(websocket.CloseMessage, []byte{})
				return
			}

			w, err := c.Conn.NextWriter(websocket.TextMessage)
			if err != nil {
				log.Error().
					Err(err).
					Str("client_id", c.ID).
					Msg("Failed to get writer")
				return
			}

			w.Write(message)

			// Batch write any queued messages
			n := len(c.Send)
			for i := 0; i < n; i++ {
				w.Write([]byte{'\n'})
				w.Write(<-c.Send)
			}

			if err := w.Close(); err != nil {
				log.Error().
					Err(err).
					Str("client_id", c.ID).
					Msg("Failed to close writer")
				return
			}

		case <-ticker.C:
			c.Conn.SetWriteDeadline(time.Now().Add(c.Hub.config.WriteTimeout))
			if err := c.Conn.WriteMessage(websocket.PingMessage, nil); err != nil {
				log.Error().
					Err(err).
					Str("client_id", c.ID).
					Msg("Failed to send ping")
				return
			}
		}
	}
}

// sendError sends an error message to the client
func (c *Client) sendError(code int, message, details string) {
	errMsg := protocol.NewErrorMessage(code, message, details)
	if err := c.SendMessage(errMsg); err != nil {
		log.Error().
			Err(err).
			Str("client_id", c.ID).
			Int("error_code", code).
			Msg("Failed to send error message")
	}
}

// MessageHandler interface for handling messages
type MessageHandler interface {
	HandleMessage(client *Client, msg *protocol.Message)
}

// DefaultMessageHandler handles WebSocket messages
type DefaultMessageHandler struct {
	hub          *Hub
	authRequired bool
	authHandler  AuthHandler
}

// AuthHandler interface for authentication
type AuthHandler interface {
	ValidateToken(token string) (userID string, roles []string, err error)
	ValidateAPIKey(apiKey string) (userID string, roles []string, err error)
}

// NewDefaultMessageHandler creates a new default message handler
func NewDefaultMessageHandler(hub *Hub, authRequired bool, authHandler AuthHandler) *DefaultMessageHandler {
	return &DefaultMessageHandler{
		hub:          hub,
		authRequired: authRequired,
		authHandler:  authHandler,
	}
}

// HandleMessage handles incoming WebSocket messages
func (h *DefaultMessageHandler) HandleMessage(client *Client, msg *protocol.Message) {
	switch msg.Type {
	case protocol.TypePing:
		h.handlePing(client, msg)

	case protocol.TypeAuthenticate:
		h.handleAuthenticate(client, msg)

	case protocol.TypeSubscribe:
		h.handleSubscribe(client, msg)

	case protocol.TypeUnsubscribe:
		h.handleUnsubscribe(client, msg)

	case protocol.TypeRequest:
		h.handleRequest(client, msg)

	default:
		log.Warn().
			Str("client_id", client.ID).
			Str("type", string(msg.Type)).
			Msg("Unknown message type")
		client.sendError(protocol.ErrCodeInvalidMessage, "Unknown message type", string(msg.Type))
	}
}

func (h *DefaultMessageHandler) handlePing(client *Client, msg *protocol.Message) {
	response := protocol.NewMessage(protocol.TypePong)
	response.ID = msg.ID

	heartbeat := &protocol.HeartbeatData{
		ServerTime:    time.Now().UnixMilli(),
		Subscriptions: client.GetSubscriptionCount(),
	}
	data, _ := json.Marshal(heartbeat)
	response.Data = data

	client.SendMessage(response)
}

func (h *DefaultMessageHandler) handleAuthenticate(client *Client, msg *protocol.Message) {
	if client.IsAuthed {
		response := protocol.NewMessage(protocol.TypeAuthenticated)
		response.ID = msg.ID
		authResp := &protocol.AuthenticatedResponse{
			UserID: client.UserID,
			Roles:  client.Roles,
		}
		data, _ := json.Marshal(authResp)
		response.Data = data
		client.SendMessage(response)
		return
	}

	var authReq protocol.AuthenticateRequest
	if err := json.Unmarshal(msg.Data, &authReq); err != nil {
		client.sendError(protocol.ErrCodeInvalidMessage, "Invalid auth request", err.Error())
		return
	}

	var userID string
	var roles []string
	var err error

	if authReq.Token != "" {
		userID, roles, err = h.authHandler.ValidateToken(authReq.Token)
	} else if authReq.APIKey != "" {
		userID, roles, err = h.authHandler.ValidateAPIKey(authReq.APIKey)
	} else {
		client.sendError(protocol.ErrCodeBadRequest, "Token or API key required", "")
		return
	}

	if err != nil {
		log.Warn().
			Err(err).
			Str("client_id", client.ID).
			Msg("Authentication failed")
		client.sendError(protocol.ErrCodeUnauthorized, "Authentication failed", err.Error())
		return
	}

	// Update client authentication
	h.hub.AuthenticateClient(client.ID, userID, roles)

	// Send success response
	response := protocol.NewMessage(protocol.TypeAuthenticated)
	response.ID = msg.ID
	authResp := &protocol.AuthenticatedResponse{
		UserID: userID,
		Roles:  roles,
	}
	data, _ := json.Marshal(authResp)
	response.Data = data
	client.SendMessage(response)

	log.Info().
		Str("client_id", client.ID).
		Str("user_id", userID).
		Msg("Client authenticated via WebSocket")
}

func (h *DefaultMessageHandler) handleSubscribe(client *Client, msg *protocol.Message) {
	// Check auth requirement
	if h.authRequired && !client.IsAuthed {
		client.sendError(protocol.ErrCodeAuthRequired, "Authentication required", "")
		return
	}

	var subReq protocol.SubscribeRequest
	if err := json.Unmarshal(msg.Data, &subReq); err != nil {
		client.sendError(protocol.ErrCodeInvalidMessage, "Invalid subscribe request", err.Error())
		return
	}

	// Validate channel
	if !isValidChannel(subReq.Channel) {
		client.sendError(protocol.ErrCodeInvalidChannel, "Invalid channel", string(subReq.Channel))
		return
	}

	// Check if channel requires auth
	if requiresAuth(subReq.Channel) && !client.IsAuthed {
		client.sendError(protocol.ErrCodeAuthRequired, "This channel requires authentication", string(subReq.Channel))
		return
	}

	subscribedSymbols := make([]string, 0, len(subReq.Symbols))

	if len(subReq.Symbols) == 0 {
		// Subscribe to channel without symbol (e.g., notifications)
		if err := h.hub.Subscribe(client, subReq.Channel, ""); err != nil {
			client.sendError(protocol.ErrCodeSubscriptionLimit, err.Error(), "")
			return
		}
		subscribedSymbols = append(subscribedSymbols, "*")
	} else {
		// Subscribe to each symbol
		for _, symbol := range subReq.Symbols {
			if err := h.hub.Subscribe(client, subReq.Channel, symbol); err != nil {
				log.Warn().
					Err(err).
					Str("client_id", client.ID).
					Str("channel", string(subReq.Channel)).
					Str("symbol", symbol).
					Msg("Failed to subscribe")
				continue
			}
			subscribedSymbols = append(subscribedSymbols, symbol)
		}
	}

	// Send confirmation
	response := protocol.NewMessage(protocol.TypeSubscribed)
	response.ID = msg.ID
	subResp := &protocol.SubscribedResponse{
		Channel: subReq.Channel,
		Symbols: subscribedSymbols,
	}
	data, _ := json.Marshal(subResp)
	response.Data = data
	client.SendMessage(response)

	log.Debug().
		Str("client_id", client.ID).
		Str("channel", string(subReq.Channel)).
		Strs("symbols", subscribedSymbols).
		Msg("Client subscribed")
}

func (h *DefaultMessageHandler) handleUnsubscribe(client *Client, msg *protocol.Message) {
	var unsubReq protocol.UnsubscribeRequest
	if err := json.Unmarshal(msg.Data, &unsubReq); err != nil {
		client.sendError(protocol.ErrCodeInvalidMessage, "Invalid unsubscribe request", err.Error())
		return
	}

	if len(unsubReq.Symbols) == 0 {
		h.hub.Unsubscribe(client, unsubReq.Channel, "")
	} else {
		for _, symbol := range unsubReq.Symbols {
			h.hub.Unsubscribe(client, unsubReq.Channel, symbol)
		}
	}

	// Send confirmation
	response := protocol.NewMessage(protocol.TypeUnsubscribed)
	response.ID = msg.ID
	response.Channel = unsubReq.Channel
	client.SendMessage(response)

	log.Debug().
		Str("client_id", client.ID).
		Str("channel", string(unsubReq.Channel)).
		Strs("symbols", unsubReq.Symbols).
		Msg("Client unsubscribed")
}

func (h *DefaultMessageHandler) handleRequest(client *Client, msg *protocol.Message) {
	// Request/response pattern for one-off data requests
	// This would typically forward to backend services
	log.Debug().
		Str("client_id", client.ID).
		Str("request_id", msg.ID).
		Msg("Request received")

	// For now, send not implemented response
	response := protocol.NewMessage(protocol.TypeResponse)
	response.ID = msg.ID
	response.Error = &protocol.ErrorInfo{
		Code:    protocol.ErrCodeInternalError,
		Message: "Request handling not implemented",
	}
	client.SendMessage(response)
}

// Helper functions

func isValidChannel(channel protocol.Channel) bool {
	switch channel {
	case protocol.ChannelTicker,
		protocol.ChannelTrades,
		protocol.ChannelOrderbook,
		protocol.ChannelCandles,
		protocol.ChannelOrders,
		protocol.ChannelPositions,
		protocol.ChannelPortfolio,
		protocol.ChannelAgentSignals,
		protocol.ChannelSentiment,
		protocol.ChannelNotifications:
		return true
	default:
		return false
	}
}

func requiresAuth(channel protocol.Channel) bool {
	switch channel {
	case protocol.ChannelOrders,
		protocol.ChannelPositions,
		protocol.ChannelPortfolio,
		protocol.ChannelNotifications:
		return true
	default:
		return false
	}
}

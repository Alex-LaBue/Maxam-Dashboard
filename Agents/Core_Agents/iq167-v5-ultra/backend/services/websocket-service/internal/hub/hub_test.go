package hub

import (
	"sync"
	"testing"
	"time"

	"github.com/gorilla/websocket"

	"github.com/maxam-capital/iq167-websocket/internal/config"
	"github.com/maxam-capital/iq167-websocket/pkg/protocol"
)

func newTestConfig() *config.WebSocketConfig {
	return &config.WebSocketConfig{
		ReadBufferSize:    4096,
		WriteBufferSize:   4096,
		MaxMessageSize:    65536,
		PingInterval:      30 * time.Second,
		PongTimeout:       60 * time.Second,
		WriteTimeout:      10 * time.Second,
		MaxConnections:    1000,
		MaxSubsPerConn:    100,
		EnableCompression: false,
		Origins:           []string{"*"},
	}
}

func TestNewHub(t *testing.T) {
	cfg := newTestConfig()
	hub := NewHub(cfg)

	if hub == nil {
		t.Fatal("Expected non-nil hub")
	}

	if hub.clients == nil {
		t.Error("Expected clients map to be initialized")
	}

	if hub.subscriptions == nil {
		t.Error("Expected subscriptions map to be initialized")
	}

	if hub.stats == nil {
		t.Error("Expected stats to be initialized")
	}
}

func TestHub_RegisterUnregister(t *testing.T) {
	cfg := newTestConfig()
	hub := NewHub(cfg)
	go hub.Run()
	defer hub.Stop()

	// Create mock client
	client := &Client{
		ID:            "test-client-1",
		UserID:        "user-1",
		Roles:         []string{"user"},
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		ConnectedAt:   time.Now(),
		LastActivity:  time.Now(),
		Hub:           hub,
	}

	// Register client
	hub.register <- client
	time.Sleep(10 * time.Millisecond)

	if hub.GetClientCount() != 1 {
		t.Errorf("Expected 1 client, got %d", hub.GetClientCount())
	}

	// Unregister client
	hub.unregister <- client
	time.Sleep(10 * time.Millisecond)

	if hub.GetClientCount() != 0 {
		t.Errorf("Expected 0 clients, got %d", hub.GetClientCount())
	}
}

func TestHub_Subscribe(t *testing.T) {
	cfg := newTestConfig()
	hub := NewHub(cfg)

	client := &Client{
		ID:            "test-client",
		UserID:        "user-1",
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		Hub:           hub,
	}

	// Subscribe to channel
	err := hub.Subscribe(client, protocol.ChannelTicker, "SOL")
	if err != nil {
		t.Fatalf("Failed to subscribe: %v", err)
	}

	// Check subscription count
	count := hub.GetSubscriberCount(protocol.ChannelTicker, "SOL")
	if count != 1 {
		t.Errorf("Expected 1 subscriber, got %d", count)
	}

	// Check client subscriptions
	if client.GetSubscriptionCount() != 1 {
		t.Errorf("Expected 1 subscription, got %d", client.GetSubscriptionCount())
	}
}

func TestHub_SubscriptionLimit(t *testing.T) {
	cfg := newTestConfig()
	cfg.MaxSubsPerConn = 3
	hub := NewHub(cfg)

	client := &Client{
		ID:            "test-client",
		UserID:        "user-1",
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		Hub:           hub,
	}

	// Subscribe up to limit
	for i := 0; i < 3; i++ {
		err := hub.Subscribe(client, protocol.ChannelTicker, string(rune('A'+i)))
		if err != nil {
			t.Fatalf("Failed to subscribe %d: %v", i, err)
		}
	}

	// Try to exceed limit
	err := hub.Subscribe(client, protocol.ChannelTicker, "D")
	if err != ErrSubscriptionLimit {
		t.Errorf("Expected ErrSubscriptionLimit, got %v", err)
	}
}

func TestHub_Unsubscribe(t *testing.T) {
	cfg := newTestConfig()
	hub := NewHub(cfg)

	client := &Client{
		ID:            "test-client",
		UserID:        "user-1",
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		Hub:           hub,
	}

	// Subscribe
	hub.Subscribe(client, protocol.ChannelTicker, "SOL")

	// Unsubscribe
	hub.Unsubscribe(client, protocol.ChannelTicker, "SOL")

	// Check subscription removed
	count := hub.GetSubscriberCount(protocol.ChannelTicker, "SOL")
	if count != 0 {
		t.Errorf("Expected 0 subscribers, got %d", count)
	}

	if client.GetSubscriptionCount() != 0 {
		t.Errorf("Expected 0 subscriptions, got %d", client.GetSubscriptionCount())
	}
}

func TestHub_GetStats(t *testing.T) {
	cfg := newTestConfig()
	hub := NewHub(cfg)

	stats := hub.GetStats()

	if stats.ActiveConnections != 0 {
		t.Errorf("Expected 0 active connections, got %d", stats.ActiveConnections)
	}

	if stats.StartTime.IsZero() {
		t.Error("Expected StartTime to be set")
	}
}

func TestHub_AuthenticateClient(t *testing.T) {
	cfg := newTestConfig()
	hub := NewHub(cfg)
	go hub.Run()
	defer hub.Stop()

	client := &Client{
		ID:            "test-client",
		UserID:        "",
		Roles:         nil,
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		IsAuthed:      false,
		Hub:           hub,
	}

	// Register client
	hub.register <- client
	time.Sleep(10 * time.Millisecond)

	// Authenticate
	hub.AuthenticateClient(client.ID, "user-123", []string{"admin", "trader"})

	// Check client is updated
	updatedClient, _ := hub.GetClient(client.ID)
	if updatedClient.UserID != "user-123" {
		t.Errorf("Expected UserID 'user-123', got '%s'", updatedClient.UserID)
	}

	if !updatedClient.IsAuthed {
		t.Error("Expected client to be authenticated")
	}
}

func TestHub_BroadcastToUser(t *testing.T) {
	cfg := newTestConfig()
	hub := NewHub(cfg)
	go hub.Run()
	defer hub.Stop()

	// Create clients for same user
	client1 := &Client{
		ID:            "client-1",
		UserID:        "user-1",
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		Hub:           hub,
	}
	client2 := &Client{
		ID:            "client-2",
		UserID:        "user-1",
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		Hub:           hub,
	}
	client3 := &Client{
		ID:            "client-3",
		UserID:        "user-2",
		Send:          make(chan []byte, 256),
		Subscriptions: make(map[string]bool),
		Hub:           hub,
	}

	// Register clients
	hub.register <- client1
	hub.register <- client2
	hub.register <- client3
	time.Sleep(20 * time.Millisecond)

	// Broadcast to user-1
	data := []byte(`{"test": "data"}`)
	hub.BroadcastToUser("user-1", data)
	time.Sleep(10 * time.Millisecond)

	// Check that user-1's clients received the message
	select {
	case msg := <-client1.Send:
		if string(msg) != string(data) {
			t.Errorf("Client1 received wrong message")
		}
	default:
		t.Error("Client1 should have received message")
	}

	select {
	case msg := <-client2.Send:
		if string(msg) != string(data) {
			t.Errorf("Client2 received wrong message")
		}
	default:
		t.Error("Client2 should have received message")
	}

	// Check that user-2's client did not receive
	select {
	case <-client3.Send:
		t.Error("Client3 should not have received message")
	default:
		// Expected
	}
}

func TestClient_HasRole(t *testing.T) {
	client := &Client{
		Roles: []string{"admin", "trader"},
	}

	if !client.HasRole("admin") {
		t.Error("Expected HasRole('admin') to be true")
	}

	if client.HasRole("superuser") {
		t.Error("Expected HasRole('superuser') to be false")
	}
}

func TestMakeSubKey(t *testing.T) {
	tests := []struct {
		channel protocol.Channel
		symbol  string
		want    string
	}{
		{protocol.ChannelTicker, "SOL", "ticker:SOL"},
		{protocol.ChannelTicker, "", "ticker"},
		{protocol.ChannelOrders, "BTC", "orders:BTC"},
	}

	for _, tt := range tests {
		got := makeSubKey(tt.channel, tt.symbol)
		if got != tt.want {
			t.Errorf("makeSubKey(%s, %s) = %s, want %s", tt.channel, tt.symbol, got, tt.want)
		}
	}
}

func TestHub_Concurrent(t *testing.T) {
	cfg := newTestConfig()
	cfg.MaxConnections = 100
	hub := NewHub(cfg)
	go hub.Run()
	defer hub.Stop()

	var wg sync.WaitGroup
	clientCount := 50

	// Create and register clients concurrently
	for i := 0; i < clientCount; i++ {
		wg.Add(1)
		go func(idx int) {
			defer wg.Done()
			client := &Client{
				ID:            "client-" + string(rune(idx)),
				UserID:        "user-" + string(rune(idx%10)),
				Send:          make(chan []byte, 256),
				Subscriptions: make(map[string]bool),
				Hub:           hub,
			}
			hub.register <- client
			time.Sleep(5 * time.Millisecond)

			// Subscribe to a channel
			hub.Subscribe(client, protocol.ChannelTicker, "SOL")
		}(i)
	}

	wg.Wait()
	time.Sleep(50 * time.Millisecond)

	count := hub.GetClientCount()
	if count != clientCount {
		t.Errorf("Expected %d clients, got %d", clientCount, count)
	}

	subCount := hub.GetSubscriberCount(protocol.ChannelTicker, "SOL")
	if subCount != clientCount {
		t.Errorf("Expected %d subscribers, got %d", clientCount, subCount)
	}
}

// MockConn implements a minimal websocket.Conn interface for testing
type MockConn struct {
	*websocket.Conn
	closed bool
}

func (m *MockConn) Close() error {
	m.closed = true
	return nil
}

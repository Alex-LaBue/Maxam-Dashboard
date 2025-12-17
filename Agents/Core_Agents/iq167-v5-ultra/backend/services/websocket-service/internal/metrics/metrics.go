package metrics

import (
	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promauto"
)

var (
	// Connection metrics
	WebSocketConnectionsTotal = promauto.NewCounter(prometheus.CounterOpts{
		Name: "websocket_connections_total",
		Help: "Total number of WebSocket connections established",
	})

	WebSocketConnectionsActive = promauto.NewGauge(prometheus.GaugeOpts{
		Name: "websocket_connections_active",
		Help: "Number of active WebSocket connections",
	})

	WebSocketConnectionDuration = promauto.NewHistogram(prometheus.HistogramOpts{
		Name:    "websocket_connection_duration_seconds",
		Help:    "Duration of WebSocket connections in seconds",
		Buckets: prometheus.ExponentialBuckets(1, 2, 15), // 1s to ~9h
	})

	// Message metrics
	WebSocketMessagesReceived = promauto.NewCounterVec(prometheus.CounterOpts{
		Name: "websocket_messages_received_total",
		Help: "Total number of messages received",
	}, []string{"type"})

	WebSocketMessagesSent = promauto.NewCounterVec(prometheus.CounterOpts{
		Name: "websocket_messages_sent_total",
		Help: "Total number of messages sent",
	}, []string{"type", "channel"})

	WebSocketBytesReceived = promauto.NewCounter(prometheus.CounterOpts{
		Name: "websocket_bytes_received_total",
		Help: "Total bytes received over WebSocket",
	})

	WebSocketBytesSent = promauto.NewCounter(prometheus.CounterOpts{
		Name: "websocket_bytes_sent_total",
		Help: "Total bytes sent over WebSocket",
	})

	// Subscription metrics
	WebSocketSubscriptions = promauto.NewGaugeVec(prometheus.GaugeOpts{
		Name: "websocket_subscriptions",
		Help: "Number of active subscriptions by channel",
	}, []string{"channel"})

	WebSocketSubscriptionsTotal = promauto.NewGauge(prometheus.GaugeOpts{
		Name: "websocket_subscriptions_total",
		Help: "Total number of active subscriptions",
	})

	// Authentication metrics
	WebSocketAuthAttempts = promauto.NewCounterVec(prometheus.CounterOpts{
		Name: "websocket_auth_attempts_total",
		Help: "Total number of authentication attempts",
	}, []string{"method", "result"}) // method: jwt, api_key; result: success, failure

	// Error metrics
	WebSocketErrors = promauto.NewCounterVec(prometheus.CounterOpts{
		Name: "websocket_errors_total",
		Help: "Total number of WebSocket errors",
	}, []string{"type"})

	// Latency metrics
	WebSocketMessageLatency = promauto.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "websocket_message_latency_seconds",
		Help:    "Message processing latency in seconds",
		Buckets: prometheus.ExponentialBuckets(0.0001, 2, 15), // 0.1ms to ~3s
	}, []string{"type"})

	WebSocketBroadcastLatency = promauto.NewHistogram(prometheus.HistogramOpts{
		Name:    "websocket_broadcast_latency_seconds",
		Help:    "Broadcast latency in seconds",
		Buckets: prometheus.ExponentialBuckets(0.0001, 2, 12), // 0.1ms to ~400ms
	})

	// Queue metrics
	WebSocketSendQueueSize = promauto.NewHistogram(prometheus.HistogramOpts{
		Name:    "websocket_send_queue_size",
		Help:    "Size of client send queues",
		Buckets: prometheus.LinearBuckets(0, 10, 26), // 0 to 250
	})

	WebSocketBroadcastQueueSize = promauto.NewGauge(prometheus.GaugeOpts{
		Name: "websocket_broadcast_queue_size",
		Help: "Size of broadcast queue",
	})

	// Client metrics
	WebSocketClientsByUser = promauto.NewGauge(prometheus.GaugeOpts{
		Name: "websocket_unique_users",
		Help: "Number of unique authenticated users connected",
	})

	WebSocketAnonymousClients = promauto.NewGauge(prometheus.GaugeOpts{
		Name: "websocket_anonymous_clients",
		Help: "Number of anonymous clients connected",
	})
)

// RecordConnection records a new WebSocket connection
func RecordConnection() {
	WebSocketConnectionsTotal.Inc()
	WebSocketConnectionsActive.Inc()
}

// RecordDisconnection records a WebSocket disconnection
func RecordDisconnection(duration float64) {
	WebSocketConnectionsActive.Dec()
	WebSocketConnectionDuration.Observe(duration)
}

// RecordMessageReceived records a received message
func RecordMessageReceived(msgType string, bytes int) {
	WebSocketMessagesReceived.WithLabelValues(msgType).Inc()
	WebSocketBytesReceived.Add(float64(bytes))
}

// RecordMessageSent records a sent message
func RecordMessageSent(msgType, channel string, bytes int) {
	WebSocketMessagesSent.WithLabelValues(msgType, channel).Inc()
	WebSocketBytesSent.Add(float64(bytes))
}

// RecordSubscription records a subscription change
func RecordSubscription(channel string, delta float64) {
	WebSocketSubscriptions.WithLabelValues(channel).Add(delta)
	WebSocketSubscriptionsTotal.Add(delta)
}

// RecordAuthAttempt records an authentication attempt
func RecordAuthAttempt(method string, success bool) {
	result := "failure"
	if success {
		result = "success"
	}
	WebSocketAuthAttempts.WithLabelValues(method, result).Inc()
}

// RecordError records an error
func RecordError(errorType string) {
	WebSocketErrors.WithLabelValues(errorType).Inc()
}

// RecordMessageLatency records message processing latency
func RecordMessageLatency(msgType string, seconds float64) {
	WebSocketMessageLatency.WithLabelValues(msgType).Observe(seconds)
}

// RecordBroadcastLatency records broadcast latency
func RecordBroadcastLatency(seconds float64) {
	WebSocketBroadcastLatency.Observe(seconds)
}

// UpdateQueueSize updates queue size metrics
func UpdateQueueSize(sendSize int, broadcastSize int) {
	WebSocketSendQueueSize.Observe(float64(sendSize))
	WebSocketBroadcastQueueSize.Set(float64(broadcastSize))
}

// UpdateUserCounts updates user count metrics
func UpdateUserCounts(uniqueUsers, anonymousClients int) {
	WebSocketClientsByUser.Set(float64(uniqueUsers))
	WebSocketAnonymousClients.Set(float64(anonymousClients))
}

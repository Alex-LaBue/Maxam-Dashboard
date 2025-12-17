package proxy

import (
	"testing"
	"time"
)

func TestNewCircuitBreaker(t *testing.T) {
	cb := NewCircuitBreaker(5, 30*time.Second)
	if cb == nil {
		t.Fatal("Expected non-nil CircuitBreaker")
	}

	if cb.threshold != 5 {
		t.Errorf("Expected threshold 5, got %d", cb.threshold)
	}

	if cb.resetTimeout != 30*time.Second {
		t.Errorf("Expected resetTimeout 30s, got %v", cb.resetTimeout)
	}

	if cb.state != CircuitClosed {
		t.Errorf("Expected initial state CircuitClosed, got %d", cb.state)
	}
}

func TestCircuitBreaker_Allow_Closed(t *testing.T) {
	cb := NewCircuitBreaker(5, 30*time.Second)

	// Should allow when closed
	if !cb.Allow() {
		t.Error("Expected Allow() to return true when circuit is closed")
	}
}

func TestCircuitBreaker_RecordSuccess(t *testing.T) {
	cb := NewCircuitBreaker(5, 30*time.Second)

	cb.RecordSuccess()
	if cb.successes != 1 {
		t.Errorf("Expected successes 1, got %d", cb.successes)
	}
}

func TestCircuitBreaker_RecordFailure(t *testing.T) {
	cb := NewCircuitBreaker(3, 30*time.Second)

	// Record failures up to threshold
	cb.RecordFailure()
	cb.RecordFailure()

	if cb.state != CircuitClosed {
		t.Error("Expected circuit to remain closed before threshold")
	}

	// Third failure should trip the circuit
	cb.RecordFailure()

	if cb.state != CircuitOpen {
		t.Error("Expected circuit to open after reaching threshold")
	}
}

func TestCircuitBreaker_Allow_Open(t *testing.T) {
	cb := NewCircuitBreaker(1, time.Hour) // Long timeout

	// Trip the circuit
	cb.RecordFailure()

	// Should not allow when open
	if cb.Allow() {
		t.Error("Expected Allow() to return false when circuit is open")
	}
}

func TestCircuitBreaker_IsOpen(t *testing.T) {
	cb := NewCircuitBreaker(1, time.Hour)

	if cb.IsOpen() {
		t.Error("Expected IsOpen() false initially")
	}

	cb.RecordFailure()

	if !cb.IsOpen() {
		t.Error("Expected IsOpen() true after failure")
	}
}

func TestCircuitBreaker_HalfOpen(t *testing.T) {
	cb := NewCircuitBreaker(1, 10*time.Millisecond) // Short timeout

	// Trip the circuit
	cb.RecordFailure()

	if cb.Allow() {
		t.Error("Expected Allow() false immediately after opening")
	}

	// Wait for reset timeout
	time.Sleep(15 * time.Millisecond)

	// Should transition to half-open and allow one request
	if !cb.Allow() {
		t.Error("Expected Allow() true after timeout (half-open)")
	}

	if cb.state != CircuitHalfOpen {
		t.Errorf("Expected state CircuitHalfOpen, got %d", cb.state)
	}
}

func TestCircuitBreaker_HalfOpen_Success(t *testing.T) {
	cb := NewCircuitBreaker(1, 10*time.Millisecond)

	// Trip the circuit
	cb.RecordFailure()

	// Wait for reset timeout to go half-open
	time.Sleep(15 * time.Millisecond)
	cb.Allow() // This transitions to half-open

	// Record success - should close circuit
	cb.RecordSuccess()

	if cb.state != CircuitClosed {
		t.Errorf("Expected state CircuitClosed after success in half-open, got %d", cb.state)
	}

	if cb.failures != 0 {
		t.Errorf("Expected failures reset to 0, got %d", cb.failures)
	}
}

func TestCircuitBreaker_Concurrent(t *testing.T) {
	cb := NewCircuitBreaker(100, 30*time.Second)

	done := make(chan bool)

	// Simulate concurrent requests
	for i := 0; i < 50; i++ {
		go func() {
			cb.Allow()
			cb.RecordSuccess()
			done <- true
		}()
	}

	// Wait for all goroutines
	for i := 0; i < 50; i++ {
		<-done
	}

	if cb.successes != 50 {
		t.Errorf("Expected 50 successes, got %d", cb.successes)
	}
}

func TestServiceHealth(t *testing.T) {
	sh := ServiceHealth{
		Healthy:     true,
		Latency:     100 * time.Millisecond,
		LastCheck:   time.Now(),
		Error:       "",
		CircuitOpen: false,
	}

	if !sh.Healthy {
		t.Error("Expected Healthy true")
	}

	if sh.Latency != 100*time.Millisecond {
		t.Errorf("Expected Latency 100ms, got %v", sh.Latency)
	}

	if sh.CircuitOpen {
		t.Error("Expected CircuitOpen false")
	}
}

func TestAggregatedResponse(t *testing.T) {
	resp := AggregatedResponse{
		Data: map[string]interface{}{
			"service1": map[string]string{"key": "value"},
		},
		Errors: []ServiceError{
			{Service: "service2", Error: "connection refused"},
		},
	}

	if len(resp.Data) != 1 {
		t.Errorf("Expected 1 data entry, got %d", len(resp.Data))
	}

	if len(resp.Errors) != 1 {
		t.Errorf("Expected 1 error, got %d", len(resp.Errors))
	}

	if resp.Errors[0].Service != "service2" {
		t.Errorf("Expected error service 'service2', got '%s'", resp.Errors[0].Service)
	}
}

func TestAggregateRequest(t *testing.T) {
	req := AggregateRequest{
		Service: "market",
		Path:    "/api/v1/prices",
		Method:  "GET",
		Body:    nil,
	}

	if req.Service != "market" {
		t.Errorf("Expected Service 'market', got '%s'", req.Service)
	}

	if req.Path != "/api/v1/prices" {
		t.Errorf("Expected Path '/api/v1/prices', got '%s'", req.Path)
	}

	if req.Method != "GET" {
		t.Errorf("Expected Method 'GET', got '%s'", req.Method)
	}
}

func TestBackendService(t *testing.T) {
	cb := NewCircuitBreaker(5, 30*time.Second)
	
	svc := &BackendService{
		Name:           "test-service",
		Timeout:        10 * time.Second,
		MaxRetries:     3,
		RetryDelay:     100 * time.Millisecond,
		HealthEndpoint: "/health",
		Healthy:        true,
		CircuitBreaker: cb,
	}

	if svc.Name != "test-service" {
		t.Errorf("Expected Name 'test-service', got '%s'", svc.Name)
	}

	if svc.Timeout != 10*time.Second {
		t.Errorf("Expected Timeout 10s, got %v", svc.Timeout)
	}

	if svc.MaxRetries != 3 {
		t.Errorf("Expected MaxRetries 3, got %d", svc.MaxRetries)
	}

	if !svc.Healthy {
		t.Error("Expected Healthy true")
	}

	if svc.CircuitBreaker == nil {
		t.Error("Expected CircuitBreaker to be set")
	}
}

// Package proxy provides reverse proxy functionality for backend services.
package proxy

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"sync"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
	"github.com/rs/zerolog/log"
	"github.com/maxam-capital/iq167-api-gateway/internal/config"
)

// ServiceProxy handles proxying requests to backend services.
type ServiceProxy struct {
	services    map[string]*BackendService
	client      *http.Client
	mu          sync.RWMutex
}

// BackendService represents a backend service configuration.
type BackendService struct {
	Name           string
	URL            *url.URL
	Timeout        time.Duration
	MaxRetries     int
	RetryDelay     time.Duration
	HealthEndpoint string
	Healthy        bool
	LastCheck      time.Time
	CircuitBreaker *CircuitBreaker
}

// CircuitBreaker implements the circuit breaker pattern.
type CircuitBreaker struct {
	failures     int
	successes    int
	state        CircuitState
	lastFailure  time.Time
	threshold    int
	resetTimeout time.Duration
	mu           sync.RWMutex
}

// CircuitState represents the state of a circuit breaker.
type CircuitState int

const (
	CircuitClosed CircuitState = iota
	CircuitOpen
	CircuitHalfOpen
)

// NewServiceProxy creates a new service proxy.
func NewServiceProxy(cfg config.ServicesConfig) (*ServiceProxy, error) {
	proxy := &ServiceProxy{
		services: make(map[string]*BackendService),
		client: &http.Client{
			Timeout: 30 * time.Second,
			Transport: &http.Transport{
				MaxIdleConns:        100,
				MaxIdleConnsPerHost: 10,
				IdleConnTimeout:     90 * time.Second,
			},
		},
	}

	// Register all services
	services := map[string]config.ServiceConfig{
		"auth":      cfg.AuthService,
		"user":      cfg.UserService,
		"trading":   cfg.TradingService,
		"market":    cfg.MarketData,
		"agent":     cfg.AgentService,
		"risk":      cfg.RiskService,
		"portfolio": cfg.PortfolioService,
	}

	for name, svcCfg := range services {
		if err := proxy.RegisterService(name, svcCfg); err != nil {
			return nil, fmt.Errorf("failed to register service %s: %w", name, err)
		}
	}

	return proxy, nil
}

// RegisterService registers a backend service.
func (p *ServiceProxy) RegisterService(name string, cfg config.ServiceConfig) error {
	parsedURL, err := url.Parse(cfg.URL)
	if err != nil {
		return fmt.Errorf("invalid URL for service %s: %w", name, err)
	}

	p.mu.Lock()
	defer p.mu.Unlock()

	p.services[name] = &BackendService{
		Name:           name,
		URL:            parsedURL,
		Timeout:        cfg.Timeout,
		MaxRetries:     cfg.MaxRetries,
		RetryDelay:     cfg.RetryDelay,
		HealthEndpoint: cfg.HealthEndpoint,
		Healthy:        true,
		CircuitBreaker: NewCircuitBreaker(5, 30*time.Second),
	}

	return nil
}

// GetService returns a backend service by name.
func (p *ServiceProxy) GetService(name string) (*BackendService, bool) {
	p.mu.RLock()
	defer p.mu.RUnlock()
	svc, ok := p.services[name]
	return svc, ok
}

// ProxyRequest proxies a request to a backend service.
func (p *ServiceProxy) ProxyRequest(c *gin.Context, serviceName, path string) {
	svc, ok := p.GetService(serviceName)
	if !ok {
		c.JSON(http.StatusBadGateway, gin.H{
			"error":   "service_unavailable",
			"message": fmt.Sprintf("Service '%s' not found", serviceName),
		})
		return
	}

	// Check circuit breaker
	if !svc.CircuitBreaker.Allow() {
		c.JSON(http.StatusServiceUnavailable, gin.H{
			"error":   "circuit_open",
			"message": fmt.Sprintf("Service '%s' is temporarily unavailable", serviceName),
		})
		return
	}

	// Build target URL
	targetURL := fmt.Sprintf("%s%s", svc.URL.String(), path)
	if c.Request.URL.RawQuery != "" {
		targetURL += "?" + c.Request.URL.RawQuery
	}

	// Create proxy request
	var body []byte
	if c.Request.Body != nil {
		body, _ = io.ReadAll(c.Request.Body)
		c.Request.Body = io.NopCloser(bytes.NewBuffer(body))
	}

	var resp *http.Response
	var err error

	// Retry logic
	for attempt := 0; attempt <= svc.MaxRetries; attempt++ {
		if attempt > 0 {
			time.Sleep(svc.RetryDelay)
			log.Debug().
				Str("service", serviceName).
				Int("attempt", attempt).
				Msg("Retrying request")
		}

		resp, err = p.doRequest(c, targetURL, body, svc.Timeout)
		if err == nil && resp.StatusCode < 500 {
			break
		}
	}

	if err != nil {
		svc.CircuitBreaker.RecordFailure()
		log.Error().
			Err(err).
			Str("service", serviceName).
			Str("path", path).
			Msg("Proxy request failed")
		c.JSON(http.StatusBadGateway, gin.H{
			"error":   "proxy_error",
			"message": "Failed to connect to backend service",
		})
		return
	}
	defer resp.Body.Close()

	// Record success
	svc.CircuitBreaker.RecordSuccess()

	// Copy response
	p.copyResponse(c, resp)
}

// doRequest performs the actual HTTP request.
func (p *ServiceProxy) doRequest(c *gin.Context, targetURL string, body []byte, timeout time.Duration) (*http.Response, error) {
	ctx, cancel := context.WithTimeout(c.Request.Context(), timeout)
	defer cancel()

	req, err := http.NewRequestWithContext(ctx, c.Request.Method, targetURL, bytes.NewBuffer(body))
	if err != nil {
		return nil, err
	}

	// Copy headers
	for key, values := range c.Request.Header {
		for _, value := range values {
			req.Header.Add(key, value)
		}
	}

	// Add gateway headers
	requestID := c.GetString("request_id")
	if requestID == "" {
		requestID = uuid.New().String()
	}
	req.Header.Set("X-Request-ID", requestID)
	req.Header.Set("X-Forwarded-For", c.ClientIP())
	req.Header.Set("X-Forwarded-Host", c.Request.Host)
	req.Header.Set("X-Forwarded-Proto", c.Request.URL.Scheme)

	// Forward user context if authenticated
	if userID := c.GetString("user_id"); userID != "" {
		req.Header.Set("X-User-ID", userID)
	}
	if userRoles := c.GetString("user_roles"); userRoles != "" {
		req.Header.Set("X-User-Roles", userRoles)
	}

	return p.client.Do(req)
}

// copyResponse copies the backend response to the client.
func (p *ServiceProxy) copyResponse(c *gin.Context, resp *http.Response) {
	// Copy response headers
	for key, values := range resp.Header {
		for _, value := range values {
			c.Header(key, value)
		}
	}

	// Read and write body
	body, err := io.ReadAll(resp.Body)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{
			"error":   "response_error",
			"message": "Failed to read backend response",
		})
		return
	}

	c.Data(resp.StatusCode, resp.Header.Get("Content-Type"), body)
}

// HealthCheck performs health checks on all services.
func (p *ServiceProxy) HealthCheck(ctx context.Context) map[string]ServiceHealth {
	p.mu.RLock()
	services := make(map[string]*BackendService, len(p.services))
	for k, v := range p.services {
		services[k] = v
	}
	p.mu.RUnlock()

	results := make(map[string]ServiceHealth)
	var wg sync.WaitGroup

	for name, svc := range services {
		wg.Add(1)
		go func(name string, svc *BackendService) {
			defer wg.Done()
			health := p.checkServiceHealth(ctx, svc)
			results[name] = health
		}(name, svc)
	}

	wg.Wait()
	return results
}

// ServiceHealth represents the health status of a service.
type ServiceHealth struct {
	Healthy     bool          `json:"healthy"`
	Latency     time.Duration `json:"latency_ms"`
	LastCheck   time.Time     `json:"last_check"`
	Error       string        `json:"error,omitempty"`
	CircuitOpen bool          `json:"circuit_open"`
}

func (p *ServiceProxy) checkServiceHealth(ctx context.Context, svc *BackendService) ServiceHealth {
	start := time.Now()
	healthURL := fmt.Sprintf("%s%s", svc.URL.String(), svc.HealthEndpoint)

	req, err := http.NewRequestWithContext(ctx, "GET", healthURL, nil)
	if err != nil {
		return ServiceHealth{
			Healthy:     false,
			Error:       err.Error(),
			LastCheck:   time.Now(),
			CircuitOpen: svc.CircuitBreaker.IsOpen(),
		}
	}

	resp, err := p.client.Do(req)
	latency := time.Since(start)

	if err != nil {
		svc.Healthy = false
		return ServiceHealth{
			Healthy:     false,
			Latency:     latency,
			Error:       err.Error(),
			LastCheck:   time.Now(),
			CircuitOpen: svc.CircuitBreaker.IsOpen(),
		}
	}
	defer resp.Body.Close()

	healthy := resp.StatusCode == http.StatusOK
	svc.Healthy = healthy
	svc.LastCheck = time.Now()

	return ServiceHealth{
		Healthy:     healthy,
		Latency:     latency,
		LastCheck:   time.Now(),
		CircuitOpen: svc.CircuitBreaker.IsOpen(),
	}
}

// NewCircuitBreaker creates a new circuit breaker.
func NewCircuitBreaker(threshold int, resetTimeout time.Duration) *CircuitBreaker {
	return &CircuitBreaker{
		state:        CircuitClosed,
		threshold:    threshold,
		resetTimeout: resetTimeout,
	}
}

// Allow checks if a request is allowed through the circuit breaker.
func (cb *CircuitBreaker) Allow() bool {
	cb.mu.RLock()
	defer cb.mu.RUnlock()

	switch cb.state {
	case CircuitClosed:
		return true
	case CircuitOpen:
		if time.Since(cb.lastFailure) > cb.resetTimeout {
			cb.mu.RUnlock()
			cb.mu.Lock()
			cb.state = CircuitHalfOpen
			cb.mu.Unlock()
			cb.mu.RLock()
			return true
		}
		return false
	case CircuitHalfOpen:
		return true
	}
	return false
}

// RecordSuccess records a successful request.
func (cb *CircuitBreaker) RecordSuccess() {
	cb.mu.Lock()
	defer cb.mu.Unlock()

	cb.successes++
	if cb.state == CircuitHalfOpen {
		cb.state = CircuitClosed
		cb.failures = 0
	}
}

// RecordFailure records a failed request.
func (cb *CircuitBreaker) RecordFailure() {
	cb.mu.Lock()
	defer cb.mu.Unlock()

	cb.failures++
	cb.lastFailure = time.Now()

	if cb.failures >= cb.threshold {
		cb.state = CircuitOpen
	}
}

// IsOpen returns whether the circuit is open.
func (cb *CircuitBreaker) IsOpen() bool {
	cb.mu.RLock()
	defer cb.mu.RUnlock()
	return cb.state == CircuitOpen
}

// AggregatedResponse represents an aggregated response from multiple services.
type AggregatedResponse struct {
	Data   map[string]interface{} `json:"data"`
	Errors []ServiceError         `json:"errors,omitempty"`
}

// ServiceError represents an error from a specific service.
type ServiceError struct {
	Service string `json:"service"`
	Error   string `json:"error"`
}

// AggregateRequests sends requests to multiple services and aggregates responses.
func (p *ServiceProxy) AggregateRequests(ctx context.Context, requests map[string]AggregateRequest) AggregatedResponse {
	var wg sync.WaitGroup
	var mu sync.Mutex

	result := AggregatedResponse{
		Data: make(map[string]interface{}),
	}

	for name, req := range requests {
		wg.Add(1)
		go func(name string, req AggregateRequest) {
			defer wg.Done()

			svc, ok := p.GetService(req.Service)
			if !ok {
				mu.Lock()
				result.Errors = append(result.Errors, ServiceError{
					Service: name,
					Error:   "service not found",
				})
				mu.Unlock()
				return
			}

			data, err := p.fetchFromService(ctx, svc, req.Path, req.Method, req.Body)
			mu.Lock()
			if err != nil {
				result.Errors = append(result.Errors, ServiceError{
					Service: name,
					Error:   err.Error(),
				})
			} else {
				result.Data[name] = data
			}
			mu.Unlock()
		}(name, req)
	}

	wg.Wait()
	return result
}

// AggregateRequest represents a request to be aggregated.
type AggregateRequest struct {
	Service string
	Path    string
	Method  string
	Body    []byte
}

func (p *ServiceProxy) fetchFromService(ctx context.Context, svc *BackendService, path, method string, body []byte) (interface{}, error) {
	targetURL := fmt.Sprintf("%s%s", svc.URL.String(), path)

	req, err := http.NewRequestWithContext(ctx, method, targetURL, bytes.NewBuffer(body))
	if err != nil {
		return nil, err
	}

	req.Header.Set("Content-Type", "application/json")

	resp, err := p.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	var result interface{}
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, err
	}

	return result, nil
}

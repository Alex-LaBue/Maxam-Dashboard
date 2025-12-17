// Package health provides health check functionality.
package health

import (
	"context"
	"sync"
	"time"
)

// Status represents the health status.
type Status string

const (
	StatusHealthy   Status = "healthy"
	StatusDegraded  Status = "degraded"
	StatusUnhealthy Status = "unhealthy"
)

// Check represents a health check.
type Check struct {
	Name        string
	CheckFunc   func(ctx context.Context) error
	Timeout     time.Duration
	Critical    bool
}

// Result represents a health check result.
type Result struct {
	Name     string        `json:"name"`
	Status   Status        `json:"status"`
	Duration time.Duration `json:"duration_ms"`
	Error    string        `json:"error,omitempty"`
}

// HealthChecker manages health checks.
type HealthChecker struct {
	checks    []Check
	mu        sync.RWMutex
	results   map[string]Result
	lastCheck time.Time
}

// NewHealthChecker creates a new health checker.
func NewHealthChecker() *HealthChecker {
	return &HealthChecker{
		checks:  make([]Check, 0),
		results: make(map[string]Result),
	}
}

// Register registers a health check.
func (h *HealthChecker) Register(check Check) {
	h.mu.Lock()
	defer h.mu.Unlock()
	h.checks = append(h.checks, check)
}

// Run runs all health checks.
func (h *HealthChecker) Run(ctx context.Context) map[string]Result {
	h.mu.Lock()
	defer h.mu.Unlock()

	results := make(map[string]Result)
	var wg sync.WaitGroup

	for _, check := range h.checks {
		wg.Add(1)
		go func(c Check) {
			defer wg.Done()
			result := h.runCheck(ctx, c)
			h.mu.Lock()
			results[c.Name] = result
			h.results[c.Name] = result
			h.mu.Unlock()
		}(check)
	}

	wg.Wait()
	h.lastCheck = time.Now()
	return results
}

func (h *HealthChecker) runCheck(ctx context.Context, check Check) Result {
	start := time.Now()

	checkCtx, cancel := context.WithTimeout(ctx, check.Timeout)
	defer cancel()

	err := check.CheckFunc(checkCtx)
	duration := time.Since(start)

	result := Result{
		Name:     check.Name,
		Status:   StatusHealthy,
		Duration: duration,
	}

	if err != nil {
		result.Status = StatusUnhealthy
		result.Error = err.Error()
	}

	return result
}

// GetStatus returns the overall health status.
func (h *HealthChecker) GetStatus() Status {
	h.mu.RLock()
	defer h.mu.RUnlock()

	hasUnhealthy := false
	hasCriticalUnhealthy := false

	for _, check := range h.checks {
		if result, ok := h.results[check.Name]; ok {
			if result.Status == StatusUnhealthy {
				hasUnhealthy = true
				if check.Critical {
					hasCriticalUnhealthy = true
				}
			}
		}
	}

	if hasCriticalUnhealthy {
		return StatusUnhealthy
	}
	if hasUnhealthy {
		return StatusDegraded
	}
	return StatusHealthy
}

// GetResults returns the latest results.
func (h *HealthChecker) GetResults() map[string]Result {
	h.mu.RLock()
	defer h.mu.RUnlock()

	results := make(map[string]Result)
	for k, v := range h.results {
		results[k] = v
	}
	return results
}

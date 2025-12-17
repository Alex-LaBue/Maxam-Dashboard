package health

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestNewHealthChecker(t *testing.T) {
	hc := NewHealthChecker()
	if hc == nil {
		t.Fatal("Expected non-nil HealthChecker")
	}

	if hc.checks == nil {
		t.Error("Expected checks to be initialized")
	}

	if hc.results == nil {
		t.Error("Expected results to be initialized")
	}
}

func TestHealthChecker_Register(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name:     "test-check",
		CheckFunc: func(ctx context.Context) error { return nil },
		Timeout:  time.Second,
		Critical: true,
	})

	if len(hc.checks) != 1 {
		t.Errorf("Expected 1 check, got %d", len(hc.checks))
	}

	if hc.checks[0].Name != "test-check" {
		t.Errorf("Expected check name 'test-check', got '%s'", hc.checks[0].Name)
	}
}

func TestHealthChecker_Run_AllHealthy(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name:     "check1",
		CheckFunc: func(ctx context.Context) error { return nil },
		Timeout:  time.Second,
	})

	hc.Register(Check{
		Name:     "check2",
		CheckFunc: func(ctx context.Context) error { return nil },
		Timeout:  time.Second,
	})

	ctx := context.Background()
	results := hc.Run(ctx)

	if len(results) != 2 {
		t.Errorf("Expected 2 results, got %d", len(results))
	}

	for name, result := range results {
		if result.Status != StatusHealthy {
			t.Errorf("Expected check '%s' to be healthy, got %s", name, result.Status)
		}
	}
}

func TestHealthChecker_Run_WithFailure(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name:     "healthy-check",
		CheckFunc: func(ctx context.Context) error { return nil },
		Timeout:  time.Second,
	})

	hc.Register(Check{
		Name:     "unhealthy-check",
		CheckFunc: func(ctx context.Context) error { return errors.New("check failed") },
		Timeout:  time.Second,
	})

	ctx := context.Background()
	results := hc.Run(ctx)

	if results["healthy-check"].Status != StatusHealthy {
		t.Error("Expected healthy-check to be healthy")
	}

	if results["unhealthy-check"].Status != StatusUnhealthy {
		t.Error("Expected unhealthy-check to be unhealthy")
	}

	if results["unhealthy-check"].Error != "check failed" {
		t.Errorf("Expected error 'check failed', got '%s'", results["unhealthy-check"].Error)
	}
}

func TestHealthChecker_GetStatus_AllHealthy(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name:     "check1",
		CheckFunc: func(ctx context.Context) error { return nil },
		Timeout:  time.Second,
		Critical: true,
	})

	ctx := context.Background()
	hc.Run(ctx)

	status := hc.GetStatus()
	if status != StatusHealthy {
		t.Errorf("Expected StatusHealthy, got %s", status)
	}
}

func TestHealthChecker_GetStatus_NonCriticalUnhealthy(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name:     "critical-check",
		CheckFunc: func(ctx context.Context) error { return nil },
		Timeout:  time.Second,
		Critical: true,
	})

	hc.Register(Check{
		Name:     "non-critical-check",
		CheckFunc: func(ctx context.Context) error { return errors.New("failed") },
		Timeout:  time.Second,
		Critical: false,
	})

	ctx := context.Background()
	hc.Run(ctx)

	status := hc.GetStatus()
	if status != StatusDegraded {
		t.Errorf("Expected StatusDegraded, got %s", status)
	}
}

func TestHealthChecker_GetStatus_CriticalUnhealthy(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name:     "critical-check",
		CheckFunc: func(ctx context.Context) error { return errors.New("critical failure") },
		Timeout:  time.Second,
		Critical: true,
	})

	ctx := context.Background()
	hc.Run(ctx)

	status := hc.GetStatus()
	if status != StatusUnhealthy {
		t.Errorf("Expected StatusUnhealthy, got %s", status)
	}
}

func TestHealthChecker_GetResults(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name:     "check1",
		CheckFunc: func(ctx context.Context) error { return nil },
		Timeout:  time.Second,
	})

	ctx := context.Background()
	hc.Run(ctx)

	results := hc.GetResults()
	if len(results) != 1 {
		t.Errorf("Expected 1 result, got %d", len(results))
	}

	if _, ok := results["check1"]; !ok {
		t.Error("Expected results to contain 'check1'")
	}
}

func TestHealthChecker_Duration(t *testing.T) {
	hc := NewHealthChecker()

	hc.Register(Check{
		Name: "slow-check",
		CheckFunc: func(ctx context.Context) error {
			time.Sleep(50 * time.Millisecond)
			return nil
		},
		Timeout: time.Second,
	})

	ctx := context.Background()
	results := hc.Run(ctx)

	if results["slow-check"].Duration < 50*time.Millisecond {
		t.Errorf("Expected duration >= 50ms, got %v", results["slow-check"].Duration)
	}
}

func TestResult(t *testing.T) {
	result := Result{
		Name:     "test",
		Status:   StatusHealthy,
		Duration: 100 * time.Millisecond,
		Error:    "",
	}

	if result.Name != "test" {
		t.Errorf("Expected Name 'test', got '%s'", result.Name)
	}

	if result.Status != StatusHealthy {
		t.Errorf("Expected StatusHealthy, got %s", result.Status)
	}

	if result.Duration != 100*time.Millisecond {
		t.Errorf("Expected Duration 100ms, got %v", result.Duration)
	}
}

func TestStatus_String(t *testing.T) {
	if StatusHealthy != "healthy" {
		t.Errorf("Expected 'healthy', got '%s'", StatusHealthy)
	}

	if StatusDegraded != "degraded" {
		t.Errorf("Expected 'degraded', got '%s'", StatusDegraded)
	}

	if StatusUnhealthy != "unhealthy" {
		t.Errorf("Expected 'unhealthy', got '%s'", StatusUnhealthy)
	}
}

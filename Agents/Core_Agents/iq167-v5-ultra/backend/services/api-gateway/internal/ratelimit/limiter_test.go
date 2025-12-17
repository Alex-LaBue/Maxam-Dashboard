package ratelimit

import (
	"context"
	"sync"
	"testing"
	"time"

	"github.com/maxam-capital/iq167-api-gateway/internal/config"
)

func TestInMemoryLimiter_Allow(t *testing.T) {
	cfg := config.RateLimitConfig{
		RequestsPerSec:  10,
		BurstSize:       20,
		CleanupInterval: time.Minute,
	}

	limiter := NewInMemoryLimiter(cfg)
	ctx := context.Background()

	// First request should be allowed
	allowed, info, err := limiter.Allow(ctx, "test-key")
	if err != nil {
		t.Fatalf("Unexpected error: %v", err)
	}

	if !allowed {
		t.Error("First request should be allowed")
	}

	if info.Limit != 20 {
		t.Errorf("Expected limit 20, got %d", info.Limit)
	}
}

func TestInMemoryLimiter_Burst(t *testing.T) {
	cfg := config.RateLimitConfig{
		RequestsPerSec:  1,
		BurstSize:       5,
		CleanupInterval: time.Minute,
	}

	limiter := NewInMemoryLimiter(cfg)
	ctx := context.Background()

	// Should allow burst of 5 requests
	for i := 0; i < 5; i++ {
		allowed, _, _ := limiter.Allow(ctx, "burst-key")
		if !allowed {
			t.Errorf("Request %d should be allowed within burst", i+1)
		}
	}

	// 6th request should be denied (burst exhausted)
	allowed, info, _ := limiter.Allow(ctx, "burst-key")
	if allowed {
		t.Error("Request after burst should be denied")
	}

	if info.RetryAfter <= 0 {
		t.Error("RetryAfter should be positive when rate limited")
	}
}

func TestInMemoryLimiter_Reset(t *testing.T) {
	cfg := config.RateLimitConfig{
		RequestsPerSec:  1,
		BurstSize:       2,
		CleanupInterval: time.Minute,
	}

	limiter := NewInMemoryLimiter(cfg)
	ctx := context.Background()

	// Exhaust the limit
	limiter.Allow(ctx, "reset-key")
	limiter.Allow(ctx, "reset-key")

	// Reset the key
	err := limiter.Reset(ctx, "reset-key")
	if err != nil {
		t.Fatalf("Failed to reset: %v", err)
	}

	// Should be allowed again after reset
	allowed, _, _ := limiter.Allow(ctx, "reset-key")
	if !allowed {
		t.Error("Request should be allowed after reset")
	}
}

func TestInMemoryLimiter_DifferentKeys(t *testing.T) {
	cfg := config.RateLimitConfig{
		RequestsPerSec:  1,
		BurstSize:       2,
		CleanupInterval: time.Minute,
	}

	limiter := NewInMemoryLimiter(cfg)
	ctx := context.Background()

	// Exhaust limit for key1
	limiter.Allow(ctx, "key1")
	limiter.Allow(ctx, "key1")
	allowed1, _, _ := limiter.Allow(ctx, "key1")

	// key2 should still have its own limit
	allowed2, _, _ := limiter.Allow(ctx, "key2")

	if allowed1 {
		t.Error("key1 should be rate limited")
	}

	if !allowed2 {
		t.Error("key2 should be allowed (different key)")
	}
}

func TestInMemoryLimiter_Concurrent(t *testing.T) {
	cfg := config.RateLimitConfig{
		RequestsPerSec:  100,
		BurstSize:       100,
		CleanupInterval: time.Minute,
	}

	limiter := NewInMemoryLimiter(cfg)
	ctx := context.Background()

	var wg sync.WaitGroup
	allowedCount := 0
	var mu sync.Mutex

	// Make concurrent requests
	for i := 0; i < 50; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			allowed, _, _ := limiter.Allow(ctx, "concurrent-key")
			if allowed {
				mu.Lock()
				allowedCount++
				mu.Unlock()
			}
		}()
	}

	wg.Wait()

	if allowedCount == 0 {
		t.Error("At least some requests should be allowed")
	}
}

func TestSlidingWindowLimiter_Allow(t *testing.T) {
	limiter := NewSlidingWindowLimiter(10, time.Second)
	ctx := context.Background()

	// First request should be allowed
	allowed, info, err := limiter.Allow(ctx, "test-key")
	if err != nil {
		t.Fatalf("Unexpected error: %v", err)
	}

	if !allowed {
		t.Error("First request should be allowed")
	}

	if info.Limit != 10 {
		t.Errorf("Expected limit 10, got %d", info.Limit)
	}
}

func TestSlidingWindowLimiter_Limit(t *testing.T) {
	limiter := NewSlidingWindowLimiter(5, time.Second)
	ctx := context.Background()

	// Make 5 requests (should all be allowed)
	for i := 0; i < 5; i++ {
		allowed, _, _ := limiter.Allow(ctx, "limit-key")
		if !allowed {
			t.Errorf("Request %d should be allowed", i+1)
		}
	}

	// 6th request should be denied
	allowed, _, _ := limiter.Allow(ctx, "limit-key")
	if allowed {
		t.Error("6th request should be denied")
	}
}

func TestSlidingWindowLimiter_Reset(t *testing.T) {
	limiter := NewSlidingWindowLimiter(2, time.Second)
	ctx := context.Background()

	// Exhaust limit
	limiter.Allow(ctx, "reset-key")
	limiter.Allow(ctx, "reset-key")

	// Reset
	err := limiter.Reset(ctx, "reset-key")
	if err != nil {
		t.Fatalf("Failed to reset: %v", err)
	}

	// Should be allowed after reset
	allowed, _, _ := limiter.Allow(ctx, "reset-key")
	if !allowed {
		t.Error("Should be allowed after reset")
	}
}

func TestTokenBucketLimiter_Allow(t *testing.T) {
	limiter := NewTokenBucketLimiter(10, 20)
	ctx := context.Background()

	// First request should be allowed
	allowed, info, err := limiter.Allow(ctx, "test-key")
	if err != nil {
		t.Fatalf("Unexpected error: %v", err)
	}

	if !allowed {
		t.Error("First request should be allowed")
	}

	if info.Limit != 20 {
		t.Errorf("Expected limit 20, got %d", info.Limit)
	}
}

func TestTokenBucketLimiter_BurstAndRefill(t *testing.T) {
	limiter := NewTokenBucketLimiter(100, 5) // 100 tokens/sec, 5 burst
	ctx := context.Background()

	// Exhaust burst
	for i := 0; i < 5; i++ {
		allowed, _, _ := limiter.Allow(ctx, "bucket-key")
		if !allowed {
			t.Errorf("Request %d should be allowed", i+1)
		}
	}

	// 6th request should be denied
	allowed, _, _ := limiter.Allow(ctx, "bucket-key")
	if allowed {
		t.Error("Request after burst should be denied")
	}

	// Wait for refill (10ms for 1 token at 100/sec)
	time.Sleep(15 * time.Millisecond)

	// Should be allowed after refill
	allowed, _, _ = limiter.Allow(ctx, "bucket-key")
	if !allowed {
		t.Error("Should be allowed after token refill")
	}
}

func TestTokenBucketLimiter_Reset(t *testing.T) {
	limiter := NewTokenBucketLimiter(1, 2)
	ctx := context.Background()

	// Exhaust tokens
	limiter.Allow(ctx, "reset-key")
	limiter.Allow(ctx, "reset-key")

	// Reset
	err := limiter.Reset(ctx, "reset-key")
	if err != nil {
		t.Fatalf("Failed to reset: %v", err)
	}

	// Should be allowed with full bucket after reset
	allowed, _, _ := limiter.Allow(ctx, "reset-key")
	if !allowed {
		t.Error("Should be allowed after reset")
	}
}

func TestRateLimitInfo(t *testing.T) {
	info := RateLimitInfo{
		Limit:      100,
		Remaining:  50,
		Reset:      time.Now().Add(time.Minute),
		RetryAfter: 5 * time.Second,
	}

	if info.Limit != 100 {
		t.Errorf("Expected Limit 100, got %d", info.Limit)
	}

	if info.Remaining != 50 {
		t.Errorf("Expected Remaining 50, got %d", info.Remaining)
	}

	if info.RetryAfter != 5*time.Second {
		t.Errorf("Expected RetryAfter 5s, got %v", info.RetryAfter)
	}
}

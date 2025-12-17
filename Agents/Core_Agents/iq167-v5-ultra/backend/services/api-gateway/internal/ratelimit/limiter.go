// Package ratelimit provides rate limiting functionality.
package ratelimit

import (
	"context"
	"fmt"
	"sync"
	"time"

	"github.com/redis/go-redis/v9"
	"golang.org/x/time/rate"
	"github.com/maxam-capital/iq167-api-gateway/internal/config"
)

// RateLimiter defines the rate limiter interface.
type RateLimiter interface {
	Allow(ctx context.Context, key string) (bool, RateLimitInfo, error)
	Reset(ctx context.Context, key string) error
}

// RateLimitInfo contains rate limit status information.
type RateLimitInfo struct {
	Limit     int
	Remaining int
	Reset     time.Time
	RetryAfter time.Duration
}

// InMemoryLimiter implements rate limiting using in-memory storage.
type InMemoryLimiter struct {
	limiters    map[string]*rate.Limiter
	mu          sync.RWMutex
	rps         rate.Limit
	burst       int
	cleanup     time.Duration
	lastCleanup time.Time
}

// NewInMemoryLimiter creates a new in-memory rate limiter.
func NewInMemoryLimiter(cfg config.RateLimitConfig) *InMemoryLimiter {
	return &InMemoryLimiter{
		limiters:    make(map[string]*rate.Limiter),
		rps:         rate.Limit(cfg.RequestsPerSec),
		burst:       cfg.BurstSize,
		cleanup:     cfg.CleanupInterval,
		lastCleanup: time.Now(),
	}
}

// Allow checks if a request is allowed for the given key.
func (l *InMemoryLimiter) Allow(ctx context.Context, key string) (bool, RateLimitInfo, error) {
	l.mu.Lock()
	defer l.mu.Unlock()

	// Cleanup old limiters periodically
	if time.Since(l.lastCleanup) > l.cleanup {
		l.cleanupLimiters()
		l.lastCleanup = time.Now()
	}

	limiter, exists := l.limiters[key]
	if !exists {
		limiter = rate.NewLimiter(l.rps, l.burst)
		l.limiters[key] = limiter
	}

	allowed := limiter.Allow()
	
	info := RateLimitInfo{
		Limit:     l.burst,
		Remaining: int(limiter.Tokens()),
		Reset:     time.Now().Add(time.Second),
	}

	if !allowed {
		info.RetryAfter = limiter.Reserve().Delay()
	}

	return allowed, info, nil
}

// Reset resets the rate limit for a key.
func (l *InMemoryLimiter) Reset(ctx context.Context, key string) error {
	l.mu.Lock()
	defer l.mu.Unlock()
	delete(l.limiters, key)
	return nil
}

// cleanupLimiters removes inactive limiters.
func (l *InMemoryLimiter) cleanupLimiters() {
	// Keep limiters that have been used recently
	// In production, would track last access time
	if len(l.limiters) > 10000 {
		l.limiters = make(map[string]*rate.Limiter)
	}
}

// RedisLimiter implements rate limiting using Redis.
type RedisLimiter struct {
	client     *redis.Client
	rps        int
	window     time.Duration
	keyPrefix  string
}

// NewRedisLimiter creates a new Redis-based rate limiter.
func NewRedisLimiter(client *redis.Client, cfg config.RateLimitConfig) *RedisLimiter {
	return &RedisLimiter{
		client:    client,
		rps:       cfg.RequestsPerSec,
		window:    cfg.WindowSize,
		keyPrefix: "ratelimit:",
	}
}

// Allow checks if a request is allowed using Redis sliding window.
func (l *RedisLimiter) Allow(ctx context.Context, key string) (bool, RateLimitInfo, error) {
	now := time.Now()
	windowStart := now.Add(-l.window)
	redisKey := l.keyPrefix + key

	// Use Redis sorted set for sliding window
	pipe := l.client.Pipeline()

	// Remove old entries
	pipe.ZRemRangeByScore(ctx, redisKey, "0", fmt.Sprintf("%d", windowStart.UnixNano()))

	// Count current entries
	countCmd := pipe.ZCard(ctx, redisKey)

	// Add current request
	pipe.ZAdd(ctx, redisKey, redis.Z{
		Score:  float64(now.UnixNano()),
		Member: now.UnixNano(),
	})

	// Set expiration
	pipe.Expire(ctx, redisKey, l.window)

	_, err := pipe.Exec(ctx)
	if err != nil {
		return false, RateLimitInfo{}, fmt.Errorf("redis error: %w", err)
	}

	count := int(countCmd.Val())
	limit := l.rps * int(l.window.Seconds())

	info := RateLimitInfo{
		Limit:     limit,
		Remaining: limit - count - 1,
		Reset:     now.Add(l.window),
	}

	if count >= limit {
		info.RetryAfter = l.window - time.Since(windowStart)
		return false, info, nil
	}

	return true, info, nil
}

// Reset resets the rate limit for a key.
func (l *RedisLimiter) Reset(ctx context.Context, key string) error {
	return l.client.Del(ctx, l.keyPrefix+key).Err()
}

// SlidingWindowLimiter implements a sliding window rate limiter.
type SlidingWindowLimiter struct {
	windows map[string]*slidingWindow
	mu      sync.RWMutex
	limit   int
	window  time.Duration
}

type slidingWindow struct {
	counts    []int64
	timestamps []time.Time
	mu        sync.Mutex
}

// NewSlidingWindowLimiter creates a new sliding window rate limiter.
func NewSlidingWindowLimiter(limit int, window time.Duration) *SlidingWindowLimiter {
	return &SlidingWindowLimiter{
		windows: make(map[string]*slidingWindow),
		limit:   limit,
		window:  window,
	}
}

// Allow checks if a request is allowed.
func (l *SlidingWindowLimiter) Allow(ctx context.Context, key string) (bool, RateLimitInfo, error) {
	l.mu.Lock()
	sw, exists := l.windows[key]
	if !exists {
		sw = &slidingWindow{}
		l.windows[key] = sw
	}
	l.mu.Unlock()

	sw.mu.Lock()
	defer sw.mu.Unlock()

	now := time.Now()
	cutoff := now.Add(-l.window)

	// Remove old entries
	var newCounts []int64
	var newTimestamps []time.Time
	for i, ts := range sw.timestamps {
		if ts.After(cutoff) {
			newCounts = append(newCounts, sw.counts[i])
			newTimestamps = append(newTimestamps, sw.timestamps[i])
		}
	}
	sw.counts = newCounts
	sw.timestamps = newTimestamps

	// Calculate current count
	count := int64(0)
	for _, c := range sw.counts {
		count += c
	}

	info := RateLimitInfo{
		Limit:     l.limit,
		Remaining: l.limit - int(count),
		Reset:     now.Add(l.window),
	}

	if count >= int64(l.limit) {
		info.RetryAfter = l.window
		return false, info, nil
	}

	// Add current request
	sw.counts = append(sw.counts, 1)
	sw.timestamps = append(sw.timestamps, now)
	info.Remaining--

	return true, info, nil
}

// Reset resets the rate limit for a key.
func (l *SlidingWindowLimiter) Reset(ctx context.Context, key string) error {
	l.mu.Lock()
	defer l.mu.Unlock()
	delete(l.windows, key)
	return nil
}

// TokenBucketLimiter implements a token bucket rate limiter.
type TokenBucketLimiter struct {
	buckets map[string]*tokenBucket
	mu      sync.RWMutex
	rate    float64 // tokens per second
	burst   int     // max tokens
}

type tokenBucket struct {
	tokens    float64
	lastRefill time.Time
	mu        sync.Mutex
}

// NewTokenBucketLimiter creates a new token bucket rate limiter.
func NewTokenBucketLimiter(tokensPerSecond float64, burstSize int) *TokenBucketLimiter {
	return &TokenBucketLimiter{
		buckets: make(map[string]*tokenBucket),
		rate:    tokensPerSecond,
		burst:   burstSize,
	}
}

// Allow checks if a request is allowed.
func (l *TokenBucketLimiter) Allow(ctx context.Context, key string) (bool, RateLimitInfo, error) {
	l.mu.Lock()
	bucket, exists := l.buckets[key]
	if !exists {
		bucket = &tokenBucket{
			tokens:    float64(l.burst),
			lastRefill: time.Now(),
		}
		l.buckets[key] = bucket
	}
	l.mu.Unlock()

	bucket.mu.Lock()
	defer bucket.mu.Unlock()

	now := time.Now()
	elapsed := now.Sub(bucket.lastRefill).Seconds()
	bucket.tokens += elapsed * l.rate
	if bucket.tokens > float64(l.burst) {
		bucket.tokens = float64(l.burst)
	}
	bucket.lastRefill = now

	info := RateLimitInfo{
		Limit:     l.burst,
		Remaining: int(bucket.tokens),
		Reset:     now.Add(time.Duration(float64(l.burst-int(bucket.tokens))/l.rate) * time.Second),
	}

	if bucket.tokens < 1 {
		info.RetryAfter = time.Duration((1-bucket.tokens)/l.rate) * time.Second
		return false, info, nil
	}

	bucket.tokens--
	info.Remaining--

	return true, info, nil
}

// Reset resets the rate limit for a key.
func (l *TokenBucketLimiter) Reset(ctx context.Context, key string) error {
	l.mu.Lock()
	defer l.mu.Unlock()
	delete(l.buckets, key)
	return nil
}

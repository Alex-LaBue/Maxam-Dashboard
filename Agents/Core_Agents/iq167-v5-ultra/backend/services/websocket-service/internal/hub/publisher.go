package hub

import (
	"context"
	"encoding/json"
	"sync"
	"time"

	"github.com/rs/zerolog/log"

	"github.com/maxam-capital/iq167-websocket/internal/config"
	"github.com/maxam-capital/iq167-websocket/pkg/protocol"
)

// DataPublisher publishes data to subscribers through the hub
type DataPublisher struct {
	hub    *Hub
	ctx    context.Context
	cancel context.CancelFunc
	wg     sync.WaitGroup
}

// NewDataPublisher creates a new data publisher
func NewDataPublisher(hub *Hub) *DataPublisher {
	ctx, cancel := context.WithCancel(context.Background())
	return &DataPublisher{
		hub:    hub,
		ctx:    ctx,
		cancel: cancel,
	}
}

// Start starts the data publisher
func (p *DataPublisher) Start() {
	log.Info().Msg("Data publisher started")
}

// Stop stops the data publisher
func (p *DataPublisher) Stop() {
	p.cancel()
	p.wg.Wait()
	log.Info().Msg("Data publisher stopped")
}

// PublishTicker publishes ticker data
func (p *DataPublisher) PublishTicker(ticker *protocol.TickerData) {
	msg, err := protocol.NewDataMessage(protocol.TypeMarketTicker, protocol.ChannelTicker, ticker.Symbol, ticker)
	if err != nil {
		log.Error().Err(err).Str("symbol", ticker.Symbol).Msg("Failed to create ticker message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.Broadcast(&BroadcastMessage{
		Channel: protocol.ChannelTicker,
		Symbol:  ticker.Symbol,
		Data:    data,
	})
}

// PublishTrade publishes trade data
func (p *DataPublisher) PublishTrade(trade *protocol.TradeData) {
	msg, err := protocol.NewDataMessage(protocol.TypeMarketTrade, protocol.ChannelTrades, trade.Symbol, trade)
	if err != nil {
		log.Error().Err(err).Str("symbol", trade.Symbol).Msg("Failed to create trade message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.Broadcast(&BroadcastMessage{
		Channel: protocol.ChannelTrades,
		Symbol:  trade.Symbol,
		Data:    data,
	})
}

// PublishOrderbook publishes orderbook data
func (p *DataPublisher) PublishOrderbook(orderbook *protocol.OrderbookData) {
	msg, err := protocol.NewDataMessage(protocol.TypeMarketOrderbook, protocol.ChannelOrderbook, orderbook.Symbol, orderbook)
	if err != nil {
		log.Error().Err(err).Str("symbol", orderbook.Symbol).Msg("Failed to create orderbook message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.Broadcast(&BroadcastMessage{
		Channel: protocol.ChannelOrderbook,
		Symbol:  orderbook.Symbol,
		Data:    data,
	})
}

// PublishCandle publishes candle data
func (p *DataPublisher) PublishCandle(candle *protocol.CandleData) {
	msg, err := protocol.NewDataMessage(protocol.TypeMarketCandle, protocol.ChannelCandles, candle.Symbol, candle)
	if err != nil {
		log.Error().Err(err).Str("symbol", candle.Symbol).Msg("Failed to create candle message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.Broadcast(&BroadcastMessage{
		Channel: protocol.ChannelCandles,
		Symbol:  candle.Symbol,
		Data:    data,
	})
}

// PublishOrderUpdate publishes order update to specific user
func (p *DataPublisher) PublishOrderUpdate(userID string, order *protocol.OrderUpdateData) {
	msg, err := protocol.NewDataMessage(protocol.TypeOrderUpdate, protocol.ChannelOrders, order.Symbol, order)
	if err != nil {
		log.Error().Err(err).Str("order_id", order.OrderID).Msg("Failed to create order message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.BroadcastToUser(userID, data)
}

// PublishPositionUpdate publishes position update to specific user
func (p *DataPublisher) PublishPositionUpdate(userID string, position *protocol.PositionUpdateData) {
	msg, err := protocol.NewDataMessage(protocol.TypePositionUpdate, protocol.ChannelPositions, position.Symbol, position)
	if err != nil {
		log.Error().Err(err).Str("symbol", position.Symbol).Msg("Failed to create position message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.BroadcastToUser(userID, data)
}

// PublishPortfolioUpdate publishes portfolio update to specific user
func (p *DataPublisher) PublishPortfolioUpdate(userID string, portfolio *protocol.PortfolioUpdateData) {
	msg, err := protocol.NewDataMessage(protocol.TypePortfolioUpdate, protocol.ChannelPortfolio, "", portfolio)
	if err != nil {
		log.Error().Err(err).Str("portfolio_id", portfolio.PortfolioID).Msg("Failed to create portfolio message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.BroadcastToUser(userID, data)
}

// PublishAgentSignal publishes AI agent signal
func (p *DataPublisher) PublishAgentSignal(signal *protocol.AgentSignalData) {
	msg, err := protocol.NewDataMessage(protocol.TypeAgentSignal, protocol.ChannelAgentSignals, signal.Symbol, signal)
	if err != nil {
		log.Error().Err(err).Str("signal_id", signal.SignalID).Msg("Failed to create agent signal message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.Broadcast(&BroadcastMessage{
		Channel: protocol.ChannelAgentSignals,
		Symbol:  signal.Symbol,
		Data:    data,
	})
}

// PublishSentiment publishes sentiment data
func (p *DataPublisher) PublishSentiment(sentiment *protocol.SentimentData) {
	msg, err := protocol.NewDataMessage(protocol.TypeAgentSentiment, protocol.ChannelSentiment, sentiment.Symbol, sentiment)
	if err != nil {
		log.Error().Err(err).Str("symbol", sentiment.Symbol).Msg("Failed to create sentiment message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.Broadcast(&BroadcastMessage{
		Channel: protocol.ChannelSentiment,
		Symbol:  sentiment.Symbol,
		Data:    data,
	})
}

// PublishNotification publishes notification to specific user
func (p *DataPublisher) PublishNotification(userID string, notification *protocol.NotificationData) {
	msg, err := protocol.NewDataMessage(protocol.TypeNotification, protocol.ChannelNotifications, "", notification)
	if err != nil {
		log.Error().Err(err).Str("notification_id", notification.NotificationID).Msg("Failed to create notification message")
		return
	}

	data, _ := json.Marshal(msg)
	p.hub.BroadcastToUser(userID, data)
}

// RedisSubscriber subscribes to Redis pub/sub channels
type RedisSubscriber struct {
	config    *config.RedisConfig
	publisher *DataPublisher
	ctx       context.Context
	cancel    context.CancelFunc
	wg        sync.WaitGroup
}

// NewRedisSubscriber creates a new Redis subscriber
func NewRedisSubscriber(cfg *config.RedisConfig, publisher *DataPublisher) *RedisSubscriber {
	ctx, cancel := context.WithCancel(context.Background())
	return &RedisSubscriber{
		config:    cfg,
		publisher: publisher,
		ctx:       ctx,
		cancel:    cancel,
	}
}

// Start starts the Redis subscriber
func (s *RedisSubscriber) Start() error {
	log.Info().Str("url", s.config.URL).Msg("Redis subscriber starting")

	// In production, this would connect to Redis and subscribe to channels
	// For now, we'll implement a mock that simulates data
	s.wg.Add(1)
	go s.simulateMarketData()

	return nil
}

// Stop stops the Redis subscriber
func (s *RedisSubscriber) Stop() {
	s.cancel()
	s.wg.Wait()
	log.Info().Msg("Redis subscriber stopped")
}

// simulateMarketData simulates market data for testing
func (s *RedisSubscriber) simulateMarketData() {
	defer s.wg.Done()

	ticker := time.NewTicker(1 * time.Second)
	defer ticker.Stop()

	symbols := []string{"SOL", "BTC", "ETH", "XRP", "ADA"}
	prices := map[string]float64{
		"SOL": 150.0,
		"BTC": 45000.0,
		"ETH": 3000.0,
		"XRP": 0.60,
		"ADA": 0.45,
	}

	for {
		select {
		case <-s.ctx.Done():
			return
		case <-ticker.C:
			// Simulate ticker updates
			for _, symbol := range symbols {
				price := prices[symbol]
				// Add small random variation
				variation := (float64(time.Now().UnixNano()%100) - 50) / 1000
				price = price * (1 + variation)
				prices[symbol] = price

				s.publisher.PublishTicker(&protocol.TickerData{
					Symbol:        symbol,
					Price:         price,
					Open24h:       price * 0.98,
					High24h:       price * 1.03,
					Low24h:        price * 0.95,
					Volume24h:     1000000 + float64(time.Now().Unix()%100000),
					Change24h:     price * 0.02,
					ChangePct24h:  2.0,
					Bid:           price * 0.9999,
					Ask:           price * 1.0001,
					BidSize:       100.0,
					AskSize:       100.0,
					LastTradeTime: time.Now().UnixMilli(),
					Timestamp:     time.Now().UnixMilli(),
				})
			}
		}
	}
}

// KafkaConsumer consumes messages from Kafka topics
type KafkaConsumer struct {
	config    *config.KafkaConfig
	publisher *DataPublisher
	ctx       context.Context
	cancel    context.CancelFunc
	wg        sync.WaitGroup
}

// NewKafkaConsumer creates a new Kafka consumer
func NewKafkaConsumer(cfg *config.KafkaConfig, publisher *DataPublisher) *KafkaConsumer {
	ctx, cancel := context.WithCancel(context.Background())
	return &KafkaConsumer{
		config:    cfg,
		publisher: publisher,
		ctx:       ctx,
		cancel:    cancel,
	}
}

// Start starts the Kafka consumer
func (c *KafkaConsumer) Start() error {
	log.Info().
		Strs("brokers", c.config.Brokers).
		Str("group", c.config.ConsumerGroup).
		Msg("Kafka consumer starting")

	// In production, this would connect to Kafka and consume from topics
	// Topics: market-data, order-updates, agent-signals, notifications, portfolio-updates

	c.wg.Add(1)
	go c.consumeLoop()

	return nil
}

// Stop stops the Kafka consumer
func (c *KafkaConsumer) Stop() {
	c.cancel()
	c.wg.Wait()
	log.Info().Msg("Kafka consumer stopped")
}

// consumeLoop is the main consumer loop
func (c *KafkaConsumer) consumeLoop() {
	defer c.wg.Done()

	// Simulate consuming agent signals every 5 seconds
	ticker := time.NewTicker(5 * time.Second)
	defer ticker.Stop()

	signalID := 0
	for {
		select {
		case <-c.ctx.Done():
			return
		case <-ticker.C:
			signalID++
			// Simulate agent signal
			c.publisher.PublishAgentSignal(&protocol.AgentSignalData{
				SignalID:    "sig-" + string(rune(signalID)),
				AgentType:   "technical",
				Symbol:      "SOL",
				Action:      "buy",
				Confidence:  75.0 + float64(time.Now().Unix()%25),
				Score:       50.0 + float64(time.Now().Unix()%50),
				TargetPrice: 160.0,
				StopLoss:    140.0,
				TakeProfit:  180.0,
				Reasoning:   "RSI oversold, volume increasing",
				Indicators:  []string{"RSI", "Volume", "MACD"},
				Timestamp:   time.Now().UnixMilli(),
			})
		}
	}
}

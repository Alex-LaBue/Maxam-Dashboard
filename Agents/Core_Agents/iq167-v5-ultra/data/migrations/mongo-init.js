// =============================================================================
// IQ-167 V5.0 ULTRA - MongoDB Initialization
// =============================================================================
// © 2024-2025 Maxam Capital Management LLC
// Document store for agent configurations, logs, and unstructured data
// =============================================================================

// Switch to the iq167 database
db = db.getSiblingDB('iq167');

// =============================================================================
// COLLECTIONS
// =============================================================================

// Agent Configurations (detailed configs, weights, parameters)
db.createCollection('agent_configs', {
    validator: {
        $jsonSchema: {
            bsonType: 'object',
            required: ['agent_type', 'version', 'config'],
            properties: {
                agent_type: {
                    bsonType: 'string',
                    description: 'Type of agent'
                },
                version: {
                    bsonType: 'string',
                    description: 'Configuration version'
                },
                config: {
                    bsonType: 'object',
                    description: 'Agent configuration object'
                },
                model_weights: {
                    bsonType: 'binData',
                    description: 'Serialized model weights'
                },
                is_active: {
                    bsonType: 'bool'
                },
                created_at: {
                    bsonType: 'date'
                },
                updated_at: {
                    bsonType: 'date'
                }
            }
        }
    }
});

// Agent Decision Logs (detailed reasoning, inputs, outputs)
db.createCollection('agent_decision_logs', {
    timeseries: {
        timeField: 'timestamp',
        metaField: 'agent_type',
        granularity: 'minutes'
    },
    expireAfterSeconds: 7776000 // 90 days
});

// Market Data Cache (recent snapshots, aggregations)
db.createCollection('market_data_cache');

// User Preferences (complex nested preferences)
db.createCollection('user_preferences');

// Notification Templates
db.createCollection('notification_templates');

// Audit Log Details (extended audit information)
db.createCollection('audit_details', {
    timeseries: {
        timeField: 'timestamp',
        metaField: 'resource_type',
        granularity: 'seconds'
    },
    expireAfterSeconds: 220752000 // 7 years
});

// Research Reports
db.createCollection('research_reports');

// Trading Strategies (user-defined strategies)
db.createCollection('trading_strategies');

// Backtest Results
db.createCollection('backtest_results');

// =============================================================================
// INDEXES
// =============================================================================

// Agent Configs
db.agent_configs.createIndex({ agent_type: 1, version: 1 }, { unique: true });
db.agent_configs.createIndex({ is_active: 1 });

// Agent Decision Logs
db.agent_decision_logs.createIndex({ agent_type: 1, timestamp: -1 });
db.agent_decision_logs.createIndex({ 'metadata.symbol': 1, timestamp: -1 });
db.agent_decision_logs.createIndex({ 'metadata.fund_id': 1, timestamp: -1 });

// Market Data Cache
db.market_data_cache.createIndex({ symbol: 1, venue: 1 });
db.market_data_cache.createIndex({ updated_at: 1 }, { expireAfterSeconds: 3600 });

// User Preferences
db.user_preferences.createIndex({ user_id: 1 }, { unique: true });

// Notification Templates
db.notification_templates.createIndex({ template_type: 1, is_active: 1 });

// Research Reports
db.research_reports.createIndex({ created_at: -1 });
db.research_reports.createIndex({ tags: 1 });
db.research_reports.createIndex({ '$**': 'text' }); // Full-text search

// Trading Strategies
db.trading_strategies.createIndex({ user_id: 1, name: 1 }, { unique: true });
db.trading_strategies.createIndex({ is_active: 1 });

// Backtest Results
db.backtest_results.createIndex({ strategy_id: 1, created_at: -1 });
db.backtest_results.createIndex({ user_id: 1, created_at: -1 });

// =============================================================================
// SEED DATA - Notification Templates
// =============================================================================

db.notification_templates.insertMany([
    {
        template_type: 'order_filled',
        channel: 'email',
        subject: 'Order Filled - {{symbol}}',
        body: 'Your {{side}} order for {{quantity}} {{symbol}} has been filled at {{price}}.',
        is_active: true,
        created_at: new Date()
    },
    {
        template_type: 'order_filled',
        channel: 'slack',
        body: ':white_check_mark: Order Filled: {{side}} {{quantity}} {{symbol}} @ {{price}}',
        is_active: true,
        created_at: new Date()
    },
    {
        template_type: 'risk_alert',
        channel: 'email',
        subject: '[{{severity}}] Risk Alert - {{alert_type}}',
        body: 'A risk alert has been triggered:\n\nType: {{alert_type}}\nSeverity: {{severity}}\nDetails: {{message}}\n\nPlease review immediately.',
        is_active: true,
        created_at: new Date()
    },
    {
        template_type: 'risk_alert',
        channel: 'slack',
        body: ':warning: *Risk Alert* [{{severity}}]\n*Type:* {{alert_type}}\n*Message:* {{message}}',
        is_active: true,
        created_at: new Date()
    },
    {
        template_type: 'daily_report',
        channel: 'email',
        subject: 'Daily Performance Report - {{date}}',
        body: 'Daily Performance Summary:\n\nTotal P&L: {{total_pnl}}\nReturn: {{return_pct}}%\nTrades: {{trade_count}}\nWin Rate: {{win_rate}}%',
        is_active: true,
        created_at: new Date()
    },
    {
        template_type: 'kill_switch',
        channel: 'email',
        subject: '[CRITICAL] Kill Switch Activated',
        body: 'EMERGENCY: Kill switch has been activated.\n\nTriggered by: {{user}}\nReason: {{reason}}\nOrders Cancelled: {{orders_cancelled}}\nPositions Closed: {{positions_closed}}\n\nImmediate attention required.',
        is_active: true,
        created_at: new Date()
    },
    {
        template_type: 'kill_switch',
        channel: 'slack',
        body: ':rotating_light: *KILL SWITCH ACTIVATED* :rotating_light:\n*Triggered by:* {{user}}\n*Reason:* {{reason}}\n*Orders Cancelled:* {{orders_cancelled}}\n*Positions Closed:* {{positions_closed}}',
        is_active: true,
        created_at: new Date()
    }
]);

// =============================================================================
// SEED DATA - Default Agent Configs
// =============================================================================

db.agent_configs.insertMany([
    {
        agent_type: 'sentiment',
        version: '1.0.0',
        config: {
            data_sources: {
                twitter: {
                    enabled: true,
                    weight: 0.3,
                    accounts_to_track: [],
                    keywords: []
                },
                reddit: {
                    enabled: true,
                    weight: 0.2,
                    subreddits: ['cryptocurrency', 'solana', 'ethfinance', 'wallstreetbets']
                },
                news: {
                    enabled: true,
                    weight: 0.3,
                    sources: ['coindesk', 'theblock', 'bloomberg', 'reuters']
                },
                discord: {
                    enabled: true,
                    weight: 0.2,
                    servers: []
                }
            },
            processing: {
                update_interval_seconds: 60,
                lookback_hours: 24,
                min_data_points: 100,
                sentiment_threshold: 0.6
            },
            model: {
                type: 'transformer',
                name: 'finbert',
                confidence_threshold: 0.7
            }
        },
        is_active: true,
        created_at: new Date(),
        updated_at: new Date()
    },
    {
        agent_type: 'technical',
        version: '1.0.0',
        config: {
            indicators: {
                trend: ['EMA_9', 'EMA_21', 'EMA_50', 'EMA_200', 'SMA_20', 'VWAP'],
                momentum: ['RSI_14', 'MACD', 'Stochastic', 'Williams_R', 'CCI'],
                volatility: ['BB_20', 'ATR_14', 'Keltner'],
                volume: ['OBV', 'VWAP_Deviation', 'Volume_Profile', 'MFI']
            },
            timeframes: ['1m', '5m', '15m', '1h', '4h', '1d'],
            signal_weights: {
                '1m': 0.05,
                '5m': 0.10,
                '15m': 0.15,
                '1h': 0.25,
                '4h': 0.25,
                '1d': 0.20
            },
            pattern_recognition: {
                enabled: true,
                patterns: ['head_shoulders', 'double_top', 'double_bottom', 'triangle', 'wedge', 'channel']
            }
        },
        is_active: true,
        created_at: new Date(),
        updated_at: new Date()
    },
    {
        agent_type: 'risk',
        version: '1.0.0',
        config: {
            var_settings: {
                confidence_levels: [0.95, 0.99],
                lookback_days: 252,
                method: 'historical_simulation'
            },
            limits: {
                max_position_size_pct: 15,
                max_sector_exposure_pct: 40,
                max_venue_exposure_pct: 25,
                max_daily_loss_pct: 2.5,
                max_drawdown_pct: 15,
                max_leverage: 3
            },
            correlation: {
                update_interval_minutes: 15,
                lookback_days: 30,
                high_correlation_threshold: 0.7
            },
            stress_testing: {
                scenarios: ['market_crash', 'crypto_winter', 'black_swan', 'liquidity_crisis'],
                frequency: 'daily'
            },
            veto_rules: {
                enabled: true,
                immediate_triggers: ['max_drawdown', 'liquidity_crisis', 'smart_contract_exploit']
            }
        },
        is_active: true,
        created_at: new Date(),
        updated_at: new Date()
    },
    {
        agent_type: 'master',
        version: '1.0.0',
        config: {
            agent_weights: {
                sentiment: 0.10,
                technical: 0.15,
                fundamental: 0.12,
                liquidity: 0.10,
                portfolio: 0.10,
                risk: 0.15,
                macro: 0.08,
                onchain: 0.08,
                momentum: 0.06,
                arbitrage: 0.06
            },
            consensus: {
                min_agents_required: 4,
                min_confidence: 0.6,
                conflict_resolution: 'weighted_average'
            },
            execution: {
                min_confidence_to_trade: 0.65,
                position_sizing_method: 'kelly_fractional',
                kelly_fraction: 0.25
            },
            override_rules: {
                risk_agent_veto: true,
                regulatory_agent_veto: true,
                manual_override_allowed: true
            }
        },
        is_active: true,
        created_at: new Date(),
        updated_at: new Date()
    }
]);

// =============================================================================
// COMPLETED
// =============================================================================

print('IQ-167 V5.0 ULTRA MongoDB Initialized Successfully');

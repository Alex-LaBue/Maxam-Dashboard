//! IQ-167 V5.0 ULTRA Market Data Service
//!
//! High-performance real-time market data service providing:
//! - Multi-source price feeds (DEX, CEX, TradFi)
//! - OHLCV candlestick data
//! - Order book depth
//! - WebSocket streaming
//! - Technical indicators

use anyhow::Result;
use axum::{
    routing::{get, post, delete},
    Router,
};
use std::sync::Arc;
use std::time::Duration;
use tokio::net::TcpListener;
use tower_http::{
    compression::CompressionLayer,
    cors::{Any, CorsLayer},
    timeout::TimeoutLayer,
    trace::TraceLayer,
};
use tracing::{info, error};

mod api;
mod cache;
mod config;
mod db;
mod domain;
mod handlers;
mod models;
mod providers;
mod services;
mod websocket;

use config::Settings;
use db::Database;
use providers::ProviderManager;
use services::{PriceService, OhlcvService, OrderBookService};
use websocket::WebSocketManager;

/// Application state shared across handlers
#[derive(Clone)]
pub struct AppState {
    pub db: Database,
    pub settings: Arc<Settings>,
    pub price_service: Arc<PriceService>,
    pub ohlcv_service: Arc<OhlcvService>,
    pub orderbook_service: Arc<OrderBookService>,
    pub provider_manager: Arc<ProviderManager>,
    pub ws_manager: Arc<WebSocketManager>,
}

#[tokio::main]
async fn main() -> Result<()> {
    // Load environment variables
    dotenvy::dotenv().ok();
    
    // Initialize tracing
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "market_data_service=info,tower_http=info".into()),
        )
        .with_thread_ids(true)
        .with_file(true)
        .with_line_number(true)
        .json()
        .init();
    
    info!("Starting IQ-167 V5.0 ULTRA Market Data Service");
    
    // Load configuration
    let settings = Settings::load()?;
    let settings = Arc::new(settings);
    
    info!(
        port = settings.server.port,
        workers = settings.server.workers,
        "Configuration loaded"
    );
    
    // Initialize database connections
    let db = Database::new(&settings.database, &settings.redis).await?;
    info!("Database connections established");
    
    // Initialize provider manager (connects to data sources)
    let provider_manager = Arc::new(ProviderManager::new(&settings).await?);
    info!(providers = provider_manager.provider_count(), "Data providers initialized");
    
    // Initialize WebSocket manager
    let ws_manager = Arc::new(WebSocketManager::new());
    
    // Initialize services
    let price_service = Arc::new(PriceService::new(
        db.clone(),
        provider_manager.clone(),
        ws_manager.clone(),
    ));
    
    let ohlcv_service = Arc::new(OhlcvService::new(
        db.clone(),
        provider_manager.clone(),
    ));
    
    let orderbook_service = Arc::new(OrderBookService::new(
        db.clone(),
        provider_manager.clone(),
        ws_manager.clone(),
    ));
    
    // Build application state
    let state = AppState {
        db,
        settings: settings.clone(),
        price_service,
        ohlcv_service,
        orderbook_service,
        provider_manager,
        ws_manager: ws_manager.clone(),
    };
    
    // Build router
    let app = create_router(state);
    
    // Start server
    let addr = format!("{}:{}", settings.server.host, settings.server.port);
    let listener = TcpListener::bind(&addr).await?;
    
    info!(address = %addr, "Market Data Service listening");
    
    // Spawn WebSocket manager background task
    let ws_manager_clone = ws_manager.clone();
    tokio::spawn(async move {
        ws_manager_clone.run().await;
    });
    
    // Serve with graceful shutdown
    axum::serve(listener, app)
        .with_graceful_shutdown(shutdown_signal())
        .await?;
    
    info!("Market Data Service shutdown complete");
    Ok(())
}

/// Create the application router with all routes
fn create_router(state: AppState) -> Router {
    // CORS configuration
    let cors = CorsLayer::new()
        .allow_origin(Any)
        .allow_methods(Any)
        .allow_headers(Any)
        .max_age(Duration::from_secs(3600));
    
    // API v1 routes
    let api_v1 = Router::new()
        // Prices
        .route("/prices", get(handlers::prices::list_prices))
        .route("/prices/:symbol", get(handlers::prices::get_price))
        .route("/prices/:symbol/history", get(handlers::prices::get_price_history))
        .route("/prices/batch", post(handlers::prices::get_batch_prices))
        
        // OHLCV / Candlesticks
        .route("/ohlcv/:symbol", get(handlers::ohlcv::get_ohlcv))
        .route("/ohlcv/:symbol/latest", get(handlers::ohlcv::get_latest_candle))
        .route("/ohlcv/batch", post(handlers::ohlcv::get_batch_ohlcv))
        
        // Order Book
        .route("/orderbook/:symbol", get(handlers::orderbook::get_orderbook))
        .route("/orderbook/:symbol/depth", get(handlers::orderbook::get_depth))
        .route("/orderbook/:symbol/spread", get(handlers::orderbook::get_spread))
        
        // Trades
        .route("/trades/:symbol", get(handlers::trades::get_trades))
        .route("/trades/:symbol/recent", get(handlers::trades::get_recent_trades))
        
        // Ticker
        .route("/ticker", get(handlers::ticker::list_tickers))
        .route("/ticker/:symbol", get(handlers::ticker::get_ticker))
        .route("/ticker/24h", get(handlers::ticker::get_24h_stats))
        
        // Assets & Symbols
        .route("/assets", get(handlers::assets::list_assets))
        .route("/assets/:symbol", get(handlers::assets::get_asset))
        .route("/symbols", get(handlers::assets::list_symbols))
        .route("/symbols/search", get(handlers::assets::search_symbols))
        
        // Technical Indicators
        .route("/indicators/:symbol", get(handlers::indicators::get_indicators))
        .route("/indicators/:symbol/sma", get(handlers::indicators::get_sma))
        .route("/indicators/:symbol/ema", get(handlers::indicators::get_ema))
        .route("/indicators/:symbol/rsi", get(handlers::indicators::get_rsi))
        .route("/indicators/:symbol/macd", get(handlers::indicators::get_macd))
        .route("/indicators/:symbol/bollinger", get(handlers::indicators::get_bollinger))
        
        // Providers
        .route("/providers", get(handlers::providers::list_providers))
        .route("/providers/:id/status", get(handlers::providers::get_provider_status))
        
        // WebSocket
        .route("/ws", get(handlers::websocket::ws_handler));
    
    // Admin routes
    let admin_routes = Router::new()
        .route("/providers", get(handlers::admin::list_all_providers))
        .route("/providers/:id/enable", post(handlers::admin::enable_provider))
        .route("/providers/:id/disable", post(handlers::admin::disable_provider))
        .route("/cache/clear", delete(handlers::admin::clear_cache))
        .route("/system/status", get(handlers::admin::get_system_status))
        .route("/system/config", get(handlers::admin::get_system_config));
    
    // Combine all routes
    Router::new()
        .nest("/api/v1", api_v1)
        .nest("/api/v1/admin", admin_routes)
        .route("/health", get(handlers::health::health_check))
        .route("/ready", get(handlers::health::readiness_check))
        .route("/live", get(handlers::health::liveness_check))
        .route("/metrics", get(handlers::health::metrics))
        .layer(TraceLayer::new_for_http())
        .layer(CompressionLayer::new())
        .layer(TimeoutLayer::new(Duration::from_secs(30)))
        .layer(cors)
        .with_state(state)
}

/// Graceful shutdown signal handler
async fn shutdown_signal() {
    let ctrl_c = async {
        tokio::signal::ctrl_c()
            .await
            .expect("Failed to install Ctrl+C handler");
    };

    #[cfg(unix)]
    let terminate = async {
        tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
            .expect("Failed to install signal handler")
            .recv()
            .await;
    };

    #[cfg(not(unix))]
    let terminate = std::future::pending::<()>();

    tokio::select! {
        _ = ctrl_c => {},
        _ = terminate => {},
    }

    info!("Shutdown signal received");
}

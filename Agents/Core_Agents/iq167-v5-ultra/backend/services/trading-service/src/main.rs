//! IQ-167 V5.0 ULTRA Trading Service
//! 
//! High-Performance Order Management System for multi-asset algorithmic trading.
//! Supports crypto DEX/CEX, traditional finance venues, and derivatives markets.

use std::{net::SocketAddr, sync::Arc, time::Duration};
use anyhow::Result;
use axum::{
    extract::FromRef,
    middleware,
    routing::{get, post, put, delete},
    Router,
};
use sqlx::postgres::PgPoolOptions;
use tokio::{signal, sync::RwLock};
use tower::ServiceBuilder;
use tower_http::{
    compression::CompressionLayer,
    cors::{Any, CorsLayer},
    request_id::MakeRequestUuid,
    trace::TraceLayer,
    timeout::TimeoutLayer,
};
use tracing::{info, warn, error, Level};
use tracing_subscriber::{layer::SubscriberExt, util::SubscriberInitExt, EnvFilter};

mod api;
mod config;
mod db;
mod domain;
mod execution;
mod handlers;
mod models;
mod services;
mod venues;
mod websocket;

use config::Settings;
use db::Database;
use services::{OrderService, PositionService, ExecutionService};
use venues::VenueManager;
use websocket::WebSocketManager;

/// Application state shared across all handlers
#[derive(Clone)]
pub struct AppState {
    pub db: Database,
    pub settings: Arc<Settings>,
    pub order_service: Arc<OrderService>,
    pub position_service: Arc<PositionService>,
    pub execution_service: Arc<ExecutionService>,
    pub venue_manager: Arc<VenueManager>,
    pub ws_manager: Arc<WebSocketManager>,
}

impl FromRef<AppState> for Database {
    fn from_ref(state: &AppState) -> Self {
        state.db.clone()
    }
}

#[tokio::main]
async fn main() -> Result<()> {
    // Load environment variables
    dotenvy::dotenv().ok();
    
    // Initialize tracing
    init_tracing();
    
    info!("Starting IQ-167 V5.0 ULTRA Trading Service");
    
    // Load configuration
    let settings = Arc::new(Settings::new()?);
    info!("Configuration loaded successfully");
    
    // Initialize database connections
    let db = Database::new(&settings).await?;
    info!("Database connections established");
    
    // Initialize services
    let venue_manager = Arc::new(VenueManager::new(&settings).await?);
    info!("Venue manager initialized with {} venues", venue_manager.venue_count());
    
    let ws_manager = Arc::new(WebSocketManager::new());
    
    let order_service = Arc::new(OrderService::new(
        db.clone(),
        venue_manager.clone(),
        ws_manager.clone(),
    ));
    
    let position_service = Arc::new(PositionService::new(db.clone()));
    
    let execution_service = Arc::new(ExecutionService::new(
        db.clone(),
        venue_manager.clone(),
        order_service.clone(),
        position_service.clone(),
        ws_manager.clone(),
    ));
    
    info!("Services initialized");
    
    // Build application state
    let state = AppState {
        db,
        settings: settings.clone(),
        order_service,
        position_service,
        execution_service,
        venue_manager,
        ws_manager: ws_manager.clone(),
    };
    
    // Build router
    let app = build_router(state.clone());
    
    // Get server address
    let addr = SocketAddr::from(([0, 0, 0, 0], settings.server.port));
    info!("Starting server on {}", addr);
    
    // Create TCP listener
    let listener = tokio::net::TcpListener::bind(addr).await?;
    
    // Spawn WebSocket event loop
    let ws_handle = tokio::spawn(async move {
        ws_manager.run().await;
    });
    
    // Start server with graceful shutdown
    axum::serve(listener, app)
        .with_graceful_shutdown(shutdown_signal())
        .await?;
    
    // Cleanup
    info!("Shutting down...");
    ws_handle.abort();
    info!("Trading Service stopped");
    
    Ok(())
}

/// Initialize tracing and logging
fn init_tracing() {
    let env_filter = EnvFilter::try_from_default_env()
        .unwrap_or_else(|_| EnvFilter::new("trading_service=debug,tower_http=debug,sqlx=warn"));
    
    let fmt_layer = tracing_subscriber::fmt::layer()
        .with_target(true)
        .with_thread_ids(true)
        .with_file(true)
        .with_line_number(true);
    
    tracing_subscriber::registry()
        .with(env_filter)
        .with(fmt_layer)
        .init();
}

/// Build the application router with all routes
fn build_router(state: AppState) -> Router {
    // CORS configuration
    let cors = CorsLayer::new()
        .allow_origin(Any)
        .allow_methods(Any)
        .allow_headers(Any)
        .max_age(Duration::from_secs(3600));
    
    // Build service layers
    let service_layers = ServiceBuilder::new()
        .layer(TraceLayer::new_for_http())
        .layer(CompressionLayer::new())
        .layer(TimeoutLayer::new(Duration::from_secs(30)))
        .layer(cors);
    
    // API routes
    let api_v1 = Router::new()
        // Order routes
        .route("/orders", get(handlers::orders::list_orders))
        .route("/orders", post(handlers::orders::create_order))
        .route("/orders/:id", get(handlers::orders::get_order))
        .route("/orders/:id", put(handlers::orders::update_order))
        .route("/orders/:id/cancel", post(handlers::orders::cancel_order))
        .route("/orders/:id/fills", get(handlers::orders::get_order_fills))
        .route("/orders/bulk", post(handlers::orders::create_bulk_orders))
        .route("/orders/bulk/cancel", post(handlers::orders::cancel_bulk_orders))
        
        // Position routes
        .route("/positions", get(handlers::positions::list_positions))
        .route("/positions/:id", get(handlers::positions::get_position))
        .route("/positions/:symbol", get(handlers::positions::get_position_by_symbol))
        .route("/positions/summary", get(handlers::positions::get_positions_summary))
        .route("/positions/:id/close", post(handlers::positions::close_position))
        
        // Fill routes
        .route("/fills", get(handlers::fills::list_fills))
        .route("/fills/:id", get(handlers::fills::get_fill))
        .route("/fills/recent", get(handlers::fills::get_recent_fills))
        
        // Execution routes
        .route("/execution/status", get(handlers::execution::get_execution_status))
        .route("/execution/venues", get(handlers::execution::list_venues))
        .route("/execution/venues/:id/status", get(handlers::execution::get_venue_status))
        .route("/execution/smart-route", post(handlers::execution::smart_route_order))
        
        // Trading session routes
        .route("/sessions", get(handlers::sessions::list_sessions))
        .route("/sessions", post(handlers::sessions::create_session))
        .route("/sessions/:id", get(handlers::sessions::get_session))
        .route("/sessions/:id/start", post(handlers::sessions::start_session))
        .route("/sessions/:id/stop", post(handlers::sessions::stop_session))
        .route("/sessions/:id/pause", post(handlers::sessions::pause_session))
        
        // Analytics routes
        .route("/analytics/pnl", get(handlers::analytics::get_pnl))
        .route("/analytics/performance", get(handlers::analytics::get_performance))
        .route("/analytics/trades", get(handlers::analytics::get_trade_analytics))
        
        // WebSocket
        .route("/ws", get(handlers::websocket::ws_handler));
    
    // Admin routes (require elevated permissions)
    let admin_routes = Router::new()
        .route("/venues", get(handlers::admin::list_all_venues))
        .route("/venues/:id/enable", post(handlers::admin::enable_venue))
        .route("/venues/:id/disable", post(handlers::admin::disable_venue))
        .route("/system/status", get(handlers::admin::get_system_status))
        .route("/system/config", get(handlers::admin::get_system_config))
        .route("/orders/purge", delete(handlers::admin::purge_old_orders));
    
    // Health routes
    let health_routes = Router::new()
        .route("/health", get(handlers::health::health_check))
        .route("/ready", get(handlers::health::readiness_check))
        .route("/live", get(handlers::health::liveness_check))
        .route("/metrics", get(handlers::health::metrics));
    
    // Combine all routes
    Router::new()
        .nest("/api/v1", api_v1)
        .nest("/api/v1/admin", admin_routes)
        .merge(health_routes)
        .layer(service_layers)
        .with_state(state)
}

/// Graceful shutdown signal handler
async fn shutdown_signal() {
    let ctrl_c = async {
        signal::ctrl_c()
            .await
            .expect("Failed to install Ctrl+C handler");
    };

    #[cfg(unix)]
    let terminate = async {
        signal::unix::signal(signal::unix::SignalKind::terminate())
            .expect("Failed to install signal handler")
            .recv()
            .await;
    };

    #[cfg(not(unix))]
    let terminate = std::future::pending::<()>();

    tokio::select! {
        _ = ctrl_c => {
            info!("Received Ctrl+C, starting graceful shutdown");
        }
        _ = terminate => {
            info!("Received terminate signal, starting graceful shutdown");
        }
    }
}

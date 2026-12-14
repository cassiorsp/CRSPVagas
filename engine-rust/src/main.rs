mod application;
mod domain;
mod infrastructure;
mod presentation;

use crate::application::commands::executar_varredura_global;
use crate::infrastructure::{build_http_client, init_db_pool, AppConfig, AppState};
use std::net::SocketAddr;
use std::time::Duration;
use tokio::net::TcpListener;
use tracing::{error, info};
use tracing_subscriber::EnvFilter;

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .init();

    let config = AppConfig::from_env();
    let port = config.rust_port;
    let interval_hours = config.scan_interval_hours;

    let db = init_db_pool(&config.database_url)
        .await
        .expect("Failed to connect to PostgreSQL");
    let http = build_http_client();

    let state = AppState { db, http, config };

    // Agendador automático de varredura a cada N horas (padrão: 3h)
    let scheduler_state = state.clone();
    tokio::spawn(async move {
        let interval = Duration::from_secs(interval_hours * 3600);
        // Aguarda 15s após boot para SearXNG estabilizar antes da 1ª varredura
        tokio::time::sleep(Duration::from_secs(15)).await;
        loop {
            info!("Agendador: iniciando varredura automática...");
            if let Err(e) = executar_varredura_global(&scheduler_state).await {
                error!("Agendador: erro na varredura automática: {e}");
            }
            tokio::time::sleep(interval).await;
        }
    });

    let app = presentation::build_router(state);
    let addr = SocketAddr::from(([0, 0, 0, 0], port));
    info!("CRSPVagas Engine Rust (CQRS + SPA) ouvindo em http://{addr}");

    let listener = TcpListener::bind(addr).await.expect("Failed to bind port");
    axum::serve(listener, app).await.expect("Server failed");
}

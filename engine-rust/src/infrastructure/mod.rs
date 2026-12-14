use fernet::Fernet;
use reqwest::Client;
use sha2::{Digest, Sha256};
use sqlx::{postgres::PgPoolOptions, PgPool};
use std::env;
use std::time::Duration;
use url::Url;

#[derive(Clone)]
pub struct AppConfig {
    pub database_url: String,
    pub fernet_key: String,
    pub searxng_url: String,
    pub rust_port: u16,
    pub scan_interval_hours: u64,
    pub frontend_dir: String,
    pub screenshots_dir: String,
}

impl AppConfig {
    pub fn from_env() -> Self {
        Self {
            database_url: env::var("DATABASE_URL")
                .expect("DATABASE_URL must be set"),
            fernet_key: env::var("FERNET_KEY")
                .expect("FERNET_KEY must be set"),
            searxng_url: env::var("SEARXNG_URL")
                .unwrap_or_else(|_| "http://searxng:8080".to_string()),
            rust_port: env::var("RUST_PORT")
                .ok()
                .and_then(|v| v.parse().ok())
                .unwrap_or(5060),
            scan_interval_hours: env::var("SCAN_INTERVAL_HOURS")
                .ok()
                .and_then(|v| v.parse().ok())
                .unwrap_or(3),
            frontend_dir: env::var("FRONTEND_DIR")
                .unwrap_or_else(|_| "/app/frontend".to_string()),
            screenshots_dir: env::var("SCREENSHOTS_DIR")
                .unwrap_or_else(|_| "/app/screenshots".to_string()),
        }
    }
}

#[derive(Clone)]
pub struct AppState {
    pub db: PgPool,
    pub http: Client,
    pub config: AppConfig,
}

pub async fn init_db_pool(database_url: &str) -> Result<PgPool, sqlx::Error> {
    PgPoolOptions::new()
        .max_connections(15)
        .acquire_timeout(Duration::from_secs(10))
        .connect(database_url)
        .await
}

pub fn build_http_client() -> Client {
    Client::builder()
        .timeout(Duration::from_secs(25))
        .user_agent("CRSPVagas/1.0 (+https://github.com/cassiorsp/CRSPVagas)")
        .build()
        .expect("Failed to build HTTP client")
}

pub fn encrypt_secret(fernet_key: &str, plaintext: &str) -> Result<String, String> {
    let fernet = Fernet::new(fernet_key).ok_or_else(|| "Invalid FERNET_KEY".to_string())?;
    Ok(fernet.encrypt(plaintext.as_bytes()))
}

pub fn decrypt_secret(fernet_key: &str, token: &str) -> Result<String, String> {
    let fernet = Fernet::new(fernet_key).ok_or_else(|| "Invalid FERNET_KEY".to_string())?;
    let bytes = fernet
        .decrypt(token)
        .map_err(|e| format!("Fernet decrypt failed: {e:?}"))?;
    String::from_utf8(bytes).map_err(|e| format!("UTF-8 decode error: {e}"))
}

/// Normalizes a job URL (strips tracking query params and fragments) and returns (clean_url, sha256_hex).
pub fn normalize_and_hash_url(raw_url: &str) -> (String, String) {
    let clean = match Url::parse(raw_url.trim()) {
        Ok(mut parsed) => {
            parsed.set_fragment(None);
            let filtered_pairs: Vec<(String, String)> = parsed
                .query_pairs()
                .filter(|(k, _)| {
                    let kl = k.to_lowercase();
                    !kl.starts_with("utm_")
                        && kl != "ref"
                        && kl != "source"
                        && kl != "gh_src"
                        && kl != "lever-source"
                })
                .map(|(k, v)| (k.into_owned(), v.into_owned()))
                .collect();
            if filtered_pairs.is_empty() {
                parsed.set_query(None);
            } else {
                parsed
                    .query_pairs_mut()
                    .clear()
                    .extend_pairs(filtered_pairs);
            }
            parsed.to_string().trim_end_matches('/').to_string()
        }
        Err(_) => raw_url.trim().to_string(),
    };

    let mut hasher = Sha256::new();
    hasher.update(clean.as_bytes());
    let hash = hex::encode(hasher.finalize());
    (clean, hash)
}

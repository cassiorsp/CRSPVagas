use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Debug, Clone, Serialize, Deserialize, sqlx::FromRow)]
pub struct JobApplication {
    pub id: i32,
    pub url_hash: String,
    pub url: String,
    pub title: String,
    pub company: String,
    pub location: String,
    pub source: String,
    pub status: String,
    pub ai_score: i32,
    pub ai_reasoning: String,
    pub cover_letter: String,
    pub screening_answers: Value,
    pub screenshot_path: String,
    pub error_message: String,
    pub discovered_at: DateTime<Utc>,
    pub applied_at: Option<DateTime<Utc>>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize, sqlx::FromRow)]
pub struct SearchRun {
    pub id: i32,
    pub engine: String,
    pub query: String,
    pub urls_found: i32,
    pub new_jobs_saved: i32,
    pub status: String,
    pub error_message: String,
    pub executed_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize, sqlx::FromRow)]
pub struct PlatformAccountView {
    pub id: i32,
    pub domain: String,
    pub email: String,
    pub imap_verified: bool,
    pub notes: String,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DashboardSummary {
    pub total_descobertas: i64,
    pub aprovadas_ia: i64,
    pub pre_preenchidas: i64,
    pub candidatadas: i64,
    pub contas_criadas: i64,
    pub buscas_executadas: i64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct SalvarCredencialPayload {
    pub domain: String,
    pub email: String,
    pub password: String,
    #[serde(default)]
    pub notes: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, sqlx::FromRow)]
pub struct SystemSecretView {
    pub id: i32,
    pub secret_key: String,
    pub description: String,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct SalvarSystemSecretPayload {
    pub secret_key: String,
    pub value: String,
    #[serde(default)]
    pub description: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct DiscoveredJob {
    pub url: String,
    pub title: String,
    pub company: String,
    pub location: String,
    pub source: String,
}

use crate::application::{commands, queries};
use crate::domain::{SalvarCredencialPayload, SalvarSystemSecretPayload};
use crate::infrastructure::AppState;
use axum::{
    extract::{Path, Query, State},
    http::{header, HeaderValue, StatusCode},
    response::{IntoResponse, Response},
    routing::{delete, get, post, put},
    Json, Router,
};
use serde::Deserialize;
use serde_json::json;
use tower_http::{
    cors::{Any, CorsLayer},
    services::ServeDir,
};

#[derive(Deserialize)]
pub struct JobsFilterQuery {
    pub status: Option<String>,
}

async fn handle_scan(State(state): State<AppState>) -> Response {
    match commands::executar_varredura_global(&state).await {
        Ok(res) => (StatusCode::OK, Json(json!({ "ok": true, "result": res }))).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_complete_job(
    State(state): State<AppState>,
    Path(job_id): Path<i32>,
) -> Response {
    match commands::concluir_candidatura(&state, job_id).await {
        Ok(affected) if affected > 0 => {
            (StatusCode::OK, Json(json!({ "ok": true, "job_id": job_id }))).into_response()
        }
        Ok(_) => (
            StatusCode::NOT_FOUND,
            Json(json!({ "ok": false, "error": "Vaga não encontrada." })),
        )
            .into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_save_account(
    State(state): State<AppState>,
    Json(payload): Json<SalvarCredencialPayload>,
) -> Response {
    match commands::salvar_credencial_portal(&state, payload).await {
        Ok(()) => (StatusCode::OK, Json(json!({ "ok": true }))).into_response(),
        Err(e) => (
            StatusCode::BAD_REQUEST,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_update_account(
    State(state): State<AppState>,
    Path(account_id): Path<i32>,
    Json(payload): Json<SalvarCredencialPayload>,
) -> Response {
    match commands::atualizar_credencial_portal(&state, account_id, payload).await {
        Ok(affected) if affected > 0 => {
            (StatusCode::OK, Json(json!({ "ok": true }))).into_response()
        }
        Ok(_) => (
            StatusCode::NOT_FOUND,
            Json(json!({ "ok": false, "error": "Conta não encontrada." })),
        )
            .into_response(),
        Err(e) => (
            StatusCode::BAD_REQUEST,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_delete_account(
    State(state): State<AppState>,
    Path(account_id): Path<i32>,
) -> Response {
    match commands::excluir_credencial_portal(&state, account_id).await {
        Ok(affected) if affected > 0 => {
            (StatusCode::OK, Json(json!({ "ok": true }))).into_response()
        }
        Ok(_) => (
            StatusCode::NOT_FOUND,
            Json(json!({ "ok": false, "error": "Conta não encontrada." })),
        )
            .into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_save_secret(
    State(state): State<AppState>,
    Json(payload): Json<SalvarSystemSecretPayload>,
) -> Response {
    match commands::salvar_system_secret(&state, payload).await {
        Ok(()) => (StatusCode::OK, Json(json!({ "ok": true }))).into_response(),
        Err(e) => (
            StatusCode::BAD_REQUEST,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_list_secrets(State(state): State<AppState>) -> Response {
    match queries::listar_system_secrets(&state).await {
        Ok(secrets) => (StatusCode::OK, Json(secrets)).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_reveal_secret(
    State(state): State<AppState>,
    Path(secret_key): Path<String>,
) -> Response {
    match queries::revelar_system_secret(&state, &secret_key).await {
        Ok(value) => (StatusCode::OK, Json(json!({ "value": value }))).into_response(),
        Err(e) => (
            StatusCode::BAD_REQUEST,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_dashboard(State(state): State<AppState>) -> Response {
    match queries::obter_resumo_dashboard(&state).await {
        Ok(summary) => (StatusCode::OK, Json(summary)).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_list_jobs(
    State(state): State<AppState>,
    Query(filter): Query<JobsFilterQuery>,
) -> Response {
    match queries::listar_vagas(&state, filter.status.as_deref()).await {
        Ok(jobs) => (StatusCode::OK, Json(jobs)).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_list_search_runs(State(state): State<AppState>) -> Response {
    match queries::listar_historico_buscas(&state).await {
        Ok(runs) => (StatusCode::OK, Json(runs)).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_list_accounts(State(state): State<AppState>) -> Response {
    match queries::listar_contas_cadastradas(&state).await {
        Ok(accounts) => (StatusCode::OK, Json(accounts)).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_reveal_password(
    State(state): State<AppState>,
    Path(account_id): Path<i32>,
) -> Response {
    match queries::revelar_senha_conta(&state, account_id).await {
        Ok(password) => (StatusCode::OK, Json(json!({ "password": password }))).into_response(),
        Err(e) => (
            StatusCode::BAD_REQUEST,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_export_csv(State(state): State<AppState>) -> Response {
    match queries::exportar_relatorio_csv(&state).await {
        Ok(csv_body) => (
            StatusCode::OK,
            [
                (
                    header::CONTENT_TYPE,
                    HeaderValue::from_static("text/csv; charset=utf-8"),
                ),
                (
                    header::CONTENT_DISPOSITION,
                    HeaderValue::from_static("attachment; filename=\"crspvagas_relatorio.csv\""),
                ),
            ],
            csv_body,
        )
            .into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_health() -> impl IntoResponse {
    (StatusCode::OK, Json(json!({ "status": "ok", "service": "crspvagas-engine" })))
}

async fn handle_reprocess_job(
    State(state): State<AppState>,
    Path(job_id): Path<i32>,
) -> Response {
    match commands::reprocessar_vaga(&state, job_id).await {
        Ok(affected) if affected > 0 => {
            (StatusCode::OK, Json(json!({ "ok": true, "job_id": job_id }))).into_response()
        }
        Ok(_) => (
            StatusCode::NOT_FOUND,
            Json(json!({ "ok": false, "error": "Vaga não encontrada ou já marcada como Candidatada." })),
        )
            .into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_reprocess_prefilled(State(state): State<AppState>) -> Response {
    match commands::reprocessar_pre_preenchidas(&state).await {
        Ok(affected) => (StatusCode::OK, Json(json!({ "ok": true, "requeued": affected }))).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

async fn handle_get_profile(State(state): State<AppState>) -> Response {
    match queries::obter_perfil_candidato(&state).await {
        Ok(Some(profile)) => (StatusCode::OK, Json(profile)).into_response(),
        Ok(None) => (
            StatusCode::NOT_FOUND,
            Json(json!({ "error": "Perfil ainda não inicializado." })),
        )
            .into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": e })),
        )
            .into_response(),
    }
}

async fn handle_save_profile(
    State(state): State<AppState>,
    Json(payload): Json<serde_json::Value>,
) -> Response {
    match commands::salvar_perfil_candidato(&state, payload).await {
        Ok(()) => (StatusCode::OK, Json(json!({ "ok": true }))).into_response(),
        Err(e) => (
            StatusCode::BAD_REQUEST,
            Json(json!({ "ok": false, "error": e })),
        )
            .into_response(),
    }
}

pub fn build_router(state: AppState) -> Router {
    let cors = CorsLayer::new()
        .allow_origin(Any)
        .allow_methods(Any)
        .allow_headers(Any);

    let screenshots_service = ServeDir::new(&state.config.screenshots_dir);
    let frontend_service = ServeDir::new(&state.config.frontend_dir);

    Router::new()
        .route("/api/health", get(handle_health))
        // Commands (CQRS Write)
        .route("/api/commands/scan", post(handle_scan))
        .route("/api/commands/jobs/reprocess-prefilled", post(handle_reprocess_prefilled))
        .route("/api/commands/jobs/:id/reprocess", post(handle_reprocess_job))
        .route("/api/commands/jobs/:id/complete", post(handle_complete_job))
        .route("/api/commands/profile", put(handle_save_profile))
        .route("/api/commands/accounts", post(handle_save_account))
        .route("/api/commands/accounts/:id", put(handle_update_account))
        .route("/api/commands/accounts/:id", delete(handle_delete_account))
        .route("/api/commands/secrets", post(handle_save_secret))
        // Queries (CQRS Read)
        .route("/api/queries/dashboard", get(handle_dashboard))
        .route("/api/queries/profile", get(handle_get_profile))
        .route("/api/queries/jobs", get(handle_list_jobs))
        .route("/api/queries/search-runs", get(handle_list_search_runs))
        .route("/api/queries/accounts", get(handle_list_accounts))
        .route("/api/queries/accounts/:id/reveal", get(handle_reveal_password))
        .route("/api/queries/secrets", get(handle_list_secrets))
        .route("/api/queries/secrets/:key/reveal", get(handle_reveal_secret))
        .route("/api/queries/export/csv", get(handle_export_csv))
        // Static files
        .nest_service("/screenshots", screenshots_service)
        .fallback_service(frontend_service)
        .layer(cors)
        .with_state(state)
}

use crate::domain::{
    DashboardSummary, JobApplication, PlatformAccountView, SearchRun, SystemSecretView,
};
use crate::infrastructure::{decrypt_secret, AppState};
use sqlx::Row;

/// Query: ObterResumoDashboardQuery
pub async fn obter_resumo_dashboard(state: &AppState) -> Result<DashboardSummary, String> {
    let row = sqlx::query(
        r#"
        SELECT
            (SELECT COUNT(*) FROM job_applications) AS total_descobertas,
            (SELECT COUNT(*) FROM job_applications WHERE ai_score >= 65 AND status <> 'DISCARDED') AS aprovadas_ia,
            (SELECT COUNT(*) FROM job_applications WHERE status IN ('READY', 'NEEDS_REVIEW')) AS pre_preenchidas,
            (SELECT COUNT(*) FROM job_applications WHERE status = 'APPLIED') AS candidatadas,
            (SELECT COUNT(*) FROM platform_accounts) AS contas_criadas,
            (SELECT COUNT(*) FROM search_runs) AS buscas_executadas
        "#,
    )
    .fetch_one(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))?;

    Ok(DashboardSummary {
        total_descobertas: row.try_get("total_descobertas").unwrap_or(0),
        aprovadas_ia: row.try_get("aprovadas_ia").unwrap_or(0),
        pre_preenchidas: row.try_get("pre_preenchidas").unwrap_or(0),
        candidatadas: row.try_get("candidatadas").unwrap_or(0),
        contas_criadas: row.try_get("contas_criadas").unwrap_or(0),
        buscas_executadas: row.try_get("buscas_executadas").unwrap_or(0),
    })
}

/// Query: ListarVagasQuery
pub async fn listar_vagas(
    state: &AppState,
    status_filter: Option<&str>,
) -> Result<Vec<JobApplication>, String> {
    let status = status_filter.unwrap_or("ALL").trim().to_uppercase();

    let rows = if status == "ALL" || status.is_empty() {
        sqlx::query_as::<_, JobApplication>(
            r#"
            SELECT id, url_hash, url, title, company, location, source, status,
                   ai_score, ai_reasoning, cover_letter, screening_answers,
                   screenshot_path, error_message, discovered_at, applied_at, updated_at
            FROM job_applications
            ORDER BY ai_score DESC, discovered_at DESC
            LIMIT 500
            "#,
        )
        .fetch_all(&state.db)
        .await
    } else {
        sqlx::query_as::<_, JobApplication>(
            r#"
            SELECT id, url_hash, url, title, company, location, source, status,
                   ai_score, ai_reasoning, cover_letter, screening_answers,
                   screenshot_path, error_message, discovered_at, applied_at, updated_at
            FROM job_applications
            WHERE status = $1
            ORDER BY ai_score DESC, discovered_at DESC
            LIMIT 500
            "#,
        )
        .bind(&status)
        .fetch_all(&state.db)
        .await
    };

    rows.map_err(|e| format!("DB error: {e}"))
}

/// Query: ListarHistoricoBuscasQuery
pub async fn listar_historico_buscas(state: &AppState) -> Result<Vec<SearchRun>, String> {
    sqlx::query_as::<_, SearchRun>(
        r#"
        SELECT id, engine, query, urls_found, new_jobs_saved, status, error_message, executed_at
        FROM search_runs
        ORDER BY executed_at DESC
        LIMIT 250
        "#,
    )
    .fetch_all(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))
}

/// Query: ListarContasCadastradasQuery
pub async fn listar_contas_cadastradas(
    state: &AppState,
) -> Result<Vec<PlatformAccountView>, String> {
    sqlx::query_as::<_, PlatformAccountView>(
        r#"
        SELECT id, domain, email, imap_verified, notes, created_at, updated_at
        FROM platform_accounts
        ORDER BY domain ASC
        "#,
    )
    .fetch_all(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))
}

/// Query: RevelarSenhaContaQuery (decrypts on demand for vault UI)
pub async fn revelar_senha_conta(state: &AppState, account_id: i32) -> Result<String, String> {
    let row = sqlx::query("SELECT encrypted_password FROM platform_accounts WHERE id = $1")
        .bind(account_id)
        .fetch_optional(&state.db)
        .await
        .map_err(|e| format!("DB error: {e}"))?;

    let Some(row) = row else {
        return Err("Conta não encontrada.".to_string());
    };

    let encrypted: String = row.try_get("encrypted_password").map_err(|e| e.to_string())?;
    decrypt_secret(&state.config.fernet_key, &encrypted)
}

/// Query: ListarSystemSecretsQuery
pub async fn listar_system_secrets(state: &AppState) -> Result<Vec<SystemSecretView>, String> {
    sqlx::query_as::<_, SystemSecretView>(
        r#"
        SELECT id, secret_key, description, updated_at
        FROM system_secrets
        ORDER BY secret_key ASC
        "#,
    )
    .fetch_all(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))
}

/// Query: RevelarSystemSecretQuery
pub async fn revelar_system_secret(state: &AppState, secret_key: &str) -> Result<String, String> {
    let row = sqlx::query("SELECT encrypted_value FROM system_secrets WHERE secret_key = $1")
        .bind(secret_key.trim().to_uppercase())
        .fetch_optional(&state.db)
        .await
        .map_err(|e| format!("DB error: {e}"))?;

    let Some(row) = row else {
        return Err("Segredo não encontrado.".to_string());
    };

    let encrypted: String = row.try_get("encrypted_value").map_err(|e| e.to_string())?;
    decrypt_secret(&state.config.fernet_key, &encrypted)
}

/// Query: ExportarRelatorioCsvQuery
pub async fn exportar_relatorio_csv(state: &AppState) -> Result<String, String> {
    let jobs = listar_vagas(state, Some("ALL")).await?;
    let mut wtr = csv::Writer::from_writer(vec![]);

    wtr.write_record([
        "id",
        "status",
        "ai_score",
        "title",
        "company",
        "location",
        "source",
        "url",
        "discovered_at",
        "applied_at",
        "ai_reasoning",
    ])
    .map_err(|e| e.to_string())?;

    for j in jobs {
        wtr.write_record([
            j.id.to_string(),
            j.status,
            j.ai_score.to_string(),
            j.title,
            j.company,
            j.location,
            j.source,
            j.url,
            j.discovered_at.to_rfc3339(),
            j.applied_at.map(|d| d.to_rfc3339()).unwrap_or_default(),
            j.ai_reasoning,
        ])
        .map_err(|e| e.to_string())?;
    }

    let data = wtr.into_inner().map_err(|e| e.to_string())?;
    String::from_utf8(data).map_err(|e| e.to_string())
}

/// Query: ObterPerfilCandidatoQuery
pub async fn obter_perfil_candidato(state: &AppState) -> Result<Option<serde_json::Value>, String> {
    let row = sqlx::query("SELECT profile FROM candidate_profile WHERE id = 1")
        .fetch_optional(&state.db)
        .await
        .map_err(|e| format!("DB error: {e}"))?;

    match row {
        Some(r) => {
            let profile: serde_json::Value = r.try_get("profile").map_err(|e| e.to_string())?;
            Ok(Some(profile))
        }
        None => Ok(None),
    }
}

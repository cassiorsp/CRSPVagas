use crate::domain::{DiscoveredJob, SalvarCredencialPayload, SalvarSystemSecretPayload};
use crate::infrastructure::{encrypt_secret, normalize_and_hash_url, AppState};
use futures::future::join_all;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use tracing::{error, info, warn};

#[derive(Debug, Serialize)]
pub struct ScanExecutionResult {
    pub total_urls_found: usize,
    pub total_new_jobs: usize,
    pub runs_logged: usize,
}

#[derive(Debug, Deserialize)]
struct SearxngResponse {
    results: Option<Vec<SearxngResult>>,
}

#[derive(Debug, Deserialize)]
struct SearxngResult {
    url: Option<String>,
    title: Option<String>,
    content: Option<String>,
}

fn build_searxng_dorks() -> Vec<(&'static str, &'static str)> {
    vec![
        (
            "searxng_greenhouse",
            r#"site:boards.greenhouse.io (".NET" OR "C#") ("Senior" OR "Architect" OR "AI") ("Remote" OR "Worldwide" OR "Anywhere" OR "LATAM" OR "Brazil")"#,
        ),
        (
            "searxng_lever",
            r#"site:jobs.lever.co (".NET" OR "C#") ("Senior" OR "Architect" OR "AI") ("Remote" OR "Worldwide" OR "Anywhere" OR "LATAM" OR "Brazil")"#,
        ),
        (
            "searxng_ashby",
            r#"site:jobs.ashbyhq.com (".NET" OR "C#") ("Senior" OR "Architect" OR "AI") ("Remote" OR "Worldwide" OR "Anywhere" OR "LATAM" OR "Brazil")"#,
        ),
        (
            "searxng_gupy",
            r#"site:gupy.io (".NET" OR "C#") ("Senior" OR "Sênior" OR "Arquiteto" OR "Architect" OR "AI") ("Remoto" OR "Remote" OR "Brazil")"#,
        ),
        (
            "searxng_workable",
            r#"site:apply.workable.com (".NET" OR "C#") ("Senior" OR "Architect" OR "AI") ("Remote" OR "Worldwide" OR "Anywhere" OR "LATAM" OR "Brazil")"#,
        ),
        (
            "searxng_smartrecruiters",
            r#"site:jobs.smartrecruiters.com (".NET" OR "C#") ("Senior" OR "Architect" OR "AI") ("Remote" OR "Worldwide" OR "Anywhere" OR "LATAM" OR "Brazil")"#,
        ),
        (
            "searxng_geekhunter_programathor",
            r#"(site:geekhunter.com.br OR site:programathor.com.br) (".NET" OR "C#") ("Remoto" OR "Sênior" OR "Arquiteto")"#,
        ),
        (
            "searxng_global_remote",
            r#"(site:wellfound.com OR site:himalayas.app OR site:bairesdev.com) (".NET" OR "C#" OR "Software Architect") ("Remote" OR "Worldwide" OR "LATAM")"#,
        ),
    ]
}

async fn query_searxng(
    state: &AppState,
    engine: &str,
    query: &str,
) -> (String, String, Result<Vec<DiscoveredJob>, String>) {
    let url = format!("{}/search", state.config.searxng_url.trim_end_matches('/'));
    let resp = state
        .http
        .get(&url)
        .query(&[("q", query), ("format", "json"), ("language", "all")])
        .send()
        .await;

    let body = match resp {
        Ok(r) if r.status().is_success() => r.json::<SearxngResponse>().await,
        Ok(r) => {
            let status = r.status();
            return (
                engine.to_string(),
                query.to_string(),
                Err(format!("SearXNG HTTP {status}")),
            );
        }
        Err(e) => {
            return (
                engine.to_string(),
                query.to_string(),
                Err(format!("SearXNG request error: {e}")),
            );
        }
    };

    match body {
        Ok(parsed) => {
            let jobs = parsed
                .results
                .unwrap_or_default()
                .into_iter()
                .filter_map(|item| {
                    let u = item.url?;
                    let t = item.title.unwrap_or_else(|| "Vaga sem título".to_string());
                    Some(DiscoveredJob {
                        url: u,
                        title: t,
                        company: String::new(),
                        location: "Remote / LATAM".to_string(),
                        source: engine.to_string(),
                    })
                })
                .collect();
            (engine.to_string(), query.to_string(), Ok(jobs))
        }
        Err(e) => (
            engine.to_string(),
            query.to_string(),
            Err(format!("SearXNG JSON parse error: {e}")),
        ),
    }
}

async fn query_remoteok(state: &AppState) -> (String, String, Result<Vec<DiscoveredJob>, String>) {
    let engine = "remoteok".to_string();
    let query = "https://remoteok.com/api (filter: .NET/C#/Architect/AI)".to_string();

    let resp = match state.http.get("https://remoteok.com/api").send().await {
        Ok(r) if r.status().is_success() => r.json::<Vec<Value>>().await,
        Ok(r) => return (engine, query, Err(format!("RemoteOK HTTP {}", r.status()))),
        Err(e) => return (engine, query, Err(format!("RemoteOK error: {e}"))),
    };

    let items = match resp {
        Ok(v) => v,
        Err(e) => return (engine, query, Err(format!("RemoteOK JSON error: {e}"))),
    };

    let keywords = [".net", "c#", "dotnet", "architect", "backend", "ai"];
    let jobs = items
        .into_iter()
        .skip(1) // first element is legal/metadata object
        .filter_map(|v| {
            let title = v.get("position")?.as_str()?.to_string();
            let url = v.get("url")?.as_str()?.to_string();
            let company = v
                .get("company")
                .and_then(|c| c.as_str())
                .unwrap_or("")
                .to_string();
            let location = v
                .get("location")
                .and_then(|l| l.as_str())
                .unwrap_or("Worldwide / Remote")
                .to_string();
            let tags = v
                .get("tags")
                .and_then(|t| t.as_array())
                .map(|arr| {
                    arr.iter()
                        .filter_map(|x| x.as_str())
                        .collect::<Vec<_>>()
                        .join(" ")
                })
                .unwrap_or_default();

            let hay = format!("{title} {tags}").to_lowercase();
            if keywords.iter().any(|kw| hay.contains(kw)) {
                Some(DiscoveredJob {
                    url,
                    title,
                    company,
                    location,
                    source: "remoteok".to_string(),
                })
            } else {
                None
            }
        })
        .collect();

    (engine, query, Ok(jobs))
}

fn extract_xml_tag(block: &str, tag: &str) -> Option<String> {
    let open = format!("<{tag}>");
    let close = format!("</{tag}>");
    let start = block.find(&open)? + open.len();
    let end = block[start..].find(&close)? + start;
    let raw = block[start..end].trim();
    let cleaned = raw
        .trim_start_matches("<![CDATA[")
        .trim_end_matches("]]>")
        .trim();
    Some(cleaned.to_string())
}

async fn query_weworkremotely(
    state: &AppState,
) -> (String, String, Result<Vec<DiscoveredJob>, String>) {
    let engine = "weworkremotely".to_string();
    let rss_url = "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss";
    let query = format!("{rss_url} (filter: .NET/C#/Architect/AI)");

    let xml = match state.http.get(rss_url).send().await {
        Ok(r) if r.status().is_success() => match r.text().await {
            Ok(t) => t,
            Err(e) => return (engine, query, Err(format!("WWR read error: {e}"))),
        },
        Ok(r) => return (engine, query, Err(format!("WWR HTTP {}", r.status()))),
        Err(e) => return (engine, query, Err(format!("WWR request error: {e}"))),
    };

    let keywords = [".net", "c#", "dotnet", "architect", "ai", "senior"];
    let mut jobs = Vec::new();
    for part in xml.split("<item>").skip(1) {
        let Some(end_idx) = part.find("</item>") else {
            continue;
        };
        let item_xml = &part[..end_idx];
        let Some(title) = extract_xml_tag(item_xml, "title") else {
            continue;
        };
        let Some(link) = extract_xml_tag(item_xml, "link") else {
            continue;
        };
        let region = extract_xml_tag(item_xml, "region").unwrap_or_else(|| "Remote".to_string());
        let hay = title.to_lowercase();
        if keywords.iter().any(|kw| hay.contains(kw)) {
            jobs.push(DiscoveredJob {
                url: link,
                title,
                company: String::new(),
                location: region,
                source: "weworkremotely".to_string(),
            });
        }
    }

    (engine, query, Ok(jobs))
}

fn is_brazil_eligible_location(location: &str, text: &str) -> bool {
    let loc = location.trim().to_lowercase();
    let hay = format!("{} {}", loc, text.to_lowercase());

    let explicit_brazil_or_global = [
        "brazil",
        "brasil",
        "latam",
        "latin america",
        "south america",
        "worldwide",
        "anywhere in the world",
        "work from anywhere",
        "remote anywhere",
        "global remote",
    ]
    .iter()
    .any(|kw| hay.contains(kw));

    let hard_blockers = [
        "us only",
        "u.s. only",
        "usa only",
        "united states only",
        "us-based only",
        "us residents only",
        "must reside in the us",
        "must reside in the united states",
        "must be located in the u.s",
        "must be located in the united states",
        "authorized to work in the u.s",
        "authorized to work in the united states",
        "us citizen",
        "green card",
        "w2 only",
        "no sponsorship",
        "unable to sponsor",
        "will not sponsor",
        "security clearance",
        "uk only",
        "united kingdom only",
        "right to work in the uk",
        "canada only",
        "work authorization in canada",
        "eu only",
        "europe only",
        "european union only",
        "eu work permit",
        "emea only",
        "apac only",
        "australia only",
        "germany only",
        "spain only",
        "poland only",
        "estonia only",
        "india only",
    ];
    if hard_blockers.iter().any(|b| hay.contains(b)) {
        return false;
    }

    if !explicit_brazil_or_global {
        let loc_blockers = [
            "remote, us",
            "remote - us",
            "remote (us)",
            "us remote",
            "usa remote",
            "united states",
            "remote, uk",
            "remote - uk",
            "uk remote",
            "united kingdom",
            "remote, ca",
            "canada",
            "germany",
            "spain",
            ", us",
            ", usa",
        ];
        if loc_blockers.iter().any(|b| loc.contains(b)) {
            return false;
        }
        // Ex.: "New York, NY" / "Tampa, FL" / "Austin, TX" sem "Worldwide/LATAM/Brazil"
        let us_states = [
            ", ny", ", ca", ", tx", ", fl", ", wa", ", il", ", ma", ", co",
            ", nc", ", ga", ", va", ", pa", ", oh", ", nj", ", az", ", or",
        ];
        if us_states.iter().any(|st| loc.ends_with(st) || loc.contains(&format!("{st},"))) {
            return false;
        }
    }

    true
}

async fn query_remotive(state: &AppState) -> (String, String, Result<Vec<DiscoveredJob>, String>) {
    let engine = "remotive".to_string();
    let query = "https://remotive.com/api/remote-jobs (filter: .NET/C#/Architect)".to_string();

    let resp = match state
        .http
        .get("https://remotive.com/api/remote-jobs")
        .send()
        .await
    {
        Ok(r) if r.status().is_success() => r,
        Ok(r) => return (engine, query, Err(format!("Remotive HTTP {}", r.status()))),
        Err(e) => return (engine, query, Err(format!("Remotive error: {e}"))),
    };

    let data: Value = match resp.json().await {
        Ok(v) => v,
        Err(e) => return (engine, query, Err(format!("Remotive JSON error: {e}"))),
    };

    let keywords = [".net", "c#", "dotnet", "architect", "backend"];
    let mut jobs = Vec::new();
    if let Some(arr) = data.get("jobs").and_then(|v| v.as_array()) {
        for item in arr {
            let title = item.get("title").and_then(|v| v.as_str()).unwrap_or("");
            let desc = item.get("description").and_then(|v| v.as_str()).unwrap_or("");
            let tags: Vec<String> = item
                .get("tags")
                .and_then(|v| v.as_array())
                .map(|a| a.iter().filter_map(|t| t.as_str().map(|s| s.to_lowercase())).collect())
                .unwrap_or_default();

            let hay = format!("{} {} {}", title.to_lowercase(), desc.to_lowercase(), tags.join(" "));
            if keywords.iter().any(|kw| hay.contains(kw)) {
                if let Some(url) = item.get("url").and_then(|v| v.as_str()) {
                    jobs.push(DiscoveredJob {
                        url: url.to_string(),
                        title: title.to_string(),
                        company: item
                            .get("company_name")
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .to_string(),
                        location: item
                            .get("candidate_required_location")
                            .and_then(|v| v.as_str())
                            .unwrap_or("Worldwide Remote")
                            .to_string(),
                        source: "remotive".to_string(),
                    });
                }
            }
        }
    }

    (engine, query, Ok(jobs))
}

async fn query_himalayas(state: &AppState) -> (String, String, Result<Vec<DiscoveredJob>, String>) {
    let engine = "himalayas".to_string();
    let query = "https://himalayas.app/jobs/api?limit=50 (filter: .NET/C#/Architect)".to_string();

    let resp = match state
        .http
        .get("https://himalayas.app/jobs/api?limit=50")
        .send()
        .await
    {
        Ok(r) if r.status().is_success() => r,
        Ok(r) => return (engine, query, Err(format!("Himalayas HTTP {}", r.status()))),
        Err(e) => return (engine, query, Err(format!("Himalayas error: {e}"))),
    };

    let data: Value = match resp.json().await {
        Ok(v) => v,
        Err(e) => return (engine, query, Err(format!("Himalayas JSON error: {e}"))),
    };

    let keywords = [".net", "c#", "dotnet", "architect", "backend"];
    let mut jobs = Vec::new();
    if let Some(arr) = data.get("jobs").and_then(|v| v.as_array()) {
        for item in arr {
            let title = item.get("title").and_then(|v| v.as_str()).unwrap_or("");
            let excerpt = item.get("excerpt").and_then(|v| v.as_str()).unwrap_or("");
            let hay = format!("{} {}", title.to_lowercase(), excerpt.to_lowercase());
            if keywords.iter().any(|kw| hay.contains(kw)) {
                if let Some(url) = item.get("applicationLink").and_then(|v| v.as_str()) {
                    let loc = item
                        .get("locationRestrictions")
                        .and_then(|v| v.as_array())
                        .map(|arr| {
                            arr.iter()
                                .filter_map(|x| x.as_str())
                                .collect::<Vec<_>>()
                                .join(", ")
                        })
                        .filter(|s| !s.trim().is_empty())
                        .unwrap_or_else(|| "Worldwide Remote".to_string());
                    jobs.push(DiscoveredJob {
                        url: url.to_string(),
                        title: title.to_string(),
                        company: item
                            .get("companyName")
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .to_string(),
                        location: loc,
                        source: "himalayas".to_string(),
                    });
                }
            }
        }
    }

    (engine, query, Ok(jobs))
}

/// Command: ExecutarVarreduraGlobalCommand
pub async fn executar_varredura_global(state: &AppState) -> Result<ScanExecutionResult, String> {
    info!("Iniciando ExecutarVarreduraGlobalCommand...");

    let dorks = build_searxng_dorks();
    let mut futures_list = Vec::new();

    for (engine, query) in dorks {
        futures_list.push(Box::pin(query_searxng(state, engine, query))
            as std::pin::Pin<
                Box<dyn std::future::Future<Output = (String, String, Result<Vec<DiscoveredJob>, String>)> + Send>,
            >);
    }
    futures_list.push(Box::pin(query_remoteok(state)));
    futures_list.push(Box::pin(query_weworkremotely(state)));
    futures_list.push(Box::pin(query_remotive(state)));
    futures_list.push(Box::pin(query_himalayas(state)));

    let results = join_all(futures_list).await;

    let mut total_urls_found = 0usize;
    let mut total_new_jobs = 0usize;
    let mut runs_logged = 0usize;

    for (engine, query, outcome) in results {
        match outcome {
            Ok(jobs) => {
                let urls_found = jobs.len();
                total_urls_found += urls_found;
                let mut new_saved = 0usize;

                for job in jobs {
                    if !is_brazil_eligible_location(&job.location, &job.title) {
                        continue;
                    }
                    let (clean_url, url_hash) = normalize_and_hash_url(&job.url);
                    let res = sqlx::query(
                        r#"
                        INSERT INTO job_applications (url_hash, url, title, company, location, source, status)
                        VALUES ($1, $2, $3, $4, $5, $6, 'NEW')
                        ON CONFLICT (url_hash) DO NOTHING
                        "#,
                    )
                    .bind(&url_hash)
                    .bind(&clean_url)
                    .bind(&job.title)
                    .bind(&job.company)
                    .bind(&job.location)
                    .bind(&job.source)
                    .execute(&state.db)
                    .await;

                    match res {
                        Ok(done) => {
                            if done.rows_affected() > 0 {
                                new_saved += 1;
                            }
                        }
                        Err(e) => {
                            warn!("Erro ao inserir vaga {}: {e}", clean_url);
                        }
                    }
                }

                total_new_jobs += new_saved;
                let _ = sqlx::query(
                    r#"
                    INSERT INTO search_runs (engine, query, urls_found, new_jobs_saved, status)
                    VALUES ($1, $2, $3, $4, 'SUCCESS')
                    "#,
                )
                .bind(&engine)
                .bind(&query)
                .bind(urls_found as i32)
                .bind(new_saved as i32)
                .execute(&state.db)
                .await;
                runs_logged += 1;
            }
            Err(err_msg) => {
                error!("Falha na varredura [{engine}]: {err_msg}");
                let _ = sqlx::query(
                    r#"
                    INSERT INTO search_runs (engine, query, urls_found, new_jobs_saved, status, error_message)
                    VALUES ($1, $2, 0, 0, 'ERROR', $3)
                    "#,
                )
                .bind(&engine)
                .bind(&query)
                .bind(&err_msg)
                .execute(&state.db)
                .await;
                runs_logged += 1;
            }
        }
    }

    info!(
        "ExecutarVarreduraGlobalCommand finalizado: {} URLs, {} novas vagas",
        total_urls_found, total_new_jobs
    );

    Ok(ScanExecutionResult {
        total_urls_found,
        total_new_jobs,
        runs_logged,
    })
}

/// Command: ConcluirCandidaturaCommand
pub async fn concluir_candidatura(state: &AppState, job_id: i32) -> Result<u64, String> {
    let res = sqlx::query(
        r#"
        UPDATE job_applications
        SET status = 'APPLIED',
            applied_at = NOW(),
            updated_at = NOW()
        WHERE id = $1
        "#,
    )
    .bind(job_id)
    .execute(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))?;

    Ok(res.rows_affected())
}

/// Command: SalvarCredencialPortalCommand
pub async fn salvar_credencial_portal(
    state: &AppState,
    payload: SalvarCredencialPayload,
) -> Result<(), String> {
    let domain = payload.domain.trim().to_lowercase();
    let email = payload.email.trim().to_string();
    if domain.is_empty() || email.is_empty() || payload.password.is_empty() {
        return Err("Domínio, e-mail e senha são obrigatórios.".to_string());
    }

    let encrypted = encrypt_secret(&state.config.fernet_key, &payload.password)?;

    sqlx::query(
        r#"
        INSERT INTO platform_accounts (domain, email, encrypted_password, imap_verified, notes)
        VALUES ($1, $2, $3, TRUE, $4)
        ON CONFLICT (domain) DO UPDATE
        SET email = EXCLUDED.email,
            encrypted_password = EXCLUDED.encrypted_password,
            notes = EXCLUDED.notes,
            updated_at = NOW()
        "#,
    )
    .bind(&domain)
    .bind(&email)
    .bind(&encrypted)
    .bind(&payload.notes)
    .execute(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))?;

    Ok(())
}

/// Command: AtualizarCredencialPortalCommand
pub async fn atualizar_credencial_portal(
    state: &AppState,
    account_id: i32,
    payload: SalvarCredencialPayload,
) -> Result<u64, String> {
    let domain = payload.domain.trim().to_lowercase();
    let email = payload.email.trim().to_string();
    if domain.is_empty() || email.is_empty() {
        return Err("Domínio e e-mail são obrigatórios.".to_string());
    }

    let res = if payload.password.trim().is_empty() {
        sqlx::query(
            r#"
            UPDATE platform_accounts
            SET domain = $1, email = $2, notes = $3, updated_at = NOW()
            WHERE id = $4
            "#,
        )
        .bind(&domain)
        .bind(&email)
        .bind(&payload.notes)
        .bind(account_id)
        .execute(&state.db)
        .await
    } else {
        let encrypted = encrypt_secret(&state.config.fernet_key, &payload.password)?;
        sqlx::query(
            r#"
            UPDATE platform_accounts
            SET domain = $1, email = $2, encrypted_password = $3, notes = $4, updated_at = NOW()
            WHERE id = $5
            "#,
        )
        .bind(&domain)
        .bind(&email)
        .bind(&encrypted)
        .bind(&payload.notes)
        .bind(account_id)
        .execute(&state.db)
        .await
    }
    .map_err(|e| format!("DB error: {e}"))?;

    Ok(res.rows_affected())
}

/// Command: ExcluirCredencialPortalCommand
pub async fn excluir_credencial_portal(state: &AppState, account_id: i32) -> Result<u64, String> {
    let res = sqlx::query("DELETE FROM platform_accounts WHERE id = $1")
        .bind(account_id)
        .execute(&state.db)
        .await
        .map_err(|e| format!("DB error: {e}"))?;
    Ok(res.rows_affected())
}

/// Command: SalvarSystemSecretCommand
pub async fn salvar_system_secret(
    state: &AppState,
    payload: SalvarSystemSecretPayload,
) -> Result<(), String> {
    let key = payload.secret_key.trim().to_uppercase();
    if key.is_empty() || payload.value.is_empty() {
        return Err("Chave e valor são obrigatórios.".to_string());
    }
    let encrypted = encrypt_secret(&state.config.fernet_key, &payload.value)?;
    sqlx::query(
        r#"
        INSERT INTO system_secrets (secret_key, encrypted_value, description)
        VALUES ($1, $2, $3)
        ON CONFLICT (secret_key) DO UPDATE
        SET encrypted_value = EXCLUDED.encrypted_value,
            description = COALESCE(NULLIF(EXCLUDED.description, ''), system_secrets.description),
            updated_at = NOW()
        "#,
    )
    .bind(&key)
    .bind(&encrypted)
    .bind(&payload.description)
    .execute(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))?;
    Ok(())
}

/// Command: ReprocessarVagaCommand
pub async fn reprocessar_vaga(state: &AppState, job_id: i32) -> Result<u64, String> {
    let res = sqlx::query(
        r#"
        UPDATE job_applications
        SET status = 'NEW', error_message = '', updated_at = NOW()
        WHERE id = $1 AND status <> 'APPLIED'
        "#,
    )
    .bind(job_id)
    .execute(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))?;
    Ok(res.rows_affected())
}

/// Command: ReprocessarPrePreenchidasCommand
pub async fn reprocessar_pre_preenchidas(state: &AppState) -> Result<u64, String> {
    let res = sqlx::query(
        r#"
        UPDATE job_applications
        SET status = 'NEW', error_message = '', updated_at = NOW()
        WHERE status IN ('NEEDS_REVIEW', 'READY', 'ERROR')
        "#,
    )
    .execute(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))?;
    Ok(res.rows_affected())
}

/// Command: SalvarPerfilCandidatoCommand
pub async fn salvar_perfil_candidato(state: &AppState, profile: Value) -> Result<(), String> {
    if !profile.is_object() {
        return Err("O perfil deve ser um objeto JSON válido.".to_string());
    }
    sqlx::query(
        r#"
        INSERT INTO candidate_profile (id, profile, updated_at)
        VALUES (1, $1, NOW())
        ON CONFLICT (id) DO UPDATE
        SET profile = EXCLUDED.profile, updated_at = NOW()
        "#,
    )
    .bind(&profile)
    .execute(&state.db)
    .await
    .map_err(|e| format!("DB error: {e}"))?;
    Ok(())
}

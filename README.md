# CRSPVagas

Sistema 100% self-hosted e open-source de descoberta, triagem por IA local gratuita (Ollama), auto-cadastro com verificação IMAP e pré-preenchimento de candidaturas, construído com **Clean Architecture + CQRS** em **Rust**, **Python**, **PostgreSQL**, **Vue.js 3** e **Docker Compose**.

## Arquitetura

- **`engine-rust/`** (Rust + Axum + SQLx + Tokio + Reqwest): Motor concorrente de descoberta de vagas (SearXNG + RemoteOK + WeWorkRemotely), API CQRS (Commands & Queries), agendador a cada 3 horas e servidor estático na porta `5060`.
- **`worker-python/`** (Python + Playwright + JobSpy + IMAP + Ollama): Scraper complementar (`python-jobspy`), triagem com LLM local gratuita (`qwen2.5:7b-instruct` via Ollama), cofre Fernet para credenciais, verificação automática de OTP/ativação via IMAP e preenchimento com screenshot de auditoria.
- **`frontend/`** (HTML5 + CSS3 + Vue.js 3 via CDN): Painel em `http://192.168.0.15:5060` sem dependência de Node.js/npm.
- **`db/init.sql`**: Schema PostgreSQL (`job_applications`, `search_runs`, `platform_accounts`).

## Pré-requisitos

1. Copie `.env.example` para `.env` e preencha as credenciais.
2. Coloque o currículo em `curriculos/Cassio - Curriculo.pdf`.
3. Aplique `db/init.sql` no banco `crspvagas` do PostgreSQL.
4. Suba os serviços:

```bash
docker compose up -d --build
```

Acesse o painel em `http://192.168.0.15:5060`.

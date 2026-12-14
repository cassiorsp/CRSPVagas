# CRSPVagas

**Plataforma 100% Self-Hosted de Descoberta, Triagem por IA Local (Custo Zero) e Automação Auditável de Candidaturas — construída com Clean Architecture, CQRS estrito, Rust, Python, PostgreSQL, Vue.js 3 e Docker.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Rust](https://img.shields.io/badge/Engine-Rust%20%2B%20Axum%20%2B%20SQLx-orange.svg)](engine-rust/)
[![Python](https://img.shields.io/badge/Worker-Python%20%2B%20Playwright%20%2B%20Ollama-3776AB.svg)](worker-python/)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL%2017-336791.svg)](db/init.sql)
[![Vue.js 3](https://img.shields.io/badge/Frontend-Vue.js%203%20(CDN)-42b883.svg)](frontend/)

---

## Visão Geral

O **CRSPVagas** é um sistema autônomo de engenharia de software projetado para eliminar o trabalho repetitivo de busca, filtragem e preenchimento de candidaturas técnicas, mantendo **privacidade total**, **custo zero em APIs externas de LLM** e **rastreabilidade completa** (auditoria visual por screenshot + justificativa estruturada da IA).

O projeto aplica rigorosamente **Clean Architecture** e **CQRS (Command Query Responsibility Segregation)**, separando o motor concorrente de descoberta e API em **Rust** do worker assíncrono de IA e automação de navegador em **Python**.

---

## Arquitetura & Fluxo de Dados

```mermaid
flowchart LR
    subgraph "Descoberta Concorrente (Rust)"
        SX[SearXNG Local<br/>Google Dorks ATS]
        ROK[RemoteOK API]
        WWR[WeWorkRemotely RSS]
        ER[Engine Rust<br/>Axum + SQLx + Tokio<br/>:5060]
        SX --> ER
        ROK --> ER
        WWR --> ER
    end

    subgraph "Persistência & Cofre Seguro"
        PG[(PostgreSQL 17<br/>job_applications<br/>search_runs<br/>platform_accounts<br/>system_secrets)]
    end

    subgraph "Worker Assíncrono (Python)"
        JSP[python-jobspy<br/>Indeed / LinkedIn]
        OLL[Ollama GPU Local<br/>qwen2.5:7b-instruct<br/>Custo R$ 0,00]
        TAILOR[Resume Tailor<br/>fpdf2 PDF por vaga]
        IMAP[IMAP Verifier<br/>OTP 6 dígitos / Link]
        PW[Playwright<br/>Chrome Persistente]
        JSP --> PG
        PG --> OLL
        OLL --> TAILOR
        TAILOR --> PW
        IMAP <--> PW
    end

    subgraph "Interface Web (SPA)"
        VUE[Vue.js 3 via CDN<br/>KPIs + Auditoria + Cofre]
    end

    ER <--> PG
    ER <--> VUE
```

---

## Decisões de Engenharia & Padrões Aplicados

### 1. Clean Architecture + CQRS Estrito (`engine-rust/`)
- **Domain (`src/domain/`):** Entidades tipadas (`JobApplication`, `SearchRun`, `PlatformAccountView`, `SystemSecretView`) desacopladas de transporte e infraestrutura.
- **Commands (`src/application/commands.rs`):**
  - `ExecutarVarreduraGlobalCommand`: dispara consultas concorrentes (`futures::join_all`) no **SearXNG** (dorks para Greenhouse, Lever, Ashby, Gupy, Workable, SmartRecruiters) + **RemoteOK** + **WeWorkRemotely**, normaliza URLs removendo parâmetros de rastreamento (`utm_*`, `gh_src`, `ref`) e aplica deduplicação determinística por **SHA-256**.
  - `ConcluirCandidaturaCommand`: transição controlada de estado para `APPLIED` com timestamp.
  - `SalvarCredencialPortalCommand` / `AtualizarCredencialPortalCommand` / `ExcluirCredencialPortalCommand` / `SalvarSystemSecretCommand`: gestão completa do cofre criptografado.
- **Queries (`src/application/queries.rs`):**
  - Read Models dedicados (`ObterResumoDashboardQuery`, `ListarVagasQuery`, `ListarHistoricoBuscasQuery`, `ListarContasCadastradasQuery`, `ExportarRelatorioCsvQuery`).
- **Agendador Resiliente:** `tokio::spawn` executando varreduras automáticas a cada 3 horas.

### 2. Segurança & Cofre Criptografado (Fernet Symmetric Encryption)
- Todas as senhas de portais (`platform_accounts`) e segredos de sistema (`system_secrets`, como `IMAP_APP_PASSWORD`, `IMAP_USER`, `SIGNUP_EMAIL_ALIAS`) são criptografados com **Fernet** antes de serem persistidos no PostgreSQL.
- Interoperabilidade criptográfica entre **Rust (`fernet` crate)** e **Python (`cryptography.fernet`)** usando a mesma chave mestra (`FERNET_KEY`).
- As credenciais podem ser adicionadas, reveladas sob demanda, copiadas, editadas e excluídas diretamente pelo painel web.

### 3. Triagem por IA Local Gratuita & Adequação de Currículo (`worker-python/`)
- **LLM 100% Local (Custo Zero):** Integração com **Ollama GPU** (`qwen2.5:7b-instruct`), avaliando aderência de `0 a 100` com base no perfil real do candidato (`profile_data.json`).
- **Regras de Negócio na Triagem:** Descarta automaticamente vagas presenciais fora da região ou que exijam inglês nativo/fluente falado sem exceção, priorizando vagas compatíveis com trabalho remoto, times LATAM/assíncronos e inglês técnico avançado.
- **Currículo Adaptado por Vaga (`resume_tailor.py`):** Gera dinamicamente um PDF específico (`curriculos/tailored_job_<id>.pdf`) via `fpdf2`, ajustando headline, resumo e skills destacadas ao idioma e foco da vaga — utilizando estritamente fatos reais do candidato.
- **Auto-Cadastro + Verificação IMAP + Auditoria Visual:** Caso um portal exija criação de conta, o worker gera senha forte aleatória, salva criptografada no PostgreSQL, preenche o *Sign Up*, escuta a caixa IMAP por até 90 segundos para capturar códigos OTP (6 dígitos) ou links de ativação, faz o upload do currículo e salva um **screenshot full-page** (`/app/screenshots/job_<id>.png`) para revisão humana (`NEEDS_REVIEW`) ou envio automático (`AUTO_SUBMIT=true`).

### 4. Frontend Leve sem Build Step (`frontend/`)
- SPA em **HTML5 + CSS3 + Vue.js 3 via CDN** servida diretamente pelo servidor **Axum** na porta `5060`, eliminando dependência de Node.js/npm em produção.

---

## Execução Self-Hosted (Docker Compose)

1. Copie `.env.example` para `.env` e configure `DATABASE_URL` e `FERNET_KEY`.
2. Aplique o schema [db/init.sql](db/init.sql) no PostgreSQL.
3. Coloque seu currículo base em `curriculos/Cassio - Curriculo.pdf`.
4. Suba os serviços:

```bash
docker compose up -d --build
```

Acesse o painel em `http://localhost:5060` (ou `http://<IP_DO_SERVIDOR>:5060`).

---

## Sobre o Autor

**Cássio Rodrigo Soares do Prado**  
*Senior .NET Developer | Software Architect | AI & Agentic Systems Engineer*

- **+21 anos de experiência em TI** e **+11 anos em engenharia de software corporativo** no ecossistema **Microsoft (.NET, C#, ASP.NET Core, Blazor, MAUI)**.
- Especialista em **Clean Architecture, SOLID, CQRS, Microsserviços, Database Tuning (SQL Server, Oracle, PostgreSQL)**, **Linux/Docker** e **Cloud (Azure/AWS)**.
- Experiência prática em **Sistemas Agênticos & IA Generativa**: **Claude (Anthropic)**, **Google Antigravity (AGY)**, **Model Context Protocol (MCP)**, **Ollama (LLMs locais e fine-tuning Q6_K/GGUF)** e **RAG com pgvector**.
- Outros projetos de destaque: [**WDOCopilot**](https://github.com/cassiorsp/wdocopilot) (Copiloto financeiro em tempo real com Rust + Python + pgvector + Ollama GPU) e **CRSPTrade**.

- LinkedIn: [linkedin.com/in/cassiorsp](https://www.linkedin.com/in/cassiorsp)
- GitHub: [github.com/cassiorsp](https://github.com/cassiorsp)

---

Licenciado sob a [Licença MIT](LICENSE).

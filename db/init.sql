-- CRSPVagas Database Schema (PostgreSQL 17)

CREATE TABLE IF NOT EXISTS job_applications (
    id SERIAL PRIMARY KEY,
    url_hash VARCHAR(64) UNIQUE NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT DEFAULT '',
    location TEXT DEFAULT '',
    source VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'NEW',
    ai_score INTEGER NOT NULL DEFAULT 0,
    ai_reasoning TEXT DEFAULT '',
    cover_letter TEXT DEFAULT '',
    screening_answers JSONB NOT NULL DEFAULT '{}'::jsonb,
    screenshot_path TEXT DEFAULT '',
    error_message TEXT DEFAULT '',
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    applied_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_job_status CHECK (
        status IN ('NEW', 'READY', 'NEEDS_REVIEW', 'APPLIED', 'DISCARDED', 'ERROR')
    )
);

CREATE INDEX IF NOT EXISTS idx_job_applications_status ON job_applications(status);
CREATE INDEX IF NOT EXISTS idx_job_applications_score ON job_applications(ai_score DESC, discovered_at DESC);

CREATE TABLE IF NOT EXISTS search_runs (
    id SERIAL PRIMARY KEY,
    engine VARCHAR(64) NOT NULL,
    query TEXT NOT NULL,
    urls_found INTEGER NOT NULL DEFAULT 0,
    new_jobs_saved INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'SUCCESS',
    error_message TEXT DEFAULT '',
    executed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_search_runs_executed_at ON search_runs(executed_at DESC);

CREATE TABLE IF NOT EXISTS platform_accounts (
    id SERIAL PRIMARY KEY,
    domain VARCHAR(255) UNIQUE NOT NULL,
    email VARCHAR(255) NOT NULL,
    encrypted_password TEXT NOT NULL,
    imap_verified BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_platform_accounts_domain ON platform_accounts(domain);

CREATE TABLE IF NOT EXISTS system_secrets (
    id SERIAL PRIMARY KEY,
    secret_key VARCHAR(128) UNIQUE NOT NULL,
    encrypted_value TEXT NOT NULL,
    description TEXT DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS candidate_profile (
    id INTEGER PRIMARY KEY DEFAULT 1,
    profile JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);



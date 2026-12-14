import hashlib
import json
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import psycopg2
import psycopg2.extras


def normalize_and_hash_url(raw_url: str) -> tuple[str, str]:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme and parsed.netloc:
        filtered = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if not k.lower().startswith("utm_")
            and k.lower() not in {"ref", "source", "gh_src", "lever-source"}
        ]
        clean = urlunparse(
            (parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", urlencode(filtered), "")
        )
    else:
        clean = raw_url.strip()
    url_hash = hashlib.sha256(clean.encode("utf-8")).hexdigest()
    return clean, url_hash


class DatabaseRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def _connect(self):
        return psycopg2.connect(self._database_url)

    def fetch_next_new_jobs(self, limit: int = 5) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, url_hash, url, title, company, location, source, status
                    FROM job_applications
                    WHERE status = 'NEW'
                    ORDER BY discovered_at ASC
                    LIMIT %s
                    """,
                    (limit,),
                )
                return [dict(row) for row in cur.fetchall()]

    def insert_discovered_job(
        self, url: str, title: str, company: str, location: str, source: str
    ) -> bool:
        clean_url, url_hash = normalize_and_hash_url(url)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO job_applications (url_hash, url, title, company, location, source, status)
                    VALUES (%s, %s, %s, %s, %s, %s, 'NEW')
                    ON CONFLICT (url_hash) DO NOTHING
                    """,
                    (url_hash, clean_url, title, company or "", location or "", source),
                )
                return cur.rowcount > 0

    def log_search_run(
        self,
        engine: str,
        query: str,
        urls_found: int,
        new_jobs_saved: int,
        status: str = "SUCCESS",
        error_message: str = "",
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO search_runs (engine, query, urls_found, new_jobs_saved, status, error_message)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (engine, query, urls_found, new_jobs_saved, status, error_message),
                )

    def update_job_triage(
        self,
        job_id: int,
        status: str,
        ai_score: int,
        ai_reasoning: str,
        cover_letter: str,
        screening_answers: dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE job_applications
                    SET status = %s,
                        ai_score = %s,
                        ai_reasoning = %s,
                        cover_letter = %s,
                        screening_answers = %s::jsonb,
                        updated_at = NOW()
                    WHERE id = %s
                    """,
                    (
                        status,
                        ai_score,
                        ai_reasoning,
                        cover_letter,
                        json.dumps(screening_answers, ensure_ascii=False),
                        job_id,
                    ),
                )

    def update_job_application_result(
        self,
        job_id: int,
        status: str,
        screenshot_path: str = "",
        error_message: str = "",
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE job_applications
                    SET status = %s,
                        screenshot_path = COALESCE(NULLIF(%s, ''), screenshot_path),
                        error_message = %s,
                        applied_at = CASE WHEN %s = 'APPLIED' THEN NOW() ELSE applied_at END,
                        updated_at = NOW()
                    WHERE id = %s
                    """,
                    (status, screenshot_path, error_message, status, job_id),
                )

    def get_platform_account(self, domain: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, domain, email, encrypted_password, imap_verified, notes
                    FROM platform_accounts
                    WHERE domain = %s
                    """,
                    (domain.lower(),),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def upsert_platform_account(
        self,
        domain: str,
        email: str,
        encrypted_password: str,
        imap_verified: bool = False,
        notes: str = "",
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO platform_accounts (domain, email, encrypted_password, imap_verified, notes)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (domain) DO UPDATE
                    SET email = EXCLUDED.email,
                        encrypted_password = EXCLUDED.encrypted_password,
                        imap_verified = EXCLUDED.imap_verified,
                        notes = EXCLUDED.notes,
                        updated_at = NOW()
                    """,
                    (domain.lower(), email, encrypted_password, imap_verified, notes),
                )

    def mark_account_imap_verified(self, domain: str) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE platform_accounts
                    SET imap_verified = TRUE, updated_at = NOW()
                    WHERE domain = %s
                    """,
                    (domain.lower(),),
                )

    def get_system_secret(self, secret_key: str) -> Optional[str]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT encrypted_value
                    FROM system_secrets
                    WHERE secret_key = %s
                    """,
                    (secret_key.upper(),),
                )
                row = cur.fetchone()
                return row[0] if row else None

    def get_candidate_profile(self) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT profile
                    FROM candidate_profile
                    WHERE id = 1
                    """
                )
                row = cur.fetchone()
                if not row:
                    return None
                return row[0] if isinstance(row[0], dict) else json.loads(row[0])

    def seed_candidate_profile_if_empty(self, profile: dict[str, Any]) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO candidate_profile (id, profile)
                    VALUES (1, %s::jsonb)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (json.dumps(profile, ensure_ascii=False),),
                )

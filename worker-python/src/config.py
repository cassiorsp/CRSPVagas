import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WorkerConfig:
    database_url: str
    fernet_key: str
    ollama_url: str
    ollama_model: str
    primary_email: str
    signup_email_alias: str
    imap_host: str
    imap_port: int
    imap_user: str
    imap_app_password: str
    poll_seconds: int
    jobspy_interval_minutes: int
    auto_submit: bool
    min_ai_score: int
    profile_path: Path
    screenshots_dir: Path
    chrome_profile_dir: Path

    @classmethod
    def from_env(cls) -> "WorkerConfig":
        return cls(
            database_url=os.environ["DATABASE_URL"],
            fernet_key=os.environ["FERNET_KEY"],
            ollama_url=os.getenv("OLLAMA_URL", "http://192.168.0.15:11434").rstrip("/"),
            ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct"),
            primary_email=os.getenv("PRIMARY_EMAIL", "cassiorsp@gmail.com"),
            signup_email_alias=os.getenv("SIGNUP_EMAIL_ALIAS", "cassiorsp+vagas@gmail.com"),
            imap_host=os.getenv("IMAP_HOST", "imap.gmail.com"),
            imap_port=int(os.getenv("IMAP_PORT", "993")),
            imap_user=os.getenv("IMAP_USER", os.getenv("PRIMARY_EMAIL", "cassiorsp@gmail.com")),
            imap_app_password=os.getenv("IMAP_APP_PASSWORD", ""),
            poll_seconds=int(os.getenv("WORKER_POLL_SECONDS", "20")),
            jobspy_interval_minutes=int(os.getenv("JOBSPY_INTERVAL_MINUTES", "180")),
            auto_submit=os.getenv("AUTO_SUBMIT", "false").lower() == "true",
            min_ai_score=int(os.getenv("MIN_AI_SCORE", "65")),
            profile_path=Path(os.getenv("PROFILE_DATA_PATH", "/app/profile_data.json")),
            screenshots_dir=Path(os.getenv("SCREENSHOTS_DIR", "/app/screenshots")),
            chrome_profile_dir=Path(os.getenv("CHROME_PROFILE_DIR", "/app/chrome_profile")),
        )

    def load_profile(self) -> dict:
        with self.profile_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        local_override = self.profile_path.with_name("profile_data.local.json")
        if local_override.is_file():
            with local_override.open("r", encoding="utf-8") as lf:
                data.update(json.load(lf))
        return data

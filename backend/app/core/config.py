from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEV_SECRET = "dev-only-secret-change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SENTRIQ_", env_file=BACKEND_DIR / ".env", extra="ignore")

    env: str = "development"
    secret_key: str = DEV_SECRET
    database_url: str = "postgresql+psycopg://sentriq:sentriq_dev_only@127.0.0.1:55443/sentriq"
    redis_url: str = "redis://127.0.0.1:63790/0"
    web_origin: str = "http://localhost:3900"
    monitor_tick_seconds: int = 60
    storage_dir: Path = BACKEND_DIR / "storage"

    session_hours: int = 12
    verification_token_days: int = 7
    reverify_after_days: int = 30

    dns_servers: str = "1.1.1.1,8.8.8.8"
    scan_user_agent: str = "SentriqScanner/1.0"
    scan_request_timeout: float = 8.0
    scan_max_bytes: int = 262_144
    scan_request_delay: float = 0.15
    scan_max_requests: int = 60

    google_client_id: str = ""
    google_client_secret: str = ""

    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "Sentriq <no-reply@localhost>"

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @model_validator(mode="after")
    def _refuse_unsafe_production(self):
        if self.is_production:
            if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError("Set SENTRIQ_SECRET_KEY to a random value of 32+ characters in production")
            if not self.web_origin.startswith("https://"):
                raise ValueError("SENTRIQ_WEB_ORIGIN must use https in production")
            if not self.smtp_host:
                raise ValueError("SENTRIQ_SMTP_HOST is required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    version: str = "0.8.0"
    environment: Literal["development", "production"] = "development"
    demo_mode: bool = False

    database_url: str = "postgresql+asyncpg://civitas_app:civitas_app@localhost:5432/civitas"
    owner_database_url: str = (
        "postgresql+asyncpg://civitas_owner:civitas_owner@localhost:5432/civitas"
    )
    redis_url: str = "redis://localhost:6379/0"

    allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    cookie_secure: bool = False
    session_ttl_hours: int = 12
    login_attempts_per_minute: int = 8
    login_attempts_per_ip_per_minute: int = 30
    requests_per_minute: int = 600

    attachments_dir: Path = Path("var/attachments")
    attachment_max_bytes: int = 10 * 1024 * 1024

    audit_retention_days: int = 730
    notification_retention_days: int = 90
    demo_reset_hours: int = 6

    # Without a host, notifications stay in the application. Only the worker needs the password.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    mail_from: str = ""

    @property
    def email_enabled(self) -> bool:
        """Never in the demo: its accounts are public and their addresses do not exist."""
        return bool(self.smtp_host) and not self.demo_mode

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def check_email(self) -> Self:
        if self.smtp_host and "@" not in self.mail_from:
            raise ValueError("MAIL_FROM must be an address when SMTP_HOST is set")
        if self.smtp_security == "none" and self.smtp_password.get_secret_value():
            raise ValueError("SMTP_SECURITY=none would send the mail password in the clear")
        return self

    @model_validator(mode="after")
    def refuse_unsafe_production(self) -> Self:
        if self.environment != "production":
            return self
        if not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production")
        if "*" in self.allowed_origins:
            raise ValueError("ALLOWED_ORIGINS cannot be a wildcard")
        if "CHANGE_ME" in self.database_url or "CHANGE_ME" in self.owner_database_url:
            raise ValueError("Database passwords still have their placeholder value")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

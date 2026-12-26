from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    version: str = "0.2.0"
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

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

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

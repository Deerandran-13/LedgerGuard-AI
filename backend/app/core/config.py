from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "LedgerGuard AI"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Database
    DATABASE_URL: str = (
        "postgresql+psycopg://ledgerguard:ledgerguard_dev_pass@localhost:5432/ledgerguard_db"
    )
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # File Uploads
    UPLOAD_DIR: Path = Path("uploads")
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_EXTENSIONS: tuple[str, ...] = ("pdf", "png", "jpg", "jpeg", "xlsx")

    # AI / SIE Integration
    SIE_API_KEY: str = ""
    SIE_MODE: str = "mock"  # "mock" | "production"
    SIE_BASE_URL: str = "https://api.superlinked.com"
    SIE_TIMEOUT_S: float = 30.0
    SIE_EMBED_MODEL: str = "Snowflake/snowflake-arctic-embed-l-v2.0"
    SIE_RERANK_MODEL: str = "Qwen/Qwen3-Reranker-0.6B"
    SIE_EXTRACT_MODEL: str = "urchade/gliner_multi-v2.1"
    SIE_GUARD_MODEL: str = "Qwen/Qwen3Guard-Gen-4B"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_S: float = 30.0

    # Multi-channel Voice & WhatsApp Cloud API
    AUDIO_MAX_SIZE_MB: int = 15
    ALLOWED_AUDIO_EXTENSIONS: tuple[str, ...] = ("wav", "mp3", "ogg", "m4a", "webm")
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""
    WHATSAPP_API_VERSION: str = "v21.0"
    WHATSAPP_TEST_RECIPIENT: str = ""

    # Authentication & RBAC
    JWT_SECRET_KEY: str = "dev-only-change-me-in-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> List[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(v).strip() for v in value]
        return ["http://localhost:5173"]

    @field_validator("SIE_MODE")
    @classmethod
    def validate_sie_mode(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"mock", "production"}:
            raise ValueError("SIE_MODE must be either 'mock' or 'production'")
        return normalized

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        env = self.ENVIRONMENT.strip().lower()
        if env == "production":
            if self.DEBUG:
                raise ValueError("DEBUG must be false in production.")
            if (
                not self.JWT_SECRET_KEY
                or self.JWT_SECRET_KEY == "dev-only-change-me-in-production-32bytes"
                or len(self.JWT_SECRET_KEY) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong secret (>= 32 chars) in production."
                )
            if not self.CORS_ORIGINS or any(origin == "*" for origin in self.CORS_ORIGINS):
                raise ValueError(
                    "CORS_ORIGINS must specify explicit frontend origins (no wildcard '*') in production."
                )
        return self

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()

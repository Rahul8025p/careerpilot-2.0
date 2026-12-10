"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Annotated, Any, List

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_INSECURE_JWT_DEFAULTS = {
    "change-me-in-production-use-a-long-random-secret-key",
    "dev-careerpilot-secret-key-change-before-production",
    "replace-with-32-plus-byte-random-secret",
}


class Settings(BaseSettings):
    """Typed application settings backed by environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "CareerPilot 2.0 API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "text"  # "text" | "json"
    API_V1_PREFIX: str = "/api/v1"
    ENABLE_API_DOCS: bool = True

    # PostgreSQL + Connection Pooling
    DATABASE_URL: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/careerpilot",
        description="SQLAlchemy PostgreSQL connection URL.",
    )
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800

    # Security & CORS
    CORS_ORIGINS: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    JWT_SECRET_KEY: str = Field(
        default="change-me-in-production-use-a-long-random-secret-key",
        description="Secret key used to sign JWT access tokens.",
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_ISSUER: str = "careerpilot-api"
    JWT_AUDIENCE: str = "careerpilot-clients"

    # Rate Limiting (uses Redis when REDIS_URL is set, otherwise in-memory sliding window)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120
    RATE_LIMIT_AI_REQUESTS_PER_MINUTE: int = 20
    REDIS_URL: str = ""

    # Resume Upload & Storage
    MAX_RESUME_FILE_SIZE_BYTES: int = 5 * 1024 * 1024  # 5 MB
    UPLOAD_DIR: str = "uploads/resumes"

    # LLM Provider (OpenAI-compatible Chat Completions API; configured for Gemini by default)
    LLM_API_KEY: str = Field(
        default="",
        description="API key for the configured LLM provider (or set GEMINI_API_KEY).",
    )
    GEMINI_API_KEY: str = Field(
        default="",
        description="Optional alias for Gemini API key if LLM_API_KEY is unset.",
    )
    LLM_BASE_URL: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta/openai",
        description="Base URL for OpenAI-compatible Chat Completions endpoint.",
    )
    LLM_MODEL: str = Field(
        default="gemini-3.5-flash-lite",
        description="Model identifier used by AI agents.",
    )
    LLM_TIMEOUT_SECONDS: float = 30.0
    LLM_MAX_RETRIES: int = 2
    LLM_TEMPERATURE: float = 0.1

    # Embeddings & pgvector RAG
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_BASE_URL: str = ""
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSIONS: int = 1536
    RAG_TOP_K: int = 8

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, value: Any) -> str:
        """Rewrite standard postgres:// / postgresql:// URLs to use psycopg v3 driver."""
        if not isinstance(value, str):
            return value
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> List[str]:
        """Accept either a JSON array string or comma-separated origin list."""
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                import json

                parsed = json.loads(raw)
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [part.strip() for part in raw.split(",") if part.strip()]
        return value

    @model_validator(mode="after")
    def resolve_provider_and_validate_security(self) -> "Settings":
        """Resolve optional GEMINI_API_KEY alias and enforce production security."""
        if not self.LLM_API_KEY and self.GEMINI_API_KEY:
            self.LLM_API_KEY = self.GEMINI_API_KEY

        if self.ENVIRONMENT.strip().lower() == "production":
            if (
                self.JWT_SECRET_KEY in _INSECURE_JWT_DEFAULTS
                or len(self.JWT_SECRET_KEY) < 32
            ):
                raise ValueError(
                    "Production requires a strong JWT_SECRET_KEY of at least 32 characters."
                )
            if "*" in self.CORS_ORIGINS:
                raise ValueError(
                    "Production CORS_ORIGINS must list explicit origins rather than '*'."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

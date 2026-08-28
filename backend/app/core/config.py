from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "TaxMate AI"
    api_prefix: str = "/api"
    jwt_secret: str = Field(default="development-only-secret-change-me-123456", min_length=32)
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 14
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_database: str = "taxmate"
    mysql_user: str = "taxmate"
    mysql_password: str = "taxmate_dev_password"
    database_url_override: str | None = None
    upload_dir: Path = Path("./uploads")
    max_upload_size_mb: int = 10
    frontend_url: str = "http://localhost:5173"
    ai_enabled: bool = True
    llm_provider: str = "mock"
    llm_api_key: str | None = None
    llm_model: str = "gpt-5.4-mini"
    embedding_provider: str = "deterministic"
    embedding_model: str = "taxmate-hash-embedding-v1"
    ai_max_retrieved_chunks: int = Field(default=6, ge=1, le=20)
    ai_max_knowledge_tokens: int = Field(default=3000, ge=200, le=20000)
    ai_max_history_messages: int = Field(default=10, ge=0, le=30)
    ai_max_user_context_chars: int = Field(default=6000, ge=500, le=20000)
    ai_requests_per_minute: int = Field(default=12, ge=1, le=120)
    ai_http_timeout_seconds: int = Field(default=30, ge=5, le=120)

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return (
            f"mysql+pymysql://{quote_plus(self.mysql_user)}:{quote_plus(self.mysql_password)}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()

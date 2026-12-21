from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"

    database_url: str = "mysql+asyncmy://app:app@localhost:3306/chat"
    test_database_url: str = "mysql+asyncmy://root:root@localhost:3306/chat_test"
    redis_url: str = "redis://localhost:6379/0"

    app_origin: str = "http://localhost:5173"

    daily_limit_flash: int = 80
    daily_limit_pro: int = 50
    daily_limit_search: int = 30
    daily_invite_limit: int = 3

    jwt_secret: str = "change-me-in-production-32-bytes"
    jwt_ttl_seconds: int = 604800

    allowed_models: str = "deepseek-flash,deepseek-v4-pro"

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_min_length(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("JWT_SECRET 必须至少 32 字节")
        return value

    @property
    def allowed_models_list(self) -> list[str]:
        return [m.strip() for m in self.allowed_models.split(",") if m.strip()]

    @property
    def is_https_origin(self) -> bool:
        return self.app_origin.startswith("https")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

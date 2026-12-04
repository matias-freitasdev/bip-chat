import os
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = ""
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ECHO_SQL: bool = False
    ENABLE_DOCS: bool = False
    TESTING: bool = False

    # CORS
    ALLOWED_ORIGINS: str = "http://localhost:8080,http://127.0.0.1:8080"

    # Rate limiting
    RATE_LIMIT_LOGIN: int = 5
    RATE_LIMIT_REGISTER: int = 10
    RATE_LIMIT_REFRESH: int = 10
    RATE_LIMIT_INVITE: int = 10

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return not self.TESTING and os.getenv("ENV", "production") != "development"


settings = Settings()

import os
from typing import List, Any
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    if not url:
        return url
    if url.startswith("sqlite"):
        return url
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and "+asyncpg" not in url:
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    parsed = urlparse(url)
    if parsed.query:
        params = parse_qs(parsed.query, keep_blank_values=True)
        if "sslmode" in params:
            params.setdefault("ssl", params.pop("sslmode"))
        params.pop("channel_binding", None)
        new_query = urlencode({k: v[0] for k, v in params.items()})
        url = urlunparse(parsed._replace(query=new_query))
    return url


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

    @field_validator("TESTING", mode="before")
    @classmethod
    def _parse_testing(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if v is None:
            return False
        s = str(v).strip().lower()
        if s == "":
            return False
        if s in ("true", "1", "yes"):
            return True
        if s in ("false", "0", "no"):
            return False
        raise ValueError(f"Invalid TESTING value: {v!r}")

    ALLOWED_ORIGINS: str = "http://localhost:8080,http://127.0.0.1:8080,https://bip-chat.netlify.app"
    # WebSocket: presença (o intervalo do heartbeat do cliente é a constante
    # BipWsHeartbeat.HEARTBEAT_INTERVAL_MS no frontend e deve ser menor que
    # este timeout).
    WS_PRESENCE_TIMEOUT_SECONDS: int = 60
    WS_PRESENCE_CLEANUP_INTERVAL_SECONDS: int = 15
    WS_TICKET_TTL_SECONDS: int = 30
    RATE_LIMIT_LOGIN: int = 5
    RATE_LIMIT_REGISTER: int = 10
    RATE_LIMIT_REFRESH: int = 10
    RATE_LIMIT_INVITE: int = 10

    # Armazenamento de uploads via Backblaze B2 (API compatível com S3).
    # Sem credenciais, usa disco local (desenvolvimento/testes).
    B2_KEY_ID: str = ""
    B2_APPLICATION_KEY: str = ""
    B2_BUCKET_NAME: str = "bip-chat"
    B2_S3_ENDPOINT: str = ""
    B2_REGION: str = ""
    B2_PRESIGNED_URL_TTL_SECONDS: int = 300

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def _validate_b2(self):
        required = [self.B2_KEY_ID, self.B2_APPLICATION_KEY, self.B2_S3_ENDPOINT]
        if any(required) and not all(required):
            raise ValueError(
                "Configuração parcial do Backblaze B2: defina B2_KEY_ID, "
                "B2_APPLICATION_KEY e B2_S3_ENDPOINT."
            )
        if self.B2_PRESIGNED_URL_TTL_SECONDS <= 0:
            raise ValueError("B2_PRESIGNED_URL_TTL_SECONDS deve ser positivo")
        return self

    @property
    def is_production(self) -> bool:
        return not self.TESTING and os.getenv("ENV", "production") != "development"

    @property
    def database_url_normalized(self) -> str:
        return normalize_database_url(self.DATABASE_URL)


settings = Settings()

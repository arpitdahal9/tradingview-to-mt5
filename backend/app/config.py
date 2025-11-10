from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SecuritySettings(BaseModel):
    tradingview_hmac_secret: str = Field(
        default="change-me",
        description="Shared secret used to validate TradingView webhook signatures.",
    )
    webhook_signature_header: str = Field(
        default="X-Webhook-Signature",
        description="Header name where TradingView signature is provided.",
    )
    ea_api_token: str = Field(
        default="local-token",
        description="Bearer token that the Expert Advisor must send when polling the API.",
    )
    dashboard_username: str = Field(default="admin")
    dashboard_password: str = Field(
        default="admin",
        description="Basic auth password for the dashboard. Use a strong passphrase.",
    )


class RetrySettings(BaseModel):
    max_attempts: int = Field(default=3, ge=0)
    backoff_base_seconds: float = Field(
        default=5.0,
        ge=0,
        description="Base for exponential backoff. Attempt N waits base * 2^(N-1).",
    )


class TelegramSettings(BaseModel):
    enabled: bool = False
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    app_name: str = "TradingView to MT5 Bridge"
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    database_url: str = Field(
        default="sqlite:///" + str(Path("data") / "bridge.db"),
        description="SQLAlchemy connection string.",
    )
    log_level: str = Field(default="INFO")
    allowed_origins: List[str] = Field(default_factory=lambda: ["*"])
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    retry: RetrySettings = Field(default_factory=RetrySettings)
    telegram: TelegramSettings = Field(default_factory=TelegramSettings)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.database_url.replace("sqlite:///", "")).parent.mkdir(
        parents=True, exist_ok=True
    )
    return settings


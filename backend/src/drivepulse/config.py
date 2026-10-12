"""Environment configuration."""

from typing import Literal

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: SecretStr
    llm_model: str = "claude-haiku-5-5"
    llm_max_tokens: int = Field(default=16000, gt=0, le=128000)
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"


def load_settings() -> Settings:
    """Load settings, failing with a message that names the missing variables."""
    try:
        return Settings()
    except ValidationError as error:
        problems = ", ".join(
            f"{'.'.join(str(part) for part in issue['loc']).upper()} ({issue['msg']})"
            for issue in error.errors()
        )
        raise ConfigError(
            f"Invalid configuration: {problems}. Copy backend/.env.example to .env and fill it in."
        ) from None

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    model_version: str = "v1"
    model_backend: str = "local"   # "local" | "s3"
    model_bucket: str = ""
    aws_region: str = "us-east-1"
    log_level: str = "INFO"
    lookback: int = 60

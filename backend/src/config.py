"""Application configuration using pydantic-settings."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str

    # Redis
    redis_url: str

    # Celery
    celery_broker_url: str
    celery_result_backend: str

    # JWT
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # Platform Credentials
    ccgp_username: str = ""
    ccgp_password: str = ""
    shanghai_username: str = ""
    shanghai_password: str = ""
    guangdong_username: str = ""
    guangdong_password: str = ""
    beijing_username: str = ""
    beijing_password: str = ""

    # Notifications
    dingtalk_webhook_url: str = ""
    email_smtp_host: str = ""
    email_smtp_port: int = 465
    email_from: str = ""
    email_password: str = ""

    # Feature Flags
    enable_ml_recommendations: bool = False


# Global settings instance
settings = Settings()

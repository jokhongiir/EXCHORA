from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./exchora.db"
    telegram_bot_token: str = ""
    admin_token: str = "change-this-before-deployment"
    cors_origins: str = "http://localhost:5173"
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[4] / ".env", extra="ignore")


settings = Settings()

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    APP_NAME: str = "Immutable Accounting System"
    DEBUG: bool = False
    DATABASE_URL: str = "sqlite:///./accounts.db"
    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    API_V1_PREFIX: str = "/v1"
    DEFAULT_ADMIN_EMAIL: str = "admin@accounts.local"
    DEFAULT_ADMIN_PASSWORD: str = "Admin123!"


settings = Settings()

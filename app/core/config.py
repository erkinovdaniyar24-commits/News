from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ANTHROPIC_API_KEY: str = ""
    REDIS_URL: str = "redis://redis:6379"
    CACHE_TTL: int = 3600
    HUNT_CACHE_TTL: int = 7200
    MAX_NEWS_BATCH: int = 50
    APP_ENV: str = "development"


settings = Settings()

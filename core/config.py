from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and .env."""

    POSTGRES_DB: str = "installbiz"
    POSTGRES_USER: str = "installbiz"
    POSTGRES_PASSWORD: str = "installbiz"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432

    REMOTE_API_BASE_URL: str = "http://localhost:8080"
    CANDIDATE_ID: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def DATABASE_URL(self) -> str:
        user = quote_plus(self.POSTGRES_USER)
        password = quote_plus(self.POSTGRES_PASSWORD)
        return (
            f"postgresql+asyncpg://{user}:{password}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def remote_api_base_url(self) -> str:
        return self.REMOTE_API_BASE_URL.rstrip("/")

    @property
    def candidate_id(self) -> str | None:
        if self.CANDIDATE_ID is None:
            return None
        value = self.CANDIDATE_ID.strip()
        return value or None


settings = Settings()

"""Configuration de l'application, lue depuis .env et vérifiée au démarrage."""
from functools import lru_cache
from typing import Literal
from urllib.parse import quote_plus

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    app_env: Literal["dev", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # PostgreSQL
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5433

    # Redis
    redis_url: str = "redis://127.0.0.1:6380/0"

    # Boutique (faux magasin en dev, vrai WooCommerce en prod)
    store_base_url: str = "http://127.0.0.1:8081"
    store_site_url: str = "https://boutique-demo.tn"
    store_consumer_key: SecretStr = SecretStr("ck_dev")
    store_consumer_secret: SecretStr = SecretStr("cs_dev")
    store_timeout_s: float = 8
    store_max_attempts: int = 3

    # LLM (rempli à l'étape 6)
    llm_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    llm_fallback_model: str = "openai/gpt-oss-20b"
    llm_temperature: float = Field(0.2, ge=0, le=1)
    llm_max_tokens: int = Field(600, gt=0)
    llm_timeout_s: float = 20
    llm_max_retries: int = 2

    @property
    def database_url(self) -> str:
        password = quote_plus(self.postgres_password.get_secret_value())
        return (f"postgresql://{self.postgres_user}:{password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}")


@lru_cache
def get_settings() -> Settings:
    """Lit la configuration une seule fois, puis la réutilise partout."""
    return Settings()
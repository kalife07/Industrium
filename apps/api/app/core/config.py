from functools import lru_cache

from pydantic import HttpUrl, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """What the running API needs."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Must be the app_api role, which can't bypass row-level security.
    database_url: PostgresDsn
    supabase_url: HttpUrl
    # Opens every stored file. It must never leave the server.
    supabase_secret_key: SecretStr

    @property
    def auth_issuer(self) -> str:
        return f"{str(self.supabase_url).rstrip('/')}/auth/v1"


class MigrationSettings(BaseSettings):
    """What migrations and the seed need. The running API never gets this."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    migration_database_url: PostgresDsn


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_migration_settings() -> MigrationSettings:
    return MigrationSettings()

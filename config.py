from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "production"
    database_url: str

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"


@lru_cache
def get_configs() -> Settings:
    # noinspection PyArgumentList
    return Settings()

from functools import lru_cache
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class RouteSettings(BaseModel):
    # Page routes (browser URLs)
    page_home: str = "/"
    page_signin: str = "/signin"
    page_signup: str = "/signup"
    page_first_sign_in: str = "/auth/account/first-sign-in"
    page_set_password: str = "/auth/account/set-password"

    # API routes
    api_create_org: str = "/organization"
    api_verify_org: str = "/organization/verify"
    api_request_code: str = "/auth/account/request-code"
    api_verify_code: str = "/auth/account/verify-code"
    api_set_password: str = "/auth/account/set-password"
    api_login: str = "/auth/account/login"
    api_logout: str = "/auth/account/logout"
    api_me: str = "/auth/account/me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "production"
    database_url: str
    routes: RouteSettings = RouteSettings()

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"


@lru_cache
def get_configs() -> Settings:
    # noinspection PyArgumentList
    return Settings()

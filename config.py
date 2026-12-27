from functools import lru_cache
from typing import ClassVar

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class RouteSettings(BaseModel):
    # Page routes (browser URLs)
    page_home: str = "/"
    page_signin: str = "/signin"
    page_signup: str = "/signup"
    page_first_sign_in: str = "/auth/first-sign-in"
    page_set_password: str = "/auth/set-password"

    # API routes
    api_create_org: str = "/organization"
    api_verify_org: str = "/organization/verify"
    api_request_code: str = "/auth/request-code"
    api_verify_code: str = "/auth/verify-code"
    api_set_password: str = "/auth/set-password"
    api_login: str = "/auth/login"
    api_logout: str = "/auth/logout"
    api_me: str = "/account/me"
    api_list_employees: str = "/list-employees"
    api_invite_employee: str = "/employee/invite"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "production"
    app_base_url: str = "http://127.0.0.1:8000"
    database_url: str
    redis_database: str
    routes: RouteSettings = RouteSettings()

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"


class CacheSessionPrefix:
    s_prefix: ClassVar[str] = "session:"
    u_prefix: ClassVar[str] = "user_sessions:"
    cooldown: ClassVar[str] = "cooldown:"
    rl: ClassVar[str] = "ratelimit:"
    email: ClassVar[str] = "email:"
    code: ClassVar[str] = "code:"
    ip: ClassVar[str] = "ip:"
    idem: ClassVar[str] = "idempotent:"


@lru_cache
def get_configs() -> Settings:
    return Settings()

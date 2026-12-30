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
    api_get_org: str = "/organization"
    api_create_org: str = "/organization/create"
    api_verify_org: str = "/organization/verify"
    api_request_code: str = "/auth/request-code"
    api_verify_code: str = "/auth/verify-code"
    api_set_password: str = "/auth/set-password"
    api_login: str = "/auth/login"
    api_logout: str = "/auth/logout"
    api_me: str = "/account/me"
    api_user_profile: str = "/account/profile"
    api_list_employees: str = "/list-employees"
    api_invite_employee: str = "/employee/invite"
    api_update_employee: str = "/employee/{emp_id}"
    api_avatar_upload_url: str = "/account/avatar/upload-url"
    api_avatar_confirm: str = "/account/avatar/confirm"
    api_update_profile: str = "/account/profile"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "production"
    app_base_url: str = "http://127.0.0.1:8000"
    database_url: str
    redis_database: str
    aws_endpoint_url_s3: str
    aws_access_key_id: str
    aws_secret_access_key: str
    aws_region: str
    s3_bucket: str
    routes: RouteSettings = RouteSettings()

    # DEBUG LINE CODE: remove in production or when email service is implemented
    totp_secret: str | None = None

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


class EmpRole:
    admin: ClassVar[str] = "admin"
    manager: ClassVar[str] = "manager"
    employee: ClassVar[str] = "employee"


class EmpStatus:
    invited: ClassVar[str] = "invited"
    active: ClassVar[str] = "active"
    deleted: ClassVar[str] = "deleted"


class AvatarNS:
    Prefix: ClassVar[str] = "avatar"
    ORG: ClassVar[str] = "original"
    PRE: ClassVar[str] = "preview"


class AvatarTypes:
    ORIGINAL: ClassVar[dict[str, str]] = {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
    }
    PREVIEW: ClassVar[dict[str, str]] = {"image/webp": "webp"}


class TokenPurpose:
    verify_org: ClassVar[str] = "verify_org"
    invite_emp: ClassVar[str] = "invite_emp"


class AppLimits:
    session_sec: ClassVar[int] = 21 * 24 * 60 * 60
    org_expire_sec: ClassVar[int] = 24 * 60 * 60
    invite_expire_sec: ClassVar[int] = 24 * 60 * 60
    token_expire_sec: ClassVar[int] = 24 * 60 * 60
    resend_cooldown_sec: ClassVar[int] = 6 * 60 * 60
    login_ip_max: ClassVar[int] = 30
    login_ip_sec: ClassVar[int] = 60
    login_email_max: ClassVar[int] = 5
    login_email_sec: ClassVar[int] = 5 * 60
    invite_retry_max: ClassVar[int] = 5
    job_max_attempts: ClassVar[int] = 5
    job_claim_sec: ClassVar[int] = 5 * 60
    job_backoff_sec: ClassVar[int] = 30
    worker_sleep_sec: ClassVar[int] = 2
    redis_timeout_sec: ClassVar[int] = 2
    avatar_put_url_sec: ClassVar[int] = 120
    avatar_get_url_sec: ClassVar[int] = 2 * 60 * 60
    avatar_max_bytes: ClassVar[int] = 5 * 1024 * 1024
    preview_avatar_max_bytes: ClassVar[int] = 200 * 1024


@lru_cache
def get_configs() -> Settings:
    return Settings()

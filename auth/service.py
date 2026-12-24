from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import models, schema
from auth.tokens import verify_token_hash
from config import get_configs
from employees import service as emp_services
from organizations.models import Organizations
from jobs.queue import enqueue


def does_user_exist(db: Session, email: str) -> None:
    email = email.lower()
    employee = emp_services.get_user_by_email(db, email)
    return employee is not None


def is_token_verified(db: Session, data: schema.CodeToken) -> bool:
    token_hash = verify_token_hash(data.token)
    hash_on_table = db.scalars(
        select(
            models.EmailVerification
        )
        .where(
            models.EmailVerification.token_hash == token_hash,
            models.EmailVerification.used_at.is_(None),
            models.EmailVerification.expires_at > datetime.now(timezone.utc)
        )
    ).one_or_none()
    return hash_on_table is not None


def request_code_to_verify(db: Session, email: str) -> None:
    email = email.lower()
    employee = emp_services.get_user_by_email(db, email)
    now = datetime.now(timezone.utc)

    if employee:
        if employee.status != "invited":
            return
        if employee.invite_expires_at and employee.invite_expires_at <= now:
            return

        kind, subject_id = "invite", employee.emp_id

    else:
        org = db.scalars(
            select(
                Organizations
            )
            .where(
                Organizations.registered_email == email,
                Organizations.verified.is_(False)
            )
        ).one_or_none()

        if org is None: return

        kind, subject_id = "verify_org", org.org_id

    recent = db.scalars(
        select(
            models.EmailVerification
        )
        .where(
            models.EmailVerification.purpose == kind,
            models.EmailVerification.subject_id == subject_id,
            models.EmailVerification.created_at > now - timedelta(minutes=1)
        )
        .limit(1)
    ).first()
    if recent: return

    set_pw_path = get_configs().routes.page_set_password
    enqueue(
        db,
        kind=kind,
        subject_id=subject_id,
        to_email=email,
        subject="Set Your Password",
        body=f"Set your password: http://127.0.0.1:8000{set_pw_path}?token={{token}}",
    )
    db.commit()

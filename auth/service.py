from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import models, schema, exception
from auth.tokens import verify_token_hash
from config import get_configs
from organizations import models as org_models
from organizations import service as org_service
from employees import service as emp_services
from employees import exception as emp_exception
from jobs.queue import enqueue


def does_user_exist(db: Session, email: str) -> None:
    email = email.lower()
    employee = emp_services.get_user_by_email(db, email)
    return employee is not None


def is_token_verified(db: Session, data: schema.CodeToken) -> models.EmailVerification:
    token_hash = verify_token_hash(data.token)
    token_hash_row = db.scalars(
        select(
            models.EmailVerification
        )
        .where(
            models.EmailVerification.token_hash == token_hash,
            models.EmailVerification.used_at.is_(None),
            models.EmailVerification.expires_at > datetime.now(timezone.utc)
        )
    ).one_or_none()

    if token_hash_row is None:
        raise exception.InvalidToken("Token invalid or expired!")

    return token_hash_row


def verify_and_save_pass(db: Session, data: schema.SetPassword) -> None:
    token_hash_row = is_token_verified(db, data)
    now = datetime.now(timezone.utc)
    purpose = token_hash_row.purpose

    if ["verify_org", "invite_emp"].__contains__(purpose):
        if purpose == "verify_org":
            org = org_service.verify_organization(db, token_hash_row.subject_id)
            admin = emp_services.get_user_by_email(db, org.registered_email)
            emp_id = admin.emp_id
            role = "admin"
        else:
            emp_id = token_hash_row.subject_id
            role = None

        emp_services.activate_user_with_password(db, emp_id, data.password, role)
        token_hash_row.used_at = now
        db.commit()


def request_code_to_verify(db: Session, email: str) -> None:
    email = email.lower()
    try:
        employee = emp_services.get_user_by_email(db, email)
    except emp_exception.EmpDoesNotExists:
        employee = None
    now = datetime.now(timezone.utc)

    if employee:
        if employee.status != "invited":
            return
        if employee.invite_expires_at and employee.invite_expires_at <= now:
            return

        kind, subject_id = "invite_emp", employee.emp_id

    else:
        org = db.scalars(
            select(
                org_models.Organizations
            )
            .where(
                org_models.Organizations.registered_email == email,
                org_models.Organizations.verified.is_(False)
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


def verify_user_login(db: Session, data: schema.LoginEmailPass):
    try:
        emp_services.verify_user_login(db, data)
    except emp_exception.EmpDoesNotExists:
        raise exception.WrongEmailOrPass("Email or Pass is wrong!")

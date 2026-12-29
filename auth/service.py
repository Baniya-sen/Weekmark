from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import exception, models, schema
from auth import tokens as token_service
from auth.format import request_code_email
from config import AppLimits, EmpRole, EmpStatus, TokenPurpose
from config import CacheSessionPrefix as cachePrefix
from employees import exception as emp_exception
from employees import service as emp_services
from jobs.queue import enqueue
from organizations import models as org_models
from organizations import service as org_service
from postgres import SessionLocal
from redis_client import cache
from storage_client import storage


def does_user_exist(db: Session, email: str) -> bool:
    email = email.lower()
    employee = emp_services.get_user_by_email(db, email)
    return employee is not None


def is_token_verified(db: Session, data: schema.CodeToken) -> models.TokenVerification:
    token_hash = token_service.get_token_hash(data.token)
    token_hash_row = db.scalars(
        select(models.TokenVerification).where(
            models.TokenVerification.token_hash == token_hash,
            models.TokenVerification.used_at.is_(None),
            models.TokenVerification.expires_at > datetime.now(UTC),
        )
    ).one_or_none()

    if token_hash_row is None:
        raise exception.InvalidToken("Token invalid or expired!")

    return token_hash_row


def verify_and_save_pass(db: Session, data: schema.SetPassword) -> None:
    token_hash_row = is_token_verified(db, data)
    now = datetime.now(UTC)
    purpose = token_hash_row.purpose

    if purpose in (TokenPurpose.verify_org, TokenPurpose.invite_emp):
        if purpose == TokenPurpose.verify_org:
            org = org_service.verify_organization(db, token_hash_row.subject_id)
            admin = emp_services.get_user_by_email(db, org.registered_email)
            emp_id = admin.emp_id
            role = EmpRole.admin
        else:
            emp_id = token_hash_row.subject_id
            role = None

        emp_services.activate_user_with_password(db, emp_id, data.password, role)
        token_hash_row.used_at = now
        db.commit()


def request_code_to_verify(db: Session, admin_org_id, email: str) -> None:
    email = email.strip().lower()
    try:
        employee = emp_services.get_user_by_email(db, email)
    except emp_exception.EmpDoesNotExists:
        employee = None

    now = datetime.now(UTC)

    # If resend send by organization for employee
    if employee:
        if employee.org_id != admin_org_id:
            raise exception.WrongEmployeeSelection(
                "Employee is not part of this organization!"
            )
        if employee.status == EmpStatus.active:
            raise exception.VerificationClosed("Email already verified!")
        if employee.status == EmpStatus.deleted:
            raise exception.VerificationClosed("Employee does not exist!")

        kind, subject_id = TokenPurpose.invite_emp, employee.emp_id

    # If resend sent by organization for themselves, but it will not happen,
    # as to verify org, resend only be done manually by support team of "Weekmark"
    else:
        org = db.scalars(
            select(org_models.Organizations).where(
                org_models.Organizations.registered_email == email,
                org_models.Organizations.verified.is_(False),
            )
        ).one_or_none()

        if org is None:
            raise emp_exception.EmpDoesNotExists("Employee does not exist!")

        kind, subject_id = TokenPurpose.verify_org, org.org_id

    hold_resend = AppLimits.resend_cooldown_sec

    if not cache.set(
        key=f"{cachePrefix.cooldown}{cachePrefix.code}{kind}:{subject_id}",
        value={"sent": True},
        ttl=hold_resend,
        nx=True,
    ):
        raise exception.VerificationNotExpired(
            "Email already sent. Try again after some time."
        )

    recent = db.scalars(
        select(models.TokenVerification)
        .where(
            models.TokenVerification.purpose == kind,
            models.TokenVerification.subject_id == subject_id,
            models.TokenVerification.created_at > now - timedelta(seconds=hold_resend),
        )
        .limit(1)
    ).first()
    if recent:
        raise exception.VerificationNotExpired(
            "Email already sent. Try again after some time."
        )

    subject, text_body, html_body = request_code_email(kind)
    enqueue(
        db,
        kind=kind,
        subject_id=subject_id,
        to_email=email,
        subject=subject,
        body=text_body,
        html_body=html_body,
    )

    db.commit()


def verify_user_login(db: Session, data: schema.LoginEmailPass, ip: str) -> str:
    try:
        ip_tries = cache.get_count(f"{cachePrefix.rl}{cachePrefix.ip}{ip}")
        email_tries = cache.get_count(
            f"{cachePrefix.rl}{cachePrefix.email}{data.email.lower()}"
        )
        if (
            ip_tries >= AppLimits.login_ip_max
            or email_tries >= AppLimits.login_email_max
        ):
            raise exception.TooManyLoginAttempts(
                "Too many login attempts, try again later."
            )

        emp = emp_services.verify_user_login(db, data)
        raw_token = token_service.get_a_token()
        token_hash = token_service.get_token_hash(raw_token)
        new_session = models.UserSession(
            emp_id=emp.emp_id,
            org_id=emp.org_id,
            name=emp.name,
            email=emp.email,
            role=emp.role,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(seconds=AppLimits.session_sec),
        )
        db.add(new_session)
        db.commit()

        cache.set_key_with_set_in_pipe(
            key=f"{cachePrefix.s_prefix}{token_hash}",
            value={
                "emp_id": emp.emp_id,
                "org_id": emp.org_id,
                "email": emp.email,
                "name": emp.name,
                "role": emp.role,
            },
            ttl=AppLimits.session_sec,
            set_key=f"{cachePrefix.u_prefix}{emp.emp_id}",
            set_value=token_hash,
            delete_key=f"{cachePrefix.rl}{cachePrefix.email}{emp.email}",
        )
        return raw_token

    except emp_exception.EmpDoesNotExists:
        cache.increase(f"{cachePrefix.rl}{cachePrefix.ip}{ip}", AppLimits.login_ip_sec)
        cache.increase(
            f"{cachePrefix.rl}{cachePrefix.email}{data.email.lower()}",
            AppLimits.login_email_sec,
        )
        raise exception.WrongEmailOrPass("Email or Pass is wrong!")
    except IntegrityError:
        db.rollback()
        raise exception.SessionAlreadyExists("Session already exists")


def get_user_session_from_db(db, token):
    token_hash = token_service.get_token_hash(token)
    saved_session = db.scalars(
        select(models.UserSession).where(models.UserSession.token_hash == token_hash)
    ).one_or_none()
    return saved_session


def user_logout(token: str | None):
    if token is None:
        return

    token_hash = token_service.get_token_hash(token)

    with SessionLocal() as db:
        deleted_user_id = db.scalar(
            delete(models.UserSession)
            .where(models.UserSession.token_hash == token_hash)
            .returning(models.UserSession.emp_id)
        )
        db.commit()

        if deleted_user_id:
            cache.delete_key_with_set_in_pipe(
                key=f"{cachePrefix.s_prefix}{token_hash}",
                set_key=f"{cachePrefix.u_prefix}{deleted_user_id}",
                set_value=token_hash,
            )


def get_user_me_detail(token: str, db: Session) -> schema.SessionUser:
    cache_hit = cache.get(
        f"{cachePrefix.s_prefix}{token_service.get_token_hash(token)}"
    )
    if cache_hit:
        return schema.SessionUser(**cache_hit)

    saved_session = get_user_session_from_db(db, token)
    if not saved_session or saved_session.expires_at <= datetime.now(UTC):
        raise exception.SessionTempered("Invalid or expired session!")

    try:
        employee = emp_services.get_user_by_id(db, saved_session.emp_id)
        if employee.status != EmpStatus.active:
            raise exception.SessionTempered("This session is stale!")

        ttl = int((saved_session.expires_at - datetime.now(UTC)).total_seconds())
        cache.set_key_with_set_in_pipe(
            key=f"{cachePrefix.s_prefix}{saved_session.token_hash}",
            value={
                "emp_id": employee.emp_id,
                "org_id": employee.org_id,
                "email": employee.email,
                "name": employee.name,
                "role": employee.role,
            },
            ttl=ttl,
            set_key=f"{cachePrefix.u_prefix}{employee.emp_id}",
            set_value=saved_session.token_hash,
        )

        return schema.SessionUser(
            emp_id=employee.emp_id,
            org_id=employee.org_id,
            email=employee.email,
            name=employee.name,
            role=employee.role,
        )
    except emp_exception.EmpDoesNotExists:
        db.delete(saved_session)
        db.commit()
        raise exception.SessionTempered("This session is stale!")


def get_user_profile(
    db: Session, user: schema.SessionUser
) -> schema.UserProfileDetails:
    user_from_db = emp_services.get_user_by_id(db, user.emp_id)
    user_model = schema.UserProfileDetails.model_validate(user_from_db)

    if user_from_db.preview_avatar_key and user_model:
        user_model.avatar_url = storage.get_from_storage(
            user_from_db.preview_avatar_key
        )

    return user_model

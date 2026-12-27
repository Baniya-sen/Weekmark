from datetime import UTC, datetime

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import exception as auth_except
from auth import models as auth_models
from auth import schema as auth_schema
from config import CacheSessionPrefix as cachePrefix
from employees import exception, models
from redis_client import cache

password_hash = PasswordHash.recommended()


def get_user_by_id(db: Session, emp_id: int) -> models.Employees:
    employee = db.scalars(
        select(models.Employees)
        .where(models.Employees.emp_id == emp_id)
    ).one_or_none()

    if employee is None:
        raise exception.EmpDoesNotExists("Employee with this email does not exists!")

    return employee


def get_user_by_email(db: Session, email: str) -> models.Employees:
    employee = db.scalars(
        select(models.Employees)
        .where(models.Employees.email == email.lower())
    ).one_or_none()

    if employee is None:
        raise exception.EmpDoesNotExists("Employee with this email does not exists!")

    return employee


def activate_user_with_password(
        db: Session,
        emp_id: int,
        pass_hash: str,
        role: str | None
) -> None:
    emp = db.scalars(
        select(models.Employees)
        .where(models.Employees.emp_id == emp_id)
    ).one_or_none()
    if emp is None:
        raise exception.EmpDoesNotExists("Employee does not exists!")

    if emp.pass_hash is not None or emp.status != "invited":
        raise exception.EmpAlreadyActive("Employee already active or deleted!")

    emp.status = "active"
    emp.pass_hash = password_hash.hash(pass_hash)
    emp.role = role if role else emp.role


def verify_user_login(db: Session, data: auth_schema.LoginEmailPass) -> models.Employees:
    emp = get_user_by_email(db, data.email)
    if (
            emp.status != "active" or
            not emp.pass_hash or
            not password_hash.verify(data.password, emp.pass_hash)
    ):
        raise exception.EmpDoesNotExists("Employee does not exists!")

    return emp


def get_user_from_session(db: Session, user_session: str | None) -> auth_schema.SessionUser:
    if user_session is None:
        raise auth_except.SessionTempered("Session logged out, signin again!")

    cache_key = f"{cachePrefix.s_prefix}{user_session}"
    db_session = cache.get(cache_key)

    if db_session is None:
        db_session = db.scalars(
            select(auth_models.UserSession).where(
                auth_models.UserSession.token_hash == user_session
            )
        ).one_or_none()

        if db_session is None:
            raise auth_except.SessionTempered("Session does not exist, signin again!")

        db_session = {
            column.key: getattr(db_session, column.key)
            for column in auth_models.UserSession.__table__.columns
        }

        if isinstance(db_session["expires_at"], str):
            db_session["expires_at"] = datetime.fromisoformat(db_session["expires_at"])

        if db_session["expires_at"] <= datetime.now(UTC):
            raise auth_except.SessionTempered("Session expired, signin again!")

    cache.set(
        key=f"{cachePrefix.s_prefix}{db_session['token_hash']}",
        value={
            "emp_id": db_session["emp_id"],
            "org_id": db_session["org_id"],
            "email": db_session["email"],
            "name": db_session["name"],
            "role": db_session["role"],
        },
        ttl=db_session["expires_at"] - datetime.now(UTC),
    )
    cache.add_to_set(
        key=f"{cachePrefix.u_prefix}{db_session['emp_id']}",
        value=db_session["token_hash"],
        ttl=db_session["expires_at"] - datetime.now(UTC),
    )

    return auth_schema.SessionUser(**db_session)


def list_all_employees(user_session: str | None, db: Session):
    get_user_from_session(db, user_session)

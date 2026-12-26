from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import schema as auth_schema
from employees import exception, models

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

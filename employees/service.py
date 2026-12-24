from datetime import datetime, timezone, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from employees import models, schema


def get_user_by_email(db: Session, email: str) -> models.Employees | None:
    return db.scalars(select(models.Employees).where(models.Employees.email == email.lower())).one_or_none()

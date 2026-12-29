from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from config import EmpStatus
from postgres import Base


class Employees(Base):
    __tablename__ = "employees"

    emp_id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.org_id"))
    email: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    pass_hash: Mapped[str | None] = mapped_column(String(255))
    industry: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(100))
    label: Mapped[str | None] = mapped_column(String(100))
    avatar_key: Mapped[str | None] = mapped_column(String(250))
    preview_avatar_key: Mapped[str | None] = mapped_column(String(250))
    phone_number: Mapped[str | None] = mapped_column(String(20))
    gender: Mapped[str | None] = mapped_column(String(30))
    dob: Mapped[date | None] = mapped_column(Date)
    about: Mapped[str | None] = mapped_column(Text)
    interests: Mapped[str | None] = mapped_column(String(500))
    marital_status: Mapped[str | None] = mapped_column(String(30))
    physically_handicapped: Mapped[bool | None] = mapped_column(Boolean)
    nationality: Mapped[str | None] = mapped_column(String(100))
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("employees.emp_id"))
    status: Mapped[str] = mapped_column(String(50), default=EmpStatus.invited)
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

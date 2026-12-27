from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class EmployeeEmail(BaseModel):
    email: EmailStr = Field(max_length=150)


class ResponseEmployee(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    emp_id: int
    email: EmailStr = Field(max_length=100)
    name: str = Field(min_length=1, max_length=100)
    role: str = Field(default="", max_length=150)
    status: str | None = Field(default=None, max_length=150)
    label: str | None = None
    manager_id: int | None = None


class AddInviteEmployee(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: EmailStr = Field(max_length=100)
    name: str = Field(min_length=1, max_length=100)
    role: Literal["employee", "manager", "admin"] = "employee"
    industry: str | None = Field(default=None, max_length=150)
    label: str | None = None
    manager_id: int | None = None


class MessageResponse(BaseModel):
    message: str = Field(default="", max_length=200)

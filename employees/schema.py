from datetime import date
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
    phone_number: str | None = None
    gender: str | None = None
    dob: date | None = None
    industry: str | None = None
    avatar_url: str | None = None


class AddInviteEmployee(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: EmailStr = Field(max_length=100)
    name: str = Field(min_length=1, max_length=100)
    role: Literal["employee", "manager", "admin"] = "employee"
    phone_number: str = Field(min_length=12, max_length=20)
    gender: Literal["Male", "Female", "Any Others"]
    dob: date | None = None
    industry: str | None = Field(default=None, max_length=150)
    label: str | None = None
    manager_id: int | None = None


class AddUpdateAvatarImagesRequest(BaseModel):
    content_type: str
    preview_content_type: str
    size_bytes: int
    preview_size_bytes: int


class AvatarUploadUrlResponse(BaseModel):
    original_key: str
    original_upload_url: str
    preview_key: str
    preview_upload_url: str


class AvatarUploadConfirmKeys(BaseModel):
    original_key: str
    preview_key: str


class AvatarFromStorageResponse(BaseModel):
    avatar_url: str


class UpdateUserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str | None = Field(default=None, max_length=100)
    about: str | None = Field(default=None, max_length=1000)
    interests: str | None = Field(default=None, max_length=500)
    marital_status: str | None = Field(default=None, max_length=30)
    physically_handicapped: bool | None = None
    nationality: str | None = Field(default=None, max_length=100)


class AdminUpdateEmployee(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    role: Literal["employee", "manager", "admin"] | None = None
    phone_number: str | None = Field(default=None, min_length=12, max_length=20)
    gender: Literal["Male", "Female", "Any Others"] | None = None
    dob: date | None = None
    industry: str | None = Field(default=None, max_length=150)
    label: str | None = Field(default=None, max_length=100)
    manager_id: int | None = None


class MessageResponse(BaseModel):
    message: str = Field(default="", max_length=200)

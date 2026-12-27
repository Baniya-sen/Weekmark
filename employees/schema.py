from pydantic import BaseModel, EmailStr, Field


class EmployeeEmail(BaseModel):
    email: EmailStr = Field(max_length=150)


class ResponseEmployee(BaseModel):
    email: EmailStr = Field(max_length=100)
    name: str = Field(min_length=1, max_length=100)
    role: str = Field(default="", max_length=150)
    status: str | None = Field(default=None, max_length=150)


class MessageResponse(BaseModel):
    message: str = Field(default="", max_length=200)

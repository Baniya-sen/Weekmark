from pydantic import BaseModel, EmailStr, Field


class EmployeeEmail(BaseModel):
    email: EmailStr = Field(max_length=150)


class LoginEmailPass(EmployeeEmail):
    password: str = Field(min_length=8, max_length=128)


class ResponseOrganization(BaseModel):
    registered_email: EmailStr = Field(max_length=100)
    domain: str = Field(min_length=1, max_length=150)
    name: str = Field(min_length=1, max_length=100)
    industry: str | None = Field(default=None, max_length=150)


class MessageResponse(BaseModel):
    message: str = Field(default=None, max_length=200)

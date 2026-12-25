from pydantic import BaseModel, EmailStr, Field


class RegisteredEmail(BaseModel):
    email: EmailStr = Field(max_length=100)


class LoginEmailPass(RegisteredEmail):
    password: str = Field(min_length=8, max_length=128)


class CodeToken(BaseModel):
    token: str = Field(max_length=43, min_length=43)


class SetPassword(CodeToken):
    password: str = Field(min_length=8, max_length=128)


class MessageResponse(BaseModel):
    message: str = Field(default=None, max_length=200)

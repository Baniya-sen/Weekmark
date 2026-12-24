from pydantic import BaseModel, EmailStr, Field


class RegisteredEmail(BaseModel):
    email: EmailStr = Field(max_length=100)


class CodeToken(BaseModel):
    token: str = Field(max_length=43, min_length=43)


class MessageResponse(BaseModel):
    message: str = Field(default=None, max_length=200)


class MessageResponse(BaseModel):
    message: str = Field(default=None, max_length=200)

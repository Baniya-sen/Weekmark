from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CodeToken(BaseModel):
    token: str = Field(max_length=43, min_length=6)

    # DEBUG LINE CODE: remove in production or when email service is implemented
    email: EmailStr | None = Field(default=None, max_length=100)


class RegisteredEmail(BaseModel):
    email: EmailStr = Field(max_length=100)


class LoginEmailPass(RegisteredEmail):
    password: str = Field(min_length=8, max_length=128)


class SetPassword(CodeToken):
    password: str = Field(min_length=8, max_length=128)


class SessionUser(RegisteredEmail):
    model_config = ConfigDict(from_attributes=True)

    emp_id: int
    org_id: int
    name: str = Field(default="", max_length=200)
    role: str = Field(default="", max_length=200)


class UserMeDetails(RegisteredEmail):
    name: str = Field(default="", max_length=200)
    role: str = Field(default="", max_length=200)


class UserProfileDetails(UserMeDetails):
    model_config = ConfigDict(from_attributes=True)

    avatar_url: str | None = None
    label: str | None = None
    about: str | None = None
    interests: str | None = None
    marital_status: str | None = None
    physically_handicapped: bool | None = None
    nationality: str | None = None


class MessageResponse(BaseModel):
    message: str = Field(default="", max_length=200)

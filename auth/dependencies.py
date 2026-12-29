from typing import Annotated

from fastapi import Cookie, Depends, HTTPException

from auth import exception, schema, service
from config import EmpRole
from postgres import SessionDep


def get_optional_user(
        db: SessionDep,
        user_session: str | None = Cookie(default=None)
) -> schema.SessionUser | None:
    if not user_session:
        return None
    try:
        return service.get_user_me_detail(user_session, db)
    except exception.SessionTempered:
        return None


Current_User_Optional = Annotated[schema.SessionUser | None, Depends(get_optional_user)]


def check_user(user: Current_User_Optional) -> schema.SessionUser:
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated!")
    return user


Require_User = Annotated[schema.SessionUser, Depends(check_user)]


def check_user_admin(user: Require_User) -> schema.SessionUser:
    if user.role != EmpRole.admin:
        raise HTTPException(status_code=403, detail="Admin access required!")
    return user


Require_Admin = Annotated[schema.SessionUser, Depends(check_user_admin)]

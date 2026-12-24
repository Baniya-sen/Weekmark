from fastapi import APIRouter, status, Cookie
from fastapi.responses import FileResponse, RedirectResponse

from auth import schema, service
from postgres import SessionDep

router = APIRouter()


@router.get("/auth/account/first-sign-in/")
def signin_page():
    return FileResponse("frontend/first-sign-in/index.html")


@router.post("/auth/account/first-sign-in/")
def signin_page():
    return FileResponse("frontend/first-sign-in/index.html")


@router.get("/auth/account/set-password/")
def set_password_page(token: str | None = None, code_sent: str | None = Cookie(default=None)):
    if not token and not code_sent:
        return RedirectResponse("/auth/account/first-sign-in/", status_code=303)
    return FileResponse("frontend/set-password/index.html")


@router.post("/auth/account/request-code", response_model=schema.MessageResponse, status_code=status.HTTP_200_OK)
def request_code_to_verify_user(data: schema.RegisteredEmail, db: SessionDep):
    service.request_code_to_verify(db, str(data.email))
    return {"message": "If that email is waiting for a password, we've sent a code."}

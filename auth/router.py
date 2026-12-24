from fastapi import APIRouter, status, Cookie, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from auth import schema, service
from postgres import SessionDep

router = APIRouter()


@router.get("/auth/account/first-sign-in")
def first_sign_in_page():
    return FileResponse("frontend/dist/index.html")


@router.post("/auth/account/verify-code")
def verify_code_from_user(data: schema.CodeToken, db: SessionDep):
    if not service.is_token_verified(db, data):
        raise HTTPException(status_code=400, detail="Invalid or expired token!")
    return {"message": "Token matched!"}


@router.get("/auth/account/set-password/")
def set_password_page(token: str | None = None, code_sent: str | None = Cookie(default=None)):
    if not token and not code_sent:
        return RedirectResponse("/auth/account/first-sign-in/", status_code=303)
    return FileResponse("frontend/dist/index.html")


@router.post("/auth/account/request-code", response_model=schema.MessageResponse, status_code=status.HTTP_200_OK)
def request_code_to_verify_user(data: schema.RegisteredEmail, db: SessionDep):
    service.request_code_to_verify(db, str(data.email))
    return {"message": "If that email is waiting for a password, we've sent a code."}

from fastapi import APIRouter, status, Cookie, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from auth import schema, service
from config import get_configs
from postgres import SessionDep

router = APIRouter()
routes = get_configs().routes


@router.get(routes.page_first_sign_in, status_code=status.HTTP_200_OK)
def first_sign_in_page():
    return FileResponse("frontend/dist/index.html")


@router.post(
    routes.api_verify_code,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK
)
def verify_code_from_user(data: schema.CodeToken, db: SessionDep):
    if not service.is_token_verified(db, data):
        raise HTTPException(status_code=400, detail="Invalid or expired token!")
    return {"message": "Token matched!"}


@router.get(routes.page_set_password, status_code=status.HTTP_200_OK)
def set_password_page(token: str | None = None, code_sent: str | None = Cookie(default=None)):
    if not token and not code_sent:
        return RedirectResponse(routes.page_first_sign_in, status_code=303)
    return FileResponse("frontend/dist/index.html")


@router.post(routes.page_set_password, status_code=status.HTTP_200_OK)
def verify_and_hash_password():
    pass


@router.post(
    routes.api_request_code,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK
)
def request_code_to_verify_user(data: schema.RegisteredEmail, db: SessionDep):
    service.request_code_to_verify(db, str(data.email))
    return {"message": "If that email is waiting for a password, we've sent a code."}

from fastapi import APIRouter, status, Cookie, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from auth import schema, service, exception
from organizations import exception as org_exception
from employees import exception as emp_exception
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
    try:
        service.is_token_verified(db, data)
        return {"message": "Token matched!"}
    except exception.InvalidToken as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(routes.page_set_password, status_code=status.HTTP_200_OK)
def set_password_page(token: str | None = None, code_sent: str | None = Cookie(default=None)):
    if not token and not code_sent:
        return RedirectResponse(routes.page_first_sign_in, status_code=303)
    return FileResponse("frontend/dist/index.html")


@router.post(
    routes.api_set_password,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK,
)
def set_password(data: schema.SetPassword, db: SessionDep):
    try:
        service.verify_and_save_pass(db, data)
        return {"message": "Password set!"}
    except exception.InvalidToken as e:
        raise HTTPException(status_code=400, detail=str(e))
    except org_exception.OrgDoesNotExists as e:
        raise HTTPException(status_code=400, detail=str(e))
    except emp_exception.EmpDoesNotExists as e:
        raise HTTPException(status_code=400, detail=str(e))
    except emp_exception.EmpAlreadyActive as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    routes.api_request_code,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK
)
def request_code_to_verify_user(data: schema.RegisteredEmail, db: SessionDep):
    service.request_code_to_verify(db, str(data.email))
    return {"message": "If that email is waiting for a password, we've sent a code."}


@router.get(routes.page_signin)
def signin_page(user_session: str | None = Cookie(default=None)):
    if user_session:
        return RedirectResponse(routes.page_home, status_code=303)
    return FileResponse("frontend/dist/index.html")


@router.post(routes.api_login)
def signin_page(data: schema.LoginEmailPass, db: SessionDep):
    try:
        service.verify_user_login(db, data)
    except exception.WrongEmailOrPass as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.WrongEmailOrPass as e:
        raise HTTPException(status_code=400, detail=str(e))

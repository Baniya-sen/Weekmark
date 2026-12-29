from fastapi import (
    APIRouter,
    BackgroundTasks,
    Cookie,
    HTTPException,
    Request,
    Response,
    status,
)
from fastapi.responses import FileResponse, RedirectResponse

from auth import dependencies, exception, schema, service
from config import AppLimits, get_configs
from employees import exception as emp_exception
from organizations import exception as org_exception
from postgres import SessionDep

router = APIRouter()
routes = get_configs().routes


@router.get(routes.page_first_sign_in, status_code=status.HTTP_200_OK)
def first_sign_in_page():
    return FileResponse("frontend/dist/index.html")


@router.post(
    routes.api_verify_code,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK,
)
def verify_code_from_user(data: schema.CodeToken, db: SessionDep):
    try:
        service.is_token_verified(db, data)
        return {"message": "Token matched!"}
    except exception.InvalidToken as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(routes.page_set_password, status_code=status.HTTP_200_OK)
def set_password_page(
    token: str | None = None, code_sent: str | None = Cookie(default=None)
):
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
    status_code=status.HTTP_200_OK,
)
def request_code_to_verify_user(
    admin: dependencies.Require_Admin, data: schema.RegisteredEmail, db: SessionDep
):
    try:
        service.request_code_to_verify(db, admin.org_id, data.email)
        return {"message": "Verification email resent!"}
    except exception.VerificationClosed as e:
        raise HTTPException(status_code=400, detail=str(e))
    except emp_exception.EmpDoesNotExists as e:
        raise HTTPException(status_code=404, detail=str(e))
    except exception.WrongEmployeeSelection as e:
        raise HTTPException(status_code=404, detail=str(e))
    except exception.VerificationNotExpired as e:
        raise HTTPException(status_code=429, detail=str(e))


@router.get(routes.page_signup)
def signup_page(user: dependencies.Current_User_Optional):
    if user:
        return RedirectResponse(routes.page_home, status_code=303)
    return FileResponse("frontend/dist/index.html")


@router.get(routes.page_signin)
def signin_page(user: dependencies.Current_User_Optional):
    if user:
        return RedirectResponse(routes.page_home, status_code=303)
    return FileResponse("frontend/dist/index.html")


@router.post(
    routes.api_login,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    data: schema.LoginEmailPass, request: Request, response: Response, db: SessionDep
):
    try:
        ip = request.client.host if request.client else "unknown"
        token = service.verify_user_login(db, data, ip)
        response.set_cookie(
            key="user_session",
            value=token,
            httponly=True,
            samesite="lax",
            secure=not get_configs().is_dev,
            max_age=AppLimits.session_sec,
        )
        return {"message": "Login successful"}
    except exception.WrongEmailOrPass as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.SessionAlreadyExists as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.TooManyLoginAttempts as e:
        raise HTTPException(status_code=429, detail=str(e))


@router.post(
    routes.api_logout,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK,
)
def logout(
    response: Response,
    background_tasks: BackgroundTasks,
    user_session: str | None = Cookie(default=None),
):
    if user_session is not None:
        background_tasks.add_task(service.user_logout, user_session)
    response.delete_cookie(
        key="user_session",
        httponly=True,
        samesite="lax",
        secure=not get_configs().is_dev,
    )
    return {"message": "Logout successful"}


@router.get(
    routes.api_me, response_model=schema.UserMeDetails, status_code=status.HTTP_200_OK
)
def get_user_info(user: dependencies.Require_User):
    return user


@router.get(
    routes.api_user_profile,
    response_model=schema.UserProfileDetails,
    status_code=status.HTTP_200_OK,
)
def get_user_profile(user: dependencies.Require_User, db: SessionDep):
    try:
        return service.get_user_profile(db, user)
    except emp_exception.EmpDoesNotExists as e:
        raise HTTPException(status_code=404, detail=str(e))

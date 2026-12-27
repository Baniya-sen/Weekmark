from fastapi import APIRouter, Cookie, HTTPException, status

from auth import exception as auth_except
from config import get_configs
from employees import schema, service
from postgres import SessionDep

router = APIRouter()
routes = get_configs().routes


@router.post(
    routes.api_list_employees,
    response_model=list[schema.ResponseEmployee],
    status_code=status.HTTP_200_OK
)
def list_all_employees(db: SessionDep, user_session: str | None = Cookie(default=None)):
    try:
        service.list_all_employees(user_session, db)
    except auth_except.SessionTempered as e:
        raise HTTPException(status_code=400, detail=str(e))

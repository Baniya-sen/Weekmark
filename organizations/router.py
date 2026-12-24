from fastapi import APIRouter, status, HTTPException, Response

from auth.schema import CodeToken
from config import get_configs
from postgres import SessionDep
from organizations import schema, service
from organizations import exception

router = APIRouter()
routes = get_configs().routes


@router.post(
    routes.api_create_org,
    response_model=schema.ResponseOrganization,
    status_code=status.HTTP_201_CREATED
)
def add_org(org: schema.CreateOrganization, response: Response, db: SessionDep):
    try:
        created_org = service.create_organization(db, org)
        response.set_cookie("code_sent", "1", max_age=24*3600, httponly=True, samesite="lax")
        return created_org
    except exception.DomainTaken as e:
        raise HTTPException(status_code=409, detail=str(e))
    except exception.VerificationPending as e:
        raise HTTPException(status_code=409, detail=str(e))
    except exception.PublicDomain as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    routes.api_verify_org,
    response_model=schema.MessageResponse,
    status_code=status.HTTP_200_OK
)
def verify_org(data: CodeToken, db: SessionDep):
    try:
        service.verify_organization(db, data)
    except exception.InvalidToken as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"message": "Organisation verified!"}

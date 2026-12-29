from fastapi import APIRouter, HTTPException, status

from auth.dependencies import Require_Admin, Require_User
from config import get_configs
from employees import exception, schema, service
from postgres import SessionDep

router = APIRouter()
routes = get_configs().routes


@router.get(
    routes.api_list_employees,
    response_model=list[schema.ResponseEmployee],
    status_code=status.HTTP_200_OK,
)
def list_all_employees(admin: Require_Admin, db: SessionDep):
    return service.list_all_employees(admin, db)


@router.post(
    routes.api_invite_employee,
    response_model=schema.ResponseEmployee,
    status_code=status.HTTP_201_CREATED,
)
def invite_employee_to_org(
    invite_details: schema.AddInviteEmployee, admin: Require_Admin, db: SessionDep
):
    try:
        return service.invite_employee(invite_details, admin, db)
    except exception.TooManyInviteRetries as e:
        raise HTTPException(status_code=429, detail=str(e))
    except exception.VerificationPending as e:
        raise HTTPException(status_code=409, detail=str(e))
    except exception.EmpDoesNotExists as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    routes.api_avatar_upload_url,
    response_model=schema.AvatarUploadUrlResponse,
    status_code=status.HTTP_200_OK,
)
def get_signed_upload_avatar_url(
    user: Require_User, avatar: schema.AddUpdateAvatarImagesRequest
):
    try:
        return service.create_avatar_upload_urls(user, avatar)
    except exception.AvatarSizeNotInLimit as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.AvatarTypeCheckFailed as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.AvatarUploadingFailed as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post(
    routes.api_avatar_confirm,
    response_model=schema.AvatarFromStorageResponse,
    status_code=status.HTTP_200_OK,
)
def avatar_post_to_storage_confirm(
    keys: schema.AvatarUploadConfirmKeys, user: Require_User, db: SessionDep
):
    try:
        return service.confirm_avatar_upload_to_storage(db, keys, user)
    except exception.AvatarVerificationFailed as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.NotAuthorized as e:
        raise HTTPException(status_code=403, detail=str(e))
    except exception.EmpDoesNotExists as e:
        raise HTTPException(status_code=404, detail=str(e))
    except exception.AvatarUploadingFailed as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.patch(
    routes.api_update_profile,
    response_model=schema.UpdateUserProfile,
    status_code=status.HTTP_200_OK,
)
def update_user_profile(
    user: Require_User, profile_data: schema.UpdateUserProfile, db: SessionDep
):
    try:
        return service.update_user_profile(db, profile_data, user)
    except exception.NoDataProvided as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.EmpDoesNotExists as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.patch(
    routes.api_update_employee,
    response_model=schema.ResponseEmployee,
    status_code=status.HTTP_200_OK,
)
def admin_update_employee(
    emp_id: int,
    data: schema.AdminUpdateEmployee,
    admin: Require_Admin,
    db: SessionDep,
):
    try:
        return service.admin_update_employee(db, emp_id, data, admin)
    except exception.NoDataProvided as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.InvalidManager as e:
        raise HTTPException(status_code=400, detail=str(e))
    except exception.EmpDoesNotExists as e:
        raise HTTPException(status_code=404, detail=str(e))

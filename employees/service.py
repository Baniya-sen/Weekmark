import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pwdlib import PasswordHash
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from auth import schema as auth_schema
from config import AppLimits, AvatarNS, AvatarTypes, EmpRole, EmpStatus, TokenPurpose
from config import CacheSessionPrefix as cachePrefix
from employees import exception, models, schema
from employees.format import invite_employee_email
from jobs.queue import enqueue
from redis_client import cache
from storage_client import storage

password_hash = PasswordHash.recommended()


def get_user_by_id(db: Session, emp_id: int) -> models.Employees:
    employee = db.scalars(
        select(models.Employees).where(models.Employees.emp_id == emp_id)
    ).one_or_none()

    if employee is None:
        raise exception.EmpDoesNotExists("Employee with this email does not exists!")

    return employee


def get_user_by_email(db: Session, email: str) -> models.Employees:
    employee = db.scalars(
        select(models.Employees).where(models.Employees.email == email.lower())
    ).one_or_none()

    if employee is None:
        raise exception.EmpDoesNotExists("Employee with this email does not exists!")

    return employee


def activate_user_with_password(
    db: Session, emp_id: int, pass_hash: str, role: str | None
) -> None:
    emp = db.scalars(
        select(models.Employees).where(models.Employees.emp_id == emp_id)
    ).one_or_none()
    if emp is None:
        raise exception.EmpDoesNotExists("Employee does not exists!")

    if emp.pass_hash is not None or emp.status != EmpStatus.invited:
        raise exception.EmpAlreadyActive("Employee already active or deleted!")

    emp.status = EmpStatus.active
    emp.pass_hash = password_hash.hash(pass_hash)
    emp.role = role if role else emp.role


def verify_user_login(
    db: Session, data: auth_schema.LoginEmailPass
) -> models.Employees:
    emp = get_user_by_email(db, data.email)
    if (
        emp.status != EmpStatus.active
        or not emp.pass_hash
        or not password_hash.verify(data.password, emp.pass_hash)
    ):
        raise exception.EmpDoesNotExists("Employee does not exists!")

    return emp


def list_all_employees(
    admin: auth_schema.SessionUser, db: Session
) -> list[schema.ResponseEmployee]:
    all_org_employees = db.scalars(
        select(models.Employees).where(models.Employees.org_id == admin.org_id)
    ).all()

    results: list[schema.ResponseEmployee] = []

    for employee in all_org_employees:
        res_model = schema.ResponseEmployee.model_validate(employee)
        if employee.preview_avatar_key:
            res_model.avatar_url = storage.get_from_storage(employee.preview_avatar_key)
        results.append(res_model)

    return results


def invite_employee(
    invite_details: schema.AddInviteEmployee,
    admin: auth_schema.SessionUser,
    db: Session,
) -> schema.ResponseEmployee:
    email = invite_details.email.strip().lower()
    cache_key = f"{cachePrefix.rl}{admin.org_id}{email}"
    rate_limit_email_invite = cache.get_count(cache_key)
    if rate_limit_email_invite >= AppLimits.invite_retry_max:
        raise exception.TooManyInviteRetries("Too many add employee re-tries!")

    already_exists = db.scalars(
        select(models.Employees).where(models.Employees.email == email)
    ).one_or_none()
    if already_exists is not None:
        if already_exists.invite_expires_at:
            delay = already_exists.invite_expires_at - datetime.now(UTC)
            if delay.total_seconds() > 0:
                cache.increase(cache_key, ttl=int(delay.total_seconds()))
        raise exception.VerificationPending("Employee already added, not verified!")

    # check if manager is in same organization
    if invite_details.manager_id:
        manager = db.scalars(
            select(models.Employees).where(
                models.Employees.org_id == admin.org_id,
                models.Employees.emp_id == invite_details.manager_id,
                models.Employees.role.in_((EmpRole.manager, EmpRole.admin)),
                models.Employees.status != EmpStatus.deleted,
            )
        ).one_or_none()
        if not manager:
            raise exception.EmpDoesNotExists("Manager with this id does not exists!")

    new_employee = models.Employees(
        email=email,
        org_id=admin.org_id,
        name=invite_details.name.strip(),
        role=invite_details.role,
        status=EmpStatus.invited,
        gender=invite_details.gender,
        phone_number=invite_details.phone_number,
        dob=invite_details.dob,
        industry=invite_details.industry if invite_details.industry else None,
        label=invite_details.label if invite_details.label else None,
        manager_id=invite_details.manager_id if invite_details.manager_id else None,
        invite_expires_at=datetime.now(UTC)
        + timedelta(seconds=AppLimits.invite_expire_sec),
    )

    db.add(new_employee)
    db.flush()

    # Enqueue verification email for employee
    subject, text_body, html_body = invite_employee_email(new_employee.name, admin.name)
    enqueue(
        db,
        kind=TokenPurpose.invite_emp,
        subject_id=new_employee.emp_id,
        to_email=new_employee.email,
        subject=subject,
        body=text_body,
        html_body=html_body,
    )

    db.commit()

    return schema.ResponseEmployee.model_validate(new_employee)


def create_avatar_upload_urls(
    employee: auth_schema.SessionUser,
    avatar: schema.AddUpdateAvatarImagesRequest,
) -> schema.AvatarUploadUrlResponse:
    """Directly upload images to object storage"""
    if not 0 < avatar.size_bytes <= AppLimits.avatar_max_bytes:
        raise exception.AvatarSizeNotInLimit("The image size should be in limits!")
    if not 0 < avatar.preview_size_bytes <= AppLimits.preview_avatar_max_bytes:
        raise exception.AvatarSizeNotInLimit(
            "The image preview size should be in limits!"
        )

    ext = AvatarTypes.ORIGINAL.get(avatar.content_type)
    if not ext:
        raise exception.AvatarTypeCheckFailed(
            "The image type should be what's defined!"
        )

    preview_ext = AvatarTypes.PREVIEW.get(avatar.preview_content_type)
    if not preview_ext:
        raise exception.AvatarTypeCheckFailed(
            "The image type should be what's defined!"
        )

    hash_sep = uuid4().hex
    emp_id = employee.emp_id
    org_id = employee.org_id

    key = f"{AvatarNS.Prefix}/{org_id}/{emp_id}/{hash_sep}/{AvatarNS.ORG}.{ext}"
    preview_key = (
        f"{AvatarNS.Prefix}/{org_id}/{emp_id}/{hash_sep}/{AvatarNS.PRE}.{preview_ext}"
    )

    url_org = storage.upload_to_storage(key, avatar.content_type)
    url_pre = storage.upload_to_storage(preview_key, avatar.preview_content_type)
    if url_org is None or url_pre is None:
        raise exception.AvatarUploadingFailed(
            "Something went wrong while uploading, Retry after sometime!"
        )

    return schema.AvatarUploadUrlResponse(
        original_key=key,
        original_upload_url=url_org,
        preview_key=preview_key,
        preview_upload_url=url_pre,
    )


def confirm_avatar_upload_to_storage(
    db: Session, keys: schema.AvatarUploadConfirmKeys, user: auth_schema.SessionUser
) -> schema.AvatarFromStorageResponse:
    """Check if images saved to object storage are confirmed"""
    parts_org = keys.original_key.split("/")
    parts_pre = keys.preview_key.split("/")

    if (
        not len(parts_org) == len(parts_pre) == 5
        or not re.fullmatch(r"[0-9a-f]{32}", parts_org[3])
        or not parts_org[3] == parts_pre[3]
        or not parts_org[0] == parts_pre[0] == AvatarNS.Prefix
    ):
        raise exception.AvatarUploadingFailed(
            "Something went wrong while uploading, Retry after sometime!"
        )

    org_file_parts = parts_org[4].split(".")
    pre_file_parts = parts_pre[4].split(".")
    if len(org_file_parts) != 2 or len(pre_file_parts) != 2:
        raise exception.AvatarUploadingFailed(
            "Something went wrong while uploading, Retry after sometime!"
        )

    name_org, ext = org_file_parts
    name_pre, pre_ext = pre_file_parts

    org_mime_type = next(
        (
            mime
            for mime, mapped_ext in AvatarTypes.ORIGINAL.items()
            if mapped_ext == ext
        ),
        None,
    )
    pre_mime_type = next(
        (
            mime
            for mime, mapped_ext in AvatarTypes.PREVIEW.items()
            if mapped_ext == pre_ext
        ),
        None,
    )

    if (
        name_org != AvatarNS.ORG
        or not org_mime_type
        or name_pre != AvatarNS.PRE
        or not pre_mime_type
    ):
        raise exception.AvatarUploadingFailed(
            "Something went wrong while uploading, Retry after sometime!"
        )

    if not parts_org[1] == parts_pre[1] == str(user.org_id) or not parts_org[
        2
    ] == parts_pre[2] == str(user.emp_id):
        raise exception.NotAuthorized("Your are not authorized to perform this action!")

    org_match = storage.verify_file_exists(
        keys.original_key, AppLimits.avatar_max_bytes, org_mime_type
    )
    pre_match = storage.verify_file_exists(
        keys.preview_key, AppLimits.preview_avatar_max_bytes, pre_mime_type
    )
    if not org_match or not pre_match:
        raise exception.AvatarVerificationFailed(
            "You avatar does not exists! Please upload again."
        )

    preview_avatar_url = storage.get_from_storage(keys.preview_key)
    if preview_avatar_url is None:
        raise exception.AvatarVerificationFailed(
            "You avatar does not exists! Please upload again."
        )

    emp = db.scalars(
        select(models.Employees).where(
            models.Employees.emp_id == user.emp_id,
            models.Employees.org_id == user.org_id,
        )
    ).one_or_none()
    if emp is None:
        raise exception.EmpDoesNotExists("No record found for you! Login again.")

    old_org_key, emp.avatar_key = emp.avatar_key, keys.original_key
    old_pre_key, emp.preview_avatar_key = emp.preview_avatar_key, keys.preview_key

    db.commit()

    if old_org_key != keys.original_key:
        storage.delete_from_storage(old_org_key, old_pre_key)

    return schema.AvatarFromStorageResponse(avatar_url=preview_avatar_url)


def update_user_profile(
    db: Session, profile_data: schema.UpdateUserProfile, user: auth_schema.SessionUser
) -> schema.UpdateUserProfile:
    user_data = profile_data.model_dump(exclude_unset=True)
    if not user_data:
        raise exception.NoDataProvided("No fields provided to update.")

    emp = db.scalars(
        select(models.Employees).where(
            models.Employees.emp_id == user.emp_id,
            models.Employees.org_id == user.org_id,
        )
    ).one_or_none()
    if emp is None:
        raise exception.EmpDoesNotExists("No record found for you! Login again.")

    for field, value in user_data.items():
        setattr(emp, field, value)

    db.commit()

    return schema.UpdateUserProfile.model_validate(emp)


def admin_update_employee(
    db: Session,
    emp_id: int,
    data: schema.AdminUpdateEmployee,
    admin: auth_schema.SessionUser,
) -> schema.ResponseEmployee:
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        raise exception.NoDataProvided("No fields provided to update.")

    if "name" in updates and updates["name"] is None:
        raise exception.NoDataProvided("Name cannot be null.")
    if "role" in updates and updates["role"] is None:
        raise exception.NoDataProvided("Role cannot be null.")

    emp = db.scalars(
        select(models.Employees).where(
            models.Employees.emp_id == emp_id,
            models.Employees.org_id == admin.org_id,
        )
    ).one_or_none()
    if emp is None:
        raise exception.EmpDoesNotExists("Employee not found in this organization.")

    if "manager_id" in updates and updates["manager_id"] is not None:
        new_manager_id = updates["manager_id"]
        if new_manager_id == emp_id:
            raise exception.InvalidManager("Employee cannot be their own manager.")
        manager = db.scalars(
            select(models.Employees).where(
                models.Employees.org_id == admin.org_id,
                models.Employees.emp_id == new_manager_id,
                models.Employees.role.in_((EmpRole.manager, EmpRole.admin)),
                models.Employees.status != EmpStatus.deleted,
            )
        ).one_or_none()
        if not manager:
            raise exception.InvalidManager("Manager with this id does not exist!")

    session_changed = "name" in updates or "role" in updates
    for field, value in updates.items():
        if field == "name" and isinstance(value, str):
            value = value.strip()
        setattr(emp, field, value)

    db.commit()

    if session_changed:
        u_key = f"{cachePrefix.u_prefix}{emp.emp_id}"
        token_hashes = cache.get_set(u_key)
        keys_to_delete = [f"{cachePrefix.s_prefix}{th}" for th in token_hashes]
        keys_to_delete.append(u_key)
        cache.delete(*keys_to_delete)

    res_model = schema.ResponseEmployee.model_validate(emp)
    if emp.preview_avatar_key:
        res_model.avatar_url = storage.get_from_storage(emp.preview_avatar_key)
    return res_model

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import AppLimits, EmpRole, EmpStatus, TokenPurpose
from employees import models as emp_models
from jobs.queue import enqueue
from organizations import exception, models, schema
from organizations.format import verify_org_email

PUBLIC_DOMAINS = {
    "googlemail.com", "yahoo.com", "yahoo.in",
    "outlook.com", "hotmail.com", "live.com", "icloud.com",
    "aol.com", "proton.me", "protonmail.com", "rediffmail.com",
}


def create_organization(db: Session, data: schema.CreateOrganization) -> models.Organizations:
    domain = data.registered_email.lower().split("@")[-1]
    stmt = select(models.Organizations).where(models.Organizations.domain == domain)
    org = db.scalars(stmt).one_or_none()

    if domain in PUBLIC_DOMAINS:
        raise exception.PublicDomain("Use your company email!")

    if org:
        if org.verified:
            raise exception.DomainTaken("Domain already registered!")

        expired = datetime.now(UTC) - org.created_at > timedelta(seconds=AppLimits.org_expire_sec)
        if not expired:
            raise exception.VerificationPending("Check your email to verify!")

        db.execute(delete(emp_models.Employees).where(emp_models.Employees.org_id == org.org_id))
        db.delete(org)
        db.flush()

    new_org = models.Organizations(
        name=data.name.strip(),
        domain=domain,
        registered_email=data.registered_email.strip().lower(),
        industry=data.industry,
    )

    db.add(new_org)

    try:
        db.flush()
        # Add admin as employee
        db.add(
            emp_models.Employees(
                name=new_org.name,
                org_id=new_org.org_id,
                email=new_org.registered_email,
                role=EmpRole.admin,
                status=EmpStatus.invited
            )
        )
        # Enqueue verification email for admin
        subject, text_body, html_body = verify_org_email(new_org.name)
        enqueue(
            db,
            kind=TokenPurpose.verify_org,
            subject_id=new_org.org_id,
            to_email=new_org.registered_email,
            subject=subject,
            body=text_body,
            html_body=html_body,
        )

        db.commit()
    except IntegrityError:
        db.rollback()
        raise exception.DomainTaken("Domain already registered!")

    return new_org


def verify_organization(db: Session, org_id: int) -> models.Organizations:
    org = db.scalars(
        select(models.Organizations)
        .where(models.Organizations.org_id == org_id)
    ).one_or_none()
    if org is None:
        raise exception.OrgDoesNotExists("Organization does not exists")

    org.verified = True
    return org


def get_organisation(db: Session, admin_org_id: int) -> schema.ResponseOrganization:
    org = db.scalars(
        select(models.Organizations)
        .where(models.Organizations.org_id == admin_org_id)
    ).one_or_none()
    if org is None:
        raise exception.OrgDoesNotExists("This organization does not exists!")

    return schema.ResponseOrganization.model_validate(org)

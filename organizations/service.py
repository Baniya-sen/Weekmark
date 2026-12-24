from datetime import datetime, timezone, timedelta

from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from auth.models import EmailVerification
from auth.schema import CodeToken
from auth.tokens import verify_token_hash
from config import get_configs
from jobs.queue import enqueue
from organizations import models, schema
from organizations import exception
from employees import models as emp_models

PUBLIC_DOMAINS = {
    "googlemail.com", "yahoo.com", "yahoo.in",
    "outlook.com", "hotmail.com", "live.com", "icloud.com",
    "aol.com", "proton.me", "protonmail.com", "rediffmail.com",
}


def create_organization(db: Session, data: schema.CreateOrganization) -> models.Organizations:
    domain = str(data.registered_email).lower().split("@")[-1]
    stmt = select(models.Organizations).where(models.Organizations.domain == domain)
    org = db.scalars(stmt).one_or_none()

    if domain in PUBLIC_DOMAINS:
        raise exception.PublicDomain("Use your company email!")

    if org:
        if org.verified:
            raise exception.DomainTaken("Domain already registered!")

        expired = datetime.now(timezone.utc) - org.created_at > timedelta(hours=24)
        if not expired:
            raise exception.VerificationPending("Check your email to verify!")

        db.execute(delete(emp_models.Employees).where(emp_models.Employees.org_id == org.org_id))
        db.delete(org)
        db.flush()

    new_org = models.Organizations(
        name=data.name.strip(),
        domain=domain,
        registered_email=str(data.registered_email).strip().lower(),
        industry=data.industry,
    )

    db.add(new_org)

    try:
        db.flush()
        db.add(
            emp_models.Employees(
                name=new_org.name,
                org_id=new_org.org_id,
                email=new_org.registered_email,
                role="admin",
                status="invited"
            )
        )
        set_pw_path = get_configs().routes.page_set_password
        enqueue(
            db,
            kind="verify_org",
            subject_id=new_org.org_id,
            to_email=new_org.registered_email,
            subject="Verify your organisation",
            body="Your token: {token} OR open the link: "
                 f"http://127.0.0.1:8000{set_pw_path}?token={{token}}"
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise exception.DomainTaken("Domain already registered!")

    return new_org


def verify_organization(db: Session, data: CodeToken):
    token_hash = verify_token_hash(data.token)
    stmt = select(EmailVerification).where(EmailVerification.token_hash == token_hash)
    verified = db.scalars(stmt).one_or_none()
    now = datetime.now(timezone.utc)

    if (verified is None or verified.purpose != "verify_org"
            or verified.used_at or verified.expires_at <= now):
        raise exception.InvalidToken("Invalid or expired token!")

    org = db.get(models.Organizations, verified.subject_id)
    if org is None:
        raise exception.InvalidToken("Invalid or expired token")

    org.verified = True
    verified.used_at = now
    db.commit()

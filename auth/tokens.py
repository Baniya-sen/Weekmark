import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from auth.models import TokenVerification
from config import AppLimits


def get_a_token() -> str:
    return secrets.token_urlsafe(32)


def get_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_for_verify_org(db: Session, purpose: str, subject_id: int, seconds: int = AppLimits.token_expire_sec) -> str:
    """Get a token for a verification, if already exists then delete old token."""
    db.execute(
        delete(TokenVerification).where(
            TokenVerification.subject_id == subject_id,
            TokenVerification.purpose == purpose,
            TokenVerification.used_at.is_(None),
        )
    )

    token = get_a_token()
    db.add(TokenVerification(
        purpose=purpose,
        subject_id=subject_id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=datetime.now(UTC) + timedelta(seconds=seconds),
    ))
    db.commit()
    return token

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from auth.models import EmailVerification


def get_a_token() -> str:
    return secrets.token_urlsafe(32)


def get_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_token_for_verify_org(db, purpose: str, subject_id: int, hours: int = 24) -> str:
    token = get_a_token()
    db.add(EmailVerification(
        purpose=purpose,
        subject_id=subject_id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=hours),
    ))
    return token

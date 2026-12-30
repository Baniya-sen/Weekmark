import base64
import hashlib
import hmac
import secrets
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from auth.models import TokenVerification
from config import AppLimits, get_configs


def get_a_token() -> str:
    return secrets.token_urlsafe(32)


def get_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_for_verify_org(
    db: Session,
    purpose: str,
    subject_id: int,
    seconds: int = AppLimits.token_expire_sec,
) -> str:
    """Get a token for a verification, if already exists then delete old token."""
    db.execute(
        delete(TokenVerification).where(
            TokenVerification.subject_id == subject_id,
            TokenVerification.purpose == purpose,
            TokenVerification.used_at.is_(None),
        )
    )

    token = get_a_token()
    db.add(
        TokenVerification(
            purpose=purpose,
            subject_id=subject_id,
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            expires_at=datetime.now(UTC) + timedelta(seconds=seconds),
        )
    )
    db.commit()
    return token


def verify_totp_code(otp: str) -> bool:
    secret = get_configs().totp_secret
    if not secret:
        return False

    secret_bytes = base64.b32decode(secret.strip(), casefold=True)
    window = int(time.time() // 30)

    for stamp in (-1, 0, 1):
        window_30_seconds = (window + stamp).to_bytes(8, "big")
        digest = hmac.new(secret_bytes, window_30_seconds, hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        code_int = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
        totp = str(code_int % 1_000_000).zfill(6)
        print(f"DEBUG stamp={stamp} expected={totp} got={otp!r}")
        if hmac.compare_digest(otp.strip(), totp):
            print(f"DEBUG MATCHED stamp={stamp} expected={totp}")
            return True

    return False

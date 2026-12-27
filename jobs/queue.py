import logging
from datetime import UTC, datetime, timedelta
from logging import Logger
from random import uniform

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from auth.models import TokenVerification
from config import AppLimits
from config import CacheSessionPrefix as cachePrefix
from jobs.models import EmailJob
from postgres import SessionLocal
from redis_client import cache

logger: Logger = logging.getLogger(__name__)


def enqueue(db: Session, **fields) -> None:
    """Queue the email job so workers pick later"""
    db.add(EmailJob(**fields))


def dequeue(db: Session) -> EmailJob | None:
    """Pop the next job using a 5-min visibility timeout"""
    now = datetime.now(UTC)

    # Filter only jobs that have attempts less than 5, with no one to claim, and not failed
    job = db.scalars(
        select(EmailJob)
        .where(
            EmailJob.sent_at.is_(None),
            EmailJob.attempts < AppLimits.job_max_attempts,
            or_(
                EmailJob.claimed_at.is_(None),
                EmailJob.claimed_at < now - timedelta(seconds=AppLimits.job_claim_sec)
            ),
            or_(
                EmailJob.next_retry_at.is_(None),
                EmailJob.next_retry_at <= now
            ),
            EmailJob.failed_at.is_(None)
        )
        .order_by(EmailJob.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).first()

    if job:
        job.claimed_at = now
        job.attempts += 1
        db.commit()

    return job


def mark_job_failed(job_id: int, attempts: int, error: str):
    """Clear the 5-min hold and add exponential backoff with jitter."""
    try:
        with SessionLocal() as db:
            stuck_job = db.get(EmailJob, job_id)
            if stuck_job:
                stuck_job.last_error = error[:500]
                stuck_job.claimed_at = None

                # If attempts are 5 or more, move to dead-lettered
                if stuck_job.attempts >= AppLimits.job_max_attempts:
                    stuck_job.failed_at = datetime.now(UTC)
                    stuck_job.next_retry_at = None

                    # Invalidate cooldown, so DLQ user can get fair resend later
                    cache.delete(
                        f"{cachePrefix.cooldown}{cachePrefix.code}"
                        f"{stuck_job.kind}:{stuck_job.subject_id}"
                    )
                    db.execute(
                        delete(TokenVerification).where(
                            TokenVerification.subject_id == stuck_job.subject_id,
                            TokenVerification.purpose == stuck_job.kind,
                            TokenVerification.used_at.is_(None),
                        )
                    )
                else:
                    delay = AppLimits.job_backoff_sec * (2 ** (attempts - 1))
                    delay *= uniform(0.8, 1.2)
                    stuck_job.next_retry_at = datetime.now(UTC) + timedelta(seconds=delay)

                db.commit()

    except Exception as db_err:
        logger.exception("Failed to update retry state for job (%s): %s", job_id, db_err)


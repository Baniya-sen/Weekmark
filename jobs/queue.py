from datetime import datetime, timedelta, timezone
from random import uniform
import logging

from sqlalchemy import select, or_
from sqlalchemy.orm import Session
from jobs.models import EmailJob
from postgres import SessionLocal


def enqueue(db: Session, **fields) -> None:
    db.add(EmailJob(**fields))


def dequeue(db: Session) -> EmailJob | None:
    """Claim the next due job using a 5-min visibility timeout and backoff check."""
    now = datetime.now(timezone.utc)

    job = db.scalars(
        select(EmailJob)
        .where(
            EmailJob.sent_at.is_(None),
            EmailJob.attempts < 3,
            or_(
                EmailJob.claimed_at.is_(None),
                EmailJob.claimed_at < now - timedelta(minutes=5)
            ),
            or_(
                EmailJob.next_retry_at.is_(None),
                EmailJob.next_retry_at <= now
            )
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


def mark_job_failed(job_id, attempts):
    """Release the claim and schedule exponential backoff with jitter."""
    try:
        with SessionLocal() as db:
            stuck_job = db.get(EmailJob, job_id)
            if stuck_job:
                delay = 5 * (2 ** (attempts - 1))
                delay *= uniform(0.8, 1.2)
                stuck_job.claimed_at = None
                stuck_job.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
                db.commit()
    except Exception as db_err:
        logging.exception("Failed to update retry state for job (%s): %s", job_id, db_err)


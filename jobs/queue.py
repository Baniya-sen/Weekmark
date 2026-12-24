from datetime import datetime, timedelta, timezone
from sqlalchemy import select, or_
from sqlalchemy.orm import Session
from jobs.models import EmailJob


def enqueue(db: Session, **fields) -> None:
    db.add(EmailJob(**fields))


def dequeue(db: Session) -> EmailJob | None:
    now = datetime.now(timezone.utc)

    job = db.scalars(
        select(EmailJob)
        .where(
            EmailJob.sent_at.is_(None),
            EmailJob.attempts < 3,
            or_(
                EmailJob.claimed_at.is_(None),
                EmailJob.claimed_at < now - timedelta(minutes=5)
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

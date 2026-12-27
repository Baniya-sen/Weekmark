import logging
import time
from datetime import UTC, datetime

from auth.tokens import token_for_verify_org
from config import AppLimits
from config import CacheSessionPrefix as cachePrefix
from email_service import send_email
from jobs.queue import dequeue, mark_job_failed
from postgres import SessionLocal
from redis_client import cache

logging.basicConfig(level=logging.INFO)
logger: logging.Logger = logging.getLogger(__name__)


def run_next_job() -> bool:
    job = None

    try:
        with SessionLocal() as db:
            job = dequeue(db)

            if not job:
                return False

            # Idempotent key marks it done
            email_idempotent_key = f"{cachePrefix.idem}{cachePrefix.email}{job.id}"
            if cache.get(email_idempotent_key):
                job.sent_at = datetime.now(UTC)
                db.commit()
                return True

            token = token_for_verify_org(db, job.kind, job.subject_id)
            html_body = job.html_body.replace("{token}", token) if job.html_body else None
            send_email(
                job.to_email,
                job.subject,
                job.body.replace("{token}", token),
                email_idempotent_key,
                html_body=html_body,
            )
            cache.set(
                email_idempotent_key,
                {"verification_email": "sent"},
                ttl=AppLimits.resend_cooldown_sec,
            )
            job.sent_at = datetime.now(UTC)
            db.commit()
            return True

    except Exception as e:
        if job:
            mark_job_failed(job.id, job.attempts, str(e))

        logger.exception("Jobs failed, will retry! %s", str(e))
        return False


def main():
    """Poll the email queue, sleeping 2s when idle."""
    while True:
        job = run_next_job()

        if not job:
            time.sleep(AppLimits.worker_sleep_sec)


if __name__ == "__main__":
    main()

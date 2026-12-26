import logging
import time
from datetime import datetime, timezone, timedelta

from auth.tokens import create_token_for_verify_org
from email_service import email_heath_check, send_email
from jobs.models import EmailJob
from jobs.queue import dequeue, mark_job_failed
from postgres import SessionLocal

logging.basicConfig(level=logging.INFO)


def run_next_job() -> bool:
    """Claim and send one email job; exponential backoff on failure."""
    job = None

    try:
        with SessionLocal() as db:
            job = dequeue(db)

            if not job:
                return False

            token = create_token_for_verify_org(db, job.kind, job.subject_id)
            send_email(job.to_email, job.subject, job.body.replace("{token}", token))
            job.sent_at = datetime.now(timezone.utc)
            db.commit()
            return True

    except Exception as e:
        if job:
            mark_job_failed(job.id, job.attempts)

        logging.exception("Jobs failed, will retry! %s", str(e))
        return False


def main():
    """Poll the email queue, sleeping 2s when idle."""
    while True:
        job = run_next_job()

        if not job:
            time.sleep(2)


if __name__ == "__main__":
    main()

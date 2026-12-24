import logging, time
from datetime import datetime, timezone
from auth.tokens import create_token_for_verify_org
from email_service import send_email
from jobs.queue import dequeue
from postgres import SessionLocal

logging.basicConfig(level=logging.INFO)

while True:
    job = None
    try:
        with SessionLocal() as db:
            job = dequeue(db)

            if job:
                token = create_token_for_verify_org(db, job.kind, job.subject_id)
                send_email(job.to_email, job.subject, job.body.replace("{token}", token))
                job.sent_at = datetime.now(timezone.utc)
                db.commit()
    except Exception as e:
        logging.exception("Jobs failed, will retry! %s", str(e))
        job = None

    if job is None:
        time.sleep(2)

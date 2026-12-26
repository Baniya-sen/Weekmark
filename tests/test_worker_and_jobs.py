from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from auth.models import TokenVerification
from auth.tokens import get_token_hash, token_for_verify_org
from config import CacheSessionPrefix, get_configs
from jobs.models import EmailJob
from jobs.queue import dequeue, enqueue, mark_job_failed
from jobs.worker import run_next_job
from redis_client import cache


def test_worker_idle_returns_false(db):
    assert run_next_job() is False


def test_worker_processes_job_and_replaces_tokens_in_text_and_html(client, db, monkeypatch):
    sent = []

    def fake_send(to, subject, body, idempotency_key=None, html_body=None):
        sent.append((to, subject, body, idempotency_key, html_body))

    monkeypatch.setattr("jobs.worker.send_email", fake_send)

    res = client.post(
        get_configs().routes.api_create_org,
        json={"name": "WorkerCo", "registered_email": "boss@workerco.com"},
    )
    assert res.status_code == 201

    assert run_next_job() is True
    assert len(sent) == 1
    to, subject, body, idem_key, html_body = sent[0]
    assert to == "boss@workerco.com"
    assert "WorkerCo" in subject
    assert idem_key.startswith(f"{CacheSessionPrefix().idem}{CacheSessionPrefix().email}")
    assert "{token}" not in body
    assert html_body is not None and "{token}" not in html_body

    job = db.scalars(select(EmailJob)).one()
    assert job.sent_at is not None

    prefix = CacheSessionPrefix()
    assert cache.get(f"{prefix.idem}{prefix.email}{job.id}") is not None


def test_worker_idempotency_skips_duplicate_send_on_retry(db, monkeypatch):
    sent = []

    def fake_send(*args, **kwargs):
        sent.append(args)

    monkeypatch.setattr("jobs.worker.send_email", fake_send)

    enqueue(
        db,
        kind="invite_emp",
        subject_id=99,
        to_email="dup@test.com",
        subject="Invite",
        body="Code: {token}",
        html_body="<p>{token}</p>",
    )
    db.commit()
    job = db.scalars(select(EmailJob)).one()

    # Simulate email already sent on a previous attempt whose db.commit() failed
    prefix = CacheSessionPrefix()
    cache.set(f"{prefix.idem}{prefix.email}{job.id}", {"verification_email": "sent"}, ttl=3600)

    assert run_next_job() is True
    assert sent == []  # send_email was NOT called again
    db.expire_all()
    job = db.scalars(select(EmailJob)).one()
    assert job.sent_at is not None


def test_worker_exponential_backoff_dlq_and_last_error(db, monkeypatch):
    def failing_send(*args, **kwargs):
        raise RuntimeError("SMTP 550 mailbox unavailable: " + "x" * 600)

    monkeypatch.setattr("jobs.worker.send_email", failing_send)

    enqueue(
        db,
        kind="invite_emp",
        subject_id=77,
        to_email="fail@test.com",
        subject="Fail",
        body="Code: {token}",
    )
    db.commit()
    job_id = db.scalars(select(EmailJob.id)).one()

    # First failure: claimed_at cleared, next_retry_at set in future, last_error truncated to 500
    assert run_next_job() is False
    db.expire_all()
    job = db.get(EmailJob, job_id)
    assert job.attempts == 1
    assert job.claimed_at is None
    assert job.next_retry_at is not None and job.next_retry_at > datetime.now(UTC)
    assert job.failed_at is None
    assert job.last_error is not None and len(job.last_error) == 500

    # While in backoff, dequeue must skip it
    assert dequeue(db) is None

    # Simulate reaching attempt 5 -> dead-lettered (failed_at set, next_retry_at cleared, cooldown + unused token cleared)
    prefix = CacheSessionPrefix()
    cooldown_key = f"{prefix.cooldown}{prefix.code}invite_emp:77"
    cache.set(cooldown_key, {"sent": True}, ttl=6 * 60 * 60)
    token_for_verify_org(db, "invite_emp", 77)
    db.commit()

    job.attempts = 5
    job.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    mark_job_failed(job_id, 5, "Final SMTP error")

    db.expire_all()
    job = db.get(EmailJob, job_id)
    assert job.failed_at is not None
    assert job.next_retry_at is None
    assert job.claimed_at is None
    assert job.last_error == "Final SMTP error"
    assert cache.get(cooldown_key) is None
    assert db.scalars(
        select(TokenVerification).where(
            TokenVerification.purpose == "invite_emp",
            TokenVerification.subject_id == 77,
        )
    ).one_or_none() is None
    assert dequeue(db) is None


def test_visibility_timeout_reclaims_stale_claimed_job(db):
    enqueue(
        db,
        kind="invite_emp",
        subject_id=55,
        to_email="stale@test.com",
        subject="Stale",
        body="Code: {token}",
    )
    db.commit()

    job = dequeue(db)
    assert job is not None
    assert dequeue(db) is None  # currently claimed

    # Simulate worker crash > 5 minutes ago
    job.claimed_at = datetime.now(UTC) - timedelta(minutes=6)
    db.commit()

    reclaimed = dequeue(db)
    assert reclaimed is not None
    assert reclaimed.id == job.id
    assert reclaimed.attempts == 2


def test_minting_new_token_invalidates_prior_unused_only(db):
    t1 = token_for_verify_org(db, "invite_emp", 101)
    db.commit()

    # Minting again for same (purpose, subject_id) deletes unused t1
    t2 = token_for_verify_org(db, "invite_emp", 101)
    db.commit()

    assert db.scalars(
        select(TokenVerification).where(TokenVerification.token_hash == get_token_hash(t1))
    ).one_or_none() is None
    assert db.scalars(
        select(TokenVerification).where(TokenVerification.token_hash == get_token_hash(t2))
    ).one_or_none() is not None

    # Mark t2 as used; minting t3 should preserve used t2 for audit
    row2 = db.scalars(
        select(TokenVerification).where(TokenVerification.token_hash == get_token_hash(t2))
    ).one()
    row2.used_at = datetime.now(UTC)
    db.commit()

    t3 = token_for_verify_org(db, "invite_emp", 101)
    db.commit()
    assert db.scalars(
        select(TokenVerification).where(TokenVerification.token_hash == get_token_hash(t2))
    ).one_or_none() is not None
    assert db.scalars(
        select(TokenVerification).where(TokenVerification.token_hash == get_token_hash(t3))
    ).one_or_none() is not None

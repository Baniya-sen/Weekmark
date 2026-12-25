import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects.sqlite import base as sqlite_base

# Make SQLite return UTC-aware datetimes to match PostgreSQL DateTime(timezone=True)
_orig_dt_result_processor = sqlite_base.DATETIME.result_processor


def _utc_result_processor(self, dialect, coltype):
    proc = _orig_dt_result_processor(self, dialect, coltype)
    if proc is None:
        return None

    def process(value):
        dt = proc(value)
        if dt is not None and dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt

    return process


sqlite_base.DATETIME.result_processor = _utc_result_processor

# Configure isolated SQLite test DB before importing app/postgres
TEST_DB_PATH = os.path.abspath("test_trackr.db")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["APP_ENV"] = "development"

from app import app  # noqa: E402
from auth.tokens import create_token_for_verify_org  # noqa: E402
from jobs.queue import dequeue  # noqa: E402
from postgres import Base, SessionLocal, engine  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_db_file():
    yield
    engine.dispose()
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    with TestClient(app, follow_redirects=False) as c:
        yield c


def process_next_email_job(db) -> str | None:
    """Simulate jobs/worker.py processing one queued email job and return the raw token."""
    job = dequeue(db)
    if not job:
        return None
    token = create_token_for_verify_org(db, job.kind, job.subject_id)
    job.sent_at = datetime.now(timezone.utc)
    db.commit()
    return token

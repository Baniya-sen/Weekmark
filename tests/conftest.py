import os
from datetime import UTC, datetime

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
            return dt.replace(tzinfo=UTC)
        return dt

    return process


sqlite_base.DATETIME.result_processor = _utc_result_processor

# Configure isolated SQLite test DB before importing app/postgres
TEST_DB_PATH = os.path.abspath("test_trackr.db")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["REDIS_DATABASE"] = "redis://localhost:6379/0"
os.environ["APP_ENV"] = "development"

from app import app
from auth.tokens import token_for_verify_org
from jobs.queue import dequeue
from postgres import Base, SessionLocal, engine
from redis_client import cache


class FakeRedis:
    """In-memory Redis double so tests run fast and deterministically without a live Redis server."""

    def __init__(self):
        self.kv: dict[str, str] = {}
        self.sets: dict[str, set[str]] = {}
        self.ttls: dict[str, int] = {}

    def get(self, key: str):
        return self.kv.get(key)

    def mget(self, keys):
        return [self.kv.get(k) for k in keys]

    def set(self, key: str, value: str, ex: int | None = None, nx: bool = False):
        if nx and key in self.kv:
            return None
        self.kv[key] = value
        if ex is not None:
            self.ttls[key] = ex
        return True

    def delete(self, *keys: str):
        for k in keys:
            self.kv.pop(k, None)
            self.sets.pop(k, None)
            self.ttls.pop(k, None)

    def smembers(self, key: str):
        return set(self.sets.get(key, set()))

    def sadd(self, key: str, *values: str):
        self.sets.setdefault(key, set()).update(values)

    def srem(self, key: str, *values: str):
        if key in self.sets:
            self.sets[key].difference_update(values)

    def expire(self, key: str, ttl: int):
        self.ttls[key] = ttl

    def incr(self, key: str) -> int:
        val = int(self.kv.get(key, 0)) + 1
        self.kv[key] = str(val)
        return val

    def pipeline(self):
        parent = self

        class _FakePipe:
            def __init__(self):
                self._ops = []

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def set(self, key: str, value: str, ex: int | None = None, nx: bool = False):
                self._ops.append(lambda: parent.set(key, value, ex=ex, nx=nx))
                return self

            def sadd(self, key: str, *values: str):
                self._ops.append(lambda: parent.sadd(key, *values))
                return self

            def expire(self, key: str, ttl: int, nx: bool = False):
                self._ops.append(lambda: parent.expire(key, ttl))
                return self

            def incr(self, key: str):
                self._ops.append(lambda: parent.incr(key))
                return self

            def delete(self, *keys: str):
                self._ops.append(lambda: parent.delete(*keys))
                return self

            def srem(self, key: str, *values: str):
                self._ops.append(lambda: parent.srem(key, *values))
                return self

            def execute(self):
                return [op() for op in self._ops]

        return _FakePipe()


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    fake = FakeRedis()
    cache._r = fake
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
    token = token_for_verify_org(db, job.kind, job.subject_id)
    job.sent_at = datetime.now(UTC)
    db.commit()
    return token

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import get_configs

configs = get_configs()

DATABASE_URL = configs.database_url
engine = create_engine(url=DATABASE_URL, pool_pre_ping=True, pool_recycle=1800)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def create_all_tables() -> None:
    # Import to register these tables
    from auth import models as auth_models  # noqa: F401
    from employees import models as employee_models  # noqa: F401
    from jobs import models as job_models  # noqa: F401
    from organizations import models as org_models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


SessionDep = Annotated[Session, Depends(get_db)]

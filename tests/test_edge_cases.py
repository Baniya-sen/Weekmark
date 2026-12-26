from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from auth.models import TokenVerification, UserSession
from auth.tokens import get_token_hash
from config import get_configs
from employees.models import Employees
from jobs.models import EmailJob
from organizations.models import Organizations
from redis_client import cache
from tests.conftest import process_next_email_job

routes = get_configs().routes


def test_expired_unverified_org_is_replaced_on_re_register(client, db):
    r1 = client.post(
        routes.api_create_org,
        json={"name": "Old Org", "registered_email": "  OLD@RetryOrg.com  "},
    )
    assert r1.status_code == 201
    assert r1.json()["domain"] == "retryorg.com"
    assert r1.json()["registered_email"] == "old@retryorg.com"

    # Age org past 24 hours
    org = db.scalars(select(Organizations).where(Organizations.domain == "retryorg.com")).one()
    org.created_at = datetime.now(UTC) - timedelta(hours=25)
    db.commit()

    r2 = client.post(
        routes.api_create_org,
        json={"name": "New Org", "registered_email": "new@retryorg.com"},
    )
    assert r2.status_code == 201
    assert r2.json()["name"] == "New Org"

    emps = db.scalars(select(Employees)).all()
    assert len(emps) == 1
    assert emps[0].email == "new@retryorg.com"


def test_email_html_escapes_org_name_and_uses_app_base_url(client, db, monkeypatch):
    monkeypatch.setattr(get_configs(), "app_base_url", "https://app.weekmark.io/")

    res = client.post(
        routes.api_create_org,
        json={"name": "<script>alert(1)</script>", "registered_email": "sec@xss.com"},
    )
    assert res.status_code == 201

    job = db.scalars(select(EmailJob)).one()
    assert "https://app.weekmark.io" in job.body
    assert "127.0.0.1:8000" not in job.body
    assert "<script>" not in job.html_body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in job.html_body


def test_set_password_page_gate_and_deleted_or_expired_sessions(client, db):
    # Without token or code_sent cookie -> redirects to first-sign-in
    r_no_gate = client.get(routes.page_set_password)
    assert r_no_gate.status_code == 303
    assert r_no_gate.headers["location"] == routes.page_first_sign_in

    # With token query param -> serves HTML
    r_with_token = client.get(f"{routes.page_set_password}?token={'a' * 43}")
    assert r_with_token.status_code == 200

    # Register, activate, login
    client.post(routes.api_create_org, json={"name": "GateCo", "registered_email": "g@gateco.com"})
    token = process_next_email_job(db)
    assert client.post(routes.api_set_password, json={"token": token, "password": "gatepassword123"}).status_code == 200
    login_res = client.post(routes.api_login, json={"email": "g@gateco.com", "password": "gatepassword123"})
    assert login_res.status_code == 200
    raw_session = login_res.cookies.get("user_session")

    # Deleted employee rejected on Postgres fallback (cache miss)
    emp = db.scalars(select(Employees).where(Employees.email == "g@gateco.com")).one()
    emp.status = "deleted"
    db.commit()
    cache._r.kv.clear()
    assert client.get(routes.api_me).status_code == 401
    assert client.get(routes.page_home).status_code == 303

    # Reactivate employee, but expire session in DB -> rejected
    emp.status = "active"
    sess = db.scalars(
        select(UserSession).where(UserSession.token_hash == get_token_hash(raw_session))
    ).one()
    sess.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    assert client.get(routes.api_me).status_code == 401


def test_expired_invite_and_db_resend_cooldown_fallback(client, db):
    client.post(routes.api_create_org, json={"name": "CoolCo", "registered_email": "a@coolco.com"})
    t = process_next_email_job(db)
    assert client.post(routes.api_set_password, json={"token": t, "password": "coolpassword123"}).status_code == 200
    org = db.scalars(select(Organizations).where(Organizations.domain == "coolco.com")).one()

    # Expired invite should not enqueue anything
    expired_emp = Employees(
        org_id=org.org_id,
        email="expired@coolco.com",
        name="Expired",
        role="employee",
        status="invited",
        invite_expires_at=datetime.now(UTC) - timedelta(hours=1),
    )
    active_emp = Employees(
        org_id=org.org_id,
        email="active@coolco.com",
        name="Active",
        role="employee",
        status="active",
        pass_hash="already-set",
    )
    valid_emp = Employees(
        org_id=org.org_id,
        email="valid@coolco.com",
        name="Valid",
        role="employee",
        status="invited",
    )
    db.add_all([expired_emp, active_emp, valid_emp])
    db.commit()

    assert client.post(routes.api_request_code, json={"email": "expired@coolco.com"}).status_code == 200
    assert process_next_email_job(db) is None

    assert client.post(routes.api_request_code, json={"email": "active@coolco.com"}).status_code == 200
    assert process_next_email_job(db) is None

    # Valid invite sends once, then even if Redis is wiped, Postgres 6h fallback blocks second send
    assert client.post(routes.api_request_code, json={"email": "valid@coolco.com"}).status_code == 200
    assert process_next_email_job(db) is not None

    cache._r.kv.clear()
    assert client.post(routes.api_request_code, json={"email": "valid@coolco.com"}).status_code == 200
    assert process_next_email_job(db) is None

    # Token count in DB for valid_emp should still be 1
    rows = db.scalars(
        select(TokenVerification).where(
            TokenVerification.purpose == "invite_emp",
            TokenVerification.subject_id == valid_emp.emp_id,
        )
    ).all()
    assert len(rows) == 1

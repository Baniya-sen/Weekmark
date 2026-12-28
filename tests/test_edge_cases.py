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

    assert client.post(routes.api_login, json={"email": "a@coolco.com", "password": "coolpassword123"}).status_code == 200

    # Expired invite CAN be resent by admin -> 200
    assert client.post(routes.api_request_code, json={"email": "expired@coolco.com"}).status_code == 200
    assert process_next_email_job(db) is not None

    # Active employee cannot be resent -> 400
    assert client.post(routes.api_request_code, json={"email": "active@coolco.com"}).status_code == 400
    assert process_next_email_job(db) is None

    # Valid invite sends once, then even if Redis is wiped, Postgres 6h fallback blocks second send -> 429
    assert client.post(routes.api_request_code, json={"email": "valid@coolco.com"}).status_code == 200
    assert process_next_email_job(db) is not None

    cache._r.kv.clear()
    assert client.post(routes.api_request_code, json={"email": "valid@coolco.com"}).status_code == 429
    assert process_next_email_job(db) is None

    # Token count in DB for valid_emp should still be 1
    rows = db.scalars(
        select(TokenVerification).where(
            TokenVerification.purpose == "invite_emp",
            TokenVerification.subject_id == valid_emp.emp_id,
        )
    ).all()
    assert len(rows) == 1


def test_admin_resend_guards_deleted_non_admin_and_whitespace(client, db):
    client.post(routes.api_create_org, json={"name": "EdgeCo", "registered_email": "admin@edgeco.com"})
    t = process_next_email_job(db)
    assert client.post(routes.api_set_password, json={"token": t, "password": "edgepassword123"}).status_code == 200
    org = db.scalars(select(Organizations).where(Organizations.domain == "edgeco.com")).one()

    deleted_emp = Employees(
        org_id=org.org_id,
        email="del@edgeco.com",
        name="Deleted",
        role="employee",
        status="deleted",
    )
    mgr_emp = Employees(
        org_id=org.org_id,
        email="mgr@edgeco.com",
        name="Manager",
        role="manager",
        status="invited",
    )
    inv_emp = Employees(
        org_id=org.org_id,
        email="inv@edgeco.com",
        name="Invited",
        role="employee",
        status="invited",
    )
    db.add_all([deleted_emp, mgr_emp, inv_emp])
    db.commit()

    # Admin login
    assert client.post(routes.api_login, json={"email": "admin@edgeco.com", "password": "edgepassword123"}).status_code == 200

    # Deleted employee cannot be resent -> 400
    assert client.post(routes.api_request_code, json={"email": "del@edgeco.com"}).status_code == 400
    assert process_next_email_job(db) is None

    # Whitespace + uppercase email normalizes cleanly -> 200, then full first-sign-in flow works
    assert client.post(routes.api_request_code, json={"email": "  INV@EDGECO.COM  "}).status_code == 200
    inv_token = process_next_email_job(db)
    assert inv_token is not None

    # Activate manager so we can test non-admin 403 on request-code
    assert client.post(routes.api_request_code, json={"email": "mgr@edgeco.com"}).status_code == 200
    mgr_token = process_next_email_job(db)
    client.post(routes.api_logout)

    # First-sign-in flow for invited employee: verify-code -> set-password -> login
    assert client.post(routes.api_verify_code, json={"token": inv_token}).status_code == 200
    assert client.post(routes.api_set_password, json={"token": inv_token, "password": "invpassword123"}).status_code == 200
    assert client.post(routes.api_login, json={"email": "inv@edgeco.com", "password": "invpassword123"}).status_code == 200
    assert client.post(routes.api_request_code, json={"email": "mgr@edgeco.com"}).status_code == 403
    client.post(routes.api_logout)

    # Manager also gets 403 on admin-only resend
    assert client.post(routes.api_set_password, json={"token": mgr_token, "password": "mgrpassword123"}).status_code == 200
    assert client.post(routes.api_login, json={"email": "mgr@edgeco.com", "password": "mgrpassword123"}).status_code == 200
    assert client.post(routes.api_request_code, json={"email": "del@edgeco.com"}).status_code == 403


def test_redis_atomic_pipeline_session_and_set_helpers():
    cache.add_to_set("test:set", "tok1", ttl=60)
    assert "tok1" in cache.get_set("test:set")

    cache._r.kv["rl:email:u@x.com"] = "3"
    cache.set_key_with_set_in_pipe(
        key="session:abc",
        value={"emp_id": 1, "role": "admin"},
        ttl=120,
        set_key="user_sessions:1",
        set_value="abc",
        delete_key="rl:email:u@x.com",
    )
    assert cache.get("session:abc") == {"emp_id": 1, "role": "admin"}
    assert "abc" in cache.get_set("user_sessions:1")
    assert cache.get_count("rl:email:u@x.com") == 0

    cache.set_key_with_set_in_pipe(
        key="session:def",
        value={"emp_id": 1, "role": "admin"},
        ttl=120,
        set_key="user_sessions:1",
        set_value="def",
    )
    assert cache.get("session:def") == {"emp_id": 1, "role": "admin"}
    assert {"abc", "def"}.issubset(cache.get_set("user_sessions:1"))


def test_get_organization_auth_scoping_and_missing_org_404(client, db):
    # Unauthenticated -> 401
    assert client.get(routes.api_get_org).status_code == 401

    # Create two orgs
    client.post(
        routes.api_create_org,
        json={"name": "Alpha Org", "registered_email": "admin@alpha.com", "industry": "SaaS"},
    )
    tok_a = process_next_email_job(db)
    assert client.post(routes.api_set_password, json={"token": tok_a, "password": "alphapassword123"}).status_code == 200

    client.post(
        routes.api_create_org,
        json={"name": "Beta Org", "registered_email": "admin@beta.com", "industry": "FinTech"},
    )
    tok_b = process_next_email_job(db)
    assert client.post(routes.api_set_password, json={"token": tok_b, "password": "betapassword123"}).status_code == 200

    org_a = db.scalars(select(Organizations).where(Organizations.domain == "alpha.com")).one()

    # Non-admin employee -> 403
    emp = Employees(
        org_id=org_a.org_id,
        email="user@alpha.com",
        name="Alpha User",
        role="employee",
        status="invited",
    )
    db.add(emp)
    db.commit()

    assert client.post(routes.api_login, json={"email": "admin@alpha.com", "password": "alphapassword123"}).status_code == 200
    assert client.post(routes.api_request_code, json={"email": "user@alpha.com"}).status_code == 200
    emp_tok = process_next_email_job(db)

    # Admin gets their own org only
    res = client.get(routes.api_get_org)
    assert res.status_code == 200
    assert res.json() == {
        "registered_email": "admin@alpha.com",
        "domain": "alpha.com",
        "name": "Alpha Org",
        "industry": "SaaS",
    }

    # Log in as employee -> 403
    client.post(routes.api_logout)
    assert client.post(routes.api_set_password, json={"token": emp_tok, "password": "userpassword123"}).status_code == 200
    assert client.post(routes.api_login, json={"email": "user@alpha.com", "password": "userpassword123"}).status_code == 200
    assert client.get(routes.api_get_org).status_code == 403
    client.post(routes.api_logout)

    # Stale cached admin session whose org row was deleted -> 404 (not 500)
    assert client.post(routes.api_login, json={"email": "admin@beta.com", "password": "betapassword123"}).status_code == 200
    org_b = db.scalars(select(Organizations).where(Organizations.domain == "beta.com")).one()
    db.delete(org_b)
    db.commit()
    assert client.get(routes.api_get_org).status_code == 404

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from auth.models import TokenVerification, UserSession
from auth.tokens import get_token_hash
from config import get_configs
from employees.models import Employees
from organizations.models import Organizations
from tests.conftest import process_next_email_job

routes = get_configs().routes


def _register_and_activate_admin(client, db, email="admin@acme.com", name="Acme", password="strongpassword123"):
    res = client.post(
        routes.api_create_org,
        json={"name": name, "registered_email": email, "industry": "IT"},
    )
    assert res.status_code == 201, res.text
    token = process_next_email_job(db)
    assert token and len(token) == 43

    verify_res = client.post(routes.api_verify_code, json={"token": token})
    assert verify_res.status_code == 200, verify_res.text

    set_res = client.post(
        routes.api_set_password,
        json={"token": token, "password": password},
    )
    assert set_res.status_code == 200, set_res.text
    return token


def test_app_config_and_404_handling(client):
    cfg = client.get("/app-config")
    assert cfg.status_code == 200
    data = cfg.json()
    assert data["page_home"] == routes.page_home
    assert data["api_login"] == routes.api_login

    # API 404 -> JSON
    api_404 = client.get("/does-not-exist", headers={"Accept": "application/json"})
    assert api_404.status_code == 404
    assert api_404.json()["detail"] == "Not Found"

    # Browser 404 -> HTML
    html_404 = client.get("/does-not-exist", headers={"Accept": "text/html"})
    assert html_404.status_code == 404
    assert "text/html" in html_404.headers["content-type"]


def test_organization_validation_and_duplicate_rules(client, db):
    # Public domain rejected
    pub = client.post(
        routes.api_create_org,
        json={"name": "Personal", "registered_email": "bob@yahoo.com"},
    )
    assert pub.status_code == 400

    # Valid org created
    ok = client.post(
        routes.api_create_org,
        json={"name": "Beta Corp", "registered_email": "ceo@beta.com"},
    )
    assert ok.status_code == 201
    assert "code_sent" in ok.cookies

    # Duplicate while unverified (<24h) -> VerificationPending
    dup_pending = client.post(
        routes.api_create_org,
        json={"name": "Beta Corp", "registered_email": "other@beta.com"},
    )
    assert dup_pending.status_code == 409
    assert "verify" in dup_pending.json()["detail"].lower()

    # Complete verification + password
    token = process_next_email_job(db)
    assert client.post(routes.api_set_password, json={"token": token, "password": "password123"}).status_code == 200

    # Duplicate after verified -> DomainTaken
    dup_taken = client.post(
        routes.api_create_org,
        json={"name": "Beta Corp", "registered_email": "other@beta.com"},
    )
    assert dup_taken.status_code == 409
    assert "already registered" in dup_taken.json()["detail"].lower()


def test_token_replay_and_expiry_blocked(client, db):
    token = _register_and_activate_admin(client, db, email="owner@replay.com", name="Replay Inc")

    # Replay same token on verify-code and set-password must fail
    assert client.post(routes.api_verify_code, json={"token": token}).status_code == 400
    assert client.post(
        routes.api_set_password,
        json={"token": token, "password": "anotherpassword123"},
    ).status_code == 400

    # Expired token must fail
    org = db.scalars(select(Organizations).where(Organizations.domain == "exp.com")).one_or_none()
    assert org is None
    client.post(routes.api_create_org, json={"name": "Exp", "registered_email": "a@exp.com"})
    exp_token = process_next_email_job(db)
    row = db.scalars(
        select(TokenVerification).where(TokenVerification.token_hash == get_token_hash(exp_token))
    ).one()
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()

    assert client.post(routes.api_verify_code, json={"token": exp_token}).status_code == 400
    assert client.post(
        routes.api_set_password,
        json={"token": exp_token, "password": "password123"},
    ).status_code == 400


def test_request_code_rate_limit_and_no_enumeration(client, db):
    _register_and_activate_admin(client, db, email="admin@rateco.com", name="Rate Co")
    _register_and_activate_admin(client, db, email="admin@otherco.com", name="Other Co")
    org = db.scalars(select(Organizations).where(Organizations.domain == "rateco.com")).one()
    other_org = db.scalars(select(Organizations).where(Organizations.domain == "otherco.com")).one()

    emp = Employees(
        org_id=org.org_id,
        email="r@rateco.com",
        name="Rate User",
        role="employee",
        status="invited",
    )
    other_emp = Employees(
        org_id=other_org.org_id,
        email="o@otherco.com",
        name="Other User",
        role="employee",
        status="invited",
    )
    db.add_all([emp, other_emp])
    db.commit()

    # Unauthenticated request-code is blocked -> 401
    assert client.post(routes.api_request_code, json={"email": "r@rateco.com"}).status_code == 401

    assert client.post(routes.api_login, json={"email": "admin@rateco.com", "password": "strongpassword123"}).status_code == 200

    # First admin resend enqueues a job
    r1 = client.post(routes.api_request_code, json={"email": "r@rateco.com"})
    assert r1.status_code == 200
    assert process_next_email_job(db) is not None

    # Within cooldown, a second resend returns 429 and enqueues nothing
    r2 = client.post(routes.api_request_code, json={"email": "r@rateco.com"})
    assert r2.status_code == 429
    assert process_next_email_job(db) is None

    # Unknown email or cross-org employee -> 404
    assert client.post(routes.api_request_code, json={"email": "nobody@unknown.com"}).status_code == 404
    assert client.post(routes.api_request_code, json={"email": "o@otherco.com"}).status_code == 404
    assert process_next_email_job(db) is None


def test_invite_employee_flow_preserves_role(client, db):
    _register_and_activate_admin(client, db, email="admin@team.com", name="TeamCo")
    org = db.scalars(select(Organizations).where(Organizations.domain == "team.com")).one()

    emp = Employees(
        org_id=org.org_id,
        email="dev@team.com",
        name="Dev User",
        role="employee",
        status="invited",
    )
    db.add(emp)
    db.commit()

    assert client.post(routes.api_login, json={"email": "admin@team.com", "password": "strongpassword123"}).status_code == 200
    assert client.post(routes.api_request_code, json={"email": "dev@team.com"}).status_code == 200
    emp_token = process_next_email_job(db)
    assert emp_token is not None

    assert client.post(
        routes.api_set_password,
        json={"token": emp_token, "password": "devpassword123"},
    ).status_code == 200

    db.refresh(emp)
    assert emp.status == "active"
    assert emp.role == "employee"
    assert emp.pass_hash is not None


def test_full_login_me_page_guards_and_logout(client, db):
    _register_and_activate_admin(
        client,
        db,
        email="lolu@molu.com",
        name="lolu",
        password="mypassword123",
    )

    # Unauthenticated checks
    assert client.get(routes.page_home).status_code == 303
    assert client.get(routes.api_me).status_code == 401
    assert client.get(routes.page_signin).status_code == 200

    # Wrong password rejected
    bad_login = client.post(
        routes.api_login,
        json={"email": "lolu@molu.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 400

    # Valid login sets HttpOnly session cookie
    login_res = client.post(
        routes.api_login,
        json={"email": "lolu@molu.com", "password": "mypassword123"},
    )
    assert login_res.status_code == 200
    assert "user_session" in login_res.cookies

    # Authenticated /me and page guards
    me_res = client.get(routes.api_me)
    assert me_res.status_code == 200
    assert me_res.json() == {"email": "lolu@molu.com", "name": "lolu", "role": "admin"}

    assert client.get(routes.page_home).status_code == 200
    assert client.get(routes.page_signin).status_code == 303

    # Logout deletes session from DB and blocks /me
    logout_res = client.post(routes.api_logout)
    assert logout_res.status_code == 200
    assert db.scalars(select(UserSession)).all() == []
    assert client.get(routes.api_me).status_code == 401
    assert client.get(routes.page_home).status_code == 303


def test_tampered_session_cookie_rejected_and_cleared(client):
    client.cookies.set("user_session", "forged-token-not-in-database")
    me_res = client.get(routes.api_me)
    assert me_res.status_code == 401
    assert client.get(routes.page_home).status_code == 303


def test_automated_bot_abuse_simulation(client, db):
    _register_and_activate_admin(client, db, email="target@shield.com", name="ShieldCo", password="realpassword123")

    # Bot brute-forcing 20 random/short tokens against verify-code and set-password
    for i in range(20):
        fake_token = f"{i:043d}"
        r1 = client.post(routes.api_verify_code, json={"token": fake_token})
        r2 = client.post(routes.api_set_password, json={"token": fake_token, "password": "hacked12345"})
        assert r1.status_code in (400, 422)
        assert r2.status_code in (400, 422)

    # Bot brute-forcing 10 wrong passwords against login (first 5 -> 400, 6th+ -> 429)
    for i in range(10):
        r = client.post(
            routes.api_login,
            json={"email": "target@shield.com", "password": f"guesspassword{i}"},
        )
        assert r.status_code == (400 if i < 5 else 429)

    # Case variation should not bypass the email rate limit
    upper_r = client.post(
        routes.api_login,
        json={"email": "TARGET@SHIELD.COM", "password": "realpassword123"},
    )
    assert upper_r.status_code == 429

    # No sessions should exist from failed attempts
    assert db.scalars(select(UserSession)).all() == []


def test_redis_cache_hit_backfill_logout_and_fail_open(client, db):
    import redis

    from config import CacheSessionPrefix
    from redis_client import cache

    prefix = CacheSessionPrefix()
    _register_and_activate_admin(client, db, email="cache@weekmark.com", name="Cache User", password="cachepassword123")

    login_res = client.post(
        routes.api_login,
        json={"email": "cache@weekmark.com", "password": "cachepassword123"},
    )
    assert login_res.status_code == 200
    raw_token = login_res.cookies.get("user_session")
    token_hash = get_token_hash(raw_token)
    emp = db.scalars(select(Employees).where(Employees.email == "cache@weekmark.com")).one()

    # 1. Login populated both session key and user_sessions set
    s_key = f"{prefix.s_prefix}{token_hash}"
    u_key = f"{prefix.u_prefix}{emp.emp_id}"
    assert cache.get(s_key)["email"] == "cache@weekmark.com"
    assert token_hash in cache.get_set(u_key)

    # 2. Cache hit serves /me without leaking internal IDs
    me_hit = client.get(routes.api_me)
    assert me_hit.status_code == 200
    assert "emp_id" not in me_hit.json()
    assert "org_id" not in me_hit.json()

    # 3. Cache miss falls back to Postgres and backfills Redis
    cache.delete(s_key, u_key)
    assert cache.get(s_key) is None
    assert client.get(routes.api_me).status_code == 200
    assert cache.get(s_key)["email"] == "cache@weekmark.com"
    assert token_hash in cache.get_set(u_key)

    # 4. Logout removes session key and removes token_hash from user_sessions set
    assert client.post(routes.api_logout).status_code == 200
    assert cache.get(s_key) is None
    assert token_hash not in cache.get_set(u_key)

    # 5. Fail-open: even if Redis raises RedisError, login /me /logout still work via Postgres
    class BrokenRedis:
        def get(self, *a, **kw): raise redis.RedisError("down")
        def mget(self, *a, **kw): raise redis.RedisError("down")
        def set(self, *a, **kw): raise redis.RedisError("down")
        def delete(self, *a, **kw): raise redis.RedisError("down")
        def smembers(self, *a, **kw): raise redis.RedisError("down")
        def sadd(self, *a, **kw): raise redis.RedisError("down")
        def srem(self, *a, **kw): raise redis.RedisError("down")
        def expire(self, *a, **kw): raise redis.RedisError("down")
        def incr(self, *a, **kw): raise redis.RedisError("down")
        def pipeline(self, *a, **kw): raise redis.RedisError("down")

    cache._r = BrokenRedis()
    assert client.post(routes.api_login, json={"email": "cache@weekmark.com", "password": "cachepassword123"}).status_code == 200
    assert client.get(routes.api_me).status_code == 200
    assert client.post(routes.api_logout).status_code == 200


def test_double_click_request_code_only_enqueues_once(client, db):
    from concurrent.futures import ThreadPoolExecutor

    from jobs.models import EmailJob

    _register_and_activate_admin(client, db, email="admin@dbl.com", name="DoubleClick")
    org = db.scalars(select(Organizations).where(Organizations.domain == "dbl.com")).one()

    emp = Employees(
        org_id=org.org_id,
        email="user@dbl.com",
        name="Double User",
        role="employee",
        status="invited",
    )
    db.add(emp)
    db.commit()

    assert client.post(routes.api_login, json={"email": "admin@dbl.com", "password": "strongpassword123"}).status_code == 200

    def hit_request_code():
        return client.post(routes.api_request_code, json={"email": "user@dbl.com"}).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(lambda _: hit_request_code(), range(5)))

    assert statuses.count(200) == 1
    assert statuses.count(429) == 4
    jobs = db.scalars(select(EmailJob).where(EmailJob.to_email == "user@dbl.com")).all()
    assert len(jobs) == 1

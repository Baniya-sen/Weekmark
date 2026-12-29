from datetime import date

from sqlalchemy import select

from config import CacheSessionPrefix, get_configs
from employees.models import Employees
from organizations.models import Organizations
from redis_client import cache
from tests.conftest import process_next_email_job

routes = get_configs().routes


def _create_org_and_users(client, db, domain="edit.com"):
    admin_email = f"admin@{domain}"
    assert (
        client.post(
            routes.api_create_org,
            json={"name": f"Org {domain}", "registered_email": admin_email},
        ).status_code
        == 201
    )
    tok = process_next_email_job(db)
    assert (
        client.post(
            routes.api_set_password,
            json={"token": tok, "password": "adminpassword123"},
        ).status_code
        == 200
    )
    org = db.scalars(select(Organizations).where(Organizations.domain == domain)).one()
    admin = db.scalars(
        select(Employees).where(Employees.email == admin_email)
    ).one()

    emp = Employees(
        org_id=org.org_id,
        email=f"emp@{domain}",
        name="Worker One",
        role="employee",
        status="invited",
        phone_number="+919876543210",
        gender="Male",
        dob=date(1996, 3, 10),
    )
    mgr = Employees(
        org_id=org.org_id,
        email=f"mgr@{domain}",
        name="Manager One",
        role="manager",
        status="invited",
        phone_number="+919876543211",
        gender="Female",
    )
    db.add_all([emp, mgr])
    db.commit()

    assert (
        client.post(
            routes.api_login,
            json={"email": admin_email, "password": "adminpassword123"},
        ).status_code
        == 200
    )
    for u in (emp, mgr):
        assert (
            client.post(routes.api_request_code, json={"email": u.email}).status_code
            == 200
        )
        utok = process_next_email_job(db)
        assert (
            client.post(
                routes.api_set_password,
                json={"token": utok, "password": "userpassword123"},
            ).status_code
            == 200
        )
    client.post(routes.api_logout)
    return org, admin, mgr, emp


def _emp_url(emp_id: int) -> str:
    return routes.api_update_employee.replace("{emp_id}", str(emp_id))


def test_admin_update_employee_auth_and_role_guards(client, db):
    _, admin, mgr, emp = _create_org_and_users(client, db, domain="authguard.com")

    # Unauthenticated -> 401
    assert client.patch(_emp_url(emp.emp_id), json={"name": "Nope"}).status_code == 401

    # Regular employee -> 403
    assert (
        client.post(
            routes.api_login, json={"email": emp.email, "password": "userpassword123"}
        ).status_code
        == 200
    )
    assert client.patch(_emp_url(emp.emp_id), json={"name": "Nope"}).status_code == 403
    client.post(routes.api_logout)

    # Manager -> 403
    assert (
        client.post(
            routes.api_login, json={"email": mgr.email, "password": "userpassword123"}
        ).status_code
        == 200
    )
    assert client.patch(_emp_url(emp.emp_id), json={"name": "Nope"}).status_code == 403


def test_admin_update_employee_happy_path_self_edit_and_partial_patch(client, db):
    _, admin, mgr, emp = _create_org_and_users(client, db, domain="happy.com")

    assert (
        client.post(
            routes.api_login,
            json={"email": admin.email, "password": "adminpassword123"},
        ).status_code
        == 200
    )

    # Admin edits another employee's admin-managed fields
    res = client.patch(
        _emp_url(emp.emp_id),
        json={
            "name": "  Worker Renamed  ",
            "phone_number": "+919999988888",
            "gender": "Any Others",
            "dob": "1995-07-20",
            "manager_id": mgr.emp_id,
            "label": "RM",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["name"] == "Worker Renamed"
    assert body["phone_number"] == "+919999988888"
    assert body["gender"] == "Any Others"
    assert body["dob"] == "1995-07-20"
    assert body["manager_id"] == mgr.emp_id
    assert body["label"] == "RM"

    # Partial PATCH preserves omitted fields
    res2 = client.patch(_emp_url(emp.emp_id), json={"label": "Lead"})
    assert res2.status_code == 200
    assert res2.json()["label"] == "Lead"
    assert res2.json()["name"] == "Worker Renamed"
    assert res2.json()["phone_number"] == "+919999988888"

    # Admin edits their OWN phone_number, gender, and dob
    self_res = client.patch(
        _emp_url(admin.emp_id),
        json={
            "phone_number": "+918888877777",
            "gender": "Female",
            "dob": "1990-01-01",
        },
    )
    assert self_res.status_code == 200, self_res.text
    assert self_res.json()["phone_number"] == "+918888877777"
    assert self_res.json()["gender"] == "Female"
    assert self_res.json()["dob"] == "1990-01-01"


def test_admin_update_employee_edge_cases_and_cross_org(client, db):
    org_a, admin_a, mgr_a, emp_a = _create_org_and_users(client, db, domain="orga.com")
    _, admin_b, _, emp_b = _create_org_and_users(client, db, domain="orgb.com")

    assert (
        client.post(
            routes.api_login,
            json={"email": admin_a.email, "password": "adminpassword123"},
        ).status_code
        == 200
    )

    # Empty body -> 400
    assert client.patch(_emp_url(emp_a.emp_id), json={}).status_code == 400

    # Explicit null for non-nullable name / role -> 400
    assert client.patch(_emp_url(emp_a.emp_id), json={"name": None}).status_code == 400
    assert client.patch(_emp_url(emp_a.emp_id), json={"role": None}).status_code == 400

    # Cross-org employee & missing employee -> 404
    assert (
        client.patch(_emp_url(emp_b.emp_id), json={"label": "Hacked"}).status_code
        == 404
    )
    assert client.patch(_emp_url(999999), json={"label": "Missing"}).status_code == 404

    # Invalid managers -> 400 (self, regular employee, cross-org manager, missing)
    assert (
        client.patch(_emp_url(mgr_a.emp_id), json={"manager_id": mgr_a.emp_id}).status_code
        == 400
    )
    assert (
        client.patch(_emp_url(mgr_a.emp_id), json={"manager_id": emp_a.emp_id}).status_code
        == 400
    )
    assert (
        client.patch(
            _emp_url(emp_a.emp_id), json={"manager_id": admin_b.emp_id}
        ).status_code
        == 400
    )
    assert (
        client.patch(_emp_url(emp_a.emp_id), json={"manager_id": 999999}).status_code
        == 400
    )

    # Invalid gender / short phone number -> 422
    assert (
        client.patch(_emp_url(emp_a.emp_id), json={"gender": "Unknown"}).status_code
        == 422
    )
    assert (
        client.patch(_emp_url(emp_a.emp_id), json={"phone_number": "12345"}).status_code
        == 422
    )

    assert org_a.org_id > 0


def test_admin_role_and_name_change_invalidates_redis_session(client, db):
    _, admin, _, emp = _create_org_and_users(client, db, domain="cacheinv.com")
    prefix = CacheSessionPrefix()

    # Employee logs in (populates Redis session)
    assert (
        client.post(
            routes.api_login, json={"email": emp.email, "password": "userpassword123"}
        ).status_code
        == 200
    )
    emp_cookie = client.cookies.get("user_session")
    u_key = f"{prefix.u_prefix}{emp.emp_id}"
    assert len(cache.get_set(u_key)) == 1
    assert client.get(routes.api_me).json()["role"] == "employee"

    # Admin promotes employee to manager and renames them
    client.cookies.clear()
    assert (
        client.post(
            routes.api_login,
            json={"email": admin.email, "password": "adminpassword123"},
        ).status_code
        == 200
    )
    res = client.patch(
        _emp_url(emp.emp_id), json={"role": "manager", "name": "Promoted Emp"}
    )
    assert res.status_code == 200

    # Employee's Redis session set was cleared
    assert cache.get_set(u_key) == set()

    # Employee's next GET /account/me reloads fresh role & name from Postgres
    client.cookies.clear()
    client.cookies.set("user_session", emp_cookie)
    me = client.get(routes.api_me)
    assert me.status_code == 200
    assert me.json() == {
        "email": emp.email,
        "name": "Promoted Emp",
        "role": "manager",
    }

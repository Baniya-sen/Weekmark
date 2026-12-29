import pytest
from sqlalchemy import select

from config import get_configs
from employees import exception as emp_exception
from employees.models import Employees
from employees.service import (
    activate_user_with_password,
    get_user_by_email,
    get_user_by_id,
)
from organizations.models import Organizations
from tests.conftest import process_next_email_job

routes = get_configs().routes


def _create_verified_org_admin(client, db, email: str, name: str, password: str = "adminpass123"):
    assert client.post(
        routes.api_create_org,
        json={"name": name, "registered_email": email},
    ).status_code == 201
    token = process_next_email_job(db)
    assert client.post(routes.api_set_password, json={"token": token, "password": password}).status_code == 200
    domain = email.split("@")[-1].lower()
    return db.scalars(select(Organizations).where(Organizations.domain == domain)).one()


def test_list_employees_requires_admin_auth_and_role(client, db):
    # 1. Unauthenticated -> 401
    assert client.get(routes.api_list_employees).status_code == 401

    org = _create_verified_org_admin(client, db, "admin@empauth.com", "EmpAuth")

    # 2. Regular employee -> 403
    emp = Employees(
        org_id=org.org_id,
        email="worker@empauth.com",
        name="Worker",
        role="employee",
        status="invited",
    )
    mgr = Employees(
        org_id=org.org_id,
        email="mgr@empauth.com",
        name="Manager",
        role="manager",
        status="invited",
    )
    db.add_all([emp, mgr])
    db.commit()

    assert client.post(routes.api_login, json={"email": "admin@empauth.com", "password": "adminpass123"}).status_code == 200
    for user_email in ("worker@empauth.com", "mgr@empauth.com"):
        assert client.post(routes.api_request_code, json={"email": user_email}).status_code == 200
        tok = process_next_email_job(db)
        assert client.post(routes.api_set_password, json={"token": tok, "password": "userpass123"}).status_code == 200

    client.post(routes.api_logout)
    for user_email in ("worker@empauth.com", "mgr@empauth.com"):
        assert client.post(routes.api_login, json={"email": user_email, "password": "userpass123"}).status_code == 200

        res = client.get(routes.api_list_employees)
        assert res.status_code == 403
        client.post(routes.api_logout)


def test_list_employees_is_org_scoped_and_strips_pass_hash(client, db):
    org_a = _create_verified_org_admin(client, db, "admin@orga.com", "Org A")
    org_b = _create_verified_org_admin(client, db, "admin@orgb.com", "Org B")

    emp_a = Employees(
        org_id=org_a.org_id,
        email="alice@orga.com",
        name="Alice",
        role="employee",
        label="PM",
        status="invited",
    )
    emp_b = Employees(
        org_id=org_b.org_id,
        email="bob@orgb.com",
        name="Bob",
        role="employee",
        status="invited",
    )
    db.add_all([emp_a, emp_b])
    db.commit()

    # Log in as Org A admin
    assert client.post(routes.api_login, json={"email": "admin@orga.com", "password": "adminpass123"}).status_code == 200
    res = client.get(routes.api_list_employees)
    assert res.status_code == 200

    data = res.json()
    emails = {item["email"] for item in data}
    assert emails == {"admin@orga.com", "alice@orga.com"}
    assert "bob@orgb.com" not in emails

    for item in data:
        assert "pass_hash" not in item
        assert "emp_id" in item
        assert item["emp_id"] > 0


def test_employee_service_lookup_and_activation_guards(client, db):
    org = _create_verified_org_admin(client, db, "admin@svc.com", "SvcCo")

    emp = Employees(
        org_id=org.org_id,
        email="dev@svc.com",
        name="Dev",
        role="manager",
        status="invited",
    )
    db.add(emp)
    db.commit()

    # Case-insensitive email lookup
    found = get_user_by_email(db, "DEV@SVC.COM")
    assert found.emp_id == emp.emp_id
    assert get_user_by_id(db, emp.emp_id).email == "dev@svc.com"

    with pytest.raises(emp_exception.EmpDoesNotExists):
        get_user_by_email(db, "missing@svc.com")
    with pytest.raises(emp_exception.EmpDoesNotExists):
        get_user_by_id(db, 999999)

    # Activate preserves role when role=None, and rejects re-activation
    activate_user_with_password(db, emp.emp_id, "devpassword123", None)
    db.commit()
    db.refresh(emp)
    assert emp.status == "active"
    assert emp.role == "manager"

    with pytest.raises(emp_exception.EmpAlreadyActive):
        activate_user_with_password(db, emp.emp_id, "newpassword123", None)

    # Deleted employee also cannot be activated
    emp.status = "deleted"
    emp.pass_hash = None
    db.commit()
    with pytest.raises(emp_exception.EmpAlreadyActive):
        activate_user_with_password(db, emp.emp_id, "newpassword123", None)


def test_invite_employee_requires_admin(client, db):
    assert client.post(
        routes.api_invite_employee,
        json={"email": "x@x.com", "name": "X", "role": "employee"},
    ).status_code == 401

    org = _create_verified_org_admin(client, db, "admin@invguard.com", "InvGuard")
    emp = Employees(
        org_id=org.org_id,
        email="emp@invguard.com",
        name="Emp",
        role="employee",
        status="invited",
    )
    db.add(emp)
    db.commit()
    assert client.post(routes.api_login, json={"email": "admin@invguard.com", "password": "adminpass123"}).status_code == 200
    assert client.post(routes.api_request_code, json={"email": "emp@invguard.com"}).status_code == 200
    tok = process_next_email_job(db)
    client.post(routes.api_logout)
    assert client.post(routes.api_set_password, json={"token": tok, "password": "emppassword123"}).status_code == 200
    assert client.post(routes.api_login, json={"email": "emp@invguard.com", "password": "emppassword123"}).status_code == 200

    assert client.post(
        routes.api_invite_employee,
        json={
            "email": "new@invguard.com",
            "name": "New",
            "role": "employee",
            "phone_number": "+919876543210",
            "gender": "Male",
        },
    ).status_code == 403


def test_invite_employee_full_end_to_end_flow(client, db, monkeypatch):
    from jobs.worker import run_next_job

    sent = []
    monkeypatch.setattr("jobs.worker.send_email", lambda *a, **kw: sent.append((a, kw)))

    _create_verified_org_admin(client, db, "admin@e2e.com", "E2E Org")
    # Drain org verification email if any, then log in as admin
    assert client.post(routes.api_login, json={"email": "admin@e2e.com", "password": "adminpass123"}).status_code == 200

    # Admin invites employee
    inv_res = client.post(
        routes.api_invite_employee,
        json={
            "email": "Dev@E2E.com",
            "name": "Dev One",
            "role": "manager",
            "label": "PM",
            "phone_number": "+919876543210",
            "gender": "Female",
            "dob": "1998-05-14",
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    body = inv_res.json()
    assert body["email"] == "dev@e2e.com"
    assert body["role"] == "manager"
    assert body["label"] == "PM"
    assert body["status"] == "invited"
    assert body["emp_id"] > 0

    emp_row = db.get(Employees, body["emp_id"])
    assert emp_row.phone_number == "+919876543210"
    assert emp_row.gender == "Female"
    assert str(emp_row.dob) == "1998-05-14"

    # Worker processes queued invite_emp email
    assert run_next_job() is True
    assert len(sent) == 1
    assert sent[0][0][0] == "dev@e2e.com"
    text_body = sent[0][0][2]
    token = text_body.split("token=")[-1].split()[0]
    assert len(token) == 43

    # Invited employee verifies code, sets password, logs in
    assert client.post(routes.api_verify_code, json={"token": token}).status_code == 200
    assert client.post(routes.api_set_password, json={"token": token, "password": "devpassword123"}).status_code == 200

    client.post(routes.api_logout)
    assert client.post(routes.api_login, json={"email": "dev@e2e.com", "password": "devpassword123"}).status_code == 200
    me = client.get(routes.api_me)
    assert me.status_code == 200
    assert me.json() == {"email": "dev@e2e.com", "name": "Dev One", "role": "manager"}


def test_invite_employee_duplicate_rate_limit_and_invalid_role(client, db):
    _create_verified_org_admin(client, db, "admin@invdup.com", "InvDup")
    assert client.post(routes.api_login, json={"email": "admin@invdup.com", "password": "adminpass123"}).status_code == 200

    # Invalid role -> 422
    bad_role = client.post(
        routes.api_invite_employee,
        json={
            "email": "bad@invdup.com",
            "name": "Bad",
            "role": "superadmin",
            "phone_number": "+919876543210",
            "gender": "Male",
        },
    )
    assert bad_role.status_code == 422

    # First invite succeeds
    assert client.post(
        routes.api_invite_employee,
        json={
            "email": "dup@invdup.com",
            "name": "Dup",
            "role": "employee",
            "phone_number": "+919876543210",
            "gender": "Male",
        },
    ).status_code == 201

    # Duplicate attempts 1..5 -> 409; 6th -> 429
    for i in range(6):
        r = client.post(
            routes.api_invite_employee,
            json={
                "email": "DUP@invdup.com",
                "name": "Dup",
                "role": "employee",
                "phone_number": "+919876543210",
                "gender": "Male",
            },
        )
        assert r.status_code == (409 if i < 5 else 429)


def test_invite_employee_manager_validation(client, db):
    org_a = _create_verified_org_admin(client, db, "admin@mgra.com", "MgrA")
    _create_verified_org_admin(client, db, "admin@mgrb.com", "MgrB")

    admin_a = db.scalars(select(Employees).where(Employees.email == "admin@mgra.com")).one()
    admin_b = db.scalars(select(Employees).where(Employees.email == "admin@mgrb.com")).one()
    regular_a = Employees(
        org_id=org_a.org_id,
        email="reg@mgra.com",
        name="Regular",
        role="employee",
        status="active",
    )
    db.add(regular_a)
    db.commit()

    assert client.post(routes.api_login, json={"email": "admin@mgra.com", "password": "adminpass123"}).status_code == 200

    # Cross-org manager -> 400
    assert client.post(
        routes.api_invite_employee,
        json={
            "email": "x1@mgra.com",
            "name": "X1",
            "role": "employee",
            "phone_number": "+919876543210",
            "gender": "Male",
            "manager_id": admin_b.emp_id,
        },
    ).status_code == 400

    # Regular employee (not manager/admin) -> 400
    assert client.post(
        routes.api_invite_employee,
        json={
            "email": "x2@mgra.com",
            "name": "X2",
            "role": "employee",
            "phone_number": "+919876543210",
            "gender": "Male",
            "manager_id": regular_a.emp_id,
        },
    ).status_code == 400

    # Non-existent manager -> 400
    assert client.post(
        routes.api_invite_employee,
        json={
            "email": "x3@mgra.com",
            "name": "X3",
            "role": "employee",
            "phone_number": "+919876543210",
            "gender": "Male",
            "manager_id": 999999,
        },
    ).status_code == 400

    # Same-org admin/manager -> 201
    ok = client.post(
        routes.api_invite_employee,
        json={
            "email": "ok@mgra.com",
            "name": "OK",
            "role": "employee",
            "phone_number": "+919876543210",
            "gender": "Any Others",
            "manager_id": admin_a.emp_id,
        },
    )
    assert ok.status_code == 201
    assert ok.json()["manager_id"] == admin_a.emp_id

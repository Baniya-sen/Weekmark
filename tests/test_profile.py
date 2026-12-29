from datetime import date

from sqlalchemy import select

from config import get_configs
from employees.models import Employees
from organizations.models import Organizations
from tests.conftest import process_next_email_job

routes = get_configs().routes


def _create_org_and_employee(client, db, email="admin@prof.com", name="Prof Org"):
    assert (
        client.post(
            routes.api_create_org,
            json={"name": name, "registered_email": email},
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
    domain = email.split("@")[-1].lower()
    org = db.scalars(select(Organizations).where(Organizations.domain == domain)).one()

    emp = Employees(
        org_id=org.org_id,
        email=f"emp@{domain}",
        name="Regular Emp",
        role="employee",
        status="invited",
        phone_number="+919876543210",
        gender="Female",
        dob=date(1998, 5, 14),
    )
    db.add(emp)
    db.commit()

    assert (
        client.post(
            routes.api_login,
            json={"email": email, "password": "adminpassword123"},
        ).status_code
        == 200
    )
    assert (
        client.post(routes.api_request_code, json={"email": emp.email}).status_code
        == 200
    )
    emp_tok = process_next_email_job(db)
    assert (
        client.post(
            routes.api_set_password,
            json={"token": emp_tok, "password": "emppassword123"},
        ).status_code
        == 200
    )
    client.post(routes.api_logout)
    return org, emp


def test_update_profile_requires_auth_and_rejects_empty_body(client, db):
    # Unauthenticated -> 401
    assert (
        client.patch(routes.api_update_profile, json={"label": "PM"}).status_code == 401
    )

    _, emp = _create_org_and_employee(client, db)
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    # Empty JSON body -> 400 (NoDataProvided)
    empty_res = client.patch(routes.api_update_profile, json={})
    assert empty_res.status_code == 400

    # Wrong HTTP method (POST instead of PATCH) -> 405
    assert (
        client.post(routes.api_update_profile, json={"label": "PM"}).status_code == 405
    )


def test_update_profile_partial_patch_and_explicit_null(client, db):
    _, emp = _create_org_and_employee(
        client, db, email="admin@patch.com", name="Patch Org"
    )
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    # 1. Update multiple fields
    res1 = client.patch(
        routes.api_update_profile,
        json={
            "label": "PM",
            "about": "Backend engineer",
            "interests": "Reading, hiking",
            "marital_status": "Single",
            "physically_handicapped": False,
            "nationality": "Indian",
        },
    )
    assert res1.status_code == 200, res1.text
    assert res1.json() == {
        "label": "PM",
        "about": "Backend engineer",
        "interests": "Reading, hiking",
        "marital_status": "Single",
        "physically_handicapped": False,
        "nationality": "Indian",
    }

    # 2. Partial update: send only `about` -> all other fields remain untouched
    res2 = client.patch(
        routes.api_update_profile,
        json={"about": "Fullstack engineer"},
    )
    assert res2.status_code == 200, res2.text
    assert res2.json()["about"] == "Fullstack engineer"
    assert res2.json()["label"] == "PM"
    assert res2.json()["interests"] == "Reading, hiking"
    assert res2.json()["marital_status"] == "Single"
    assert res2.json()["physically_handicapped"] is False
    assert res2.json()["nationality"] == "Indian"

    # 3. Explicit null clears only the specified field
    res3 = client.patch(
        routes.api_update_profile,
        json={"label": None, "physically_handicapped": True},
    )
    assert res3.status_code == 200, res3.text
    assert res3.json()["label"] is None
    assert res3.json()["physically_handicapped"] is True
    assert res3.json()["about"] == "Fullstack engineer"

    db.expire_all()
    emp_row = db.get(Employees, emp.emp_id)
    assert emp_row.label is None
    assert emp_row.about == "Fullstack engineer"
    assert emp_row.physically_handicapped is True


def test_update_profile_ignores_protected_fields_and_validates_inputs(client, db):
    _, emp = _create_org_and_employee(
        client, db, email="admin@secprof.com", name="SecProf Org"
    )
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    # Protected/admin-managed fields sent alongside `label` must be ignored
    res = client.patch(
        routes.api_update_profile,
        json={
            "label": "RM",
            "role": "admin",
            "name": "Hacked Name",
            "email": "hacked@evil.com",
            "phone_number": "+911111111111",
            "gender": "Male",
            "dob": "2000-01-01",
            "status": "deleted",
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["label"] == "RM"

    db.expire_all()
    emp_row = db.get(Employees, emp.emp_id)
    assert emp_row.label == "RM"
    assert emp_row.role == "employee"
    assert emp_row.name == "Regular Emp"
    assert emp_row.email == emp.email
    assert emp_row.phone_number == "+919876543210"
    assert emp_row.gender == "Female"
    assert emp_row.dob == date(1998, 5, 14)
    assert emp_row.status == "active"

    # Field max_length violations -> 422
    assert (
        client.patch(routes.api_update_profile, json={"label": "x" * 101}).status_code
        == 422
    )
    assert (
        client.patch(routes.api_update_profile, json={"about": "x" * 1001}).status_code
        == 422
    )
    assert (
        client.patch(
            routes.api_update_profile, json={"interests": "x" * 501}
        ).status_code
        == 422
    )
    assert (
        client.patch(
            routes.api_update_profile, json={"marital_status": "x" * 31}
        ).status_code
        == 422
    )
    assert (
        client.patch(
            routes.api_update_profile, json={"nationality": "x" * 101}
        ).status_code
        == 422
    )

    # Wrong type for physically_handicapped -> 422
    assert (
        client.patch(
            routes.api_update_profile, json={"physically_handicapped": "maybe"}
        ).status_code
        == 422
    )


def test_update_profile_missing_employee_returns_404(client, db):
    _, emp = _create_org_and_employee(
        client, db, email="admin@gone.com", name="Gone Org"
    )
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    # Simulate stale Redis session pointing to deleted employee row
    db.delete(emp)
    db.commit()

    res = client.patch(routes.api_update_profile, json={"label": "PM"})
    assert res.status_code == 404

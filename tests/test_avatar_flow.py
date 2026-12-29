import re

from sqlalchemy import select

from config import AppLimits, AvatarNS, get_configs
from employees.models import Employees
from organizations.models import Organizations
from tests.conftest import process_next_email_job

routes = get_configs().routes


class FakeAvatarStorage:
    def __init__(self, fail_put=False, fail_get=False):
        self.fail_put = fail_put
        self.fail_get = fail_get
        self.objects: dict[str, dict] = {}
        self.deleted_batches: list[tuple] = []

    def upload_to_storage(self, key: str, ContentType: str) -> str | None:
        if self.fail_put:
            return None
        return f"https://storage.example/put/{key}?ct={ContentType}"

    def get_from_storage(self, key: str) -> str | None:
        if self.fail_get:
            return None
        return f"https://storage.example/get/{key}"

    def delete_from_storage(self, *keys: str | None) -> None:
        valid = tuple(k for k in keys if k)
        if not valid:
            return
        self.deleted_batches.append(valid)
        for k in valid:
            self.objects.pop(k, None)

    def verify_file_exists(self, key: str, max_bytes: int, expected_type: str) -> bool:
        meta = self.objects.get(key)
        if not meta:
            return False
        return 0 < meta["size"] <= max_bytes and meta["content_type"] == expected_type


def _create_org_and_employee(client, db, email="admin@ava.com", name="Ava Org"):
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


def _valid_upload_payload(
    content_type="image/png",
    size_bytes=2048,
    preview_content_type="image/webp",
    preview_size_bytes=1024,
):
    return {
        "content_type": content_type,
        "size_bytes": size_bytes,
        "preview_content_type": preview_content_type,
        "preview_size_bytes": preview_size_bytes,
    }


def test_avatar_endpoints_require_auth_not_admin(client, db, monkeypatch):
    fake = FakeAvatarStorage()
    monkeypatch.setattr("employees.service.storage", fake)

    # Unauthenticated -> 401
    assert (
        client.post(
            routes.api_avatar_upload_url, json=_valid_upload_payload()
        ).status_code
        == 401
    )
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": f"{AvatarNS.Prefix}/1/1/{'a' * 32}/{AvatarNS.ORG}.png",
                "preview_key": f"{AvatarNS.Prefix}/1/1/{'a' * 32}/{AvatarNS.PRE}.webp",
            },
        ).status_code
        == 401
    )

    # Regular employee (not admin) can upload and confirm their own avatar
    org, emp = _create_org_and_employee(client, db)
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    up = client.post(routes.api_avatar_upload_url, json=_valid_upload_payload())
    assert up.status_code == 200, up.text
    body = up.json()

    org_key = body["original_key"]
    pre_key = body["preview_key"]
    pattern_org = rf"^{AvatarNS.Prefix}/{org.org_id}/{emp.emp_id}/([0-9a-f]{{32}})/{AvatarNS.ORG}\.png$"
    pattern_pre = rf"^{AvatarNS.Prefix}/{org.org_id}/{emp.emp_id}/([0-9a-f]{{32}})/{AvatarNS.PRE}\.webp$"
    m_org = re.fullmatch(pattern_org, org_key)
    m_pre = re.fullmatch(pattern_pre, pre_key)
    assert m_org and m_pre
    assert m_org.group(1) == m_pre.group(1)
    assert org_key in body["original_upload_url"]
    assert pre_key in body["preview_upload_url"]
    assert org_key != pre_key

    # Simulate direct browser PUT to storage
    fake.objects[org_key] = {"size": 2048, "content_type": "image/png"}
    fake.objects[pre_key] = {"size": 1024, "content_type": "image/webp"}

    conf = client.post(
        routes.api_avatar_confirm,
        json={"original_key": org_key, "preview_key": pre_key},
    )
    assert conf.status_code == 200, conf.text
    assert conf.json() == {"avatar_url": f"https://storage.example/get/{pre_key}"}

    # DB updated, nothing deleted on first upload
    db.expire_all()
    emp_row = db.get(Employees, emp.emp_id)
    assert emp_row.avatar_key == org_key
    assert emp_row.preview_avatar_key == pre_key
    assert fake.deleted_batches == []


def test_avatar_replace_deletes_old_keys_and_reconfirm_does_not(
    client, db, monkeypatch
):
    fake = FakeAvatarStorage()
    monkeypatch.setattr("employees.service.storage", fake)
    _, emp = _create_org_and_employee(client, db, email="admin@rep.com", name="Rep Org")

    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    # First upload
    up1 = client.post(
        routes.api_avatar_upload_url,
        json=_valid_upload_payload(content_type="image/jpeg"),
    ).json()
    fake.objects[up1["original_key"]] = {"size": 2048, "content_type": "image/jpeg"}
    fake.objects[up1["preview_key"]] = {"size": 1024, "content_type": "image/webp"}
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": up1["original_key"],
                "preview_key": up1["preview_key"],
            },
        ).status_code
        == 200
    )
    assert fake.deleted_batches == []

    # Re-confirming the exact same keys must NOT delete the active avatar
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": up1["original_key"],
                "preview_key": up1["preview_key"],
            },
        ).status_code
        == 200
    )
    assert fake.deleted_batches == []
    assert up1["original_key"] in fake.objects
    assert up1["preview_key"] in fake.objects

    # Second upload replaces DB keys and deletes the old pair in one batch
    up2 = client.post(
        routes.api_avatar_upload_url,
        json=_valid_upload_payload(content_type="image/webp"),
    ).json()
    fake.objects[up2["original_key"]] = {"size": 1500, "content_type": "image/webp"}
    fake.objects[up2["preview_key"]] = {"size": 800, "content_type": "image/webp"}
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": up2["original_key"],
                "preview_key": up2["preview_key"],
            },
        ).status_code
        == 200
    )

    assert fake.deleted_batches == [(up1["original_key"], up1["preview_key"])]
    assert up1["original_key"] not in fake.objects
    assert up1["preview_key"] not in fake.objects
    assert up2["original_key"] in fake.objects
    assert up2["preview_key"] in fake.objects

    db.expire_all()
    emp_row = db.get(Employees, emp.emp_id)
    assert emp_row.avatar_key == up2["original_key"]
    assert emp_row.preview_avatar_key == up2["preview_key"]


def test_avatar_upload_url_validation_and_storage_failure(client, db, monkeypatch):
    fake = FakeAvatarStorage()
    monkeypatch.setattr("employees.service.storage", fake)
    _, emp = _create_org_and_employee(client, db, email="admin@val.com", name="Val Org")

    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    # Size boundaries: exact max passes, 0 / negative / max+1 fail -> 400
    assert (
        client.post(
            routes.api_avatar_upload_url,
            json=_valid_upload_payload(
                size_bytes=AppLimits.avatar_max_bytes,
                preview_size_bytes=AppLimits.preview_avatar_max_bytes,
            ),
        ).status_code
        == 200
    )
    for bad_size in (0, -1, AppLimits.avatar_max_bytes + 1):
        assert (
            client.post(
                routes.api_avatar_upload_url,
                json=_valid_upload_payload(size_bytes=bad_size),
            ).status_code
            == 400
        )
    for bad_prev_size in (0, -10, AppLimits.preview_avatar_max_bytes + 1):
        assert (
            client.post(
                routes.api_avatar_upload_url,
                json=_valid_upload_payload(preview_size_bytes=bad_prev_size),
            ).status_code
            == 400
        )

    # Unsupported MIME types -> 400
    assert (
        client.post(
            routes.api_avatar_upload_url,
            json=_valid_upload_payload(content_type="image/gif"),
        ).status_code
        == 400
    )
    assert (
        client.post(
            routes.api_avatar_upload_url,
            json=_valid_upload_payload(preview_content_type="image/png"),
        ).status_code
        == 400
    )

    # Presign PUT failure -> 503
    fake.fail_put = True
    assert (
        client.post(
            routes.api_avatar_upload_url, json=_valid_upload_payload()
        ).status_code
        == 503
    )


def test_avatar_confirm_edge_cases(client, db, monkeypatch):
    fake = FakeAvatarStorage()
    monkeypatch.setattr("employees.service.storage", fake)
    org, emp = _create_org_and_employee(
        client, db, email="admin@edge.com", name="Edge Org"
    )
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )

    u1 = "1" * 32
    u2 = "2" * 32
    p = AvatarNS.Prefix

    # Malformed keys (wrong segment count, bad uuid, mismatched uuid, bad prefix, no dot, extra dot, wrong filename/ext)
    bad_format_pairs = [
        ("too/short", "too/short"),
        (f"{p}/{org.org_id}/{emp.emp_id}/not-a-uuid/{AvatarNS.ORG}.png", f"{p}/{org.org_id}/{emp.emp_id}/not-a-uuid/{AvatarNS.PRE}.webp"),
        (f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.ORG}.png", f"{p}/{org.org_id}/{emp.emp_id}/{u2}/{AvatarNS.PRE}.webp"),
        (f"wrong/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.ORG}.png", f"wrong/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.webp"),
        (f"{p}/{org.org_id}/{emp.emp_id}/{u1}/original", f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.webp"),
        (f"{p}/{org.org_id}/{emp.emp_id}/{u1}/original.png.evil", f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.webp"),
        (f"{p}/{org.org_id}/{emp.emp_id}/{u1}/other.png", f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.webp"),
        (f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.ORG}.gif", f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.webp"),
        (f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.ORG}.png", f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.png"),
    ]
    for orig_k, prev_k in bad_format_pairs:
        res = client.post(
            routes.api_avatar_confirm,
            json={"original_key": orig_k, "preview_key": prev_k},
        )
        assert res.status_code in (400, 503), f"Expected failure for {orig_k}, got {res.status_code}"

    # Cross-user / cross-org key ownership -> 403
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": f"{p}/{org.org_id}/{emp.emp_id + 99}/{u1}/{AvatarNS.ORG}.png",
                "preview_key": f"{p}/{org.org_id}/{emp.emp_id + 99}/{u1}/{AvatarNS.PRE}.webp",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": f"{p}/{org.org_id + 99}/{emp.emp_id}/{u1}/{AvatarNS.ORG}.png",
                "preview_key": f"{p}/{org.org_id + 99}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.webp",
            },
        ).status_code
        == 403
    )

    # Admin cannot confirm an avatar key belonging to another employee -> 403
    client.post(routes.api_logout)
    assert (
        client.post(
            routes.api_login,
            json={"email": "admin@edge.com", "password": "adminpassword123"},
        ).status_code
        == 200
    )
    emp_orig = f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.ORG}.png"
    emp_prev = f"{p}/{org.org_id}/{emp.emp_id}/{u1}/{AvatarNS.PRE}.webp"
    fake.objects[emp_orig] = {"size": 1000, "content_type": "image/png"}
    fake.objects[emp_prev] = {"size": 500, "content_type": "image/webp"}
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={"original_key": emp_orig, "preview_key": emp_prev},
        ).status_code
        == 403
    )

    # Log back in as employee: fake/missing UUID in S3 -> 400
    client.post(routes.api_logout)
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )
    fake_uuid = "f" * 32
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": f"{p}/{org.org_id}/{emp.emp_id}/{fake_uuid}/{AvatarNS.ORG}.png",
                "preview_key": f"{p}/{org.org_id}/{emp.emp_id}/{fake_uuid}/{AvatarNS.PRE}.webp",
            },
        ).status_code
        == 400
    )

    # Oversized preview or mismatched MIME type in S3 -> 400
    fake.objects[emp_prev] = {
        "size": AppLimits.preview_avatar_max_bytes + 1,
        "content_type": "image/webp",
    }
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={"original_key": emp_orig, "preview_key": emp_prev},
        ).status_code
        == 400
    )

    fake.objects[emp_prev] = {"size": 500, "content_type": "image/png"}
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={"original_key": emp_orig, "preview_key": emp_prev},
        ).status_code
        == 400
    )

    # Presign GET failure on confirm -> 400 (current behavior)
    fake.objects[emp_prev] = {"size": 500, "content_type": "image/webp"}
    fake.fail_get = True
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={"original_key": emp_orig, "preview_key": emp_prev},
        ).status_code
        == 400
    )

    # DB must remain unchanged after all failed confirms
    db.expire_all()
    emp_row = db.get(Employees, emp.emp_id)
    assert emp_row.avatar_key is None
    assert emp_row.preview_avatar_key is None


def test_list_employees_includes_avatar_url_and_fails_open(client, db, monkeypatch):
    fake = FakeAvatarStorage()
    monkeypatch.setattr("employees.service.storage", fake)
    _, emp = _create_org_and_employee(
        client, db, email="admin@listava.com", name="ListAva Org"
    )

    # Employee uploads and confirms avatar
    assert (
        client.post(
            routes.api_login,
            json={"email": emp.email, "password": "emppassword123"},
        ).status_code
        == 200
    )
    up = client.post(routes.api_avatar_upload_url, json=_valid_upload_payload()).json()
    fake.objects[up["original_key"]] = {"size": 2048, "content_type": "image/png"}
    fake.objects[up["preview_key"]] = {"size": 1024, "content_type": "image/webp"}
    assert (
        client.post(
            routes.api_avatar_confirm,
            json={
                "original_key": up["original_key"],
                "preview_key": up["preview_key"],
            },
        ).status_code
        == 200
    )

    # Admin calls GET /list-employees: emp has presigned preview URL, admin has None
    client.post(routes.api_logout)
    assert (
        client.post(
            routes.api_login,
            json={"email": "admin@listava.com", "password": "adminpassword123"},
        ).status_code
        == 200
    )
    res = client.get(routes.api_list_employees)
    assert res.status_code == 200, res.text
    by_email = {item["email"]: item for item in res.json()}
    assert by_email[emp.email]["avatar_url"] == (
        f"https://storage.example/get/{up['preview_key']}"
    )
    assert by_email["admin@listava.com"]["avatar_url"] is None

    # Fail-open: if presign GET fails, GET /list-employees still returns 200 with avatar_url=None
    fake.fail_get = True
    res_fail_open = client.get(routes.api_list_employees)
    assert res_fail_open.status_code == 200
    by_email_fo = {item["email"]: item for item in res_fail_open.json()}
    assert by_email_fo[emp.email]["avatar_url"] is None
    assert by_email_fo["admin@listava.com"]["avatar_url"] is None

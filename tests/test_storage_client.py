from botocore.exceptions import BotoCoreError, ClientError

from config import AppLimits, get_configs
from storage_client import ObjectStorage, storage


def _client_error(code="NoSuchKey", message="Not found"):
    return ClientError({"Error": {"Code": code, "Message": message}}, "TestOp")


class FakeS3Client:
    def __init__(self, fail_with=None, objects=None):
        self.fail_with = fail_with
        self.objects = dict(objects or {})
        self.calls = []

    def generate_presigned_url(self, client_method, Params, ExpiresIn):
        self.calls.append(("presign", client_method, Params, ExpiresIn))
        if self.fail_with:
            raise self.fail_with
        return f"https://storage.example/{Params['Bucket']}/{Params['Key']}?op={client_method}&exp={ExpiresIn}"

    def delete_objects(self, Bucket, Delete):
        self.calls.append(("delete_objects", Bucket, Delete))
        if self.fail_with:
            raise self.fail_with
        for obj in Delete["Objects"]:
            self.objects.pop(obj["Key"], None)

    def head_object(self, Bucket, Key):
        self.calls.append(("head", Bucket, Key))
        if self.fail_with:
            raise self.fail_with
        if Key not in self.objects:
            raise _client_error("404", "Not Found")
        return self.objects[Key]


def _make_storage(fake_s3: FakeS3Client) -> ObjectStorage:
    obj = ObjectStorage(
        endpoint_url="https://storage.example",
        aws_access_key="test-key",
        aws_secret_key="test-secret",
        region="auto",
        bucket="uploads",
        put_url_valid_sec=120,
        get_url_valid_sec=7200,
    )
    obj._client = fake_s3
    return obj


def test_upload_to_storage_success_and_error():
    fake = FakeS3Client()
    store = _make_storage(fake)

    url = store.upload_to_storage("avatars/1/2/pic.webp", "image/webp")
    assert url == "https://storage.example/uploads/avatars/1/2/pic.webp?op=put_object&exp=120"
    assert fake.calls[-1] == (
        "presign",
        "put_object",
        {"Bucket": "uploads", "Key": "avatars/1/2/pic.webp", "ContentType": "image/webp"},
        120,
    )

    # ClientError -> None
    store._client = FakeS3Client(fail_with=_client_error("AccessDenied", "Denied"))
    assert store.upload_to_storage("avatars/1/2/pic.webp", "image/webp") is None

    # BotoCoreError -> None
    store._client = FakeS3Client(fail_with=BotoCoreError())
    assert store.upload_to_storage("avatars/1/2/pic.webp", "image/webp") is None


def test_get_from_storage_success_and_fail_open():
    fake = FakeS3Client()
    store = _make_storage(fake)

    url = store.get_from_storage("avatars/1/2/preview.webp")
    assert url == "https://storage.example/uploads/avatars/1/2/preview.webp?op=get_object&exp=7200"
    assert fake.calls[-1] == (
        "presign",
        "get_object",
        {"Bucket": "uploads", "Key": "avatars/1/2/preview.webp"},
        7200,
    )

    store._client = FakeS3Client(fail_with=_client_error("InternalError", "Boom"))
    assert store.get_from_storage("avatars/1/2/preview.webp") is None

    store._client = FakeS3Client(fail_with=BotoCoreError())
    assert store.get_from_storage("avatars/1/2/preview.webp") is None


def test_delete_from_storage_success_and_fail_open():
    fake = FakeS3Client(
        objects={
            "avatars/1/2/old.webp": {"ContentLength": 100, "ContentType": "image/webp"},
            "avatars/1/2/old_orig.png": {"ContentLength": 200, "ContentType": "image/png"},
        }
    )
    store = _make_storage(fake)

    # Empty / None keys should be a no-op (no S3 call)
    store.delete_from_storage(None, None)
    assert fake.calls == []

    # Batch delete skips None and deletes valid keys
    store.delete_from_storage("avatars/1/2/old.webp", None, "avatars/1/2/old_orig.png")
    assert "avatars/1/2/old.webp" not in fake.objects
    assert "avatars/1/2/old_orig.png" not in fake.objects
    assert fake.calls[-1] == (
        "delete_objects",
        "uploads",
        {
            "Objects": [
                {"Key": "avatars/1/2/old.webp"},
                {"Key": "avatars/1/2/old_orig.png"},
            ],
            "Quiet": True,
        },
    )

    # Fail-open on ClientError / BotoCoreError with multiple keys (must not raise)
    store._client = FakeS3Client(fail_with=_client_error("AccessDenied", "Denied"))
    store.delete_from_storage("avatars/1/2/old.webp", "avatars/1/2/old_orig.png")

    store._client = FakeS3Client(fail_with=BotoCoreError())
    store.delete_from_storage("avatars/1/2/old.webp", "avatars/1/2/old_orig.png")


def test_verify_file_exists_valid_and_invalid_cases():
    objects = {
        "ok.webp": {"ContentLength": 50_000, "ContentType": "image/webp"},
        "exact.webp": {"ContentLength": 200_000, "ContentType": "image/webp"},
        "empty.webp": {"ContentLength": 0, "ContentType": "image/webp"},
        "huge.webp": {"ContentLength": 200_001, "ContentType": "image/webp"},
        "wrong_type.png": {"ContentLength": 10_000, "ContentType": "image/png"},
    }
    store = _make_storage(FakeS3Client(objects=objects))

    assert store.verify_file_exists("ok.webp", max_bytes=200_000, expected_type="image/webp") is True
    assert store.verify_file_exists("exact.webp", max_bytes=200_000, expected_type="image/webp") is True
    assert store.verify_file_exists("empty.webp", max_bytes=200_000, expected_type="image/webp") is False
    assert store.verify_file_exists("huge.webp", max_bytes=200_000, expected_type="image/webp") is False
    assert store.verify_file_exists("wrong_type.png", max_bytes=200_000, expected_type="image/webp") is False
    assert store.verify_file_exists("missing.webp", max_bytes=200_000, expected_type="image/webp") is False

    # Fail-closed on BotoCoreError
    store._client = FakeS3Client(fail_with=BotoCoreError())
    assert store.verify_file_exists("ok.webp", max_bytes=200_000, expected_type="image/webp") is False


def test_module_storage_instance_uses_app_limits():
    assert storage._bucket == get_configs().s3_bucket
    assert storage._put_object_link_valid_sec == AppLimits.avatar_put_url_sec
    assert storage._get_object_link_valid_sec == AppLimits.avatar_get_url_sec

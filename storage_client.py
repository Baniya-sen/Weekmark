from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from config import AppLimits, get_configs

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_s3.type_defs import ObjectIdentifierTypeDef

logger = logging.getLogger(__name__)


class ObjectStorage:
    def __init__(
        self,
        endpoint_url: str,
        aws_access_key: str,
        aws_secret_key: str,
        region: str,
        bucket: str,
        put_url_valid_sec: int,
        get_url_valid_sec: int,
    ):
        self._client: S3Client = boto3.client(
            service_name="s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=aws_access_key,
            aws_secret_access_key=aws_secret_key,
            region_name=region,
            config=Config(signature_version="s3v4"),
        )
        self._bucket = bucket
        self._put_object_link_valid_sec = put_url_valid_sec
        self._get_object_link_valid_sec = get_url_valid_sec

    def upload_to_storage(self, key: str, ContentType: str) -> str | None:
        try:
            return self._client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ContentType": ContentType,
                },
                ExpiresIn=self._put_object_link_valid_sec,
            )
        except (BotoCoreError, ClientError) as e:
            logger.warning("Presign PUT failed key - (%s): %s", key, e)
            return None

    def get_from_storage(self, key: str) -> str | None:
        try:
            return self._client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                },
                ExpiresIn=self._get_object_link_valid_sec,
            )
        except (BotoCoreError, ClientError) as e:
            logger.warning("Presign GET failed key - (%s): %s", key, e)
            return None

    def delete_from_storage(self, *keys: str | None) -> None:
        valid_keys: list[ObjectIdentifierTypeDef] = [
            {"Key": key} for key in keys if key
        ]
        if not valid_keys:
            return

        try:
            self._client.delete_objects(
                Bucket=self._bucket,
                Delete={
                    "Objects": valid_keys,
                    "Quiet": True,
                },
            )
        except (BotoCoreError, ClientError) as e:
            logger.warning("DELETE failed key - (%s): %s", keys, e)

    def verify_file_exists(self, key: str, max_bytes: int, expected_type: str) -> bool:
        try:
            meta = self._client.head_object(Bucket=self._bucket, Key=key)
            size_bytes = meta["ContentLength"]
            actual_type = meta["ContentType"]
            return 0 < size_bytes <= max_bytes and actual_type == expected_type
        except (BotoCoreError, ClientError) as e:
            logger.warning("VERIFY failed key - (%s): %s", key, e)
            return False


_cfg = get_configs()

storage = ObjectStorage(
    endpoint_url=_cfg.aws_endpoint_url_s3,
    aws_access_key=_cfg.aws_access_key_id,
    aws_secret_key=_cfg.aws_secret_access_key,
    region=_cfg.aws_region,
    bucket=_cfg.s3_bucket,
    put_url_valid_sec=AppLimits.avatar_put_url_sec,
    get_url_valid_sec=AppLimits.avatar_get_url_sec,
)

"""그림·채점 결과 저장소.

저장 구조 (로컬과 S3가 같다)
  users/{user_id}/{request_id}/drawing.png   사용자가 그린 그림
  users/{user_id}/{request_id}/result.json   제시어, 상위 3개 점수, 합격 여부, 모델·프롬프트 버전

- LocalSubmissionStore: 로컬 개발 (local_data/ 폴더)
- AwsSubmissionStore:   배포 (S3 데이터 버킷 + DynamoDB doodle-requests, doodle-image-hashes)
- InMemorySubmissionStore: 테스트
"""

import base64
import json
import os
import shutil
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Protocol

MAX_HISTORY = 200


class SubmissionStore(Protocol):
    def save_drawing(self, user_id: str, request_id: str, png_bytes: bytes) -> str: ...

    def save_result(self, user_id: str, request_id: str, record: dict) -> None: ...

    def list_results(self, user_id: str, limit: int = MAX_HISTORY) -> list: ...

    def get_result(self, user_id: str, request_id: str) -> dict | None: ...

    def drawing_url(self, user_id: str, request_id: str) -> str: ...

    def delete(self, user_id: str, request_id: str) -> dict | None: ...

    def claim_hash(self, user_id: str, sha256: str, request_id: str) -> bool: ...

    def has_hash(self, user_id: str, sha256: str) -> bool: ...

    def release_hash(self, user_id: str, sha256: str) -> None: ...

    def log_request(self, record: dict) -> None: ...


def drawing_key(user_id: str, request_id: str) -> str:
    return f"users/{user_id}/{request_id}/drawing.png"


def result_key(user_id: str, request_id: str) -> str:
    return f"users/{user_id}/{request_id}/result.json"


def _newest_first(records: list, limit: int) -> list:
    records.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return records[:limit]


def _data_url(png_bytes: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")


# ---------------------------------------------------------------- 테스트용

class InMemorySubmissionStore:
    def __init__(self) -> None:
        self.drawings: dict = {}
        self.results: dict = {}
        self.hashes: dict = {}
        self.requests: list = []

    def save_drawing(self, user_id, request_id, png_bytes):
        self.drawings[(user_id, request_id)] = png_bytes
        return drawing_key(user_id, request_id)

    def save_result(self, user_id, request_id, record):
        self.results[(user_id, request_id)] = dict(record)

    def list_results(self, user_id, limit=MAX_HISTORY):
        return _newest_first([dict(r) for (u, _), r in self.results.items() if u == user_id], limit)

    def get_result(self, user_id, request_id):
        record = self.results.get((user_id, request_id))
        return dict(record) if record else None

    def drawing_url(self, user_id, request_id):
        return _data_url(self.drawings.get((user_id, request_id), b""))

    def delete(self, user_id, request_id):
        self.drawings.pop((user_id, request_id), None)
        return self.results.pop((user_id, request_id), None)

    def claim_hash(self, user_id, sha256, request_id):
        key = f"{user_id}#{sha256}"
        if key in self.hashes:
            return False
        self.hashes[key] = request_id
        return True

    def has_hash(self, user_id, sha256):
        return f"{user_id}#{sha256}" in self.hashes

    def release_hash(self, user_id, sha256):
        self.hashes.pop(f"{user_id}#{sha256}", None)

    def log_request(self, record):
        self.requests.append(dict(record))


# ---------------------------------------------------------------- 로컬 파일

class LocalSubmissionStore:
    """run_local.ps1용. local_data/ 아래에 S3와 같은 경로로 저장한다."""

    def __init__(self, root: str) -> None:
        self.root = Path(root)
        self._lock = threading.Lock()
        (self.root / "users").mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.root / key

    def save_drawing(self, user_id, request_id, png_bytes):
        key = drawing_key(user_id, request_id)
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png_bytes)
        return key

    def save_result(self, user_id, request_id, record):
        path = self._path(result_key(user_id, request_id))
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, path)

    def list_results(self, user_id, limit=MAX_HISTORY):
        user_dir = self.root / "users" / user_id
        records = []
        if user_dir.is_dir():
            for result_file in user_dir.glob("*/result.json"):
                try:
                    records.append(json.loads(result_file.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    continue
        return _newest_first(records, limit)

    def get_result(self, user_id, request_id):
        path = self._path(result_key(user_id, request_id))
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def drawing_url(self, user_id, request_id):
        # 로컬에는 공개 주소가 없으므로 그림을 data URL로 넣어 보낸다
        path = self._path(drawing_key(user_id, request_id))
        return _data_url(path.read_bytes()) if path.exists() else ""

    def delete(self, user_id, request_id):
        record = self.get_result(user_id, request_id)
        folder = self.root / "users" / user_id / request_id
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
        return record

    def _hashes_path(self, user_id):
        return self.root / "hashes" / f"{user_id}.json"

    def _load_hashes(self, user_id):
        try:
            return json.loads(self._hashes_path(user_id).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_hashes(self, user_id, hashes):
        path = self._hashes_path(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(hashes, indent=2), encoding="utf-8")

    def claim_hash(self, user_id, sha256, request_id):
        with self._lock:
            hashes = self._load_hashes(user_id)
            if sha256 in hashes:
                return False
            hashes[sha256] = request_id
            self._save_hashes(user_id, hashes)
            return True

    def has_hash(self, user_id, sha256):
        return sha256 in self._load_hashes(user_id)

    def release_hash(self, user_id, sha256):
        with self._lock:
            hashes = self._load_hashes(user_id)
            if hashes.pop(sha256, None) is not None:
                self._save_hashes(user_id, hashes)

    def log_request(self, record):
        path = self.root / "requests.jsonl"
        with self._lock, open(path, "a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- AWS (배포)

class AwsSubmissionStore:
    def __init__(self, bucket: str, requests_table: str, hashes_table: str, region: str,
                 presign_ttl: int, retention_days: int) -> None:
        import boto3

        if not bucket:
            raise RuntimeError("DATA_BUCKET 환경 변수가 필요합니다.")

        self.bucket = bucket
        self.presign_ttl = presign_ttl
        self.retention_seconds = retention_days * 86400
        self.s3 = boto3.client("s3", region_name=region)
        dynamodb = boto3.resource("dynamodb", region_name=region)
        self.requests = dynamodb.Table(requests_table)
        self.hashes = dynamodb.Table(hashes_table)

    def _expire_at(self) -> int:
        return int(time.time()) + self.retention_seconds

    def save_drawing(self, user_id, request_id, png_bytes):
        key = drawing_key(user_id, request_id)
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=png_bytes, ContentType="image/png")
        return key

    def save_result(self, user_id, request_id, record):
        self.s3.put_object(
            Bucket=self.bucket,
            Key=result_key(user_id, request_id),
            Body=json.dumps(record, ensure_ascii=False).encode("utf-8"),
            ContentType="application/json",
        )

    def list_results(self, user_id, limit=MAX_HISTORY):
        keys = []
        paginator = self.s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=f"users/{user_id}/"):
            for item in page.get("Contents", []):
                if item["Key"].endswith("/result.json"):
                    keys.append((item["LastModified"], item["Key"]))

        keys.sort(reverse=True)
        records = []
        for _, key in keys[:limit]:
            body = self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()
            try:
                records.append(json.loads(body.decode("utf-8")))
            except json.JSONDecodeError:
                continue
        return _newest_first(records, limit)

    def get_result(self, user_id, request_id):
        from botocore.exceptions import ClientError

        try:
            body = self.s3.get_object(Bucket=self.bucket, Key=result_key(user_id, request_id))["Body"].read()
            return json.loads(body.decode("utf-8"))
        except ClientError as error:
            if error.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None
            raise

    def drawing_url(self, user_id, request_id):
        # 브라우저는 S3에 직접 접근하지 않고 짧은 유효기간의 Presigned URL로만 그림을 본다
        return self.s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": drawing_key(user_id, request_id)},
            ExpiresIn=self.presign_ttl,
        )

    def delete(self, user_id, request_id):
        record = self.get_result(user_id, request_id)
        self.s3.delete_objects(
            Bucket=self.bucket,
            Delete={"Objects": [
                {"Key": drawing_key(user_id, request_id)},
                {"Key": result_key(user_id, request_id)},
            ]},
        )
        return record

    def claim_hash(self, user_id, sha256, request_id):
        from botocore.exceptions import ClientError

        try:
            self.hashes.put_item(
                Item={
                    "hash_key": f"{user_id}#{sha256}",
                    "request_id": request_id,
                    "expire_at": self._expire_at(),
                },
                ConditionExpression="attribute_not_exists(hash_key)",
            )
            return True
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def has_hash(self, user_id, sha256):
        response = self.hashes.get_item(Key={"hash_key": f"{user_id}#{sha256}"}, ConsistentRead=True)
        return "Item" in response

    def release_hash(self, user_id, sha256):
        self.hashes.delete_item(Key={"hash_key": f"{user_id}#{sha256}"})

    def log_request(self, record):
        item = {k: v for k, v in record.items() if v is not None and v != ""}
        # DynamoDB는 float을 받지 않으므로 숫자는 정수로 맞춘다
        for key, value in list(item.items()):
            if isinstance(value, float):
                item[key] = int(round(value))
        item["expire_at"] = self._expire_at()
        self.requests.put_item(Item=item)


@lru_cache
def get_submission_store() -> SubmissionStore:
    from app.config import get_settings

    settings = get_settings()

    if settings.storage_backend == "memory":
        return InMemorySubmissionStore()

    if settings.storage_backend == "file":
        return LocalSubmissionStore(settings.local_data_dir)

    return AwsSubmissionStore(
        bucket=settings.data_bucket,
        requests_table=settings.requests_table,
        hashes_table=settings.hashes_table,
        region=settings.aws_region,
        presign_ttl=settings.presign_ttl_seconds,
        retention_days=settings.retention_days,
    )

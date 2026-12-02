"""사용자 저장소.

- DynamoUserRepository: 배포용 (DynamoDB doodle-users 테이블, PK user_id)
- FileUserRepository: 로컬 개발용 (local_data/users.json, 서버를 껐다 켜도 계정 유지)
- InMemoryUserRepository: 테스트용
"""

import json
import os
import threading
from datetime import datetime, timezone
from functools import lru_cache
from typing import Protocol


class UserAlreadyExists(Exception):
    pass


class UserRepository(Protocol):
    def create(self, user_id: str, password_hash: str) -> None: ...

    def get_password_hash(self, user_id: str) -> str | None: ...

    def exists(self, user_id: str) -> bool: ...


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[str, dict] = {}

    def create(self, user_id: str, password_hash: str) -> None:
        if user_id in self._users:
            raise UserAlreadyExists(user_id)
        self._users[user_id] = {"password_hash": password_hash, "created_at": _now()}

    def get_password_hash(self, user_id: str) -> str | None:
        user = self._users.get(user_id)
        return user["password_hash"] if user else None

    def exists(self, user_id: str) -> bool:
        return user_id in self._users


class FileUserRepository:
    """로컬 개발용. JSON 파일 하나에 계정을 저장한다 (배포에는 쓰지 않는다)."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def _load(self) -> dict:
        try:
            with open(self._path, encoding="utf-8") as file:
                return json.load(file)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def create(self, user_id: str, password_hash: str) -> None:
        with self._lock:
            users = self._load()
            if user_id in users:
                raise UserAlreadyExists(user_id)
            users[user_id] = {"password_hash": password_hash, "created_at": _now()}

            temp_path = self._path + ".tmp"
            with open(temp_path, "w", encoding="utf-8") as file:
                json.dump(users, file, ensure_ascii=False, indent=2)
            os.replace(temp_path, self._path)

    def get_password_hash(self, user_id: str) -> str | None:
        user = self._load().get(user_id)
        return user["password_hash"] if user else None

    def exists(self, user_id: str) -> bool:
        return user_id in self._load()


class DynamoUserRepository:
    def __init__(self, table_name: str, region: str) -> None:
        import boto3

        self._table = boto3.resource("dynamodb", region_name=region).Table(table_name)

    def create(self, user_id: str, password_hash: str) -> None:
        from botocore.exceptions import ClientError

        try:
            # 같은 아이디가 이미 있으면 실패하도록 조건부 쓰기 (동시 가입도 안전)
            self._table.put_item(
                Item={
                    "user_id": user_id,
                    "password_hash": password_hash,
                    "created_at": _now(),
                },
                ConditionExpression="attribute_not_exists(user_id)",
            )
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise UserAlreadyExists(user_id) from error
            raise

    def get_password_hash(self, user_id: str) -> str | None:
        response = self._table.get_item(
            Key={"user_id": user_id},
            ProjectionExpression="password_hash",
            ConsistentRead=True,
        )
        item = response.get("Item")
        return item["password_hash"] if item else None

    def exists(self, user_id: str) -> bool:
        response = self._table.get_item(
            Key={"user_id": user_id}, ProjectionExpression="user_id"
        )
        return "Item" in response


@lru_cache
def get_user_repository() -> UserRepository:
    from app.config import get_settings

    settings = get_settings()

    if settings.storage_backend == "memory":
        return InMemoryUserRepository()

    if settings.storage_backend == "file":
        return FileUserRepository(os.path.join(settings.local_data_dir, "users.json"))

    return DynamoUserRepository(settings.users_table, settings.aws_region)

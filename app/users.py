"""사용자 저장소.

- DynamoUserRepository: 배포용 (DynamoDB doodle-users 테이블, PK user_id)
- InMemoryUserRepository: 로컬 개발·테스트용
"""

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

    return DynamoUserRepository(settings.users_table, settings.aws_region)

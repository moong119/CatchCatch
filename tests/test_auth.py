"""회원가입·로그인 API 테스트.

실행: pip install -r app/requirements-dev.txt && pytest -q
"""

import os

os.environ.setdefault("STORAGE_BACKEND", "memory")
os.environ.setdefault("JWT_SECRET", "test-secret-for-pytest-only-0123456789")

from datetime import datetime, timedelta, timezone  # noqa: E402

import boto3  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from moto import mock_aws  # noqa: E402

from app.main import app  # noqa: E402
from app.users import (  # noqa: E402
    DynamoUserRepository,
    InMemoryUserRepository,
    UserAlreadyExists,
    get_user_repository,
)


@pytest.fixture
def client():
    repo = InMemoryUserRepository()
    app.dependency_overrides[get_user_repository] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


def signup(client, user_id="user01", password="drawing123"):
    return client.post("/auth/signup", json={"user_id": user_id, "password": password})


def login(client, user_id="user01", password="drawing123"):
    return client.post("/auth/login", json={"user_id": user_id, "password": password})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_signup_and_login(client):
    response = signup(client)
    assert response.status_code == 201
    assert response.json() == {"user_id": "user01"}

    response = login(client)
    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == "user01"
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["access_token"]


def test_signup_normalizes_user_id(client):
    response = signup(client, user_id="  User01 ")
    assert response.status_code == 201
    assert response.json()["user_id"] == "user01"
    assert login(client, user_id="USER01").status_code == 200


def test_duplicate_signup_returns_409(client):
    signup(client)
    response = signup(client)
    assert response.status_code == 409
    assert response.json()["error"]["type"] == "user_exists"


@pytest.mark.parametrize("user_id", ["abc", "a" * 21, "user-01", "유저01", "user 01"])
def test_invalid_user_id_returns_400(client, user_id):
    response = signup(client, user_id=user_id)
    assert response.status_code == 400
    assert response.json()["error"]["type"] == "invalid_input"


@pytest.mark.parametrize("password", ["short1", "onlyletters", "12345678", "a1" * 33])
def test_weak_password_returns_400(client, password):
    response = signup(client, password=password)
    assert response.status_code == 400
    assert "비밀번호" in response.json()["error"]["message"]


def test_password_hash_is_not_plain_text():
    repo = InMemoryUserRepository()
    app.dependency_overrides[get_user_repository] = lambda: repo
    try:
        TestClient(app).post("/auth/signup", json={"user_id": "user02", "password": "drawing123"})
        stored = repo.get_password_hash("user02")
        assert stored and stored != "drawing123" and stored.startswith("$2")
    finally:
        app.dependency_overrides.clear()


def test_wrong_password_and_unknown_user_look_the_same(client):
    signup(client)
    wrong = login(client, password="wrong12345")
    unknown = login(client, user_id="nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_me_with_valid_token(client):
    signup(client)
    token = login(client).json()["access_token"]
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json() == {"user_id": "user01"}


@pytest.mark.parametrize(
    "header",
    [None, "Bearer", "Bearer not-a-token", "Basic abc"],
)
def test_me_rejects_missing_or_bad_token(client, header):
    headers = {"Authorization": header} if header else {}
    response = client.get("/auth/me", headers=headers)
    assert response.status_code == 401


def test_me_rejects_expired_token(client):
    signup(client)
    expired = jwt.encode(
        {"sub": "user01", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert response.json()["error"]["type"] == "token_expired"


def test_me_rejects_token_signed_with_other_key(client):
    signup(client)
    forged = jwt.encode(
        {"sub": "user01", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "another-secret-key-that-is-long-enough",
        algorithm="HS256",
    )
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


@mock_aws
def test_dynamo_repository_conditional_create():
    boto3.client("dynamodb", region_name="ap-northeast-2").create_table(
        TableName="doodle-users",
        KeySchema=[{"AttributeName": "user_id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "user_id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    repo = DynamoUserRepository("doodle-users", "ap-northeast-2")

    repo.create("user01", "hash-value")
    assert repo.exists("user01")
    assert repo.get_password_hash("user01") == "hash-value"
    assert repo.get_password_hash("nobody") is None

    with pytest.raises(UserAlreadyExists):
        repo.create("user01", "other-hash")


def test_file_repository_keeps_users_after_restart(tmp_path):
    from app.users import FileUserRepository

    path = tmp_path / "users.json"
    FileUserRepository(str(path)).create("user01", "hash-value")

    # 새 객체(= 서버 재시작)로 읽어도 남아 있다
    reopened = FileUserRepository(str(path))
    assert reopened.exists("user01")
    assert reopened.get_password_hash("user01") == "hash-value"

    with pytest.raises(UserAlreadyExists):
        reopened.create("user01", "other")

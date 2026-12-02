"""회원가입·로그인 API.

POST /auth/signup  {user_id, password}  → 201 {user_id}
POST /auth/login   {user_id, password}  → 200 {access_token, token_type, expires_in, user_id}
GET  /auth/me      Authorization: Bearer → 200 {user_id}
"""

import json
import logging
import re

import jwt
from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, field_validator

from app.errors import ApiError
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password_or_dummy,
)
from app.users import UserAlreadyExists, UserRepository, get_user_repository

logger = logging.getLogger("catchcatch.auth")


def log_event(event: str, user_id: str) -> None:
    # 비밀번호·토큰은 절대 남기지 않는다
    logger.info(json.dumps({"event": event, "user_id": user_id[:40]}, ensure_ascii=False))

router = APIRouter(prefix="/auth", tags=["auth"])

USER_ID_PATTERN = re.compile(r"^[a-z0-9_]{4,20}$")


class SignupRequest(BaseModel):
    user_id: str
    password: str

    @field_validator("user_id")
    @classmethod
    def check_user_id(cls, value: str) -> str:
        value = value.strip().lower()
        if not USER_ID_PATTERN.fullmatch(value):
            raise ValueError("아이디는 영문 소문자·숫자·밑줄(_) 4~20자로 입력해주세요.")
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        if not 8 <= len(value) <= 64:
            raise ValueError("비밀번호는 8~64자로 입력해주세요.")
        if not re.search(r"[A-Za-z]", value) or not re.search(r"[0-9]", value):
            raise ValueError("비밀번호에 영문과 숫자를 모두 포함해주세요.")
        # bcrypt는 72바이트까지만 쓰므로 한글 등 멀티바이트 문자로 넘치지 않게 막는다
        if len(value.encode("utf-8")) > 72:
            raise ValueError("비밀번호가 너무 깁니다.")
        return value


class LoginRequest(BaseModel):
    user_id: str
    password: str

    @field_validator("user_id")
    @classmethod
    def normalize_user_id(cls, value: str) -> str:
        return value.strip().lower()


class SignupResponse(BaseModel):
    user_id: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str


class MeResponse(BaseModel):
    user_id: str


def get_current_user(
    authorization: str | None = Header(default=None),
    users: UserRepository = Depends(get_user_repository),
) -> str:
    """Authorization: Bearer <토큰>을 확인하고 user_id를 돌려준다. 다른 API에서도 재사용."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "unauthorized", "로그인이 필요합니다.")

    token = authorization.split(" ", 1)[1].strip()

    try:
        user_id = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise ApiError(401, "token_expired", "로그인이 만료되었습니다. 다시 로그인해주세요.")
    except jwt.InvalidTokenError:
        raise ApiError(401, "unauthorized", "로그인 정보가 올바르지 않습니다.")

    # 탈퇴·삭제된 계정의 토큰은 거절
    if not users.exists(user_id):
        raise ApiError(401, "unauthorized", "로그인 정보가 올바르지 않습니다.")

    return user_id


@router.post("/signup", status_code=201, response_model=SignupResponse)
def signup(body: SignupRequest, users: UserRepository = Depends(get_user_repository)):
    try:
        users.create(body.user_id, hash_password(body.password))
    except UserAlreadyExists:
        raise ApiError(409, "user_exists", "이미 사용 중인 아이디입니다.")

    log_event("signup", body.user_id)
    return SignupResponse(user_id=body.user_id)


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, users: UserRepository = Depends(get_user_repository)):
    password_hash = users.get_password_hash(body.user_id)

    # 아이디가 없는 경우와 비밀번호가 틀린 경우를 구분하지 않는다
    if not verify_password_or_dummy(body.password, password_hash):
        log_event("login_failed", body.user_id)
        raise ApiError(401, "invalid_credentials", "아이디 또는 비밀번호가 올바르지 않습니다.")

    token, expires_in = create_access_token(body.user_id)
    log_event("login", body.user_id)

    return LoginResponse(access_token=token, expires_in=expires_in, user_id=body.user_id)


@router.get("/me", response_model=MeResponse)
def me(user_id: str = Depends(get_current_user)):
    return MeResponse(user_id=user_id)

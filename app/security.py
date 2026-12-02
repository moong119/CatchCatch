"""비밀번호 해시(bcrypt)와 로그인 토큰(JWT)."""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import get_jwt_secret, get_settings

JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# 존재하지 않는 아이디로 로그인할 때도 같은 시간이 걸리게 하는 더미 해시
_DUMMY_HASH = hash_password("dummy-password-for-timing")


def verify_password_or_dummy(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        verify_password(password, _DUMMY_HASH)
        return False
    return verify_password(password, password_hash)


def create_access_token(user_id: str) -> tuple[str, int]:
    """토큰과 유효 시간(초)을 돌려준다."""
    ttl_seconds = get_settings().token_ttl_minutes * 60
    now = datetime.now(timezone.utc)

    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
    }

    token = jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)
    return token, ttl_seconds


def decode_access_token(token: str) -> str:
    """유효하면 user_id를 돌려주고, 아니면 jwt.InvalidTokenError를 낸다."""
    payload = jwt.decode(
        token,
        get_jwt_secret(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
    return payload["sub"]

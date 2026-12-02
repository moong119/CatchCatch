"""환경 변수로 받는 설정값.

로컬 개발:  run_local.ps1 실행 (STORAGE_BACKEND=file, SERVE_WEB=1)
Lambda 배포: STORAGE_BACKEND=dynamodb, USERS_TABLE=doodle-users,
             JWT_SECRET_PARAM=/catchcatch/jwt-secret (SSM SecureString)
"""

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    storage_backend: str
    users_table: str
    jwt_secret: str
    jwt_secret_param: str
    token_ttl_minutes: int
    allowed_origins: tuple
    aws_region: str
    serve_web: bool
    local_data_dir: str


@lru_cache
def get_settings() -> Settings:
    origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500")

    return Settings(
        storage_backend=os.getenv("STORAGE_BACKEND", "dynamodb"),
        users_table=os.getenv("USERS_TABLE", "doodle-users"),
        jwt_secret=os.getenv("JWT_SECRET", ""),
        jwt_secret_param=os.getenv("JWT_SECRET_PARAM", ""),
        token_ttl_minutes=int(os.getenv("TOKEN_TTL_MINUTES", "720")),
        allowed_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        aws_region=os.getenv("AWS_REGION", "ap-northeast-2"),
        serve_web=os.getenv("SERVE_WEB", "0") == "1",
        local_data_dir=os.getenv("LOCAL_DATA_DIR", "local_data"),
    )


@lru_cache
def get_jwt_secret() -> str:
    """JWT 서명 키. SSM 파라미터가 지정돼 있으면 거기서 한 번만 읽어 둔다."""
    settings = get_settings()

    if settings.jwt_secret_param:
        import boto3

        ssm = boto3.client("ssm", region_name=settings.aws_region)
        response = ssm.get_parameter(Name=settings.jwt_secret_param, WithDecryption=True)
        return response["Parameter"]["Value"]

    if settings.jwt_secret:
        return settings.jwt_secret

    raise RuntimeError("JWT_SECRET 또는 JWT_SECRET_PARAM 환경 변수가 필요합니다.")

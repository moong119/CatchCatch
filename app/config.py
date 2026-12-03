"""환경 변수로 받는 설정값.

로컬 개발:  run_local.ps1 실행 (STORAGE_BACKEND=file, SERVE_WEB=1)
            Gemini API 키는 local_data/gemini-api-key.txt 에 넣는다.
Lambda 배포: STORAGE_BACKEND=dynamodb, USERS_TABLE=doodle-users,
             JWT_SECRET_PARAM=/catchcatch/jwt-secret (SSM SecureString),
             GEMINI_API_KEY_PARAM=/catchcatch/gemini-api-key (SSM SecureString),
             DATA_BUCKET=<그림 저장 버킷>, REQUESTS_TABLE, HASHES_TABLE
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
    # AI
    ai_provider: str
    gemini_api_key: str
    gemini_api_key_param: str
    gemini_model: str
    gemini_fallback_model: str
    ai_timeout_seconds: float
    pass_min_score: int
    labels_file: str
    # 그림·결과 저장 (배포)
    data_bucket: str
    requests_table: str
    hashes_table: str
    presign_ttl_seconds: int
    retention_days: int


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
        ai_provider=os.getenv("AI_PROVIDER", "gemini").lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_api_key_param=os.getenv("GEMINI_API_KEY_PARAM", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash"),
        # 기본 모델이 붐벼서(503 등) 못 쓸 때 대신 쓰는 모델. 빈 값이면 대체하지 않는다.
        gemini_fallback_model=os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite").strip(),
        ai_timeout_seconds=float(os.getenv("AI_TIMEOUT_SECONDS", "12")),
        pass_min_score=int(os.getenv("PASS_MIN_SCORE", "50")),
        labels_file=os.getenv("LABELS_FILE", ""),
        data_bucket=os.getenv("DATA_BUCKET", ""),
        requests_table=os.getenv("REQUESTS_TABLE", "doodle-requests"),
        hashes_table=os.getenv("HASHES_TABLE", "doodle-image-hashes"),
        presign_ttl_seconds=int(os.getenv("PRESIGN_TTL_SECONDS", "600")),
        retention_days=int(os.getenv("RETENTION_DAYS", "30")),
    )


@lru_cache
def _read_ssm_parameter(name: str) -> str:
    import boto3

    ssm = boto3.client("ssm", region_name=get_settings().aws_region)
    response = ssm.get_parameter(Name=name, WithDecryption=True)
    return response["Parameter"]["Value"].strip()


@lru_cache
def get_jwt_secret() -> str:
    """JWT 서명 키. SSM 파라미터가 지정돼 있으면 거기서 한 번만 읽어 둔다."""
    settings = get_settings()

    if settings.jwt_secret_param:
        return _read_ssm_parameter(settings.jwt_secret_param)

    if settings.jwt_secret:
        return settings.jwt_secret

    raise RuntimeError("JWT_SECRET 또는 JWT_SECRET_PARAM 환경 변수가 필요합니다.")


def get_gemini_api_key() -> str:
    """Gemini API 키. 없으면 빈 문자열 (채점 API가 503을 돌려준다)."""
    settings = get_settings()

    if settings.gemini_api_key_param:
        return _read_ssm_parameter(settings.gemini_api_key_param)

    return settings.gemini_api_key

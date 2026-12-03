"""제시어·채점·기록 API.

GET    /prompts                        제시어 전체 목록 (40개)
GET    /prompt?exclude=apple,cat       제시어 하나 무작위 (exclude는 최근에 받은 것 제외)
POST   /predict                        그림 채점 → 합격 여부와 상위 3개 점수
GET    /users/me/history               내 기록 목록 (최신순)
DELETE /users/me/history/{request_id}  기록 하나 삭제
DELETE /users/me/history               내 기록 전체 삭제
"""

import json
import logging
import random
import re
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.ai import (
    AiError,
    AiOutputError,
    Classifier,
    get_classifier,
    get_label_set_dependency,
)
from app.auth import get_current_user
from app.config import get_settings
from app.errors import ApiError
from app.images import check_image
from app.judge import REASON_MESSAGES, InvalidAiOutput, judge, validate_ai_output
from app.labels import LabelSet
from app.storage import SubmissionStore, get_submission_store

logger = logging.getLogger("catchcatch.predict")

router = APIRouter(tags=["drawings"])

REQUEST_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
MAX_AI_ATTEMPTS = 2  # 형식이 틀린 응답이면 한 번 더 요청


# ---------------------------------------------------------------- 응답 모델

class PromptItem(BaseModel):
    label: str
    name: str


class PromptListResponse(BaseModel):
    version: str
    prompts: list[PromptItem]


class PredictRequest(BaseModel):
    image_base64: str
    prompt_label: str


class Prediction(BaseModel):
    label: str
    name: str
    score: int


class PredictResponse(BaseModel):
    request_id: str
    prompt_label: str
    prompt_name: str
    passed: bool
    reason: str
    message: str
    top_score: int
    top3: list[Prediction]
    min_score: int
    ai_model: str
    prompt_version: str
    latency_ms: int
    created_at: str


class HistoryItem(PredictResponse):
    image_url: str


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
    count: int


class DeleteResponse(BaseModel):
    deleted: int


# ---------------------------------------------------------------- 로그

def log_and_metrics(record: dict) -> None:
    """구조화 로그 한 줄 + CloudWatch 지표(EMF). EMF는 로그만으로 지표가 만들어져 별도 권한이 필요 없다."""
    logger.info(json.dumps({"event": "predict", **record}, ensure_ascii=False, default=str))

    emf = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [{
                "Namespace": "CatchCatch",
                "Dimensions": [["Status"]],
                "Metrics": [
                    {"Name": "LatencyMs", "Unit": "Milliseconds"},
                    {"Name": "AiLatencyMs", "Unit": "Milliseconds"},
                    {"Name": "Requests", "Unit": "Count"},
                ],
            }],
        },
        "Status": record.get("status", "unknown"),
        "LatencyMs": record.get("latency_ms", 0),
        "AiLatencyMs": record.get("ai_latency_ms", 0),
        "Requests": 1,
    }
    print(json.dumps(emf), flush=True)


# ---------------------------------------------------------------- 제시어

@router.get("/prompts", response_model=PromptListResponse)
def list_prompts(label_set: LabelSet = Depends(get_label_set_dependency)):
    return PromptListResponse(
        version=label_set.version,
        prompts=[PromptItem(label=l.id, name=l.ko) for l in label_set.labels],
    )


@router.get("/prompt", response_model=PromptItem)
def random_prompt(
    exclude: str = Query(default="", description="쉼표로 구분한 제외할 label"),
    label_set: LabelSet = Depends(get_label_set_dependency),
):
    excluded = {item.strip() for item in exclude.split(",") if item.strip()}
    available = [l for l in label_set.labels if l.id not in excluded]

    # 다 받았으면 처음부터 다시
    if not available:
        available = list(label_set.labels)

    chosen = random.choice(available)
    return PromptItem(label=chosen.id, name=chosen.ko)


# ---------------------------------------------------------------- 채점

def _to_response(record: dict) -> dict:
    return {key: record[key] for key in PredictResponse.model_fields if key in record}


@router.post("/predict", response_model=PredictResponse)
def predict(
    body: PredictRequest,
    user_id: str = Depends(get_current_user),
    store: SubmissionStore = Depends(get_submission_store),
    label_set: LabelSet = Depends(get_label_set_dependency),
):
    started = time.perf_counter()
    request_id = uuid.uuid4().hex
    settings = get_settings()

    log = {
        "request_id": request_id,
        "user_id": user_id,
        "prompt_label": body.prompt_label,
        "prompt_version": label_set.prompt_version,
        "status": "error",
        "error_type": None,
        "ai_model": None,
        "passed": None,
        "top_score": None,
        "ai_latency_ms": 0,
        "retry_count": 0,
        "latency_ms": 0,
    }

    try:
        # 1) 입력 검사 (AI를 부르기 전에 걸러서 비용 절약)
        if label_set.get(body.prompt_label) is None:
            raise ApiError(400, "invalid_prompt", "알 수 없는 제시어입니다.")

        image = check_image(body.image_base64)

        if store.has_hash(user_id, image.sha256):
            raise ApiError(400, "duplicate_drawing", "이미 제출한 그림과 똑같은 그림입니다. 새로 그려주세요.")

        # 2) AI 호출 — [제시어 리스트, 그림]만 보낸다
        try:
            classifier: Classifier = get_classifier()
        except AiError as error:
            raise ApiError(error.status_code, error.error_type, error.message) from None

        log["ai_model"] = classifier.model_name
        top3 = None
        ai_started = time.perf_counter()

        for attempt in range(1, MAX_AI_ATTEMPTS + 1):
            log["retry_count"] = attempt - 1
            try:
                raw = classifier.classify(image.png_bytes, label_set)
                log["ai_model"] = getattr(classifier, "last_model", classifier.model_name)
                top3 = validate_ai_output(raw, label_set.ids)
                break
            except (AiOutputError, InvalidAiOutput) as error:
                logger.warning(json.dumps({
                    "event": "ai_invalid_output", "request_id": request_id,
                    "attempt": attempt, "detail": str(error)[:200],
                }, ensure_ascii=False))
            except AiError as error:
                log["ai_latency_ms"] = int((time.perf_counter() - ai_started) * 1000)
                if error.detail:
                    log["error_detail"] = error.detail[:300]
                raise ApiError(error.status_code, error.error_type, error.message) from None

        log["ai_latency_ms"] = int((time.perf_counter() - ai_started) * 1000)

        if top3 is None:
            raise ApiError(502, "ai_invalid_output", "AI 응답 형식이 올바르지 않아 채점하지 못했습니다. 다시 시도해주세요.")

        # 3) 판정 — 합격 여부는 AI가 아니라 서버 규칙이 정한다
        verdict = judge(top3, body.prompt_label, settings.pass_min_score)

        # 4) 같은 그림 중복 제출 방지 (동시에 두 번 눌러도 한 번만 통과)
        if not store.claim_hash(user_id, image.sha256, request_id):
            raise ApiError(400, "duplicate_drawing", "이미 제출한 그림과 똑같은 그림입니다. 새로 그려주세요.")

        # 5) 저장
        created_at = datetime.now(timezone.utc).isoformat()
        latency_ms = int((time.perf_counter() - started) * 1000)

        record = {
            "request_id": request_id,
            "user_id": user_id,
            "prompt_label": body.prompt_label,
            "prompt_name": label_set.name(body.prompt_label),
            "passed": verdict.passed,
            "reason": verdict.reason,
            "message": REASON_MESSAGES[verdict.reason],
            "top_score": verdict.top3[0].score,
            "top3": [
                {"label": c.label, "name": label_set.name(c.label), "score": c.score}
                for c in verdict.top3
            ],
            "min_score": settings.pass_min_score,
            "ai_model": log["ai_model"],
            "prompt_version": label_set.prompt_version,
            "latency_ms": latency_ms,
            "created_at": created_at,
            "image_sha256": image.sha256,
        }

        try:
            store.save_drawing(user_id, request_id, image.png_bytes)
            store.save_result(user_id, request_id, record)
        except Exception:
            store.release_hash(user_id, image.sha256)
            raise

        log.update(status="success", passed=verdict.passed, top_score=record["top_score"], latency_ms=latency_ms)
        return _to_response(record)

    except ApiError as error:
        log["error_type"] = error.error_type
        log["status_code"] = error.status_code
        raise

    finally:
        if not log["latency_ms"]:
            log["latency_ms"] = int((time.perf_counter() - started) * 1000)
        log_and_metrics(log)
        try:
            store.log_request(log)
        except Exception:  # 운영 기록 실패가 사용자 응답을 막지 않게
            logger.exception("request log write failed")


# ---------------------------------------------------------------- 기록

def _check_request_id(request_id: str) -> None:
    if not REQUEST_ID_PATTERN.fullmatch(request_id):
        raise ApiError(404, "not_found", "기록을 찾을 수 없습니다.")


@router.get("/users/me/history", response_model=HistoryResponse)
def history(
    user_id: str = Depends(get_current_user),
    store: SubmissionStore = Depends(get_submission_store),
):
    items = []
    for record in store.list_results(user_id):
        item = _to_response(record)
        item["image_url"] = store.drawing_url(user_id, record["request_id"])
        items.append(item)

    return HistoryResponse(items=items, count=len(items))


@router.delete("/users/me/history/{request_id}", response_model=DeleteResponse)
def delete_one(
    request_id: str,
    user_id: str = Depends(get_current_user),
    store: SubmissionStore = Depends(get_submission_store),
):
    _check_request_id(request_id)

    record = store.delete(user_id, request_id)
    if record is None:
        raise ApiError(404, "not_found", "기록을 찾을 수 없습니다.")

    # 지운 그림은 다시 제출할 수 있게
    if record.get("image_sha256"):
        store.release_hash(user_id, record["image_sha256"])

    return DeleteResponse(deleted=1)


@router.delete("/users/me/history", response_model=DeleteResponse)
def delete_all(
    user_id: str = Depends(get_current_user),
    store: SubmissionStore = Depends(get_submission_store),
):
    deleted = 0
    for record in store.list_results(user_id):
        store.delete(user_id, record["request_id"])
        if record.get("image_sha256"):
            store.release_hash(user_id, record["image_sha256"])
        deleted += 1

    return DeleteResponse(deleted=deleted)

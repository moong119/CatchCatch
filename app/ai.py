"""생성형 AI 호출 (Gemini).

- GeminiClassifier: Gemini API(generateContent, REST)를 표준 라이브러리로 호출한다.
  추가 SDK가 필요 없어서 Lambda 패키지가 가볍다.
- FakeClassifier: API 키 없이 흐름만 시험할 때 쓰는 가짜 AI (AI_PROVIDER=fake).

AI에는 [제시어 리스트, 그림]만 보낸다. 제시어(정답)는 보내지 않는다.
"""

import base64
import hashlib
import json
import logging
import random
import socket
import time
import urllib.error
import urllib.request
from functools import lru_cache
from typing import Protocol

from app.config import get_gemini_api_key, get_settings
from app.labels import LabelSet, get_label_set

logger = logging.getLogger("catchcatch.ai")

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class AiError(Exception):
    """AI 호출 실패. error_type은 API 응답의 error.type으로 쓰인다."""

    def __init__(self, error_type: str, message: str, status_code: int, detail: str | None = None) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.message = message
        self.status_code = status_code
        self.detail = detail  # 원인(서버 로그용, 사용자에게는 보내지 않음)


class AiNotConfigured(AiError):
    def __init__(self) -> None:
        super().__init__(
            "ai_not_configured",
            "AI API 키가 설정되지 않았습니다. local_data/gemini-api-key.txt 를 확인하세요.",
            503,
        )


class AiTimeout(AiError):
    def __init__(self) -> None:
        super().__init__("ai_timeout", "AI 응답이 늦어 채점하지 못했습니다. 다시 시도해주세요.", 504)


class AiOutputError(Exception):
    """AI가 응답은 했지만 JSON으로 읽을 수 없다 (재요청 대상)."""


class Classifier(Protocol):
    model_name: str

    def classify(self, png_bytes: bytes, label_set: LabelSet) -> dict: ...


def build_response_schema(label_ids) -> dict:
    return {
        "type": "object",
        "properties": {
            "top3": {
                "type": "array",
                "minItems": 3,
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string", "enum": list(label_ids)},
                        "score": {"type": "integer", "minimum": 0, "maximum": 100},
                    },
                    "required": ["label", "score"],
                },
            }
        },
        "required": ["top3"],
    }


class GeminiClassifier:
    # JSON 스키마를 넘기는 필드 이름이 API 버전에 따라 다를 수 있어 순서대로 시도한다.
    # (responseJsonSchema → responseSchema → 스키마 없이 JSON만)
    SCHEMA_MODES = ("responseJsonSchema", "responseSchema", "none")

    def __init__(self, api_key: str, model: str, timeout: float, fallback_model: str | None = None) -> None:
        self._api_key = api_key
        self.model_name = model
        self.fallback_model = fallback_model if fallback_model and fallback_model != model else None
        self.last_model = model  # 마지막 채점에 실제로 쓴 모델 (기록용)
        self._timeout = timeout
        self._schema_mode_index = 0

    def _body(self, png_bytes: bytes, label_set: LabelSet) -> dict:
        generation_config = {
            "responseMimeType": "application/json",
            "temperature": 0,
            "maxOutputTokens": 2048,  # 생각(thinking) 토큰이 포함되는 모델도 있어 넉넉히
        }

        mode = self.SCHEMA_MODES[self._schema_mode_index]
        if mode != "none":
            generation_config[mode] = build_response_schema(label_set.ids)

        return {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png_bytes).decode("ascii")}},
                        {"text": label_set.instruction()},
                    ],
                }
            ],
            "generationConfig": generation_config,
        }

    def _post(self, body: dict, model: str) -> dict:
        request = urllib.request.Request(
            GEMINI_ENDPOINT.format(model=model),
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": self._api_key},
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:500]
            raise _GeminiHttpError(error.code, detail) from None
        except (TimeoutError, socket.timeout):
            raise AiTimeout() from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise AiTimeout() from None
            raise AiError("ai_unreachable", "AI 서버에 연결할 수 없습니다.", 502, str(error.reason)[:300]) from None

    # Gemini가 일시적으로 바쁠 때(500/502/503) 잠깐 쉬었다가 다시 보내는 횟수 (마지막 모델에서만)
    TRANSIENT_RETRIES = 2
    TRANSIENT_WAIT_SECONDS = 1.5
    # 기본 모델이 바쁘다고 답하면 이 시간 동안은 바로 대체 모델로 보낸다 (매번 기다리지 않게)
    BUSY_COOLDOWN_SECONDS = 60

    def classify(self, png_bytes: bytes, label_set: LabelSet) -> dict:
        models = [self.model_name]
        if self.fallback_model:
            if _is_busy(self.model_name):
                models = [self.fallback_model]
            else:
                models.append(self.fallback_model)

        for index, model in enumerate(models):
            is_last = index == len(models) - 1
            try:
                payload = self._request(png_bytes, label_set, model, retry_when_busy=is_last)
            except _GeminiHttpError as error:
                if error.status in BUSY_STATUSES and not is_last:
                    _mark_busy(model, self.BUSY_COOLDOWN_SECONDS)
                    logger.warning("Gemini 모델 %s 이(가) 바빠서 %s 로 넘어갑니다.", model, models[index + 1])
                    continue
                raise error.to_ai_error() from None

            self.last_model = model
            return parse_gemini_response(payload)

        raise AssertionError("unreachable")

    def _request(self, png_bytes: bytes, label_set: LabelSet, model: str, retry_when_busy: bool) -> dict:
        transient_left = self.TRANSIENT_RETRIES if retry_when_busy else 0
        while True:
            try:
                return self._post(self._body(png_bytes, label_set), model)
            except _GeminiHttpError as error:
                logger.warning("Gemini HTTP %s (%s): %s", error.status, model, error.detail)
                # 스키마 필드를 모르는 모델·버전이면 다음 방식으로 다시 시도
                if error.status == 400 and self._schema_mode_index < len(self.SCHEMA_MODES) - 1 and (
                    "schema" in error.detail.lower() or "unknown name" in error.detail.lower()
                ):
                    self._schema_mode_index += 1
                    continue
                if error.status in BUSY_STATUSES and transient_left > 0:
                    transient_left -= 1
                    time.sleep(self.TRANSIENT_WAIT_SECONDS)
                    continue
                raise


BUSY_STATUSES = (500, 502, 503)

# 모델별 "바쁨" 표시 (서버 프로세스 안에서 요청끼리 공유)
_busy_until: dict[str, float] = {}


def _is_busy(model: str) -> bool:
    return time.monotonic() < _busy_until.get(model, 0.0)


def _mark_busy(model: str, seconds: float) -> None:
    _busy_until[model] = time.monotonic() + seconds


class _GeminiHttpError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"Gemini HTTP {status}: {detail}")
        self.status = status
        self.detail = detail

    def to_ai_error(self) -> AiError:
        detail = f"HTTP {self.status}: {self.detail}"
        if self.status == 429:
            return AiError("ai_rate_limited", "AI 사용량이 많아 잠시 후 다시 시도해주세요.", 503, detail)
        if self.status in (401, 403):
            return AiError("ai_auth_failed", "AI API 키가 올바르지 않거나 권한이 없습니다.", 500, detail)
        if self.status == 404:
            return AiError("ai_model_not_found", "AI 모델 이름을 찾을 수 없습니다. GEMINI_MODEL을 확인하세요.", 500, detail)
        if self.status == 400:
            return AiError("ai_bad_request", "AI 요청 형식 오류입니다.", 502, detail)
        if self.status in (500, 502, 503):
            return AiError("ai_upstream_error", "AI 서버가 잠시 바빠요. 조금 뒤 다시 제출해주세요.", 503, detail)
        return AiError("ai_upstream_error", "AI 서버 오류로 채점하지 못했습니다.", 502, detail)


def parse_gemini_response(payload: dict) -> dict:
    """generateContent 응답에서 모델이 쓴 JSON 텍스트를 꺼내 dict로 돌려준다."""
    feedback = payload.get("promptFeedback") or {}
    if feedback.get("blockReason"):
        raise AiOutputError(f"요청이 차단되었습니다: {feedback['blockReason']}")

    candidates = payload.get("candidates") or []
    if not candidates:
        raise AiOutputError("AI 응답에 후보가 없습니다.")

    parts = (candidates[0].get("content") or {}).get("parts") or []
    # 생각(thought) 부분은 빼고 실제 답변만 이어 붙인다
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))

    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):] if "{" in text else text

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
        raise AiOutputError("AI 응답을 JSON으로 읽을 수 없습니다.") from None


class FakeClassifier:
    """API 키 없이 흐름을 시험하기 위한 가짜 AI. 그림 내용과 무관하게 점수를 만든다."""

    model_name = "fake-classifier"

    def classify(self, png_bytes: bytes, label_set: LabelSet) -> dict:
        seed = int(hashlib.sha256(png_bytes).hexdigest()[:8], 16)
        rng = random.Random(seed)
        labels = rng.sample(list(label_set.ids), 3)
        scores = sorted((rng.randint(10, 95) for _ in range(3)), reverse=True)
        time.sleep(0.3)
        return {"top3": [{"label": l, "score": s} for l, s in zip(labels, scores)]}


@lru_cache
def get_classifier() -> Classifier:
    settings = get_settings()

    if settings.ai_provider == "fake":
        return FakeClassifier()

    api_key = get_gemini_api_key()
    if not api_key:
        raise AiNotConfigured()

    return GeminiClassifier(
        api_key, settings.gemini_model, settings.ai_timeout_seconds, settings.gemini_fallback_model
    )


def get_label_set_dependency() -> LabelSet:
    return get_label_set()

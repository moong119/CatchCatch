"""제시어·채점·기록 API와 판정 규칙 테스트. (실제 Gemini는 부르지 않는다)"""

import base64
import io
import json
import os

os.environ.setdefault("STORAGE_BACKEND", "memory")
os.environ.setdefault("JWT_SECRET", "test-secret-for-pytest-only-0123456789")

import boto3  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from moto import mock_aws  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from app import ai as ai_module  # noqa: E402
from app.ai import AiError, AiOutputError, AiTimeout, GeminiClassifier, parse_gemini_response  # noqa: E402
from app.judge import InvalidAiOutput, judge, validate_ai_output  # noqa: E402
from app.labels import get_label_set  # noqa: E402
from app.main import app  # noqa: E402
from app.storage import AwsSubmissionStore, InMemorySubmissionStore, get_submission_store  # noqa: E402
from app.users import InMemoryUserRepository, get_user_repository  # noqa: E402

LABELS = get_label_set()


# ---------------------------------------------------------------- 도우미

def png_data_url(seed: int = 0, blank: bool = False) -> str:
    image = Image.new("RGB", (700, 400), "white")
    if not blank:
        draw = ImageDraw.Draw(image)
        draw.ellipse((200 + seed, 100, 400 + seed, 300), outline="black", width=6)
        draw.line((300, 100, 320 + seed, 40), fill="black", width=6)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


class ScriptedClassifier:
    """정해 둔 응답을 차례로 돌려주는 가짜 AI."""

    model_name = "scripted-test"

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = 0
        self.last_instruction = ""

    def classify(self, png_bytes, label_set):
        self.calls += 1
        self.last_instruction = label_set.instruction()
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        return response


def top3(*pairs):
    return {"top3": [{"label": l, "score": s} for l, s in pairs]}


@pytest.fixture
def env():
    users = InMemoryUserRepository()
    store = InMemorySubmissionStore()
    state = {"classifier": ScriptedClassifier(top3(("apple", 90), ("banana", 40), ("cake", 10)))}

    app.dependency_overrides[get_user_repository] = lambda: users
    app.dependency_overrides[get_submission_store] = lambda: store
    app.dependency_overrides[ai_module.get_label_set_dependency] = lambda: LABELS
    original = ai_module.get_classifier

    def fake_get_classifier():
        if isinstance(state["classifier"], Exception):
            raise state["classifier"]
        return state["classifier"]

    import app.drawings as drawings_module
    drawings_module.get_classifier = fake_get_classifier

    client = TestClient(app)

    def login(user_id="user01"):
        client.post("/auth/signup", json={"user_id": user_id, "password": "drawing123"})
        token = client.post("/auth/login", json={"user_id": user_id, "password": "drawing123"}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    yield {"client": client, "store": store, "state": state, "login": login}

    drawings_module.get_classifier = original
    app.dependency_overrides.clear()


def submit(env, headers, prompt="apple", seed=0, blank=False, image=None):
    return env["client"].post(
        "/predict",
        headers=headers,
        json={"image_base64": image or png_data_url(seed, blank), "prompt_label": prompt},
    )


# ---------------------------------------------------------------- 판정 규칙

IDS = LABELS.ids


def test_judge_pass():
    verdict = judge(validate_ai_output(top3(("apple", 80), ("banana", 30), ("cake", 5)), IDS), "apple")
    assert verdict.passed and verdict.reason == "pass"


def test_judge_low_score_fails():
    verdict = judge(validate_ai_output(top3(("apple", 49), ("banana", 30), ("cake", 5)), IDS), "apple")
    assert not verdict.passed and verdict.reason == "low_score"


def test_judge_exactly_min_score_passes():
    assert judge(validate_ai_output(top3(("apple", 50), ("banana", 30), ("cake", 5)), IDS), "apple").passed


def test_judge_tied_first_fails():
    verdict = judge(validate_ai_output(top3(("banana", 80), ("apple", 80), ("cake", 5)), IDS), "apple")
    assert not verdict.passed and verdict.reason == "tied_top"


def test_judge_three_way_tie_with_prompt_last_is_tie():
    verdict = judge(validate_ai_output(top3(("banana", 70), ("cake", 70), ("apple", 70)), IDS), "apple")
    assert verdict.reason == "tied_top"


def test_judge_tie_between_other_labels_is_wrong_top():
    verdict = judge(validate_ai_output(top3(("banana", 80), ("cake", 80), ("apple", 70)), IDS), "apple")
    assert verdict.reason == "wrong_top"


def test_judge_wrong_top_fails():
    verdict = judge(validate_ai_output(top3(("banana", 90), ("apple", 60), ("cake", 5)), IDS), "apple")
    assert not verdict.passed and verdict.reason == "wrong_top"


def test_validate_sorts_by_score_itself():
    result = validate_ai_output(top3(("cake", 10), ("apple", 90), ("banana", 40)), IDS)
    assert [c.label for c in result] == ["apple", "banana", "cake"]


@pytest.mark.parametrize("bad", [
    top3(("apple", 90), ("apple", 40), ("cake", 10)),          # 중복 클래스
    top3(("apple", 90), ("tiger", 40), ("cake", 10)),          # 목록 밖
    top3(("apple", 90), ("banana", 40)),                       # 2개
    top3(("apple", 90), ("banana", 140), ("cake", 10)),        # 범위 밖
    top3(("apple", 90.5), ("banana", 40), ("cake", 10)),       # 소수
    top3(("apple", True), ("banana", 40), ("cake", 10)),       # bool
    {"top3": "apple"},
    {"result": []},
    ["apple"],
])
def test_validate_rejects_bad_output(bad):
    with pytest.raises(InvalidAiOutput):
        validate_ai_output(bad, IDS)


# ---------------------------------------------------------------- 제시어

def test_prompts_list_has_40(env):
    body = env["client"].get("/prompts").json()
    assert len(body["prompts"]) == 40
    assert {"label": "apple", "name": "사과"} in body["prompts"]


def test_random_prompt_respects_exclude(env):
    all_ids = [p["label"] for p in env["client"].get("/prompts").json()["prompts"]]
    exclude = ",".join(all_ids[:-1])
    for _ in range(5):
        assert env["client"].get("/prompt", params={"exclude": exclude}).json()["label"] == all_ids[-1]


def test_random_prompt_restarts_when_all_used(env):
    all_ids = [p["label"] for p in env["client"].get("/prompts").json()["prompts"]]
    assert env["client"].get("/prompt", params={"exclude": ",".join(all_ids)}).json()["label"] in all_ids


# ---------------------------------------------------------------- 채점

def test_predict_pass(env):
    headers = env["login"]()
    response = submit(env, headers)
    assert response.status_code == 200
    body = response.json()
    assert body["passed"] is True and body["reason"] == "pass"
    assert body["prompt_name"] == "사과"
    assert [p["label"] for p in body["top3"]] == ["apple", "banana", "cake"]
    assert body["top3"][0] == {"label": "apple", "name": "사과", "score": 90}
    assert body["prompt_version"] == LABELS.prompt_version
    assert body["ai_model"] == "scripted-test"


def test_predict_never_sends_prompt_to_ai(env):
    headers = env["login"]()
    submit(env, headers, prompt="apple")
    instruction = env["state"]["classifier"].last_instruction
    # 지시문에는 40개 목록만 있고 "정답은 apple" 같은 정보는 없다
    assert "apple" in instruction and "prompt" not in instruction.lower()


def test_predict_fail_wrong_top(env):
    headers = env["login"]()
    body = submit(env, headers, prompt="banana").json()
    assert body["passed"] is False and body["reason"] == "wrong_top"


def test_predict_requires_login(env):
    assert submit(env, {}).status_code == 401


def test_predict_blank_canvas_400(env):
    headers = env["login"]()
    response = submit(env, headers, blank=True)
    assert response.status_code == 400
    assert response.json()["error"]["type"] == "empty_canvas"
    assert env["state"]["classifier"].calls == 0  # AI를 부르지 않는다


def test_predict_duplicate_drawing_400(env):
    headers = env["login"]()
    assert submit(env, headers, seed=1).status_code == 200
    response = submit(env, headers, seed=1)
    assert response.status_code == 400
    assert response.json()["error"]["type"] == "duplicate_drawing"
    assert env["state"]["classifier"].calls == 1


def test_duplicate_check_is_per_user(env):
    assert submit(env, env["login"]("user01"), seed=2).status_code == 200
    assert submit(env, env["login"]("user02"), seed=2).status_code == 200


@pytest.mark.parametrize("image,error_type", [
    ("data:image/jpeg;base64,AAAA", "invalid_image"),
    ("not-base64!!", "invalid_image"),
    (base64.b64encode(b"hello").decode(), "invalid_image"),
])
def test_predict_invalid_image_400(env, image, error_type):
    response = submit(env, env["login"](), image=image)
    assert response.status_code == 400
    assert response.json()["error"]["type"] == error_type


def test_predict_unknown_prompt_400(env):
    response = submit(env, env["login"](), prompt="tiger")
    assert response.status_code == 400
    assert response.json()["error"]["type"] == "invalid_prompt"


def test_predict_retries_once_on_bad_ai_output(env):
    env["state"]["classifier"] = ScriptedClassifier(
        top3(("apple", 90), ("apple", 40), ("cake", 10)),   # 1회차: 중복 클래스
        top3(("apple", 90), ("banana", 40), ("cake", 10)),  # 2회차: 정상
    )
    response = submit(env, env["login"]())
    assert response.status_code == 200
    assert env["state"]["classifier"].calls == 2


def test_predict_502_after_two_bad_outputs_and_nothing_saved(env):
    env["state"]["classifier"] = ScriptedClassifier(AiOutputError("not json"))
    headers = env["login"]()
    response = submit(env, headers, seed=3)
    assert response.status_code == 502
    assert response.json()["error"]["type"] == "ai_invalid_output"
    assert env["state"]["classifier"].calls == 2
    assert env["store"].results == {}
    # 실패한 그림은 다시 제출할 수 있다
    env["state"]["classifier"] = ScriptedClassifier(top3(("apple", 90), ("banana", 40), ("cake", 10)))
    assert submit(env, headers, seed=3).status_code == 200


def test_predict_timeout_504(env):
    env["state"]["classifier"] = ScriptedClassifier(AiTimeout())
    response = submit(env, env["login"]())
    assert response.status_code == 504
    assert response.json()["error"]["type"] == "ai_timeout"


def test_predict_without_api_key_503(env):
    env["state"]["classifier"] = ai_module.AiNotConfigured()
    response = submit(env, env["login"]())
    assert response.status_code == 503
    assert response.json()["error"]["type"] == "ai_not_configured"


def test_request_log_written_for_success_and_error(env):
    headers = env["login"]()
    submit(env, headers, seed=4)
    submit(env, headers, blank=True)
    statuses = [(r["status"], r["error_type"]) for r in env["store"].requests]
    assert ("success", None) in statuses and ("error", "empty_canvas") in statuses


# ---------------------------------------------------------------- 기록

def test_history_lists_only_my_records(env):
    me, other = env["login"]("user01"), env["login"]("user02")
    submit(env, me, seed=5)
    submit(env, me, seed=6)
    submit(env, other, seed=7)

    body = env["client"].get("/users/me/history", headers=me).json()
    assert body["count"] == 2
    assert all(item["image_url"].startswith("data:image/png") for item in body["items"])
    assert env["client"].get("/users/me/history", headers=other).json()["count"] == 1


def test_history_requires_login(env):
    assert env["client"].get("/users/me/history").status_code == 401


def test_delete_one_and_resubmit_same_drawing(env):
    headers = env["login"]()
    request_id = submit(env, headers, seed=8).json()["request_id"]

    assert env["client"].delete(f"/users/me/history/{request_id}", headers=headers).json() == {"deleted": 1}
    assert env["client"].get("/users/me/history", headers=headers).json()["count"] == 0
    assert submit(env, headers, seed=8).status_code == 200


def test_cannot_delete_other_users_record(env):
    request_id = submit(env, env["login"]("user01"), seed=9).json()["request_id"]
    response = env["client"].delete(f"/users/me/history/{request_id}", headers=env["login"]("user02"))
    assert response.status_code == 404


@pytest.mark.parametrize("bad_id", ["..%2F..%2Fetc", "abc", "Z" * 32])
def test_delete_rejects_bad_request_id(env, bad_id):
    response = env["client"].delete(f"/users/me/history/{bad_id}", headers=env["login"]())
    assert response.status_code == 404


def test_delete_all(env):
    headers = env["login"]()
    for seed in (10, 11, 12):
        submit(env, headers, seed=seed)
    assert env["client"].delete("/users/me/history", headers=headers).json() == {"deleted": 3}
    assert env["client"].get("/users/me/history", headers=headers).json()["count"] == 0


# ---------------------------------------------------------------- Gemini 호출부

def gemini_payload(text, thought=None):
    parts = ([{"text": thought, "thought": True}] if thought else []) + [{"text": text}]
    return {"candidates": [{"content": {"parts": parts}}]}


def test_parse_gemini_response_reads_json_and_skips_thoughts():
    payload = gemini_payload('{"top3": [{"label": "apple", "score": 90}]}', thought="thinking...")
    assert parse_gemini_response(payload) == {"top3": [{"label": "apple", "score": 90}]}


def test_parse_gemini_response_handles_code_fence():
    payload = gemini_payload('```json\n{"top3": []}\n```')
    assert parse_gemini_response(payload) == {"top3": []}


@pytest.mark.parametrize("payload", [
    {"promptFeedback": {"blockReason": "SAFETY"}},
    {"candidates": []},
    gemini_payload("I think it is an apple"),
])
def test_parse_gemini_response_errors(payload):
    with pytest.raises(AiOutputError):
        parse_gemini_response(payload)


def test_gemini_request_body_has_image_list_and_schema():
    classifier = GeminiClassifier("key", "gemini-test", 5)
    body = classifier._body(b"\x89PNG-bytes", LABELS)
    parts = body["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "image/png"
    assert "- apple (사과)" in parts[1]["text"]
    schema = body["generationConfig"]["responseJsonSchema"]
    assert schema["properties"]["top3"]["items"]["properties"]["label"]["enum"] == list(LABELS.ids)


def test_gemini_falls_back_when_schema_field_unknown(monkeypatch):
    classifier = GeminiClassifier("key", "gemini-test", 5)
    seen = []

    def fake_post(body, model=None):
        mode = [k for k in ("responseJsonSchema", "responseSchema") if k in body["generationConfig"]]
        seen.append(mode[0] if mode else "none")
        if mode == ["responseJsonSchema"]:
            raise ai_module._GeminiHttpError(400, 'Invalid JSON payload. Unknown name "responseJsonSchema"')
        return gemini_payload(json.dumps(top3(("apple", 90), ("banana", 40), ("cake", 10))))

    monkeypatch.setattr(classifier, "_post", fake_post)
    assert classifier.classify(b"png", LABELS)["top3"][0]["label"] == "apple"
    assert seen == ["responseJsonSchema", "responseSchema"]


@pytest.mark.parametrize("status,error_type,code", [
    (429, "ai_rate_limited", 503),
    (403, "ai_auth_failed", 500),
    (404, "ai_model_not_found", 500),
    (500, "ai_upstream_error", 503),
    (503, "ai_upstream_error", 503),
    (418, "ai_upstream_error", 502),
])
def test_gemini_http_errors_map_to_api_errors(monkeypatch, status, error_type, code):
    classifier = GeminiClassifier("key", "gemini-test", 5)
    classifier.TRANSIENT_WAIT_SECONDS = 0

    def fake_post(body, model=None):
        raise ai_module._GeminiHttpError(status, "error")

    monkeypatch.setattr(classifier, "_post", fake_post)
    with pytest.raises(AiError) as caught:
        classifier.classify(b"png", LABELS)
    assert (caught.value.error_type, caught.value.status_code) == (error_type, code)
    assert f"HTTP {status}" in caught.value.detail


def test_gemini_retries_when_busy(monkeypatch):
    classifier = GeminiClassifier("key", "gemini-test", 5)
    classifier.TRANSIENT_WAIT_SECONDS = 0
    calls = []

    def fake_post(body, model=None):
        calls.append(1)
        if len(calls) < 3:
            raise ai_module._GeminiHttpError(503, "The model is overloaded")
        return {"candidates": [{"content": {"parts": [{"text": '{"top3": []}'}]}}]}

    monkeypatch.setattr(classifier, "_post", fake_post)
    assert classifier.classify(b"png", LABELS) == {"top3": []}
    assert len(calls) == 3


# ---------------------------------------------------------------- AWS 저장소

@mock_aws
def test_aws_store_roundtrip():
    region = "ap-northeast-2"
    boto3.client("s3", region_name=region).create_bucket(
        Bucket="catchcatch-data-test", CreateBucketConfiguration={"LocationConstraint": region}
    )
    dynamodb = boto3.client("dynamodb", region_name=region)
    for name, key in (("doodle-requests", "request_id"), ("doodle-image-hashes", "hash_key")):
        dynamodb.create_table(
            TableName=name,
            KeySchema=[{"AttributeName": key, "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )

    store = AwsSubmissionStore("catchcatch-data-test", "doodle-requests", "doodle-image-hashes", region, 600, 30)

    store.save_drawing("user01", "a" * 32, b"png")
    store.save_result("user01", "a" * 32, {"request_id": "a" * 32, "created_at": "2026-12-03T00:00:00"})
    assert store.list_results("user01")[0]["request_id"] == "a" * 32
    assert store.list_results("user02") == []
    assert "X-Amz-Signature" in store.drawing_url("user01", "a" * 32)

    assert store.claim_hash("user01", "h1", "a" * 32) is True
    assert store.claim_hash("user01", "h1", "b" * 32) is False
    assert store.has_hash("user01", "h1")
    store.release_hash("user01", "h1")
    assert not store.has_hash("user01", "h1")

    store.log_request({"request_id": "a" * 32, "status": "success", "latency_ms": 12.7, "error_type": None})
    item = dynamodb.get_item(TableName="doodle-requests", Key={"request_id": {"S": "a" * 32}})["Item"]
    assert item["latency_ms"]["N"] == "13" and "expire_at" in item

    assert store.delete("user01", "a" * 32)["request_id"] == "a" * 32
    assert store.get_result("user01", "a" * 32) is None


# ---------------------------------------------------------------- 기본 모델이 바쁠 때 대체 모델

OK_PAYLOAD = {"candidates": [{"content": {"parts": [{"text": '{"top3": []}'}]}}]}


@pytest.fixture
def fresh_busy_state():
    ai_module._busy_until.clear()
    yield
    ai_module._busy_until.clear()


def make_fallback_classifier(monkeypatch, busy_models, calls):
    classifier = GeminiClassifier("key", "flash", 5, fallback_model="flash-lite")
    classifier.TRANSIENT_WAIT_SECONDS = 0

    def fake_post(body, model=None):
        calls.append(model)
        if model in busy_models:
            raise ai_module._GeminiHttpError(503, "high demand")
        return OK_PAYLOAD

    monkeypatch.setattr(classifier, "_post", fake_post)
    return classifier


def test_falls_back_to_lite_when_flash_is_busy(monkeypatch, fresh_busy_state):
    calls = []
    classifier = make_fallback_classifier(monkeypatch, {"flash"}, calls)

    assert classifier.classify(b"png", LABELS) == {"top3": []}
    assert calls == ["flash", "flash-lite"]  # flash는 기다리지 않고 바로 lite로
    assert classifier.last_model == "flash-lite"

    # 잠시 동안은 flash를 건너뛰고 바로 lite로 보낸다
    calls.clear()
    classifier.classify(b"png", LABELS)
    assert calls == ["flash-lite"]


def test_uses_flash_when_not_busy(monkeypatch, fresh_busy_state):
    calls = []
    classifier = make_fallback_classifier(monkeypatch, set(), calls)

    classifier.classify(b"png", LABELS)
    assert calls == ["flash"]
    assert classifier.last_model == "flash"


def test_both_models_busy_returns_503(monkeypatch, fresh_busy_state):
    calls = []
    classifier = make_fallback_classifier(monkeypatch, {"flash", "flash-lite"}, calls)

    with pytest.raises(AiError) as caught:
        classifier.classify(b"png", LABELS)
    assert (caught.value.error_type, caught.value.status_code) == ("ai_upstream_error", 503)
    assert calls == ["flash", "flash-lite", "flash-lite", "flash-lite"]  # lite에서만 재시도


def test_other_errors_do_not_fall_back(monkeypatch, fresh_busy_state):
    classifier = GeminiClassifier("key", "flash", 5, fallback_model="flash-lite")
    calls = []

    def fake_post(body, model=None):
        calls.append(model)
        raise ai_module._GeminiHttpError(403, "bad key")

    monkeypatch.setattr(classifier, "_post", fake_post)
    with pytest.raises(AiError) as caught:
        classifier.classify(b"png", LABELS)
    assert caught.value.error_type == "ai_auth_failed"
    assert calls == ["flash"]

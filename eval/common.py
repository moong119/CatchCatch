"""평가 스크립트 공통 기능: 경로, API 키, AI 한 번 채점하기, 결과 파일 읽고 쓰기.

채점은 서버(app/)와 같은 코드를 그대로 쓴다.
  - Gemini 호출: app.ai.GeminiClassifier
  - 응답 검증:   app.judge.validate_ai_output
  - 판정:        app.judge.judge
"""

import json
import os
import random
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"
DATA_DIR = EVAL_DIR / "data"
RESULTS_DIR = EVAL_DIR / "results"
QUICKDRAW_DIR = DATA_DIR / "quickdraw"
DRAWINGS_DIR = DATA_DIR / "drawings"

SEED = 42  # 무작위 선택을 고정해서 다시 돌려도 같은 결과가 나오게 한다


def load_api_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        return key

    key_file = ROOT / "local_data" / "gemini-api-key.txt"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8-sig").strip()

    raise SystemExit("Gemini API 키가 없습니다. local_data\\gemini-api-key.txt 에 키를 넣어주세요.")


def make_classifier(model: str | None, fake: bool):
    """채점기 만들기. fake=True면 키 없이 흐름만 시험하는 가짜 AI."""
    from app.ai import FakeClassifier, GeminiClassifier
    from app.config import get_settings

    if fake:
        return FakeClassifier()

    model = model or get_settings().gemini_model
    # 평가는 시간 제한을 넉넉히 둔다 (서버는 12초)
    return GeminiClassifier(load_api_key(), model, 30.0)


def classify_like_server(classifier, png_bytes: bytes, label_set, busy_retries: int = 5) -> dict:
    """서버와 같은 방식으로 채점한다: 형식이 틀리면 1번 다시 요청.

    돌려주는 값
      first_valid  첫 응답이 검증을 통과했는가 (출력 검증 통과율에 쓴다)
      top3         점수 내림차순 [(label, score), ...] / 끝내 실패하면 None
      error        실패 이유
      latency_ms   마지막 요청에 걸린 시간
    """
    from app.ai import AiError, AiOutputError
    from app.judge import InvalidAiOutput, validate_ai_output

    first_valid = None
    error = None
    latency_ms = 0

    for attempt in range(2):
        for busy_try in range(busy_retries + 1):
            started = time.perf_counter()
            try:
                raw = classifier.classify(png_bytes, label_set)
                latency_ms = int((time.perf_counter() - started) * 1000)
                top3 = validate_ai_output(raw, label_set.ids)
                if first_valid is None:
                    first_valid = True
                return {
                    "first_valid": first_valid,
                    "top3": [[c.label, c.score] for c in top3],
                    "error": None,
                    "latency_ms": latency_ms,
                }
            except (AiOutputError, InvalidAiOutput) as exc:
                # AI가 답은 했지만 형식이 틀렸다 → 서버처럼 1번 다시 요청
                latency_ms = int((time.perf_counter() - started) * 1000)
                if first_valid is None:
                    first_valid = False
                error = f"invalid_output: {exc}"
                break
            except AiError as exc:
                # 사용량 초과·혼잡·시간 초과는 AI 품질과 무관하니 기다렸다가 다시 보낸다
                error = f"{exc.error_type}: {exc.detail or exc.message}"
                if busy_try == busy_retries:
                    return {"first_valid": first_valid, "top3": None, "error": error, "latency_ms": 0}
                wait = 10 * (busy_try + 1)
                print(f"    AI 오류({exc.error_type}) → {wait}초 기다렸다가 다시 보냅니다")
                time.sleep(wait)

    return {"first_valid": first_valid, "top3": None, "error": error, "latency_ms": latency_ms}


def read_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def wrong_label_for(index: int, true_label: str, label_ids) -> str:
    """오합격률용 '틀린 제시어'. 그림마다 정답이 아닌 제시어를 하나 무작위로(고정 시드) 고른다."""
    rng = random.Random(SEED * 1000 + index)
    return rng.choice([label for label in label_ids if label != true_label])


def percentile(values, pct: float) -> float:
    """가장 가까운 순위 방식의 백분위수 (p95 등)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, int(-(-pct * len(ordered) // 100)))  # ceil(pct/100 * n)
    return float(ordered[rank - 1])

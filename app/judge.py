"""AI 응답 검증과 합격 판정.

AI는 점수만 매기고, 합격 여부는 여기서 정해진 규칙으로 결정한다.

판정 규칙 (수행계획서 5절)
  ① 1등이 제시어
  ② 단독 1등 (공동 1등이면 불합격)
  ③ 1등 점수가 PASS_MIN_SCORE(기본 50점) 이상
  셋을 모두 만족하면 합격, 하나라도 아니면 불합격
"""

from dataclasses import dataclass


class InvalidAiOutput(Exception):
    """AI 응답이 약속한 형식·규칙을 어겼다."""


@dataclass(frozen=True)
class Candidate:
    label: str
    score: int


@dataclass(frozen=True)
class Verdict:
    passed: bool
    reason: str          # pass | wrong_top | tied_top | low_score
    top3: tuple          # 점수 내림차순 Candidate 3개


REASON_MESSAGES = {
    "pass": "합격! AI가 제시어로 알아봤어요.",
    "wrong_top": "AI는 다른 그림으로 봤어요.",
    "tied_top": "1등이 공동이라 판정할 수 없어요.",
    "low_score": "제시어와 닮은 점수가 기준보다 낮아요.",
}


def _to_score(value) -> int:
    # bool은 int의 하위 타입이라 따로 막는다
    if isinstance(value, bool):
        raise InvalidAiOutput("점수가 숫자가 아닙니다.")

    if isinstance(value, int):
        score = value
    elif isinstance(value, float) and value.is_integer():
        score = int(value)
    else:
        raise InvalidAiOutput(f"점수가 정수가 아닙니다: {value!r}")

    if not 0 <= score <= 100:
        raise InvalidAiOutput(f"점수가 0~100 범위를 벗어났습니다: {score}")

    return score


def validate_ai_output(data, allowed_labels) -> tuple:
    """AI 응답(JSON 객체)을 검사해 점수 내림차순 Candidate 3개로 돌려준다."""
    if not isinstance(data, dict) or not isinstance(data.get("top3"), list):
        raise InvalidAiOutput("응답에 top3 목록이 없습니다.")

    items = data["top3"]
    if len(items) != 3:
        raise InvalidAiOutput(f"후보가 3개가 아닙니다: {len(items)}개")

    allowed = set(allowed_labels)
    candidates = []

    for item in items:
        if not isinstance(item, dict):
            raise InvalidAiOutput("후보 형식이 올바르지 않습니다.")

        label = item.get("label")
        if not isinstance(label, str) or label not in allowed:
            raise InvalidAiOutput(f"목록에 없는 라벨입니다: {label!r}")

        candidates.append(Candidate(label=label, score=_to_score(item.get("score"))))

    if len({c.label for c in candidates}) != 3:
        raise InvalidAiOutput("같은 라벨이 중복되었습니다.")

    # AI가 준 순서를 믿지 않고 직접 정렬한다 (점수가 같으면 원래 순서 유지)
    return tuple(sorted(candidates, key=lambda c: c.score, reverse=True))


def judge(top3: tuple, prompt_label: str, min_score: int = 50) -> Verdict:
    top_score = top3[0].score
    leaders = [c.label for c in top3 if c.score == top_score]

    if prompt_label not in leaders:
        reason = "wrong_top"
    elif len(leaders) > 1:
        reason = "tied_top"
    elif top_score < min_score:
        reason = "low_score"
    else:
        reason = "pass"

    return Verdict(passed=reason == "pass", reason=reason, top3=top3)

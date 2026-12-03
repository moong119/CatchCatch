"""제시어 목록과 AI 프롬프트 파일을 읽는다.

- prompts/labels_v1.json : 제시어 40개 (id, ko, hint)
- prompts/classify_v1.txt: Gemini에 보내는 지시문

두 파일 내용의 sha256 앞 12자리를 prompt_version에 넣어,
결과가 어떤 목록·지시문으로 만들어졌는지 추적할 수 있게 한다.
"""

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import get_settings

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
DEFAULT_LABELS_FILE = PROMPTS_DIR / "labels_v1.json"
DEFAULT_INSTRUCTION_FILE = PROMPTS_DIR / "classify_v1.txt"


@dataclass(frozen=True)
class Label:
    id: str
    ko: str
    hint: str


@dataclass(frozen=True)
class LabelSet:
    version: str
    labels: tuple
    instruction_template: str
    prompt_version: str

    @property
    def ids(self) -> tuple:
        return tuple(label.id for label in self.labels)

    def get(self, label_id: str) -> Label | None:
        for label in self.labels:
            if label.id == label_id:
                return label
        return None

    def name(self, label_id: str) -> str:
        label = self.get(label_id)
        return label.ko if label else label_id

    def instruction(self) -> str:
        lines = "\n".join(
            f"- {label.id} ({label.hint or label.ko})" for label in self.labels
        )
        return self.instruction_template.replace("{label_list}", lines)


@lru_cache
def get_label_set() -> LabelSet:
    settings = get_settings()
    labels_path = Path(settings.labels_file) if settings.labels_file else DEFAULT_LABELS_FILE

    labels_bytes = labels_path.read_bytes()
    instruction_bytes = DEFAULT_INSTRUCTION_FILE.read_bytes()

    data = json.loads(labels_bytes.decode("utf-8"))
    labels = tuple(
        Label(id=item["id"], ko=item["ko"], hint=item.get("hint", ""))
        for item in data["labels"]
    )

    ids = [label.id for label in labels]
    if len(ids) != len(set(ids)):
        raise ValueError("제시어 id가 중복되었습니다.")
    if len(labels) < 3:
        raise ValueError("제시어는 3개 이상이어야 합니다.")

    digest = hashlib.sha256(labels_bytes + b"\n" + instruction_bytes).hexdigest()[:12]
    instruction_name = DEFAULT_INSTRUCTION_FILE.stem  # classify_v1

    return LabelSet(
        version=data.get("version", labels_path.stem),
        labels=labels,
        instruction_template=instruction_bytes.decode("utf-8"),
        prompt_version=f"{instruction_name}+{data.get('version', 'labels')}@{digest}",
    )

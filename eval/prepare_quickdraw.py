"""1단계: Quick, Draw! 평가 그림 만들기 (제시어 39개 × 10장 = 390장)

하트(heart)는 Quick, Draw!에 없는 클래스라 이 평가에서 뺀다 (직접 그린 그림 평가에는 포함).

Google Quick, Draw! 데이터(CC BY 4.0)는 그림 파일이 아니라 '펜이 지나간 좌표'다.
제시어마다 데이터 앞부분만 내려받아, Google 모델이 알아본(recognized) 그림 중 10장을
고정 시드로 뽑고, 우리 캔버스와 같은 700×400 흰 배경 + 검은 선 PNG로 그린다.

실행 (저장소 맨 위 폴더에서):
    .\\.venv\\Scripts\\python.exe -m eval.prepare_quickdraw

결과: eval/data/quickdraw/<제시어>/<제시어>_00.png ... + manifest.csv
데이터 출처: https://github.com/googlecreativelab/quickdraw-dataset
"""

import argparse
import csv
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image, ImageDraw

from eval.common import QUICKDRAW_DIR, ROOT, SEED

DATA_URL = "https://storage.googleapis.com/quickdraw_dataset/full/simplified/{name}.ndjson"

# 우리 제시어 id → Quick, Draw! 클래스 이름 (이름이 다른 것만)
# None = Quick, Draw!에 해당 클래스가 없어 이 평가에서 뺀다 (AI가 고르는 목록에는 그대로 40개)
QUICKDRAW_NAMES = {
    "boat": "sailboat",
    "turtle": "sea turtle",
    "heart": None,
}

CANVAS_W, CANVAS_H = 700, 400   # 우리 캔버스 크기
LINE_WIDTH = 5                  # 우리 기본 펜 굵기
FIT_W, FIT_H = 560, 320         # 그림이 들어갈 영역 (가장자리 여백)
DOWNLOAD_BYTES = 3_000_000      # 클래스마다 앞부분 3MB만 받는다 (수천 장)


def load_label_ids() -> list:
    data = json.loads((ROOT / "prompts" / "labels_v1.json").read_text(encoding="utf-8"))
    return [item["id"] for item in data["labels"]]


def download_head(name: str) -> list:
    """클래스 데이터 앞부분을 받아 줄 단위 JSON 목록으로 돌려준다."""
    url = DATA_URL.format(name=urllib.parse.quote(name))
    request = urllib.request.Request(url, headers={"Range": f"bytes=0-{DOWNLOAD_BYTES - 1}"})

    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                text = response.read().decode("utf-8", errors="ignore")
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise SystemExit(f"Quick, Draw!에 '{name}' 클래스가 없습니다. QUICKDRAW_NAMES를 확인하세요.")
            if attempt == 2:
                raise
        except urllib.error.URLError:
            if attempt == 2:
                raise
        time.sleep(3)

    lines = text.split("\n")[:-1]  # 마지막 줄은 중간에 잘렸을 수 있어 버린다
    return [json.loads(line) for line in lines if line.strip()]


def render(strokes) -> Image.Image:
    """좌표 [[xs], [ys]] 목록을 700×400 흰 배경 PNG로 그린다 (비율 유지, 가운데 정렬)."""
    xs = [x for stroke in strokes for x in stroke[0]]
    ys = [y for stroke in strokes for y in stroke[1]]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    width = max(max_x - min_x, 1)
    height = max(max_y - min_y, 1)

    scale = min(FIT_W / width, FIT_H / height)
    offset_x = (CANVAS_W - width * scale) / 2 - min_x * scale
    offset_y = (CANVAS_H - height * scale) / 2 - min_y * scale

    image = Image.new("RGB", (CANVAS_W, CANVAS_H), "white")
    draw = ImageDraw.Draw(image)
    radius = LINE_WIDTH / 2

    for stroke in strokes:
        points = [(x * scale + offset_x, y * scale + offset_y) for x, y in zip(stroke[0], stroke[1])]
        if len(points) > 1:
            draw.line(points, fill="black", width=LINE_WIDTH, joint="curve")
        for x, y in (points[0], points[-1]):  # 둥근 끝
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill="black")

    return image


def main() -> None:
    parser = argparse.ArgumentParser(description="Quick, Draw! 평가 그림 만들기")
    parser.add_argument("--per-class", type=int, default=10, help="제시어당 그림 수 (기본 10)")
    args = parser.parse_args()

    label_ids = load_label_ids()
    QUICKDRAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest_rows = []
    skipped = []

    for index, label in enumerate(label_ids):
        name = QUICKDRAW_NAMES.get(label, label)
        folder = QUICKDRAW_DIR / label
        meta_path = folder / "meta.json"

        if name is None:
            print(f"[{index + 1:2d}/{len(label_ids)}] {label} → Quick, Draw!에 없는 클래스라 건너뜀")
            skipped.append(label)
            continue

        if meta_path.exists():
            # 이미 만든 클래스는 다시 받지 않는다
            rows = json.loads(meta_path.read_text(encoding="utf-8"))
            if len(rows) == args.per_class and all((QUICKDRAW_DIR / row["file"]).exists() for row in rows):
                print(f"[{index + 1:2d}/{len(label_ids)}] {label} ({name}) 이미 있음")
                manifest_rows.extend(rows)
                continue

        print(f"[{index + 1:2d}/{len(label_ids)}] {label} ({name})")
        drawings = [d for d in download_head(name) if d.get("recognized")]
        if len(drawings) < args.per_class:
            raise SystemExit(f"  '{name}' 그림이 부족합니다: {len(drawings)}장")

        picked = random.Random(SEED + index).sample(drawings, args.per_class)
        folder.mkdir(parents=True, exist_ok=True)

        rows = []
        for k, drawing in enumerate(picked):
            file_name = f"{label}_{k:02d}.png"
            render(drawing["drawing"]).save(folder / file_name)
            rows.append({
                "file": f"{label}/{file_name}",
                "label": label,
                "quickdraw_class": name,
                "key_id": drawing.get("key_id", ""),
                "countrycode": drawing.get("countrycode", ""),
            })
        meta_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        manifest_rows.extend(rows)

    with (QUICKDRAW_DIR / "manifest.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        writer.writerows(manifest_rows)

    print(f"\n완료: {len(manifest_rows)}장 → {QUICKDRAW_DIR}")
    if skipped:
        print(f"Quick, Draw!에 없어서 뺀 제시어: {', '.join(skipped)}")


if __name__ == "__main__":
    main()

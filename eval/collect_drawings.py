"""3단계: 배포된 서비스에서 직접 그린 그림과 채점 결과 내려받기

웹사이트에서 그려서 제출한 그림은 서버가 이미 채점해서 저장해 두었다.
계정으로 로그인해 '내 기록'(GET /users/me/history)을 받아 그림 PNG와 결과를 저장한다.
AWS 키가 없어도 되고, AI를 다시 부르지도 않는다.

실행 (저장소 맨 위 폴더에서, 계정마다 한 번씩):
    .\\.venv\\Scripts\\python.exe -m eval.collect_drawings --user user01
    .\\.venv\\Scripts\\python.exe -m eval.collect_drawings --user jinho01

API 주소는 web/js/config.js 의 API_BASE_URL 을 쓴다 (--api 로 바꿀 수 있음).
결과: eval/data/drawings/<아이디>/<request_id>.png + eval/data/drawings/drawings.csv
"""

import argparse
import base64
import csv
import getpass
import json
import re
import urllib.error
import urllib.request

from eval.common import DRAWINGS_DIR, ROOT

FIELDS = [
    "user_id", "request_id", "prompt_label", "prompt_name", "passed", "reason", "top_score",
    "top3", "latency_ms", "ai_model", "prompt_version", "created_at", "file",
]


def default_api_url() -> str:
    text = (ROOT / "web" / "js" / "config.js").read_text(encoding="utf-8")
    match = re.search(r'API_BASE_URL:\s*"([^"]*)"', text)
    return match.group(1).rstrip("/") if match else ""


def call(url: str, method: str = "GET", body: dict | None = None, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} {url} 실패: HTTP {exc.code} {exc.read().decode('utf-8', 'ignore')[:200]}")


def download_image(image_url: str) -> bytes:
    if image_url.startswith("data:"):  # 로컬 실행일 때
        return base64.b64decode(image_url.split(",", 1)[1])
    with urllib.request.urlopen(image_url, timeout=30) as response:  # S3 임시 주소(Presigned URL)
        return response.read()


def main() -> None:
    parser = argparse.ArgumentParser(description="직접 그린 그림·결과 내려받기")
    parser.add_argument("--user", required=True, help="로그인 아이디")
    parser.add_argument("--api", default=default_api_url(), help="API 주소 (기본: web/js/config.js)")
    args = parser.parse_args()

    if not args.api:
        raise SystemExit("API 주소가 없습니다. --api https://... 로 넣어주세요.")

    password = getpass.getpass(f"{args.user} 비밀번호 (입력해도 화면에 안 보임): ")
    token = call(f"{args.api}/auth/login", "POST", {"user_id": args.user, "password": password})["access_token"]
    items = call(f"{args.api}/users/me/history", token=token)["items"]
    print(f"{args.user}: 기록 {len(items)}개")

    csv_path = DRAWINGS_DIR / "drawings.csv"
    rows = {}
    if csv_path.exists():
        with csv_path.open(encoding="utf-8-sig") as f:
            rows = {row["request_id"]: row for row in csv.DictReader(f)}

    folder = DRAWINGS_DIR / args.user
    folder.mkdir(parents=True, exist_ok=True)

    for item in items:
        file_rel = f"{args.user}/{item['request_id']}.png"
        target = DRAWINGS_DIR / file_rel
        if not target.exists():
            target.write_bytes(download_image(item["image_url"]))

        rows[item["request_id"]] = {
            "user_id": args.user,
            "request_id": item["request_id"],
            "prompt_label": item["prompt_label"],
            "prompt_name": item["prompt_name"],
            "passed": item["passed"],
            "reason": item["reason"],
            "top_score": item["top_score"],
            "top3": json.dumps([[p["label"], p["score"]] for p in item["top3"]], ensure_ascii=False),
            "latency_ms": item["latency_ms"],
            "ai_model": item["ai_model"],
            "prompt_version": item["prompt_version"],
            "created_at": item["created_at"],
            "file": file_rel,
        }

    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(sorted(rows.values(), key=lambda r: (r["user_id"], r["created_at"])))

    print(f"저장 완료: {csv_path} (전체 {len(rows)}장)")


if __name__ == "__main__":
    main()

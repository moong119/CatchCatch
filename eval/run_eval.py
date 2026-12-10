"""2단계: Quick, Draw! 390장을 Gemini로 채점하기 (+ 판정 일관성 20장 × 5회)

서버와 같은 코드(Gemini 호출 → 응답 검증 → 판정)로 채점하고 결과를 한 줄씩 저장한다.
중간에 끊겨도 다시 실행하면 이미 채점한 그림은 건너뛰고 이어서 한다.

실행 (저장소 맨 위 폴더에서):
    .\\.venv\\Scripts\\python.exe -m eval.run_eval --fake --limit 5   # 키 없이 흐름만 시험
    .\\.venv\\Scripts\\python.exe -m eval.run_eval                    # 실제 평가

결과: eval/results/quickdraw_results.jsonl, eval/results/consistency_results.jsonl
"""

import argparse
import csv
import random
import time

from eval.common import (
    QUICKDRAW_DIR, RESULTS_DIR, SEED, append_jsonl, classify_like_server, make_classifier, read_jsonl,
)


def load_manifest() -> list:
    path = QUICKDRAW_DIR / "manifest.csv"
    if not path.exists():
        raise SystemExit("평가 그림이 없습니다. 먼저 python -m eval.prepare_quickdraw 를 실행하세요.")
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def pick_consistency_items(manifest, count: int) -> list:
    """일관성 시험용 그림: 서로 다른 제시어에서 1장씩, 고정 시드로 count장."""
    by_label = {}
    for row in manifest:
        by_label.setdefault(row["label"], []).append(row)
    labels = random.Random(SEED).sample(sorted(by_label), min(count, len(by_label)))
    return [by_label[label][0] for label in labels]


def main() -> None:
    parser = argparse.ArgumentParser(description="Quick, Draw! 평가 채점")
    parser.add_argument("--model", help="Gemini 모델 (기본: 서버 기본값 gemini-3.5-flash-lite)")
    parser.add_argument("--fake", action="store_true", help="키 없이 가짜 AI로 흐름만 시험")
    parser.add_argument("--limit", type=int, default=0, help="앞에서 N장만 (시험용)")
    parser.add_argument("--sleep", type=float, default=1.0, help="요청 사이 쉬는 시간(초), 사용량 제한 대비")
    parser.add_argument("--consistency-images", type=int, default=20)
    parser.add_argument("--consistency-runs", type=int, default=5)
    parser.add_argument("--skip-consistency", action="store_true")
    args = parser.parse_args()

    from app.labels import get_label_set

    label_set = get_label_set()
    classifier = make_classifier(args.model, args.fake)
    model_name = getattr(classifier, "model_name", "?")
    suffix = "_fake" if args.fake else ""

    manifest = load_manifest()
    if args.limit:
        manifest = manifest[: args.limit]

    # ---------- 본 평가: 400장 각 1회 ----------
    main_path = RESULTS_DIR / f"quickdraw_results{suffix}.jsonl"
    done = {row["file"] for row in read_jsonl(main_path)}
    todo = [row for row in manifest if row["file"] not in done]
    print(f"모델 {model_name} | 본 평가 {len(manifest)}장 중 남은 {len(todo)}장")

    for i, row in enumerate(todo, 1):
        png = (QUICKDRAW_DIR / row["file"]).read_bytes()
        result = classify_like_server(classifier, png, label_set)
        append_jsonl(main_path, {
            "file": row["file"], "label": row["label"], "model": model_name,
            "prompt_version": label_set.prompt_version, **result,
        })
        top1 = result["top3"][0] if result["top3"] else None
        mark = "O" if top1 and top1[0] == row["label"] else "X"
        print(f"  [{i}/{len(todo)}] {row['file']:<28} 정답 {row['label']:<11} AI 1등 {top1} {mark}")
        time.sleep(args.sleep)

    # ---------- 판정 일관성: 20장 × 5회 ----------
    if not args.skip_consistency:
        cons_path = RESULTS_DIR / f"consistency_results{suffix}.jsonl"
        done = {(row["file"], row["run"]) for row in read_jsonl(cons_path)}
        items = pick_consistency_items(load_manifest(), args.consistency_images)
        jobs = [(row, run) for row in items for run in range(args.consistency_runs) if (row["file"], run) not in done]
        print(f"\n판정 일관성 {len(items)}장 × {args.consistency_runs}회 | 남은 {len(jobs)}회")

        for i, (row, run) in enumerate(jobs, 1):
            png = (QUICKDRAW_DIR / row["file"]).read_bytes()
            result = classify_like_server(classifier, png, label_set)
            append_jsonl(cons_path, {
                "file": row["file"], "label": row["label"], "run": run, "model": model_name, **result,
            })
            print(f"  [{i}/{len(jobs)}] {row['file']:<28} {run + 1}회차 AI 1등 {result['top3'][0] if result['top3'] else None}")
            time.sleep(args.sleep)

    print("\n채점 끝. 다음: python -m eval.summarize" + (" --fake" if args.fake else ""))


if __name__ == "__main__":
    main()

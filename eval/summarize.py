"""4단계: 품질 지표 계산 → 목표 대비 결과표

수행계획서의 6개 목표와 비교한 표를 만든다.
  ① top-1 정확도        Quick, Draw! 400장           목표 70% 이상
  ② 정답 제시어 합격률  직접 그린 80장 (실서비스)    목표 70% 이상
  ③ 오합격률            400장 + 틀린 제시어          목표 5% 이하
  ④ 출력 검증 통과율    재요청 전 첫 응답            목표 98% 이상
  ⑤ 판정 일관성         20장 × 5회                   목표 90% 이상
  ⑥ 응답 시간 p95       직접 그린 80장의 서버 처리 시간  목표 5초 이하

실행:
    .\\.venv\\Scripts\\python.exe -m eval.summarize

결과: eval/results/summary.md, eval/results/per_class.csv
"""

import argparse
import csv
import json
from collections import Counter, defaultdict

from eval.common import DRAWINGS_DIR, RESULTS_DIR, percentile, read_jsonl, wrong_label_for


def to_candidates(top3):
    from app.judge import Candidate
    return tuple(Candidate(label=label, score=int(score)) for label, score in top3)


def pct(numerator: int, denominator: int) -> float:
    return 100.0 * numerator / denominator if denominator else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description="품질 지표 계산")
    parser.add_argument("--fake", action="store_true", help="가짜 AI 시험 결과로 계산")
    args = parser.parse_args()

    from app.config import get_settings
    from app.judge import judge
    from app.labels import get_label_set

    min_score = get_settings().pass_min_score
    label_set = get_label_set()
    label_ids = label_set.ids
    suffix = "_fake" if args.fake else ""

    main_rows = read_jsonl(RESULTS_DIR / f"quickdraw_results{suffix}.jsonl")
    cons_rows = read_jsonl(RESULTS_DIR / f"consistency_results{suffix}.jsonl")
    if not main_rows:
        raise SystemExit("채점 결과가 없습니다. 먼저 python -m eval.run_eval 을 실행하세요.")

    models = sorted({row["model"] for row in main_rows})
    n = len(main_rows)
    answered = [row for row in main_rows if row["top3"]]

    # ① top-1 정확도 (응답 실패도 오답으로 센다)
    top1_correct = sum(1 for row in answered if row["top3"][0][0] == row["label"])
    top3_correct = sum(1 for row in answered if row["label"] in [label for label, _ in row["top3"]])

    # 참고: Quick, Draw! 그림을 정답 제시어로 판정했을 때 합격률
    qd_pass = sum(1 for row in answered if judge(to_candidates(row["top3"]), row["label"], min_score).passed)

    # ③ 오합격률: 그림마다 틀린 제시어 하나(고정 시드)를 붙여 판정
    false_pass = 0
    for index, row in enumerate(main_rows):
        if row["top3"]:
            wrong = wrong_label_for(index, row["label"], label_ids)
            false_pass += judge(to_candidates(row["top3"]), wrong, min_score).passed
    # 참고: 정답이 아닌 클래스를 단독 1등·기준 점수 이상으로 고른 비율 (그 클래스가 제시어였다면 오합격)
    risky = sum(
        1 for row in answered
        if row["top3"][0][0] != row["label"]
        and row["top3"][0][1] >= min_score
        and row["top3"][1][1] < row["top3"][0][1]
    )

    # ④ 출력 검증 통과율 (본 평가 + 일관성 시험의 모든 요청, 재요청 전 첫 응답 기준)
    all_calls = [row for row in main_rows + cons_rows if row["first_valid"] is not None]
    first_valid = sum(1 for row in all_calls if row["first_valid"])

    # ⑤ 판정 일관성: 같은 그림 5회 판정이 모두 같은가
    runs_by_file = defaultdict(list)
    top1_by_file = defaultdict(list)
    for row in cons_rows:
        if row["top3"]:
            runs_by_file[row["file"]].append(judge(to_candidates(row["top3"]), row["label"], min_score).passed)
            top1_by_file[row["file"]].append(row["top3"][0][0])
    cons_total = len(runs_by_file)
    cons_same = sum(1 for verdicts in runs_by_file.values() if len(set(verdicts)) == 1)
    cons_top1_same = sum(1 for labels in top1_by_file.values() if len(set(labels)) == 1)

    # ②⑥ 직접 그린 그림 (실서비스 결과)
    drawings = []
    csv_path = DRAWINGS_DIR / "drawings.csv"
    if csv_path.exists():
        with csv_path.open(encoding="utf-8-sig") as f:
            drawings = list(csv.DictReader(f))
    d_total = len(drawings)
    d_pass = sum(1 for row in drawings if row["passed"] in ("True", "true", "1"))
    d_latency = [int(row["latency_ms"]) for row in drawings if row["latency_ms"]]
    d_models = sorted({row["ai_model"] for row in drawings})

    # 참고: 평가 스크립트에서 잰 Gemini 응답 시간
    qd_latency = [row["latency_ms"] for row in answered if row["latency_ms"]]

    # ---------- 클래스별 정확도와 자주 헷갈린 쌍 ----------
    per_class = defaultdict(lambda: [0, 0])
    confusions = Counter()
    for row in main_rows:
        per_class[row["label"]][1] += 1
        if row["top3"] and row["top3"][0][0] == row["label"]:
            per_class[row["label"]][0] += 1
        elif row["top3"]:
            confusions[(row["label"], row["top3"][0][0])] += 1

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with (RESULTS_DIR / f"per_class{suffix}.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["label", "name", "correct", "total", "accuracy_%"])
        for label in label_ids:
            correct, total = per_class[label]
            if not total:
                continue
            writer.writerow([label, label_set.name(label), correct, total, f"{pct(correct, total):.0f}"])

    # ---------- 결과표 ----------
    def line(name, method, target, value, ok):
        status = "달성" if ok else "미달"
        return f"| {name} | {method} | {target} | {value} | {status} |"

    acc = pct(top1_correct, n)
    fp = pct(false_pass, len(answered))
    valid = pct(first_valid, len(all_calls))
    cons = pct(cons_same, cons_total)
    rows = [
        "| 지표 | 측정 방법 | 목표 | 결과 | 달성 |",
        "|---|---|---|---|---|",
        line("① top-1 정확도", f"Quick, Draw! {n}장", "70% 이상", f"{acc:.1f}% ({top1_correct}/{n})", acc >= 70),
    ]
    if d_total:
        rate = pct(d_pass, d_total)
        p95 = percentile(d_latency, 95) / 1000
        rows.append(line("② 정답 제시어 합격률", f"직접 그린 {d_total}장 (실서비스)", "70% 이상",
                         f"{rate:.1f}% ({d_pass}/{d_total})", rate >= 70))
    else:
        rows.append("| ② 정답 제시어 합격률 | 직접 그린 그림 | 70% 이상 | 미측정 (collect_drawings 필요) | - |")
    rows += [
        line("③ 오합격률", f"{len(answered)}장 × 틀린 제시어", "5% 이하", f"{fp:.1f}% ({false_pass}/{len(answered)})", fp <= 5),
        line("④ 출력 검증 통과율", f"전체 요청 {len(all_calls)}회 (재요청 전)", "98% 이상",
             f"{valid:.1f}% ({first_valid}/{len(all_calls)})", valid >= 98),
        line("⑤ 판정 일관성", f"{cons_total}장 × 5회", "90% 이상", f"{cons:.1f}% ({cons_same}/{cons_total})", cons >= 90)
        if cons_total else "| ⑤ 판정 일관성 | 20장 × 5회 | 90% 이상 | 미측정 | - |",
    ]
    if d_latency:
        rows.append(line("⑥ 응답 시간 p95", f"실서비스 요청 {len(d_latency)}건", "5초 이하",
                         f"{p95:.2f}초 (p50 {percentile(d_latency, 50) / 1000:.2f}초)", p95 <= 5))
    else:
        rows.append("| ⑥ 응답 시간 p95 | 실서비스 요청 | 5초 이하 | 미측정 | - |")

    measured = [label for label in label_ids if per_class[label][1]]
    worst = sorted(measured, key=lambda label: (pct(*per_class[label]), label))[:5]
    top_confusions = confusions.most_common(8)

    md = [
        "# AI 품질 평가 결과",
        "",
        f"- 평가 모델: {', '.join(models)} / 실서비스 모델: {', '.join(d_models) or '-'}",
        f"- 프롬프트 버전: {label_set.prompt_version}",
        f"- 합격 기준: 1등이 제시어(단독) + {min_score}점 이상",
        "",
        "## 목표 대비 결과",
        "",
        *rows,
        "",
        "## 참고 지표",
        "",
        f"- top-3 정확도(정답이 3개 안에 있음): {pct(top3_correct, n):.1f}% ({top3_correct}/{n})",
        f"- Quick, Draw! 그림을 정답 제시어로 판정했을 때 합격률: {pct(qd_pass, len(answered)):.1f}%",
        f"- 오분류 고득점 비율(틀린 클래스를 단독 1등·{min_score}점 이상으로 고름): {pct(risky, len(answered)):.1f}%",
        f"- 판정 일관성 중 1등 클래스까지 5회 모두 같은 비율: {pct(cons_top1_same, cons_total):.1f}%" if cons_total else "",
        f"- 평가 스크립트에서 잰 Gemini 응답 시간: p50 {percentile(qd_latency, 50) / 1000:.2f}초, p95 {percentile(qd_latency, 95) / 1000:.2f}초" if qd_latency else "",
        f"- 응답 실패(재요청 후에도 형식 오류 또는 AI 오류): {n - len(answered)}장",
        "",
        "## 정확도가 낮은 제시어 5개",
        "",
        "| 제시어 | 정확도 |",
        "|---|---|",
        *[f"| {label_set.name(label)} ({label}) | {pct(*per_class[label]):.0f}% ({per_class[label][0]}/{per_class[label][1]}) |" for label in worst],
        "",
        "## 자주 헷갈린 쌍 (정답 → AI 1등)",
        "",
        "| 정답 | AI 1등 | 횟수 |",
        "|---|---|---|",
        *[f"| {label_set.name(a)} | {label_set.name(b)} | {count} |" for (a, b), count in top_confusions],
        "",
    ]
    text = "\n".join(part for part in md if part is not None)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"summary{suffix}.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"\n저장: {RESULTS_DIR / f'summary{suffix}.md'}, {RESULTS_DIR / f'per_class{suffix}.csv'}")


if __name__ == "__main__":
    main()

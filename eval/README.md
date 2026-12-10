# AI 품질 평가

수행계획서의 품질 목표 6개를 `gemini-3.5-flash-lite`로 측정한다. 채점은 서버(`app/`)와 같은 코드(Gemini 호출 → 응답 검증 → 판정)를 그대로 쓴다.

| 지표 | 데이터 | 목표 |
|---|---|---|
| ① top-1 정확도 | Quick, Draw! 390장 (제시어 39개 × 10장) | 70% 이상 |
| ② 정답 제시어 합격률 | 직접 그린 80장 (배포된 서비스에서 제출) | 70% 이상 |
| ③ 오합격률 | 390장 각각에 틀린 제시어 1개를 붙여 판정 | 5% 이하 |
| ④ 출력 검증 통과율 | 모든 요청의 첫 응답 (재요청 전) | 98% 이상 |
| ⑤ 판정 일관성 | 20장 × 5회 | 90% 이상 |
| ⑥ 응답 시간 p95 | 직접 그린 80장의 서버 처리 시간 | 5초 이하 |

③은 AI를 다시 부르지 않는다. 서비스가 제시어를 AI에 보내지 않으므로, 이미 받은 AI 답에 제시어만 바꿔 끼워 판정하면 된다.

## 실행 순서 (저장소 맨 위 폴더, PowerShell)

```powershell
# 1. Quick, Draw! 평가 그림 390장 만들기 (몇 분)
.\.venv\Scripts\python.exe -m eval.prepare_quickdraw

# 2. 키 없이 흐름만 시험 (선택)
.\.venv\Scripts\python.exe -m eval.run_eval --fake --limit 5

# 3. 실제 채점: 390장 + 일관성 100회 = 약 490회 호출 (끊겨도 다시 실행하면 이어서 함)
.\.venv\Scripts\python.exe -m eval.run_eval

# 4. 배포된 서비스에서 직접 그린 그림과 결과 받기 (계정마다)
.\.venv\Scripts\python.exe -m eval.collect_drawings --user user01

# 5. 지표 계산 → eval/results/summary.md
.\.venv\Scripts\python.exe -m eval.summarize
```

- Gemini 키는 서버와 같은 `local_data\gemini-api-key.txt`를 쓴다.
- 사용량 제한(429)이나 혼잡(503)이 나면 기다렸다가 자동으로 다시 보낸다. 요청 간격은 `--sleep 2`처럼 늘릴 수 있다.
- 무작위 선택은 시드 42로 고정해서, 다시 돌려도 같은 그림·같은 틀린 제시어가 나온다.

## CloudWatch로 응답 시간 확인 (운영 증거)

CloudWatch → Logs Insights → 로그 그룹 `/aws/lambda/catchcatch-api`, 그림을 제출한 시간대로 맞추고:

```
filter ispresent(LatencyMs)
| stats count(*) as requests, pct(LatencyMs, 50) as p50, pct(LatencyMs, 95) as p95, pct(AiLatencyMs, 95) as ai_p95
```

## 데이터 출처

Quick, Draw! Dataset (Google, CC BY 4.0) — https://github.com/googlecreativelab/quickdraw-dataset  
제시어 40개 중 `boat`는 `sailboat`, `turtle`은 `sea turtle` 클래스를 쓰고, `heart`는 Quick, Draw!에 없어 이 평가에서 뺐다(AI가 고르는 목록에는 40개 그대로, 직접 그린 그림 평가에는 포함). Google 모델이 알아본(`recognized`) 그림 중에서 뽑았다.

# CatchCatch
2026-2학기 클라우드 컴퓨팅 기말 프로젝트 캐치캐치
파이팅!

접속 웹사이트 링크: http://catchcatch-web-2271206-2026.s3-website.ap-northeast-2.amazonaws.com/ (서비스 종료)
## 폴더 구조

| 폴더 | 내용 |
|---|---|
| `web/` | 프론트엔드 (S3 정적 웹 호스팅) |
| `app/` | 백엔드 API (FastAPI → Lambda + Mangum) |
| `tests/` | 백엔드 테스트 (pytest) |
| `prompts/` | 제시어 목록(`labels_v1.json`)과 AI 지시문(`classify_v1.txt`) |
| `eval/` | AI 품질 평가 스크립트와 결과 |
| `run_local.ps1`, `run_local.sh` | 로컬 실행 스크립트 (백엔드가 화면까지 함께 제공) |

## 로컬 실행 (한 번에)

**Windows PowerShell**
```powershell
.\run_local.ps1
```

**macOS / Linux**
```bash
./run_local.sh
```

- 처음 한 번은 가상환경(`.venv`) 생성과 패키지 설치를 자동으로 한다.
- **http://localhost:8000** 에서 그림판 화면과 API가 함께 열린다. API 문서는 http://localhost:8000/docs
- 계정은 `local_data/users.json`에 저장되어 서버를 다시 켜도 남는다. (`local_data/`는 git에 올라가지 않음)
- 종료는 `Ctrl + C`. PowerShell 창 안을 마우스로 클릭하면 서버가 멈추니, 멈추면 `Esc`를 누른다.
- 스크립트 실행이 막히면: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 후 다시 실행
  (zip으로 받은 폴더라면 `Unblock-File .\run_local.ps1`도 필요할 수 있다)

### Gemini API 키 넣기 (채점에 필요)

1. https://aistudio.google.com/apikey 에서 키를 발급받는다.
2. `local_data\gemini-api-key.txt` 파일을 만들고 **키 한 줄만** 넣는다. (`local_data/`는 git에 안 올라감)
3. 서버를 껐다 다시 켠다 (`Ctrl + C` → `.\run_local.ps1`).

- 키는 **절대 `web/` 폴더나 GitHub에 넣지 않는다.** 브라우저는 우리 서버만 부르고, 서버가 Gemini를 부른다.
- 기본 모델은 `gemini-3.5-flash-lite`다. `gemini-3.5-flash`는 혼잡(503)과 응답 지연이 잦아 lite를 기본으로 쓴다.
  모델 바꾸기: 실행 전에 `$env:GEMINI_MODEL = "모델명"`. 404 `ai_model_not_found`가 나면
  https://ai.google.dev/gemini-api/docs/models 에서 지금 쓸 수 있는 이름으로 바꾼다.
- 기본 모델이 붐벼서 503을 돌려줄 때 다른 모델로 넘어가게 하려면 `$env:GEMINI_FALLBACK_MODEL = "모델명"` (기본은 꺼짐).
  켜 두면 한 번 넘어간 뒤 60초 동안은 바로 대체 모델로 보낸다.
- 키 없이 화면 흐름만 보기: `$env:AI_PROVIDER = "fake"; .\run_local.ps1` (가짜 점수로 채점)

### 채점 규칙 (서버 `app/judge.py`)

- Gemini에는 **그림 + 제시어 목록 40개**만 보낸다. 지금 제시어가 뭔지는 보내지 않는다.
- Gemini는 목록 안에서 서로 다른 3개와 각각의 점수(0~100)를 돌려준다.
- **합격** = 1등이 제시어 **그리고** 단독 1등(공동 1등이면 불합격) **그리고** 50점 이상
- 빈 그림 → 400 `empty_canvas`(AI 호출 안 함), 같은 계정이 똑같은 그림 다시 제출 → 400 `duplicate_drawing`
- AI 답이 형식에 안 맞으면(3개가 아님·중복·목록 밖) 1번 다시 요청, 그래도 안 되면 502 `ai_invalid_output`
- 시간 초과 504 `ai_timeout` · 키 없음 503 `ai_not_configured` · 사용량 초과 503 `ai_rate_limited`
- 제시어 목록은 `prompts/labels_v1.json`, 지시문은 `prompts/classify_v1.txt`

### 프론트만 따로 열기 (백엔드 없이)

```bash
cd web
python -m http.server 5500   # http://localhost:5500
```

`web/js/config.js`의 `API_BASE_URL`이 비어 있으면 **로컬 테스트 모드**로 동작한다.
회원가입·로그인 정보가 브라우저(localStorage)에만 저장된다.

## 테스트

```bash
pip install -r app/requirements-dev.txt
pytest -q
```

## API

| API | 설명 | 응답 |
|---|---|---|
| `POST /auth/signup` | `{user_id, password}` 회원가입 | 201 `{user_id}` / 400 형식 오류 / 409 중복 아이디 |
| `POST /auth/login` | `{user_id, password}` 로그인 | 200 `{access_token, token_type, expires_in, user_id}` / 401 |
| `GET /auth/me` | `Authorization: Bearer <토큰>` | 200 `{user_id}` / 401 |
| `GET /health` | 상태 확인 | 200 `{status: "ok"}` |
| `GET /prompts` | 제시어 목록 | 200 `{version, prompts:[{label, name}]}` |
| `GET /prompt?exclude=cat,dog` | 무작위 제시어 1개 (이미 쓴 것 제외) | 200 `{label, name}` |
| `POST /predict` 🔒 | `{image_base64, prompt_label}` 채점 | 200 `{request_id, passed, reason, message, top3:[{label,name,score}], ...}` / 400 / 502 / 503 / 504 |
| `GET /users/me/history` 🔒 | 내 기록 (최신순) | 200 `{items:[...+image_url], count}` |
| `DELETE /users/me/history/{request_id}` 🔒 | 기록 1개 삭제 | 200 `{deleted:1}` / 404 |
| `DELETE /users/me/history` 🔒 | 내 기록 전부 삭제 | 200 `{deleted:n}` |

- 아이디: 영문 소문자·숫자·밑줄 4~20자 / 비밀번호: 8~64자, 영문+숫자 포함
- 오류 형식: `{"error": {"type": "...", "message": "..."}}`
- 비밀번호는 bcrypt 해시로만 저장하고, 로그에는 비밀번호·토큰을 남기지 않는다.

## Lambda 배포 시 환경 변수

| 이름 | 값 |
|---|---|
| `STORAGE_BACKEND` | `dynamodb` (로컬은 `file`, 테스트는 `memory`) |
| `USERS_TABLE` | `doodle-users` (PK `user_id`, String) |
| `JWT_SECRET_PARAM` | SSM SecureString 이름 (예: `/catchcatch/jwt-secret`) |
| `ALLOWED_ORIGINS` | S3 웹사이트 주소 (쉼표로 여러 개) |
| `TOKEN_TTL_MINUTES` | 토큰 유효 시간, 기본 720 |
| `GEMINI_API_KEY_PARAM` | SSM SecureString 이름 (예: `/catchcatch/gemini-api-key`) |
| `GEMINI_MODEL` | 기본 `gemini-3.5-flash-lite` |
| `GEMINI_FALLBACK_MODEL` | 기본 모델이 503일 때 쓸 모델, 기본은 빈 값(끔) |
| `AI_TIMEOUT_SECONDS` | 기본 12 (Lambda 제한 시간은 30초 이상으로) |
| `PASS_MIN_SCORE` | 기본 50 |
| `DATA_BUCKET` | 그림·결과 저장 S3 버킷 (`users/{user_id}/{request_id}/drawing.png`, `result.json`) |
| `REQUESTS_TABLE` | `doodle-requests` (PK `request_id`, TTL 속성 `expire_at`) |
| `HASHES_TABLE` | `doodle-image-hashes` (PK `hash_key`) |

- 핸들러: `app.main.handler`
- zip에 **`app/`와 함께 `prompts/` 폴더도 넣어야 한다** (제시어 목록·지시문을 거기서 읽음)
- `bcrypt`, `Pillow`는 네이티브 라이브러리라 Lambda(Linux x86_64 / arm64)용으로 패키징해야 한다.
    예: `pip install -r app/requirements.txt --target build --platform manylinux2014_x86_64 --implementation cp --python-version 3.12 --only-binary=:all:`
  그다음 `app/`, `prompts/`를 `build/` 안에 복사하고, `build/` **안의 내용물**을 zip으로 묶는다.
- Lambda 실행 역할 권한:
  - `dynamodb:GetItem`, `PutItem`, `DeleteItem` (doodle-users, doodle-requests, doodle-image-hashes)
  - `s3:GetObject`, `PutObject`, `DeleteObject` (`DATA_BUCKET/users/*`), `s3:ListBucket` (`DATA_BUCKET`)
  - `ssm:GetParameter` (JWT 키, Gemini 키 2개) — SecureString이면 `kms:Decrypt`(기본 aws/ssm 키는 자동)

## 그림판 기능

- **전체화면**: 그림판만 화면 가득. 지원하지 않는 브라우저(아이폰 Safari 등)는 화면을 꽉 채우는 모드로 대체. ESC 또는 [전체화면 종료]로 나간다. 제출하면 자동으로 전체화면이 꺼진다.
- **펜 종류**: 펜, 연필(질감), 붓(속도·필압에 따라 굵기 변화), 형광펜(반투명), 스프레이, 지우개 + 색상 10개 프리셋
- **태블릿**: 스타일러스 필압 반영, "스타일러스 펜으로만 그리기"로 손바닥 터치 무시, 그리는 중 두 번째 손가락 무시
- **해상도**: 화면에는 2배 해상도(1400×800)로 그리고, 제출 이미지는 700×400 PNG로 줄여서 보낸다.

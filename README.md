# CatchCatch
2026-2학기 클라우드 컴퓨팅 기말 프로젝트 캐치캐치

파이팅!

## 폴더 구조

| 폴더 | 내용 |
|---|---|
| `web/` | 프론트엔드 (S3 정적 웹 호스팅) |
| `app/` | 백엔드 API (FastAPI → Lambda + Mangum) |
| `tests/` | 백엔드 테스트 (pytest) |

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

### 프론트만 따로 열기 (백엔드 없이)

```bash
cd web
python -m http.server 5500   # http://localhost:5500
```

`web/js/config.js`의 `API_BASE_URL`이 비어 있으면 **로컬 테스트 모드**로 동작한다.
회원가입·로그인 정보가 브라우저(localStorage)에만 저장된다.

### 테스트

```bash
pip install -r app/requirements-dev.txt
pytest -q
```

### API

| API | 설명 | 응답 |
|---|---|---|
| `POST /auth/signup` | `{user_id, password}` 회원가입 | 201 `{user_id}` / 400 형식 오류 / 409 중복 아이디 |
| `POST /auth/login` | `{user_id, password}` 로그인 | 200 `{access_token, token_type, expires_in, user_id}` / 401 |
| `GET /auth/me` | `Authorization: Bearer <토큰>` | 200 `{user_id}` / 401 |
| `GET /health` | 상태 확인 | 200 `{status: "ok"}` |

- 아이디: 영문 소문자·숫자·밑줄 4~20자 / 비밀번호: 8~64자, 영문+숫자 포함
- 오류 형식: `{"error": {"type": "...", "message": "..."}}`
- 비밀번호는 bcrypt 해시로만 저장하고, 로그에는 비밀번호·토큰을 남기지 않는다.

### Lambda 배포 시 환경 변수

| 이름 | 값 |
|---|---|
| `STORAGE_BACKEND` | `dynamodb` (로컬은 `file`, 테스트는 `memory`) |
| `USERS_TABLE` | `doodle-users` (PK `user_id`, String) |
| `JWT_SECRET_PARAM` | SSM SecureString 이름 (예: `/catchcatch/jwt-secret`) |
| `ALLOWED_ORIGINS` | S3 웹사이트 주소 (쉼표로 여러 개) |
| `TOKEN_TTL_MINUTES` | 토큰 유효 시간, 기본 720 |

- 핸들러: `app.main.handler`
- `bcrypt`는 네이티브 라이브러리라 Lambda(Linux x86_64 / arm64)용으로 패키징해야 한다.
  예: `pip install -r app/requirements.txt --platform manylinux2014_x86_64 --only-binary=:all: -t package/`
- Lambda 실행 역할 권한: `dynamodb:GetItem`, `dynamodb:PutItem` (doodle-users), `ssm:GetParameter` (JWT 키 1개)

## 그림판 기능

- **전체화면**: 그림판만 화면 가득. 지원하지 않는 브라우저(아이폰 Safari 등)는 화면을 꽉 채우는 모드로 대체. ESC 또는 [전체화면 종료]로 나간다. 제출하면 자동으로 전체화면이 꺼진다.
- **펜 종류**: 펜, 연필(질감), 붓(속도·필압에 따라 굵기 변화), 형광펜(반투명), 스프레이, 지우개 + 색상 10개 프리셋
- **태블릿**: 스타일러스 필압 반영, "스타일러스 펜으로만 그리기"로 손바닥 터치 무시, 그리는 중 두 번째 손가락 무시
- **해상도**: 화면에는 2배 해상도(1400×800)로 그리고, 제출 이미지는 700×400 PNG로 줄여서 보낸다.

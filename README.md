# CatchCatch
2026-2학기 클라우드 컴퓨팅 기말 프로젝트 캐치캐치

파이팅!

## 폴더 구조

| 폴더 | 내용 |
|---|---|
| `web/` | 프론트엔드 (S3 정적 웹 호스팅) |
| `app/` | 백엔드 API (FastAPI → Lambda + Mangum) |
| `tests/` | 백엔드 테스트 (pytest) |

## 프론트엔드 실행

```bash
cd web
python3 -m http.server 5500
# 브라우저에서 http://localhost:5500 접속
```

- `web/js/config.js`의 `API_BASE_URL`이 비어 있으면 **로컬 테스트 모드**로 동작한다.
  회원가입·로그인 정보가 브라우저(localStorage)에만 저장되므로 백엔드 없이 화면을 확인할 수 있다.
- 백엔드에 연결하려면 `API_BASE_URL`에 API 주소를 넣는다. (예: `http://localhost:8000`, 배포 후에는 API Gateway 주소)

## 백엔드 실행 (로컬)

```bash
pip install -r app/requirements-dev.txt

# 메모리 저장소로 실행 (DynamoDB 없이)
STORAGE_BACKEND=memory \
JWT_SECRET=local-dev-secret-change-me-0123456789 \
ALLOWED_ORIGINS=http://localhost:5500 \
uvicorn app.main:app --reload --port 8000

# 테스트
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
| `STORAGE_BACKEND` | `dynamodb` |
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

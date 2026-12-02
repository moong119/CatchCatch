#!/usr/bin/env bash
# CatchCatch 로컬 실행 (macOS / Linux)
# 사용법: ./run_local.sh   → http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"

[ -x .venv/bin/python ] || python3 -m venv .venv
PY=.venv/bin/python

REQ_HASH="$("$PY" -c 'import hashlib;print(hashlib.sha256(open("app/requirements.txt","rb").read()+open("app/requirements-dev.txt","rb").read()).hexdigest())')"
if [ "$(cat .venv/.requirements-hash 2>/dev/null || true)" != "$REQ_HASH" ]; then
  echo "패키지를 설치하는 중..."
  "$PY" -m pip install --disable-pip-version-check -q -r app/requirements-dev.txt
  echo "$REQ_HASH" > .venv/.requirements-hash
fi

mkdir -p local_data
[ -f local_data/jwt-secret.txt ] || "$PY" -c "import secrets; print(secrets.token_urlsafe(32))" > local_data/jwt-secret.txt

export STORAGE_BACKEND=file LOCAL_DATA_DIR=local_data SERVE_WEB=1
export JWT_SECRET="$(cat local_data/jwt-secret.txt)"
export ALLOWED_ORIGINS="http://localhost:$PORT,http://127.0.0.1:$PORT"

echo "CatchCatch -> http://localhost:$PORT  (API 문서: /docs, 종료: Ctrl+C)"
exec "$PY" -m uvicorn app.main:app --reload --reload-dir app --port "$PORT"
